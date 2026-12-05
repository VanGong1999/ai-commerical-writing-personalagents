"""Personal assistant model/tool turn loop; HTTP and ownership enter through the router."""
from __future__ import annotations
import json
from ..context_refs import current_turn_refs
from typing import Any
from sqlmodel import Session
from ..models import Conversation
from .contracts import SupervisorServices

async def run_supervisor(
    session: Session,
    conv: Conversation,
    emit,
    *,
    claimed_events: list | None = None,
    services: SupervisorServices,
) -> str | None:
    """多轮 REACT 循环。遇到确认/无工具即停；返回最终回复文本。

    claimed_events：本轮已抢占事件；步间用 claim_additional 并入新到达消息（全双工）。
    默认委托 bot_runtime.run_bot_turn（幕僚长 / 会话绑定 Bot）。
    """
    # 群聊走 group_router
    if getattr(conv, "kind", "dm") == "group":
        from ..group_router import run_group_turn

        return await run_group_turn(session, conv, emit, claimed_events=claimed_events)

    from ..bot_registry import CHIEF_BOT_ID, get_bot, seed_system_bots
    from ..bot_runtime import run_bot_turn

    try:
        seed_system_bots(session)
    except Exception:  # noqa: BLE001
        pass
    bot_id = getattr(conv, "bot_id", None) or CHIEF_BOT_ID
    from ..knowledge_colleague import colleague
    bot = (get_bot(session, CHIEF_BOT_ID) if bot_id == CHIEF_BOT_ID else
           colleague(session, bot_id, conv.user_id, conv.project_id))
    if bot is not None:
        return await run_bot_turn(session, conv, bot, emit, claimed_events=claimed_events)

    # 兜底：旧逻辑（无 Bot 表时）
    turn_id = services.new_id()
    batch = list(claimed_events or [])

    async def emit_and_log(event: str, data: dict[str, Any]) -> None:
        if event == "error":
            from ..feishu_outbox import ReplyTurn
            data = {**data, "botId": services.CHIEF_ID, "contextRefs": current_turn_refs(conv.id)}
            active = ReplyTurn.current(session, conv.id)
            if active:
                active.fallback_actor = services.CHIEF_ID
        kind_map = {
            "tool_call": "tool_call",
            "tool_result": "tool_result",
            "read_progress": "read_progress",
            "budget_handoff": "budget_handoff",
            "plan": "dispatch",
            "confirm": "confirm",
            "done": "reply",
            "error": "error",
        }
        kind = kind_map.get(event)
        if event == "tool_result" and (data.get("detail") or {}).get("error"):
            kind = "error"
        if kind:
            step = services._append_run_step(
                session,
                conv.id,
                kind,
                {"event": event, **data},
                actor=services.CHIEF_ID,
                turn_id=turn_id,
                run_id=data.get("run_id") or data.get("runId"),
            )
        if event == "budget_handoff":
            data = step.payload
        await emit(event, data)

    loaded_tools: set[str] = set(services._CORE_NAMES)
    loaded_tool_order: list[str] = []
    error_sig = ""
    error_sig_hits = 0

    turn_limit=min(services.MAX_TURNS,getattr(services.get_settings(),'personal_agent_max_turns',services.MAX_TURNS))
    observed_history=[]
    budget_warnings=set()
    for turn in range(turn_limit):
        merged_extra = None
        # 步间注入：运行期间到达的新 pending 并入本轮
        try:
            from ..agent_inbox import claim_additional, inbox_event_actions, merge_user_messages

            extra = claim_additional(session, conv.id)
            if extra:
                batch.extend(extra)
                merged_extra = merge_user_messages(extra)
                if merged_extra:
                    services._append_message(
                        session,
                        conv.id,
                        "user",
                        merged_extra,
                        actions=inbox_event_actions(extra),
                    )
        except Exception:  # noqa: BLE001
            merged_extra = None
        if merged_extra:
            await emit_and_log(
                "tool_result",
                {
                    "tool": "_inbox_inject",
                    "detail": {"injected": len(extra), "preview": merged_extra[:120]},
                },
            )

        try:
            original_history = services._load_history(session, conv.id)
            history = services._compact_history(original_history, max_chars=2**63 - 1)
            observed_history=history
        except services.ContextBudgetExceeded as exc:
            await services._emit_budget_delivery(session,conv,emit_and_log,services.CHIEF_ID,turn_id,getattr(exc,'visible_messages',observed_history),'context_budget','limit_reached',turn+1,turn_limit)
            await emit_and_log("error", {"message": str(exc), "code": getattr(exc,"code","context_budget_exceeded")})
            return str(exc)
        try:
            memory_sources = []
            sections = [{"name": "platform", "text": services.SUPERVISOR_SYSTEM}]
            if conv.source == "feishu":
                sections.append({"name": "feishu", "text": services.FEISHU_IM_HINT})
            sections.append({"name": "facts", "text": services._core_facts_block(session, conv, memory_sources)})
            system = "".join(section["text"] for section in sections)
        except services.ContextSourceUnavailable as exc:
            await emit_and_log("error", {"message": str(exc), "code": "context_source_unavailable"})
            return str(exc)
        from ..feedback_loop import conversation_context
        user_preferences = conversation_context(session, conv.project_id)
        if user_preferences:
            sections.append({"name": "user_preferences", "text": user_preferences})
            system += "\n" + user_preferences
        # candidate 静默：可回 [NOOP]
        if any(getattr(e, "source", "") == "feishu_candidate" for e in batch):
            system += (
                "\n## 候选事件\n"
                "本批含群聊候选消息：若不需要行动，请只回复 [NOOP]，不要调用工具。\n"
            )
        messages, sections = services._personal_model_context(system, history, sections)
        active_tools = services._tools_for_loaded(loaded_tools, loaded_tool_order)
        try:
            messages = services._budget_personal_request(messages, active_tools,remaining_turns=turn_limit-turn)
            observed_history=messages
            warning=getattr(messages,'budget_delivery_hint',None)
            reason=getattr(messages,'budget_delivery_reason',None)
            if warning and reason not in budget_warnings:
                await services._emit_budget_delivery(session,conv,emit_and_log,services.CHIEF_ID,turn_id,messages,reason,'warning',turn+1,turn_limit,hint_included=warning=='included')
                budget_warnings.add(reason)
            services.check_owner(session, conv.id)
            call_id = services.new_id()
            services._append_run_step(session, conv.id, "model_call", {
                "manifest": services.context_manifest(messages, original_history, active_tools, sections, memory_sources)
            }, actor=services.CHIEF_ID, turn_id=turn_id, step_id=call_id)
            with services.personal_project_dispatch(session,conv):
                resp = await services.chat_completion(
                    messages,
                    temperature=0.2,
                    max_tokens=services.get_settings().personal_agent_max_output_tokens,
                    tools=active_tools,
                    tool_choice="auto",
                    admit_priority="pa_meta",
                )
        except Exception as exc:  # noqa: BLE001
            from ..llm_service import LlmBusyError
            from llm_gateway import RateLimitedError

            if getattr(exc,"code",None)=='context_source_unavailable':
                await services._emit_budget_delivery(session,conv,emit_and_log,services.CHIEF_ID,turn_id,[], 'source_unavailable','limit_reached',turn+1,turn_limit)
                await emit_and_log("error",{"message":str(exc),"code":exc.code})
                return str(exc)
            if getattr(exc, "code", None) in {"context_budget_exceeded","context_length_exceeded"}:
                await services._emit_budget_delivery(session,conv,emit_and_log,services.CHIEF_ID,turn_id,getattr(exc,'visible_messages',observed_history),'context_budget','limit_reached',turn+1,turn_limit)
                await emit_and_log("error", {"message": str(exc), "code": getattr(exc,"code","context_budget_exceeded")})
                return str(exc)
            if isinstance(exc, (LlmBusyError, RateLimitedError)) or "rate limited" in str(exc).lower():
                msg = "上游限流，已排队自动重试。请稍后再发，或降低并发后继续。"
                await emit_and_log(
                    "error",
                    {"message": msg, "code": "rate_limited", "retryAfter": getattr(exc, "retry_after_s", 15)},
                )
                return msg
            await emit_and_log("error", {"message": str(exc)})
            return f"LLM 调用失败：{exc}。下一步：检查模型 Provider 或稍后重试。"

        try:
            from ..bot_runtime import record_bot_usage
            usage_id = record_bot_usage(session, bot_id=CHIEF_BOT_ID, user_id=conv.user_id,
                             project_id=conv.project_id, **services.actual_usage(resp))
        except Exception:  # noqa: BLE001
            usage_id = None
        services._append_run_step(session, conv.id, "usage", {"callId": call_id, "usageEventId": usage_id,
                         **services.actual_usage(resp)}, actor=services.CHIEF_ID, turn_id=turn_id)
        services.check_owner(session, conv.id)
        try:
            services.validate_agent_output(resp)
        except services.IncompleteAgentOutput as exc:
            await emit_and_log("error", {"message": str(exc), "code": exc.code})
            return str(exc)

        tool_calls = list(getattr(resp, "tool_calls", None) or [])
        content = getattr(resp, "content", "") or ""
        try:
            if not tool_calls and content:
                tool_calls = services._extract_dsml_tool_calls(content)
            services.validate_tool_batch(tool_calls, services.SUPERVISOR_TOOLS_ALL)
        except (services.IncompleteAgentOutput, services.HTTPException) as exc:
            await emit_and_log("error", {"message": str(exc), "code": "incomplete_model_output",
                **({"validation":exc.validation} if getattr(exc,"validation",None) else {})})
            return str(exc)

        if not tool_calls:
            reply = services._clean_dsml(content)
            if not reply.strip():
                msg = "模型未返回有效回复，本轮未执行工具。请重试。"
                await emit_and_log("error", {"message": msg, "code": "incomplete_model_output"})
                return msg
            # 候选静默：不投递对外信道
            if reply.strip().upper() == "[NOOP]" or reply.strip() == "NOOP":
                reply = ""
                services._append_message(session, conv.id, "assistant", "[NOOP]", final_reply=True)
                await emit_and_log("done", {"reply": "", "noop": True, "conversationId": conv.id})
                return ""
            services._append_message(session, conv.id, "assistant", reply, final_reply=True)
            await emit_and_log("done", {"reply": reply, "conversationId": conv.id})
            return reply

        # 确保每个 tool_call 有稳定 id，便于配对
        for tc in tool_calls:
            if not tc.get("id"):
                tc["id"] = services.new_id()

        services._route_collaboration_calls(tool_calls, history, conv.project_id)

        # 记录 assistant 的 tool_calls
        services._append_message(session, conv.id, "assistant", content, tool_calls=tool_calls)

        # 预扫描：是否有需要确认的调用；若有，整轮为每个 tool_call 写占位 tool 结果
        confirm_idx: int | None = None
        confirm_name = ""
        confirm_args: dict[str, Any] = {}
        confirm_text = ""
        for i, tc in enumerate(tool_calls):
            fn = tc.get("function") or {}
            name = str(fn.get("name") or "")
            args = services._parse_tool_args(tc)
            c_name, c_args = name, args
            if name in {"invoke_tool", "tool_invoke"}:
                c_name = str(args.get("name") or "")
                c_args = args.get("args") if isinstance(args.get("args"), dict) else {}
            if args.get("_parse_error"):
                continue
            reason = services._requires_confirm(c_name, c_args)
            if reason:
                confirm_idx = i
                confirm_name, confirm_args, confirm_text = c_name, c_args, reason
                break

        if confirm_idx is not None:
            confirm_tc = tool_calls[confirm_idx]
            confirm_tcid = str(confirm_tc.get("id") or services.new_id())
            confirm_result_id=None
            for i, tc in enumerate(tool_calls):
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "")
                tcid = str(tc.get("id") or services.new_id())
                if i == confirm_idx:
                    text = f"等待用户确认：{confirm_text}"
                    action_type = "confirm_pending"
                else:
                    text = "已暂停，待确认后再执行。"
                    action_type = "paused_for_confirm"
                tool_message=services._append_message(
                    session,
                    conv.id,
                    "tool",
                    text,
                    actions=[
                        {
                            "type": action_type,
                            "tool": name,
                            "tool_call_id": tcid,
                            "name": name,
                        }
                    ],
                )
                if i==confirm_idx:confirm_result_id=tool_message.id
            msg = services._append_message(
                session,
                conv.id,
                "assistant",
                confirm_text,
                final_reply=True,
                actions=[
                    {
                        "type": "confirm_required",
                        "tool": confirm_name,
                        "args": confirm_args,
                        "tool_call_id": confirm_tcid,
                        "toolMessageId":confirm_result_id,
                        "paused_tool_call_ids": [
                            str(tc.get("id") or "") for j, tc in enumerate(tool_calls) if j != confirm_idx
                        ],
                    }
                ],
            )
            # 同步推一条 message 事件：让前端立即渲染确认卡片（含批准/拒绝按钮）
            await emit_and_log(
                "message",
                {
                    "id": msg.id,
                    "conversationId": conv.id,
                    "role": "assistant",
                    "content": confirm_text,
                    "actions":msg.actions,
                    "createdAt": msg.created_at.isoformat(),
                },
            )
            await emit_and_log(
                "confirm",
                {
                    "messageId": msg.id,
                    "actions": msg.actions,
                    "conversationId": conv.id,
                    "tool": confirm_name,
                    "args": confirm_args,
                    "message": confirm_text,
                    "toolCallId": confirm_tcid,
                },
            )
            return None

        read_history=[*messages,{'role':'assistant','tool_calls':tool_calls}]
        for tc in tool_calls:
            fn = tc.get("function") or {}
            name = str(fn.get("name") or "")
            args = services._parse_tool_args(tc)
            tcid = str(tc.get("id") or services.new_id())
            # 自动路由：目录内但未加载 → 加载并执行
            if name in services._TOOL_INDEX and name not in loaded_tools:
                loaded_tools.add(name)
            if args.get("_parse_error"):
                text = (
                    f"工具参数不是合法 JSON：{args.get('_parse_error')}。"
                    "请重发这次工具调用，确保 arguments 是合法 JSON 对象。"
                )
                detail = {"tool": name, "error": "invalid_args_json"}
                err_code = "invalid_args_json"
            else:
                await emit_and_log("tool_call", {"tool": name, "args": args, "toolCallId": tcid})
                services.check_owner(session, conv.id)
                text, detail = await services._execute_supervisor_tool(name, args, session, conv)
                from ..personal_read_reuse import reuse_tool_result
                text, detail = reuse_tool_result(name, args, text, detail, read_history)
                services._audit_safe(session, conv, name, args, text, detail)
                err_code = ""
                if name in {"tool_search", "search_tools"}:
                    for n in detail.get("load") or []:
                        if n in services._TOOL_INDEX:
                            loaded_tools.add(str(n))
                if detail.get("tool") == "plan" and detail.get("ok") is True:
                    await emit_and_log(
                        "plan",
                        {
                            "goal": detail.get("goal"),
                            "format": detail.get("format"),
                            "steps": detail.get("steps"),
                            "ok": True,
                            "executionStatus": detail["executionStatus"],
                        },
                    )
                if str(text).startswith("未知工具"):
                    err_code = "unknown_tool"

            if err_code:
                sig = f"{name}|{err_code}"
                if sig == error_sig:
                    error_sig_hits += 1
                else:
                    error_sig, error_sig_hits = sig, 1
                if error_sig_hits >= 3:
                    await emit_and_log("error", {"message": f"熔断：{sig}"})
                    return f"工具调用熔断（{sig} 连续失败），请换指令后重试。"
            else:
                error_sig, error_sig_hits = "", 0

            await emit_and_log("tool_result", {"tool": name, "detail": detail, "toolCallId": tcid})
            services._append_message(
                session,
                conv.id,
                "tool",
                text,
                actions=[{"type": "tool_result", "tool": name, "tool_call_id": tcid, "name": name, "detail": services._json_safe(detail)}],
            )
            from ..personal_read_progress import diagnose_read_result
            progress=diagnose_read_result(name,args,text,read_history,call_id=tcid)
            read_history.append({'role':'tool','tool_call_id':tcid,'content':text})
            observed_history=read_history
            if progress:
                await emit_and_log('read_progress',{**progress,'toolCallId':tcid})

    await services._emit_budget_delivery(session,conv,emit_and_log,services.CHIEF_ID,turn_id,observed_history,'turn_budget','limit_reached',turn_limit,turn_limit)
    reply = "本轮已达到回合上限，已保存阶段交接。部分读取或操作已有回执，但未覆盖范围和剩余验收尚未确认；请先核对已有稿件版本，再拆分后续请求，不要直接重放写入。"
    services._append_message(session, conv.id, "assistant", reply, final_reply=True)
    await emit_and_log("done", {"reply": reply, "conversationId": conv.id,"complete":False,"budgetStop":True})
    return reply
