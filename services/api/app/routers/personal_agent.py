"""Personal Agent：统一对话账本 + Supervisor 决策层。

Phase B：Conversation / Message 记录 + 时间线聚合。
Phase C：有状态多轮 REACT 工具循环（分类 simple/team、确认门槛、SSE 流式）。
"""

from __future__ import annotations

from ..agent_inbox import check_owner, conversation_owner, fence_turn_writes, owned_turn

import json
import re
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlmodel import Session, select

from ..context_manifest import context_manifest, memory_source, section_source
from ..context_refs import live_context_refs, resolve_refs, refs_from_evidence, quoted_context, reference_turn, include_turn_refs, current_turn_refs, reference_emitter
from ..agent_colleagues import FORMAT_LABEL
from ..memory_service import _cjk_bigrams
from ..db import get_session
from ..scheduling import SCHEDULE_TASK_JOB_TYPES, initial_run_at, validate_schedule, validate_schedule_job_type
from ..llm_service import chat_completion
from ..personal_agent_output import validate_tool_batch, IncompleteAgentOutput, actual_usage, validate_agent_output
from ..personal_vfs_discovery import DISCOVERY_PROPERTIES,discover,bounded_discovery_receipt
from ..personal_plan import PLAN_PROPERTIES, PLAN_REQUIRED, plan_result, bounded_plan_receipt
from ..personal_budget_delivery import BudgetDeliveryMessage,prepare_delivery_context,bound_handoff,handoff_for_turn,personal_project_dispatch
from ..settings import get_settings
from ..memory_service import MemoryConflictError, MemoryFrozenError, cas_write_memory
from ..run_steps import conversation_steps, next_step_seq
from ..models import (
    ActivityLog,
    AgentRun,
    Artifact,
    Conversation,
    Job,
    MemoryFile,
    Message,
    Project,
    RunStep,
    TaskProposal,
    new_id,
    utcnow,
)
from .. import vfs as vfs_mod
from ..schemas import (
    ChatConversationIn,
    ConversationOut,
    CreateConversationIn,
    MessageOut,
    RespondConversationIn,
)
from ..agent_colleagues import agent_id_from_bot_id, bot_id_aliases, canonical_members, is_agent_colleague_id
from ..seed import DEMO_USER
from .assistant import (
    _clean_dsml,
    _crawl,
    _detect_agent,
    _extract_dsml_tool_calls,
    _latest_project,
    _log,
    _search_distilled,
    _trigger_agent,
)

from ..personal_agent.catalog import (MAX_TURNS, _SUBAGENT_ROLE_AGENT, CHIEF_ID, CHIEF_NAME, APPROVAL_STATE_AUTHORITY, SUPERVISOR_SYSTEM, FEISHU_IM_HINT, _tool, SUPERVISOR_TOOLS_ALL, _CORE_NAMES, READONLY_TOOLS, studio_tools, CORE_SUPERVISOR_TOOLS, SUPERVISOR_TOOLS, _TOOL_INDEX)
from ..personal_agent.registry import TOOL_HANDLERS
from ..personal_agent.contracts import ToolServices

async def _dispatch_capability(name,args,session,conv,project_id,detail):
    services=ToolServices(_detect_agent=_detect_agent, _execute_supervisor_tool=_execute_supervisor_tool, _json_safe=_json_safe, _lifecycle_tool=_lifecycle_tool, _log=_log, _memory_metadata=_memory_metadata, _route_collaboration_tool=_route_collaboration_tool, _shared_memory_eligible=_shared_memory_eligible, _trigger_agent=_trigger_agent)
    return await TOOL_HANDLERS[name](name,args,session,conv,project_id=project_id,detail=detail,services=services)

from ..personal_agent.history import (_EVIDENCE_FIELD, _HistoryEntry, _load_history, _parse_tool_args, _receipt, _sanitize_history)
from ..personal_agent.context import (ContextSourceUnavailable, _core_facts_block, _memory_context_block, _memory_metadata, _project_decisions, _shared_memory_eligible)
from ..personal_agent.observability import (_aware_dt, _backend_overview, _current_watchdog_steps, _dedupe_alerts, _run_out, _runtime_snapshot, _stuck_minutes, _sub_out, _timer_conversation_id, _timer_out, _title_maps)

from ..personal_agent.contracts import SupervisorServices
from ..personal_agent.supervisor import run_supervisor

router = APIRouter(prefix="/conversations", tags=["personal-agent"])

# —— Phase B：统一对话账本 ——

def _conversation_out(conv: Conversation) -> ConversationOut:
    return ConversationOut.model_validate(conv, from_attributes=True).model_copy(update={
        "bot_id": agent_id_from_bot_id(conv.bot_id),
        "member_bot_ids": canonical_members(conv.member_bot_ids or []),
    })

@router.get("", response_model=list[ConversationOut])
def list_conversations(
    source: str | None = None,
    project_id: str | None = None,
    session: Session = Depends(get_session),
) -> list[ConversationOut]:
    stmt = select(Conversation).where(Conversation.user_id == DEMO_USER)
    if source:
        stmt = stmt.where(Conversation.source == source)
    if project_id:
        stmt = stmt.where(Conversation.project_id == project_id)
    stmt = stmt.order_by(Conversation.updated_at.desc())
    return [_conversation_out(conv) for conv in session.exec(stmt)]

@router.post("", response_model=ConversationOut)
def create_conversation(
    body: CreateConversationIn,
    session: Session = Depends(get_session),
) -> ConversationOut:
    from ..bot_registry import CHIEF_BOT_ID, seed_system_bots

    try:
        seed_system_bots(session)
    except Exception:  # noqa: BLE001
        pass
    if {"pipeline_execution", "pipelineAdmissionProjectId"} & (body.group_rules or {}).keys():
        raise HTTPException(422, "工作流执行记录由服务端生成")
    kind = getattr(body, "kind", None) or "dm"
    bot_id = agent_id_from_bot_id(body.bot_id)
    from ..knowledge_colleague import colleague, owned_project
    if body.project_id:
        owned_project(session, body.project_id, DEMO_USER)
    from ..knowledge_colleague import team_members
    team = team_members(session, body.team_id, DEMO_USER) if body.team_id else None
    members = body.member_bot_ids or (team.member_bot_ids if team else [])
    lead = (body.group_rules or {}).get("lead_bot_id") or (team.lead_bot_id if team else None)
    for identity in canonical_members([identity for identity in [bot_id, *members, lead] if identity]):
        colleague(session, identity, DEMO_USER, body.project_id)
    if kind in ("dm", "bot_dm") and bot_id:
        existing = session.exec(select(Conversation).where(
            Conversation.user_id == DEMO_USER, Conversation.project_id == body.project_id,
            Conversation.source == body.source, Conversation.kind.in_(("dm", "bot_dm")),
            Conversation.bot_id.in_(bot_id_aliases(bot_id)),
        ).order_by(Conversation.updated_at.desc(), Conversation.id)).first()
        if existing:
            return _conversation_out(existing)
    if kind == "dm" and not bot_id:
        bot_id = CHIEF_BOT_ID
    title = body.title
    if not title:
        if kind == "group":
            title = "群聊"
        elif bot_id and bot_id != CHIEF_BOT_ID:
            from ..bot_registry import get_bot

            b = get_bot(session, bot_id)
            title = f"与{b.name}" if b else "新对话"
        else:
            title = "新对话"
    conv = Conversation(
        user_id=DEMO_USER,
        source=body.source,
        project_id=body.project_id,
        title=title,
        kind=kind,
        bot_id=bot_id,
        team_id=getattr(body, "team_id", None),
        member_bot_ids=canonical_members(body.member_bot_ids or []),
        group_rules=dict(getattr(body, "group_rules", None) or {}),
    )
    session.add(conv)
    session.commit()
    session.refresh(conv)
    return _conversation_out(conv)

@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: str,
    session: Session = Depends(get_session),
) -> ConversationOut:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    return _conversation_out(conv)

def _message_out(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        conversation_id=m.conversation_id,
        role=m.role,
        content=m.content,
        tool_calls=m.tool_calls,
        actions=m.actions,
        confirm=any(
            (a or {}).get("type") == "confirm_required" for a in (m.actions or [])
        ),
        run_id=m.run_id,
        bot_id=agent_id_from_bot_id(getattr(m, "bot_id", None)),
        mentions=canonical_members(getattr(m, "mentions", None) or []),
        evidence=list(getattr(m, "evidence", None) or []),
        context_refs=refs_from_evidence(m.evidence or []),
        created_at=m.created_at,
    )

@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(
    conversation_id: str,
    session: Session = Depends(get_session),
) -> list[MessageOut]:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
    )
    from ..feishu_outbox import metadata
    from ..models import FeishuReplyPart
    parts = {}
    for part in session.exec(select(FeishuReplyPart).where(
        FeishuReplyPart.conversation_id == conv.id).order_by(FeishuReplyPart.position)):
        parts.setdefault(part.message_id, []).append(part)
    messages = [_message_out(m) for m in session.exec(stmt)]
    for message in messages:
        if message.id in parts:
            message.actions = [*message.actions, {"type": "feishu_delivery",
                "parts": metadata(parts[message.id])}]
    return messages

@router.get("/{conversation_id}/messages/{message_id}/feishu-delivery")
def get_feishu_delivery(conversation_id: str, message_id: str, session: Session = Depends(get_session)):
    from ..feishu_outbox import metadata
    from ..models import FeishuReplyPart
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    parts = session.exec(select(FeishuReplyPart).where(FeishuReplyPart.conversation_id == conv.id,
        FeishuReplyPart.message_id == message_id).order_by(FeishuReplyPart.position)).all()
    return {"parts": metadata(parts)}

@router.post("/{conversation_id}/messages/{message_id}/feishu-retry")
def retry_feishu_reply(conversation_id: str, message_id: str, session: Session = Depends(get_session)):
    from ..feishu_outbox import retry
    conv = session.get(Conversation, conversation_id)
    message = session.get(Message, message_id)
    if not conv or conv.user_id != DEMO_USER or not message or message.conversation_id != conv.id:
        raise HTTPException(404, "message not found")
    if not retry(session, conv, message):
        raise HTTPException(409, "请核对本会话飞书绑定及当前投递状态")
    return {"ok": True}

@router.get("/{conversation_id}/timeline")
def conversation_timeline(
    conversation_id: str,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")

    events: list[dict[str, Any]] = []

    log_conds = [ActivityLog.conversation_id == conversation_id]
    if conv.project_id:
        log_conds.append(ActivityLog.project_id == conv.project_id)
    for row in session.exec(select(ActivityLog).where(*log_conds)).all():
        events.append({
            "kind": "activity",
            "id": row.id,
            "actor": row.actor,
            "action": row.action,
            "summary": row.summary,
            "projectId": row.project_id,
            "detail": row.detail,
            "createdAt": row.created_at,
        })

    run_conds = [AgentRun.conversation_id == conversation_id]
    if conv.project_id:
        run_conds.append(AgentRun.project_id == conv.project_id)
    for row in session.exec(select(AgentRun).where(*run_conds)).all():
        events.append({
            "kind": "run",
            "id": row.id,
            "agentId": row.agent_id,
            "status": row.status,
            "projectId": row.project_id,
            "outputArtifactIds": row.output_artifact_ids,
            "tokenPrompt": row.token_prompt,
            "tokenCompletion": row.token_completion,
            "createdAt": row.created_at,
            "finishedAt": row.finished_at,
        })

    job_conds = [Job.conversation_id == conversation_id]
    if conv.project_id:
        job_conds.append(Job.project_id == conv.project_id)
    for row in session.exec(select(Job).where(*job_conds)).all():
        events.append({
            "kind": "job",
            "id": row.id,
            "type": row.type,
            "status": row.status,
            "projectId": row.project_id,
            "createdAt": row.created_at,
            "startedAt": row.started_at,
            "finishedAt": row.finished_at,
        })

    events.sort(key=lambda e: e["createdAt"], reverse=True)
    return {"conversationId": conversation_id, "projectId": conv.project_id, "events": events}

# —— 确认门槛：写正文 / 采纳 / 批量编排需人工确认 ——

# 与 packages/agent-runtime/src/subagents.ts BUILTIN_SUBAGENTS 的 role→agentId 映射对齐

# 全量工具定义（执行路由）；LLM 初始只看到 CORE

# 兼容旧引用

def _estimate_chars(messages: list[dict[str, Any]]) -> int:
    n = 0
    for m in messages:
        n += len(str(m.get("content") or ""))
        for tc in m.get("tool_calls") or []:
            n += len(json.dumps(tc, ensure_ascii=False))
    return n

def _truncate_tool_bodies(history: list[dict[str, Any]], *, limit: int = 1200) -> list[dict[str, Any]]:
    """微压缩：始终截断过长 tool 结果（对齐 agent-worker microCompactTools）。"""
    out: list[dict[str, Any]] = []
    called_tools: dict[str, str] = {}
    for m in history:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            called_tools = {}
            for tc in m["tool_calls"]:
                call_id = str(tc.get("id") or "")
                name = str((tc.get("function") or {}).get("name") or "")
                if name in {"invoke_tool", "tool_invoke"}:
                    arguments = _parse_tool_args(tc)
                    # Execution accepts one wrapper layer; nested wrappers are
                    # rejected, so only the immediate authoritative target counts.
                    name = str(arguments.get("name") or "").strip() if not arguments.get("_parse_error") else ""
                if call_id:
                    called_tools[call_id] = name
        elif m.get("role") != "tool":
            called_tools.clear()
        c = str(m.get("content") or "")
        actual_tool = called_tools.pop(str(m.get("tool_call_id") or ""), "") if m.get("role") == "tool" else ""
        # Server-bounded shared-memory pages carry exact content/hash/offset
        # receipts. Identify the tool through its causal call, not result metadata.
        bounded_memory_page = actual_tool == "read_memory" and len(c.encode('utf-8')) <= 6000
        from ..personal_read_pages import bounded_vfs_receipt
        bounded_source_page = actual_tool == 'read' and bounded_vfs_receipt(c)
        bounded_artifact_page = actual_tool in {"read_artifact", "list_artifacts"} and len(c.encode("utf-8")) <= studio_tools.EXACT_PAGE_BUDGET
        bounded_plan = actual_tool == 'plan' and bounded_plan_receipt(c)
        bounded_discovery = actual_tool in DISCOVERY_PROPERTIES and bounded_discovery_receipt(c,actual_tool)
        if m.get("role") == "tool" and len(c) > limit and not (bounded_memory_page or bounded_artifact_page or bounded_source_page or bounded_plan or bounded_discovery):
            nm = _HistoryEntry(m)
            nm.message_id = getattr(m, "message_id", None)
            nm.note = getattr(m, "note", None)
            nm.optional_read = getattr(m, "optional_read", False)
            nm["content"] = c[:400] + f"\n…[truncated {len(c)}]…\n" + c[-200:]
            if nm.note:
                nm["content"] += "\n" + json.dumps(nm.note, ensure_ascii=False)
            out.append(nm)
        else:
            out.append(m)
    return out

async def _emit_budget_delivery(session,conv,emit,actor,turn_id,messages,reason,phase,turn,max_turns,*,hint_included=None):
    check_owner(session,conv.id)
    payload=handoff_for_turn(session,conv,actor,turn_id,messages,reason,phase,turn,max_turns)
    if hint_included is not None:payload['hintIncluded']=hint_included
    check_owner(session,conv.id)
    await emit('budget_handoff',payload)

class ContextBudgetExceeded(ValueError):
    """Mandatory current-turn context cannot fit without changing user evidence."""

    code = "context_budget_exceeded"

def _bound_history(history: list[dict[str, Any]], max_chars: int) -> list[dict[str, Any]]:
    if _estimate_chars(history) <= max_chars:
        return history
    raise ContextBudgetExceeded("当前请求、引用及历史证据超出上下文预算；请拆分请求后重试。")

def _compact_history(
    history: list[dict[str, Any]],
    *,
    trigger_chars: int = 16000,
    keep_tail: int = 16,
    keep_head_users: int = 2,
    max_chars: int = 64000,
) -> list[dict[str, Any]]:
    """Keep scoped receipts and user turns in chronological order, plus the exact latest round."""
    latest_round = max((i for i, m in enumerate(history) if m.get("tool_calls")), default=len(history))
    history = _truncate_tool_bodies(history[:latest_round]) + history[latest_round:]
    size = _estimate_chars(history)
    if size < trigger_chars and size <= max_chars:
        return history
    latest_user = max((i for i, m in enumerate(history) if m.get("role") == "user"), default=0)
    cut = min(max(0, len(history) - max(1, keep_tail)), latest_user)
    if size > max_chars:
        cut = latest_user
    while cut > 0 and history[cut].get("role") == "tool":
        cut -= 1
    # Even when a newer user turn follows it, the last tool round is still
    # the only exact result available for a follow-up about that operation.
    end_round = latest_round + 1
    while end_round < len(history) and history[end_round].get("role") == "tool":
        end_round += 1
    retained_round = history[latest_round:end_round] if latest_round < cut else []
    notes = []
    read_range = {}
    for i, m in enumerate(history[:cut]):
        if retained_round and latest_round <= i < end_round:
            continue
        note = getattr(m, "note", None)
        if getattr(m, "optional_read", False):
            read_range.setdefault("firstReadMessageId", note["messageId"])
            read_range["lastReadMessageId"] = note["messageId"]
            continue
        if note:
            notes.append(note)
        elif m.get("role") == "user" and size <= max_chars:
            notes.append({"message": m.get("content")})
    tail = [*retained_round, *history[cut:]]
    if notes or read_range:
        label = "历史会话记录，按时间排列，仅适用于原来源和项目。以当前请求为准。\n"
        records = [*notes, read_range] if read_range else notes
        summary = _HistoryEntry(role="user", content=label + json.dumps(records, ensure_ascii=False))
        if read_range and _estimate_chars([summary, *tail]) > max_chars:
            summary["content"] = label + json.dumps(notes, ensure_ascii=False) if notes else ""
            read_range = {}
        if summary["content"]:
            summary.summarized = {n["messageId"] for n in notes if "messageId" in n} | set(read_range.values())
            summary.receipts = [n["tool_call_id"] for n in notes if n.get("tool_call_id")]
            summary.references = [r for n in notes for r in n.get("references", [])]
            tail = [summary, *tail]
    return _bound_history(tail, max_chars)

def _budget_personal_request(
    messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None, *,
    budget: dict[str, Any] | None = None,
    remaining_turns: int | None = None,
    tool_choice: str | None = "auto",
) -> list[dict[str, Any]]:
    """Fit the assembled request without clipping instructions or latest tool evidence."""
    from ..llm_service import resolve_context_budget,personal_request_meter
    from ..personal_read_reuse import verify_visible_references
    from ..personal_read_progress import prepare_read_progress,ReadProgressMessage,ReadProgressContext
    messages = [message for message in verify_visible_references(messages) if not isinstance(message,(ReadProgressMessage,BudgetDeliveryMessage))]
    prepared = prepare_read_progress(messages)
    budget = budget if budget is not None else resolve_context_budget(get_settings().personal_agent_max_output_tokens)

    size,optional_fits,input_tokens=personal_request_meter(model=budget.get('model',''),tools=tools,
        max_tokens=budget['outputTokens'],input_tokens=budget['inputTokens'],tool_choice=tool_choice)
    budget={**budget,'inputTokens':input_tokens}

    def finish(candidate):
        return prepare_delivery_context(candidate,remaining_turns=remaining_turns,input_tokens=budget['inputTokens'],size=size,optional_fits=optional_fits)

    if size(prepared) <= budget["inputTokens"] and optional_fits(messages,prepared):
        return finish(prepared)
    if size(messages) <= budget["inputTokens"]:
        return finish(ReadProgressContext(messages))
    fixed = [m for m in messages if m.get("role") == "system"]
    history = [m for m in messages if m.get("role") != "system"]
    # A large limit preserves every user instruction and versioned receipt in
    # the summary. The final token budget, not character count, is authoritative.
    compacted = verify_visible_references([*fixed, *_compact_history(history, trigger_chars=0, keep_tail=1, max_chars=2**63 - 1)])
    prepared = prepare_read_progress(compacted)
    if size(prepared)<=budget['inputTokens'] and optional_fits(compacted,prepared):
        return finish(prepared)
    if size(compacted)<=budget['inputTokens']:
        return finish(ReadProgressContext(compacted))
    error=ContextBudgetExceeded("完整请求、工具定义与不可裁剪证据超出上下文预算；原稿和引用已保留，请拆分请求或减少引用后重试。")
    error.visible_messages=compacted
    raise error

def _personal_model_context(
    system: str, history: list[dict[str, Any]], sections: list[dict[str, Any]], *, include_clock: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    messages = [{"role": "system", "content": system}, *history]
    if not include_clock:
        return messages, sections
    # Place volatile runtime data at the current turn boundary, before its request
    # and any tool exchanges. Never write it to the user ledger or its summary.
    current = len(messages)
    for index in range(len(messages) - 1, 0, -1):
        message = messages[index]
        if message["role"] == "user" and not hasattr(message, "summarized"):
            current = index
            break
    from ..scheduling import SCHEDULE_TIMEZONE
    now = utcnow()
    clock = f"运行时钟（UTC）：{now.isoformat()} 北京时间：{now.astimezone(SCHEDULE_TIMEZONE).isoformat()}"
    messages.insert(current, {"role": "user", "name": "runtime_clock", "content": clock})
    return messages, [*sections, {"name": "runtime_clock", "text": clock}]

def _json_safe(value: Any) -> Any:
    """JSON 列不得含 datetime（agent_ps/inspect / RunStep 详情 / SSE 曾踩坑）。"""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    # bytes/UUID/Enum 等
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)

def _append_run_step(
    session: Session,
    conversation_id: str,
    kind: str,
    payload: dict[str, Any],
    *,
    actor: str = CHIEF_ID,
    run_id: str | None = None,
    turn_id: str | None = None,
    step_id: str | None = None,
) -> RunStep:
    try:
        # Lock the inbox lease before the counter, as recovery does.
        fence_turn_writes(session)
        row = RunStep(
            id=step_id or new_id(),
            conversation_id=conversation_id,
            run_id=run_id,
            turn_id=turn_id,
            seq=next_step_seq(session, conversation_id),
            actor=actor,
            kind=kind,
            payload=_json_safe(bound_handoff(payload or {}) if kind=='budget_handoff' else payload or {}),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
    except Exception:
        session.rollback()
        raise
    return row

def _append_message(
    session: Session,
    conversation_id: str,
    role: str,
    content: str,
    *,
    tool_calls: list[dict[str, Any]] | None = None,
    actions: list[dict[str, Any]] | None = None,
    run_id: str | None = None,
    bot_id: str | None = None,
    mentions: list[str] | None = None,
    evidence: list[dict[str, Any]] | None = None,
    final_reply: bool = False,
) -> Message:
    # Both Chief and an active Bot can drain the inbox; preserve the same source
    # evidence whichever consumer appends this user message.
    if role == "user":
        event_ids = {eid for action in actions or [] if action.get("type") == "inbox_event"
                     for eid in action.get("eventIds", [])}
        if event_ids:
            from sqlalchemy import String, cast, or_
            # Exact membership below checks the action type and the original IDs.
            previous = session.exec(select(Message).where(
                Message.conversation_id == conversation_id, Message.role == "user",
                or_(*(cast(Message.actions, String).contains(eid, autoescape=True) for eid in event_ids))
            ).order_by(Message.created_at.desc()))
            covered = set()
            last = None
            for message in previous:
                recorded = {eid for action in message.actions or [] if action.get("type") == "inbox_event"
                            for eid in action.get("eventIds", [])}
                if recorded & event_ids:
                    covered.update(recorded)
                    last = message
            if event_ids <= covered:
                return last
            if covered:
                from ..agent_inbox import inbox_event_actions, merge_user_messages
                from ..models import AgentEvent
                remaining = [session.get(AgentEvent, eid) for action in actions or []
                             if action.get("type") == "inbox_event" for eid in action.get("eventIds", [])
                             if eid not in covered]
                actions = inbox_event_actions(remaining)
                content = merge_user_messages(remaining)
    if role == "user" and not evidence:
        from ..models import AgentEvent
        evidence = []
        for action in actions or []:
            if action.get("type") != "inbox_event":
                continue
            for event_id in action.get("eventIds", []):
                event = session.get(AgentEvent, event_id)
                if event and event.conversation_id == conversation_id:
                    evidence.extend({"kind": "context_ref", "ref": ref}
                                    for ref in (event.payload or {}).get("contextRefs", []))
    if role == "user" and any(action.get("type") == "inbox_event" for action in actions or []):
        include_turn_refs(conversation_id, refs_from_evidence(evidence or []))
    elif role == "assistant":
        # Selection targets are server provenance, never model-authored evidence.
        evidence = [item for item in evidence or [] if item.get("kind") != "context_ref"]
        evidence.extend({"kind": "context_ref", "ref": ref} for ref in current_turn_refs(conversation_id))
    row = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        tool_calls=_json_safe(tool_calls or []),
        actions=_json_safe(actions or []),
        run_id=run_id,
        bot_id=agent_id_from_bot_id(bot_id),
        mentions=canonical_members(mentions or []),
        evidence=_json_safe(evidence or []),
    )
    if any(action.get('type')=='confirm_required' and action.get('tool')!='pipeline_stage_ack' for action in row.actions):
        from ..personal_agent.confirmations.contracts import prepare_confirmation
        conv = session.get(Conversation, conversation_id)
        if conv is None:
            raise HTTPException(404, 'conversation not found')
        row.actions = [prepare_confirmation(session,conv,action,bot_id=row.bot_id,evidence=row.evidence) for action in row.actions]
    from ..feishu_outbox import ReplyTurn
    ReplyTurn.bind_confirmation(session, row)
    turn = ReplyTurn.current(session, conversation_id)
    if turn and final_reply:
        turn.stage(session, row)
        return row
    ReplyTurn.add_message(session, row)
    session.commit()
    session.refresh(row)
    return row

def _maybe_title_conversation(session: Session, conv: Conversation, message: str) -> None:
    """首条用户消息自动生成会话标题。"""
    if conv.title and conv.title not in {"新对话", "助手对话"}:
        return
    title = (message or "").strip().replace("\n", " ")
    if not title:
        return
    if len(title) > 36:
        title = title[:36] + "…"
    conv.title = title
    conv.updated_at = utcnow()
    session.add(conv)
    session.commit()

def _route_collaboration_tool(
    name: str, args: dict[str, Any], *, project_id: str | None, user_text: str,
) -> tuple[str, dict[str, Any]]:
    """Honor explicit fleet requests without dropping task-group dependencies."""
    explicit = bool(re.search(r"协作编组|并行编组|create_fleet|\bfleet\b", user_text, re.I))
    refused = bool(re.search(r"(?:不要|不用|不使用|别用)(?:使用)?(?:协作编组|并行编组|create_fleet|fleet)", user_text, re.I))
    if name != "start_async_task" or not explicit or refused:
        return name, args
    target_project = args.get("project_id") or project_id
    routed: dict[str, Any] = {"project_id": target_project, "goal": args.get("goal") or args.get("instruction") or "协作编组", "mode": "union", "members": []}
    tasks = args.get("tasks")
    if not tasks and args.get("agent_id") and args.get("instruction"):
        tasks = [args]
    if not target_project or (project_id and target_project != project_id) or not isinstance(tasks, list) or not 1 <= len(tasks) <= 4:
        routed["_routing_error"] = "明确请求了协作编组。请调用 create_fleet，提供当前项目的1至4名成员及各自任务。"
        return "create_fleet", routed
    for index, task in enumerate(tasks):
        if not isinstance(task, dict) or (task.get("project_id") or task.get("projectId") or target_project) != target_project or task.get("new_project_title") or task.get("newProjectTitle") or task.get("depends_on") or task.get("dependsOn") or task.get("input_extra") or task.get("inputExtra") or task.get("checkpoint"):
            routed["_routing_error"] = "协作编组与跨项目或依赖任务组不能混用。请按用户要求用 create_fleet 分配同项目独立任务；确需依赖时显式选择 ordered。"
            return "create_fleet", routed
        agent = task.get("agent_id") or task.get("agentId")
        instruction = task.get("instruction") or task.get("task")
        if not agent or not instruction:
            routed["_routing_error"] = "每位协作编组成员都需要 agent_id 和独立 task，请改用 create_fleet 补全。"
            return "create_fleet", routed
        routed["members"].append({"name": task.get("name") or task.get("label") or f"{agent} · {index + 1}", "agent_id": agent, "task": instruction, **({"workdir":task["workdir"]} if task.get("workdir") else {})})
    return "create_fleet", routed

def _route_collaboration_calls(tool_calls: list[dict[str, Any]], history: list[dict[str, Any]], project_id: str | None) -> None:
    user_text = next((str(row.get("content") or "") for row in reversed(history) if row.get("role") == "user"), "")
    for call in tool_calls:
        fn = call.get("function") or {}
        name, args = str(fn.get("name") or ""), _parse_tool_args(call)
        if name in {"invoke_tool", "tool_invoke"}:
            name, args = str(args.get("name") or ""), args.get("args") or {}
        if not isinstance(args, dict) or args.get("_parse_error"):
            continue
        routed_name, routed_args = _route_collaboration_tool(name, args, project_id=project_id, user_text=user_text)
        if routed_name == "start_studio_batch" and "mode" not in routed_args:
            routed_args = {**routed_args, "mode": "step"}
            call["function"] = {"name": routed_name, "arguments": json.dumps(routed_args, ensure_ascii=False)}
        elif routed_name != name:
            call["function"] = {"name": routed_name, "arguments": json.dumps(routed_args, ensure_ascii=False)}

def _requires_confirm(name: str, args: dict[str, Any]) -> str | None:
    from ..trust_policy import requires_confirm, TRUST_PROPOSE
    if args.get('_routing_error'):return None
    need,_=requires_confirm(tool_name=name,trust_level=TRUST_PROPOSE,args=args)
    return f'即将执行关键操作「{name}」，是否继续？' if need else None

def _audit_safe(session: Session, conv: Conversation, name: str, args: dict[str, Any], text: str, detail: dict[str, Any], bot: Any | None = None) -> None:
    """代主人操作的统一审计钩子（失败不影响主流程）。invoke_tool 包装时记录内层工具。"""
    try:
        from ..action_audit import audit_tool_call

        if name in {"invoke_tool", "tool_invoke"}:
            return  # 内层工具在递归调用 _execute_supervisor_tool 时已处理（这里不重复）
        audit_tool_call(
            session,
            name=name,
            args=args,
            text=text,
            detail=detail or {},
            conversation_id=conv.id,
            project_id=conv.project_id,
            bot=bot,
        )
    except Exception:  # noqa: BLE001
        _audit_log.debug("audit hook failed", exc_info=True)

def _lifecycle_tool(name, args, session, conv):
    from ..personal_agent.confirmations.control import admit_control
    actor=admit_control(session,conv,name,args)
    project_id = args.get("project_id") or conv.project_id
    detail = {"tool": name}
    if name == "stop_agent":
        from .. import run_lease

        run_id = str(args.get("run_id") or "").strip()
        run = session.get(AgentRun, run_id)
        if not run:
            return f"找不到 run {run_id}。", detail
        out = run_lease.stop(session, run_id)  # 统一经生命周期模块：清租约 + 取消 job + 通知 worker
        if not out.get("ok"):
            return f"run 已结束（{out.get('reason')}），无需停止。", detail
        detail.update({"run_id": run_id, "status": "cancelled"})
        return f"已请求停止 {run.agent_id}（run={run_id}）。", detail

    if name in {"agent_ps", "agent_inspect", "agent_pause", "agent_resume"}:
        from .. import run_lease

        if name == "agent_ps":
            items = run_lease.list_instances(
                session,
                state=str(args.get("state") or "") or None,
                project_id=project_id if args.get("project_id") else None,
                include_finished=bool(args.get("include_finished")),
                limit=min(40, int(args.get("limit") or 20)),
                owner_user_id=conv.user_id, allowed_agent_ids=actor.allowed_agent_ids if actor else None,
            )
            detail["instances"] = _json_safe(items)
            if not items:
                return "当前没有活跃的 Agent 实例。", detail
            lines = []
            for it in items[:20]:
                flag = f" ⚠{it['attention']}" if it.get("attention") else ""
                lines.append(
                    f"{it['runId'][:8]}… {it['agentId']} [{it['state']}] "
                    f"try={it['attempt']}/{it['maxAttempts']} {it.get('progressStage') or ''}{flag}"
                )
            return f"Agent 实例 {len(items)} 个：\n" + "\n".join(lines), detail
        run_id = str(args.get("run_id") or "").strip()
        if name == "agent_inspect":
            view = run_lease.inspect_instance(session, run_id, steps=min(60, int(args.get("steps") or 15)))
            if not view:
                return f"找不到 run {run_id}。", detail
            detail["instance"] = _json_safe(view)
            cp = view.get("checkpoint") or {}
            tail = "；".join(f"{x.get('kind')}" for x in (view.get("recentSteps") or [])[-6:])
            return (
                f"{view['agentId']} [{view['state']}] try={view['attempt']}/{view['maxAttempts']} "
                f"checkpoint.turn={cp.get('turn')} 最近步骤：{tail or '无'}",
                detail,
            )
        out = run_lease.pause(session, run_id) if name == "agent_pause" else run_lease.resume(session, run_id)
        if not out.get("ok"):
            return f"无法{'暂停' if name == 'agent_pause' else '恢复'}：{out.get('reason')}", detail
        detail.update({"run_id": run_id, **{k: v for k, v in out.items() if k != "ok"}})
        return (f"已暂停 run={run_id}（可 agent_resume 续跑）。" if name == "agent_pause" else f"已恢复 run={run_id}。"), detail

    raise ValueError("Unsupported lifecycle command")

async def _execute_supervisor_tool(
    name: str,
    args: dict[str, Any],
    session: Session,
    conv: Conversation,
) -> tuple[str, dict[str, Any]]:
    """执行 supervisor 工具，返回 (给 LLM 的结果文本, 给前端的结构化 detail)。"""
    if name in {"write_memory", "write", "edit"} and any(args.get(key) == "*" for key in ("expected_hash", "expectedHash")):
        return "写入必须使用精读返回的实际 hash，不能用通配符绕过版本保护。", {"tool": name, "error": "memory_hash_required"}
    from ..personal_agent.confirmations.dispatch import current_scope
    from ..personal_agent.confirmations.contracts import _validated_call,digest
    from ..personal_agent.confirmations.targets import admit_mutation_targets
    scope = current_scope()
    actor = None
    if scope and scope['actor'] is not None:
        # Also fence internal compatibility/routing calls, not only the outer call.
        actor, name, args, _ = _validated_call(session, conv, scope['actor'].id, name, args,
            knowledge_action=scope.get('knowledge_action'),evidence=scope.get('evidence'))
    if session is not None and (not scope or scope.get('admitted')!=(name,digest(args))):
        try:admit_mutation_targets(session,conv,name,args,actor=actor)
        except HTTPException as exc:
            return '工具未执行：目标或当前授权不匹配。',{'tool':name,'error':exc.detail,'blocked':True}
    if session is None and name in {"search_agents", "get_stage_graph"}:
        return await _execute_tool_impl(name, args, session, conv)
    if session.info.get("inbox_owners"):
        check_owner(session, conv.id)
        return await _execute_tool_impl(name, args, session, conv)
    async with conversation_owner(session, conv.id):
        return await _execute_tool_impl(name, args, session, conv)

async def _execute_tool_impl(name, args, session, conv):
    if name in {"invoke_tool", "tool_invoke"}:
        target = str(args.get("name") or "").strip()
        inner = args.get("args") if isinstance(args.get("args"), dict) else {}
        if not target or target in {"invoke_tool", "tool_invoke", "search_tools", "tool_search"}:
            return "tool_invoke 需要有效的 name（不能是元工具自身）。", {"tool": name}
        if target not in _TOOL_INDEX:
            return (
                f"未知工具 {target}。下一步：tool_search 确认名称。",
                {"tool": name, "target": target},
            )
        return await _execute_supervisor_tool(target, inner, session, conv)

    project_id = args.get("project_id") or conv.project_id
    detail: dict[str, Any] = {"tool": name}
    if name == "record_writing_feedback":
        return await _dispatch_capability(name,args,session,conv,project_id,detail)

    if args.get("_routing_error"):
        return str(args["_routing_error"]), {"tool": name, "error": "fleet_route_mismatch"}
    if name == "start_async_task":
        user_message = session.exec(select(Message).where(Message.conversation_id == conv.id, Message.role == "user").order_by(Message.created_at.desc())).first()
        routed_name, routed_args = _route_collaboration_tool(name, args, project_id=conv.project_id, user_text=user_message.content if user_message else "")
        if routed_name == "start_studio_batch" and "mode" not in routed_args:
            routed_args = {**routed_args, "mode": "step"}
            call["function"] = {"name": routed_name, "arguments": json.dumps(routed_args, ensure_ascii=False)}
        elif routed_name != name:
            return await _execute_supervisor_tool(routed_name, routed_args, session, conv)
    # Dispatch tools persist durable jobs; capacity is enforced when workers run them.

    if name in TOOL_HANDLERS:
        return await _dispatch_capability(name,args,session,conv,project_id,detail)

    if name in studio_tools.NAMES:
        return studio_tools.execute(name, args, session, conv)

    return (
        f"未知工具 {name}。下一步：先 tool_search 查询正确名称，命中后直接调用。",
        detail,
    )

def _tools_for_loaded(
    loaded: set[str], loaded_order: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Stable core prefix; request-local discovery batches append deterministically.

    Without an order ledger, the same set produces the same sorted definitions.
    A turn retains its own ledger so later discoveries never reorder cached tools.
    """
    extras = sorted(n for n in loaded if n not in _CORE_NAMES)
    if loaded_order is not None:
        known = set(loaded_order)
        loaded_order.extend(n for n in extras if n not in known)
        extras = [n for n in loaded_order if n in loaded and n not in _CORE_NAMES]
    names = sorted(_CORE_NAMES) + extras
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for n in names:
        if n in seen or n in {"search_tools", "invoke_tool", "tool_invoke"}:
            continue
        tdef = _TOOL_INDEX.get(n)
        if tdef:
            out.append(tdef)
            seen.add(n)
    # 保证 tool_search 在
    if "tool_search" not in seen and "tool_search" in _TOOL_INDEX:
        out.insert(0, _TOOL_INDEX["tool_search"])
    return out

async def _run_supervisor(session: Session, conv: Conversation, emit, *, claimed_events: list | None = None) -> str | None:
    with reference_turn(conv.id, claimed_events, session=session, owner=conv.user_id):
        return await _run_supervisor_impl(session, conv, reference_emitter(conv.id, emit), claimed_events=claimed_events)

@owned_turn
async def _run_supervisor_impl(
    session: Session,
    conv: Conversation,
    emit,
    *,
    claimed_events: list | None = None,
) -> str | None:
    services = SupervisorServices(
        CHIEF_ID=CHIEF_ID,
        ContextBudgetExceeded=ContextBudgetExceeded,
        ContextSourceUnavailable=ContextSourceUnavailable,
        FEISHU_IM_HINT=FEISHU_IM_HINT,
        HTTPException=HTTPException,
        IncompleteAgentOutput=IncompleteAgentOutput,
        MAX_TURNS=MAX_TURNS,
        SUPERVISOR_SYSTEM=SUPERVISOR_SYSTEM,
        SUPERVISOR_TOOLS_ALL=SUPERVISOR_TOOLS_ALL,
        _CORE_NAMES=_CORE_NAMES,
        _TOOL_INDEX=_TOOL_INDEX,
        _append_message=_append_message,
        _append_run_step=_append_run_step,
        _audit_safe=_audit_safe,
        _budget_personal_request=_budget_personal_request,
        _clean_dsml=_clean_dsml,
        _compact_history=_compact_history,
        _core_facts_block=_core_facts_block,
        _emit_budget_delivery=_emit_budget_delivery,
        _execute_supervisor_tool=_execute_supervisor_tool,
        _extract_dsml_tool_calls=_extract_dsml_tool_calls,
        _json_safe=_json_safe,
        _load_history=_load_history,
        _parse_tool_args=_parse_tool_args,
        _personal_model_context=_personal_model_context,
        _requires_confirm=_requires_confirm,
        _route_collaboration_calls=_route_collaboration_calls,
        _tools_for_loaded=_tools_for_loaded,
        actual_usage=actual_usage,
        chat_completion=chat_completion,
        check_owner=check_owner,
        context_manifest=context_manifest,
        get_settings=get_settings,
        new_id=new_id,
        personal_project_dispatch=personal_project_dispatch,
        validate_agent_output=validate_agent_output,
        validate_tool_batch=validate_tool_batch,
    )
    return await run_supervisor(session,conv,emit,claimed_events=claimed_events,services=services)

def _sse(event: str, data: dict[str, Any]) -> str:
    # tool_result/detail 可能夹带 datetime（agent_ps/inspect）；SSE 必须可序列化，否则长会话中途空断
    return f"data: {json.dumps(_json_safe({'event': event, **data}), ensure_ascii=False)}\n\n"

@router.post("/{conversation_id}/chat")
async def chat_conversation(
    conversation_id: str,
    body: ChatConversationIn,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    message = (body.message or "").strip()
    if not message:
        raise HTTPException(400, "message is required")
    from ..knowledge_colleague import colleague, owned_project
    target_project = body.project_id or conv.project_id
    if target_project:
        owned_project(session, target_project, conv.user_id)
    if conv.project_id and body.project_id and conv.project_id != body.project_id:
        raise HTTPException(409, "请打开目标项目的独立会话")
    from ..knowledge_colleague import team_members
    team = team_members(session, conv.team_id, conv.user_id) if conv.team_id else None
    members = conv.member_bot_ids or (team.member_bot_ids if team else [])
    lead = (conv.group_rules or {}).get("lead_bot_id") or (team.lead_bot_id if team else None)
    mention_bot_ids = list(getattr(body, "mention_bot_ids", None) or [])
    # 正文 @ 解析补强
    if not mention_bot_ids and getattr(conv, "kind", "dm") == "group":
        try:
            from ..bot_registry import list_bots, resolve_mentions

            mention_bot_ids = resolve_mentions(message, list_bots(session))
        except Exception:  # noqa: BLE001
            pass

    from ..knowledge_colleague import validate_reference_ids
    admitted_knowledge_ids = []
    for identity in canonical_members([identity for identity in [conv.bot_id, *members, lead, *mention_bot_ids] if identity]):
        participant = colleague(session, identity, conv.user_id, target_project)
        scope = participant.execution or {}
        if scope.get("enabled"):
            validate_reference_ids(scope, [(ref.kind, ref.source_id) for ref in body.context_refs])
            admitted_knowledge_ids.append(participant.id)
    canonical_refs = [r.model_dump(by_alias=True, exclude_none=True) for r in resolve_refs(session, body.context_refs).refs]
    if admitted_knowledge_ids and canonical_refs:
        from ..knowledge_colleague import current_selected_sources
        current_selected_sources(session, canonical_refs)
    from ..group_router import is_preset_pipeline
    pipeline = is_preset_pipeline(session, conv)
    if not pipeline:
        if body.project_id:
            conv.project_id = body.project_id
        conv.updated_at = utcnow()
        session.add(conv)
        session.commit()

    from ..agent_inbox import submit_event
    from ..chief_runner import run_conversation_turns
    from ..thread_router import route_user_message

    # Thread 订阅直通（Fast Path）
    command = re.fullmatch(r"/?(agent_ps|ps)|/?(agent_pause|pause|stop_agent|stop)\s+([\w-]+)", message)
    route = {} if pipeline or canonical_refs or command else route_user_message(
        session,
        dedupe_key=f"web:{body.client_message_id}" if body.client_message_id else None,
        conversation_id=conv.id,
        message=message,
        project_id=conv.project_id or body.project_id,
        force_continue=bool(getattr(body, "force_continue", False) or getattr(body, "continue_run", False)),
    )
    if not canonical_refs and route.get("action") == "steer":
        async def steer_stream():
            yield _sse(
                "done",
                {
                    "reply": f"已直通运行中的「{route.get('agent_id') or 'Worker'}」，指令已追加。",
                    "conversationId": conversation_id,
                    "steered": True,
                    "runId": route.get("run_id"),
                },
            )

        return StreamingResponse(steer_stream(), media_type="text/event-stream")

    if not canonical_refs and route.get("action") == "continue_run":
        # 直接续跑：用 parent 产物指针 Inline 进指令
        from .assistant import _trigger_agent

        project = session.get(Project, route.get("project_id")) if route.get("project_id") else None
        if project:
            parent = session.get(AgentRun, route.get("parent_run_id"))
            from ..personal_agent.confirmations.subscriptions import admit_subscription
            allowed,_=admit_subscription(session,conv.id,parent,message,continuation=True)
            if not allowed:raise HTTPException(409,'订阅的当前授权已变化，请重新发起。')
            arts = (parent.output_artifact_ids if parent else []) or []
            ptr = ""
            if arts and project:
                ptr = " 上一版产物：" + "; ".join(
                    f"/projects/{project.id}/artifacts/{a}" for a in arts[:3]
                )
            info = _trigger_agent(
                session,
                project,
                str(route.get("agent_id") or (parent.agent_id if parent else "")),
                f"续跑·{route.get('agent_id')}",
                message + ptr,
                conversation_id=conv.id,
                parent_run_id=parent.id if parent else None,
            )
            # 更新订阅到新 run
            try:
                from ..thread_router import project_thread_key, upsert_subscription

                upsert_subscription(
                    session,
                    thread_key=project_thread_key(project.id),
                    conversation_id=conv.id,
                    run_id=info.get("run_id"),
                    agent_id=info.get("agent_id"),
                    project_id=project.id,
                    mode=route["sub"].mode,
                )
            except Exception:  # noqa: BLE001
                pass

            async def cont_stream():
                yield _sse(
                    "tool_result",
                    {
                        "tool": "run_agent",
                        "detail": info,
                        "conversationId": conversation_id,
                    },
                )
                yield _sse(
                    "done",
                    {
                        "reply": f"已续跑「{info.get('agent_id')}」（run_id={info.get('run_id')}）。",
                        "conversationId": conversation_id,
                    },
                )

            return StreamingResponse(cont_stream(), media_type="text/event-stream")

    force_continue = bool(getattr(body, "force_continue", False))

    # Only explicit lifecycle commands can run alongside an inference turn.
    if command and not (canonical_refs or force_continue or mention_bot_ids) and conv.kind != "group":
        from ..bot_registry import CHIEF_BOT_ID, get_bot
        from ..bot_runtime import requires_confirm, studio_tool_denial, tools_allowed_for_trust
        from ..agent_inbox import inbox_event_actions
        from sqlalchemy import update
        from ..models import AgentEvent

        name = "agent_ps" if command[1] else (
            "agent_pause" if command[2] in {"pause", "agent_pause"} else "stop_agent"
        )
        args = {"run_id": command[3]} if command[3] else {}
        bot = get_bot(session, conv.bot_id or CHIEF_BOT_ID)
        allowed = tools_allowed_for_trust(bot.trust_level, bot.tool_allowlist or None) if bot else set()
        if bot and (allowed is None or name in allowed) and not bot.restate_before_act and not studio_tool_denial(bot, name, args) and not requires_confirm(
            tool_name=name, trust_level=bot.trust_level, args=args, restate_before_act=False
        )[0]:
            from ..personal_agent.confirmations.control import admit_control
            admit_control(session,conv,name,args)
            receipt = submit_event(session, conversation_id=conv.id, source="web",
                payload={"message": message, "meta": True, "command": name, "arguments": args,
                         "clientMessageId": body.client_message_id},
                dedupe_key=f"web:{body.client_message_id}" if body.client_message_id else None,
                initial_status="control_ready", commit=False)
            won = session.execute(update(AgentEvent).where(
                AgentEvent.id == receipt.id, AgentEvent.status == "control_ready"
            ).values(status="control_processing")).rowcount
            session.commit()
            reply = "已接收此控制请求。"
            if won:
                intent = receipt.payload
                if receipt.conversation_id != conv.id or intent.get("command") != name or intent.get("arguments") != args:
                    raise HTTPException(409, "control receipt does not match command")
                _append_message(session, conv.id, "user", message, actions=inbox_event_actions([receipt]))
                try:reply, detail = _lifecycle_tool(name, args, session, conv)
                except Exception:
                    session.rollback()
                    receipt=session.get(AgentEvent,receipt.id)
                    receipt.status='failed';receipt.processed_at=utcnow();session.add(receipt);session.commit()
                    raise
                _append_message(session, conv.id, "assistant", reply, actions=[{"type":"tool_result","detail":detail}])
                receipt.status = "done"
                receipt.processed_at = utcnow()
                session.commit()
            async def control_stream():
                yield _sse("done", {"reply": reply, "conversationId": conversation_id, "meta": True})
            return StreamingResponse(control_stream(), media_type="text/event-stream")

    def admit(commit):
        return submit_event(
            session,
            conversation_id=conv.id,
            source="web",
            commit=commit, admitted_knowledge_ids=admitted_knowledge_ids,
            dedupe_key=f"web:{body.client_message_id}" if body.client_message_id else None,
            payload={
                "message": message,
                "clientMessageId": body.client_message_id,
                "contextRefs": canonical_refs,
                "project_id": conv.project_id,
                "mention_bot_ids": mention_bot_ids,
                "force_continue": force_continue,
                "requestedDispatch": route.get('requestedDispatch'),
            },
            priority=0 if getattr(conv, "kind", "dm") != "group" else 10,
            target_bot_id=agent_id_from_bot_id(getattr(conv, "bot_id", None)),
        )

    if pipeline:
        from ..agent_inbox import InboxBusy
        requested = body.project_id or conv.project_id
        project = session.get(Project, requested) if requested else None
        if not project or project.user_id != conv.user_id:
            raise HTTPException(404, "请绑定会话主人拥有的项目")
        def pinned():
            rules = conv.group_rules or {}
            return (rules.get("pipeline_execution") or {}).get("projectId") or rules.get("pipelineAdmissionProjectId")
        if pinned():
            if pinned() != requested or conv.project_id != requested:
                raise HTTPException(409, "执行已绑定项目")
            admit(True)
        else:
            try:
                async with conversation_owner(session, conv.id):
                    session.refresh(conv)
                    if pinned() and pinned() != requested:
                        raise HTTPException(409, "执行已绑定项目")
                    conv.project_id = requested
                    conv.group_rules = {**(conv.group_rules or {}), "pipelineAdmissionProjectId": requested}
                    conv.updated_at = utcnow()
                    session.add(conv)
                    admit(False)
                    session.commit()
            except InboxBusy:
                raise HTTPException(409, "会话正在首次绑定项目")
    else:
        admit(True)

    async def stream():
        import asyncio

        q: asyncio.Queue = asyncio.Queue()
        from ..db import engine as _engine

        run_session = Session(_engine)

        async def emit_q(event: str, data: dict[str, Any]) -> None:
            await q.put((event, data))

        async def _run() -> None:
            try:
                from ..thread_router import is_meta_control_message

                result = await run_conversation_turns(
                    run_session,
                    conversation_id,
                    emit=emit_q,
                )
                if result.get("idle"):
                    # 已有 processing：普通消息可排队；元操作必须等空闲后由总编执行
                    # （OpenClaw personal-agent：lifecycle/schedule 不得被长跑 Worker 饿死）
                    if is_meta_control_message(message):
                        from ..agent_inbox import preempt_stale_processing

                        for _i in range(6):
                            # 抢占卡住的 processing，避免元操作被慢回合饿死
                            preempt_stale_processing(
                                run_session, conversation_id, max_age_seconds=20
                            )
                            try:
                                result = await asyncio.wait_for(
                                    run_conversation_turns(
                                        run_session,
                                        conversation_id,
                                        emit=emit_q,
                                    ),
                                    timeout=75.0,
                                )
                            except asyncio.TimeoutError:
                                # 本轮 LLM/工具卡死：强制释放后重试
                                preempt_stale_processing(
                                    run_session, conversation_id, max_age_seconds=0
                                )
                                await q.put(
                                    (
                                        "token",
                                        {
                                            "text": "元操作回合超时，已抢占释放，重试中…",
                                            "conversationId": conversation_id,
                                        },
                                    )
                                )
                                continue
                            if not result.get("idle"):
                                # Supervisor 已通过 emit_q 推送 done/confirm
                                return
                            await asyncio.sleep(1.0)
                        await q.put(
                            (
                                "error",
                                {
                                    "message": "元操作等待总编空闲超时。请稍后重试 schedule_task / create_fleet / agent_ps。",
                                    "conversationId": conversation_id,
                                    "meta": True,
                                },
                            )
                        )
                        return
                    await q.put(
                        (
                            "done",
                            {
                                "reply": "当前任务进行中，已将你的指令加入队列。",
                                "conversationId": conversation_id,
                                "queued": True,
                            },
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                await q.put(("error", {"message": str(exc)}))
            finally:
                run_session.close()

        task = asyncio.create_task(_run())

        async def _finalize() -> None:
            try:
                await task
            except Exception:  # noqa: BLE001
                pass

        fin = asyncio.create_task(_finalize())
        try:
            while True:
                try:
                    event, data = await asyncio.wait_for(q.get(), timeout=300)
                except asyncio.TimeoutError:
                    break
                yield _sse(event, data)
                if event in {"done", "error", "confirm"}:
                    break
        finally:
            if fin.done() is False:
                try:
                    await asyncio.wait_for(asyncio.shield(fin), timeout=0.05)
                except Exception:  # noqa: BLE001
                    pass

    return StreamingResponse(stream(), media_type="text/event-stream")

def _pending_approval(session, conv, message_id):
    if message_id:
        pending = session.get(Message, message_id)
        return pending if pending and pending.conversation_id == conv.id else None
    rows = session.exec(select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at.desc()))
    pending = []
    for row in rows:
        if any(a.get('type')=='confirm_required' for a in row.actions or []):pending.append(row)
        if len(pending)>1:
            raise HTTPException(409,detail={'code':'confirmation_message_required','message':'存在多张待确认卡，请指定原消息。'})
    return pending[0] if pending else None

async def respond_conversation_impl(
    session: Session,
    conv: Conversation,
    *,
    approve: bool,
    message_id: str | None = None,
    emit=None,
    edited_args: dict[str, Any] | None = None,
    automatic: bool = False,
) -> dict[str, Any]:
    """批准/拒绝待确认操作并可选续跑 Supervisor。飞书与 HTTP 共用。"""
    from ..agent_inbox import InboxBusy
    try:
        async with conversation_owner(session, conv.id):
            from ..feishu_outbox import ReplyTurn
            pending = _pending_approval(session, conv, message_id)
            if pending is None:
                return {"ok": False, "error": "no pending confirmation"}
            is_pending = any(action.get('type')=='confirm_required' for action in pending.actions or [])
            turn = ReplyTurn.for_confirmation(conv, pending) if approve and is_pending else None
            if turn:
                session.info["feishu_reply_turn"] = turn
            try:
                async def observe(event, data):
                    if turn and event == "confirm":
                        turn.confirm = True
                    if turn:
                        turn.refs = data.get("contextRefs", turn.refs)
                    if emit:
                        await emit(event, data)

                result = await _respond_owned(session, conv, pending, approve=approve, message_id=message_id,
                                             emit=observe, edited_args=edited_args,automatic=automatic)
                final_reply = result.pop("_supervisor_reply", result.get("reply"))
                if turn and result.get("ok"):
                    if not turn.sealed:
                        from ..agent_inbox import processing_for_owner
                        turn.finish(session, conv, final_reply, processing_for_owner(session, conv.id))
                        session.flush()
                if approve and result.get("ok"):
                    result["feishuReplyHandled"] = True
                return result
            finally:
                session.info.pop("feishu_reply_turn", None)
    except InboxBusy:
        return {"ok": False, "error": "conversation_busy", "reply": "会话仍在处理中，请稍后重试确认。"}

async def _respond_owned(
    session: Session,
    conv: Conversation,
    pending: Message,
    *,
    approve: bool,
    message_id: str | None = None,
    emit=None,
    edited_args: dict[str, Any] | None = None,
    automatic: bool = False,
) -> dict[str, Any]:
    """Keep pipeline's independent contract; ordinary decisions use durable receipts."""
    if any(a.get('tool')=='pipeline_stage_ack' and a.get('type')!='confirm_required' for a in pending.actions or []):
        return {'ok':False,'error':'stale_pipeline_confirmation'}
    action = next((a for a in pending.actions or [] if a.get('type')=='confirm_required'),None)
    if action and action.get('tool')=='pipeline_stage_ack':
        from ..pipeline_checkpoint import respond_gate
        return await respond_gate(session,conv,pending,approve,message_id,emit,edited_args)
    from ..personal_agent.confirmations.continuation import respond_owned
    return await respond_owned(session,conv,pending,approve=approve,emit=emit,edited_args=edited_args,automatic=automatic)

@router.post("/{conversation_id}/respond")
async def respond_conversation(
    conversation_id: str,
    body: RespondConversationIn,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")

    result = await respond_conversation_impl(
        session,
        conv,
        approve=body.approve,
        message_id=body.message_id,
        edited_args=getattr(body, "edited_args", None),
    )
    if not result.get("ok") and result.get("error") == "no pending confirmation":
        raise HTTPException(404, "no pending confirmation")
    return result

@router.get("/{conversation_id}/steps")
def list_conversation_steps(
    conversation_id: str,
    session: Session = Depends(get_session),
    after_seq: int = 0,
    run_id: str | None = None,
    actor: str | None = None,
    after_id: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=1000)] = None,
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    stmt = conversation_steps(conversation_id, after_seq, after_id)
    if run_id:
        stmt = stmt.where(RunStep.run_id == run_id)
    if actor:
        stmt = stmt.where(RunStep.actor == actor)
    rows = list(session.exec(stmt.limit(limit)))
    return {
        "conversationId": conversation_id,
        "steps": [
            {
                "id": r.id,
                "seq": r.seq,
                "actor": r.actor,
                "kind": r.kind,
                "payload": r.payload,
                "runId": r.run_id,
                "turnId": r.turn_id,
                "createdAt": r.created_at,
            }
            for r in rows
        ],
    }

@router.get("/_backend/overview")
def backend_overview(session: Session = Depends(get_session)) -> dict[str, Any]:
    return _backend_overview(session)

@router.get("/{conversation_id}/runtime")
def conversation_runtime(
    conversation_id: str,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    return _runtime_snapshot(session, conv)

@router.get("/{conversation_id}/inbox")
def conversation_inbox(
    conversation_id: str,
    session: Session = Depends(get_session),
    status: str | None = Query(None),
    limit: int = Query(50),
) -> dict[str, Any]:
    from ..models import AgentEvent

    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    stmt = select(AgentEvent).where(AgentEvent.conversation_id == conversation_id)
    if status:
        stmt = stmt.where(AgentEvent.status == status)
    rows = list(session.exec(stmt.order_by(AgentEvent.created_at.desc()).limit(max(1, min(200, limit)))))
    now = utcnow()
    events = []
    for r in rows:
        wait_ms = None
        if r.created_at:
            created = r.created_at
            if created.tzinfo is None:
                from datetime import timezone as _tz

                created = created.replace(tzinfo=_tz.utc)
            end = r.processed_at or now
            if end.tzinfo is None:
                from datetime import timezone as _tz

                end = end.replace(tzinfo=_tz.utc)
            wait_ms = int((end - created).total_seconds() * 1000)
        events.append(
            {
                "id": r.id,
                "source": r.source,
                "status": r.status,
                "payload": r.payload,
                "dedupeKey": r.dedupe_key,
                "createdAt": r.created_at,
                "processedAt": r.processed_at,
                "waitMs": wait_ms,
            }
        )
    return {"conversationId": conversation_id, "events": events}

@router.get("/{conversation_id}/stream")
async def conversation_stream(
    conversation_id: str,
    after_seq: int = 0,
    session: Session = Depends(get_session),
    after_id: str | None = None,
) -> StreamingResponse:
    """SSE：推送 step / message / inbox / run / subscription / ping，步骤按 (after_seq, after_id) 续传。"""
    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")

    async def gen():
        import asyncio

        from ..db import engine as _engine
        from ..models import AgentEvent, ThreadSubscription

        last_seq, last_id = after_seq, after_id
        from sqlalchemy import literal_column
        message_rowid = literal_column("message.rowid")
        last_message_rowid = 0
        last_inbox_count = 0
        ticks = 0
        while ticks < 600:  # ~10 分钟
            ticks += 1
            with Session(_engine) as s:
                c = s.get(Conversation, conversation_id)
                if not c or c.user_id != DEMO_USER:
                    yield _sse("error", {"message": "gone"})
                    return
                # steps
                steps = list(
                    s.exec(
                        conversation_steps(conversation_id, last_seq, last_id)
                        .limit(50)
                    )
                )
                for r in steps:
                    last_seq, last_id = r.seq, r.id
                    yield _sse(
                        "step",
                        {
                            "id": r.id,
                            "seq": r.seq,
                            "actor": r.actor,
                            "kind": r.kind,
                            "payload": r.payload,
                            "runId": r.run_id,
                            "turnId": r.turn_id,
                            "createdAt": r.created_at.isoformat() if r.created_at else None,
                        },
                    )
                # new messages
                # Staged replies keep their original creation time and can commit
                # after a later handoff. Tail committed inserts on this connection.
                msgs = s.exec(select(message_rowid, Message).where(
                    Message.conversation_id == conversation_id, message_rowid > last_message_rowid
                ).order_by(message_rowid).limit(30)).all()
                for rowid, m in msgs:
                    last_message_rowid = rowid
                    yield _sse("message", _message_out(m).model_dump(by_alias=True, mode="json"))
                # inbox pending/processing count change
                inbox_rows = list(
                    s.exec(
                        select(AgentEvent).where(
                            AgentEvent.conversation_id == conversation_id,
                            AgentEvent.status.in_(["pending", "processing"]),  # type: ignore[attr-defined]
                        )
                    )
                )
                # fallback filter
                if not inbox_rows:
                    all_e = list(
                        s.exec(
                            select(AgentEvent)
                            .where(AgentEvent.conversation_id == conversation_id)
                            .order_by(AgentEvent.created_at.desc())
                            .limit(30)
                        )
                    )
                    inbox_rows = [e for e in all_e if e.status in {"pending", "processing"}]
                if len(inbox_rows) != last_inbox_count:
                    last_inbox_count = len(inbox_rows)
                    yield _sse(
                        "inbox",
                        {
                            "pending": sum(1 for e in inbox_rows if e.status == "pending"),
                            "processing": sum(1 for e in inbox_rows if e.status == "processing"),
                        },
                    )
                # runtime snapshot periodically
                if ticks % 3 == 1:
                    snap = _runtime_snapshot(s, c)
                    yield _sse("runtime", snap)
                yield _sse("ping", {"seq": last_seq})
            await asyncio.sleep(1.0)

    return StreamingResponse(gen(), media_type="text/event-stream")

@router.get("/{conversation_id}/subscriptions")
def list_subscriptions(
    conversation_id: str,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    from ..thread_router import list_active

    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    subs = list_active(session, conversation_id=conversation_id)
    return {
        "conversationId": conversation_id,
        "subscriptions": [
            {
                "id": s.id,
                "threadKey": s.thread_key,
                "runId": s.run_id,
                "agentId": s.agent_id,
                "projectId": s.project_id,
                "mode": s.mode,
                "status": s.status,
                "createdAt": s.created_at,
            }
            for s in subs
        ],
    }

@router.post("/{conversation_id}/subscriptions/{sub_id}")
def update_subscription(
    conversation_id: str,
    sub_id: str,
    body: dict[str, Any],
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    from ..thread_router import release_subscription, set_subscription_mode

    conv = session.get(Conversation, conversation_id)
    if not conv or conv.user_id != DEMO_USER:
        raise HTTPException(404, "conversation not found")
    mode = body.get("mode")
    release = body.get("release") or body.get("status") == "released"
    if release:
        row = release_subscription(session, sub_id)
    elif mode:
        row = set_subscription_mode(session, sub_id, str(mode))
    else:
        raise HTTPException(400, "mode or release required")
    if not row or row.conversation_id != conversation_id:
        raise HTTPException(404, "subscription not found")
    return {
        "id": row.id,
        "mode": row.mode,
        "status": row.status,
        "threadKey": row.thread_key,
    }
