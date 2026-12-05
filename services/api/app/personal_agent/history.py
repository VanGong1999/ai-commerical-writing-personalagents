"""history functions; one implementation, router reexports the established helper contract."""
from __future__ import annotations
import json
import re
from typing import Any
from sqlmodel import Session, select
from ..context_refs import live_context_refs, refs_from_evidence, quoted_context
from ..models import Conversation, Message
from .catalog import READONLY_TOOLS

class _HistoryEntry(dict):
    """Local provenance kept outside the provider's message fields."""
    note: dict | None = None
    optional_read = False

_EVIDENCE_FIELD = re.compile(
    r"id|.*_id|.*Ids?|revision|version(?:Before|After)?|ok|passed|status|result|error|path|gate|name|type|url|"
    r"source|sourceScope|availability|fetchedAt|contentHash|hash|requiresVerification|notReplayed|outcome|rejected",
    re.I,
)

def _receipt(value):
    if isinstance(value, list):
        return [item for child in value if (item := _receipt(child))]
    if not isinstance(value, dict):
        return {}
    result = {}
    for key, child in value.items():
        if _EVIDENCE_FIELD.fullmatch(key) and not isinstance(child, dict) and (
            not isinstance(child, list) or all(not isinstance(v, (list, dict)) for v in child)
        ):
            result[key] = child
        elif key in {"receipt", "result", "detail", "artifact", "artifacts", "run", "task", "verification", "source"} and (nested := _receipt(child)):
            result[key] = nested
    return result

def _sanitize_history(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """丢弃孤立的 tool_calls / tool 消息，保证发给 LLM 的历史可配对。"""
    from ..tool_call_causality import paired_calls
    valid_receipts={result for _,_,result in paired_calls(history)}
    for index,message in enumerate(history):
        if message.get('role')=='tool':
            call_id=message.get('tool_call_id')
            if call_id and index not in valid_receipts:
                # Keep ambiguity after protocol cleanup discards duplicate receipts.
                message['failedRead']=True
                if isinstance(message,_HistoryEntry):
                    message.optional_read=False
                    message.note={**(message.note or {}),'requiresVerification':True,'ambiguousReceipt':True}
    pending_ids: set[str] = set()
    out: list[dict[str, Any]] = []
    for index,m in enumerate(history):
        role = m.get("role")
        if role == "assistant" and m.get("tool_calls"):
            if pending_ids:
                while out and out[-1].get("role") == "tool":
                    out.pop()
                if out and out[-1].get("tool_calls"):
                    out.pop()
                pending_ids.clear()
            ids = [tc.get('id') if isinstance(tc,dict) else None for tc in m['tool_calls']]
            if any(not isinstance(identity,str) or not identity for identity in ids) or len(set(ids))!=len(ids):continue
            # 先收下；若后续没有完整 tool 结果，在收尾时剔除
            out.append(m)
            pending_ids = set(ids)
            continue
        if role == "tool":
            tcid = str(m.get("tool_call_id") or "")
            if not tcid or tcid not in pending_ids or index not in valid_receipts:
                # 孤立 tool 结果：跳过
                continue
            pending_ids.discard(tcid)
            out.append(m)
            continue
        # 普通消息到来时，若上一轮 tool_calls 未配对完，回退丢掉那条 assistant
        if pending_ids:
            while out and out[-1].get("role") == "tool":
                out.pop()
            if out and out[-1].get("role") == "assistant" and out[-1].get("tool_calls"):
                out.pop()
            pending_ids.clear()
        out.append(m)
    # 尾部未闭合的 tool_calls
    if pending_ids:
        while out and out[-1].get("role") == "tool":
            out.pop()
        if out and out[-1].get("role") == "assistant" and out[-1].get("tool_calls"):
            out.pop()
    return out

def _load_history(session: Session, conversation_id: str, *, ordinary_bot_id: str | None = None) -> list[dict[str, Any]]:
    rows = list(
        session.exec(
            select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at)
        )
    )
    from ..feishu_outbox import ReplyTurn
    turn = ReplyTurn.current(session, conversation_id)
    if turn:
        rows.extend(turn.staged())
        rows.sort(key=lambda row: row.created_at.replace(tzinfo=None))
    conversation = session.get(Conversation, conversation_id, populate_existing=True)
    owner = conversation.user_id if conversation is not None else ''
    all_refs = [ref for m in rows if m.role == 'user' for ref in refs_from_evidence(m.evidence or [])]
    live_refs = {id(ref) for ref in live_context_refs(session, all_refs, owner)}
    history: list[dict[str, Any]] = []
    targets = {}
    for m in rows:
        refs = refs_from_evidence(m.evidence or []) if m.role == "user" else []
        if ordinary_bot_id and refs and any(
            ordinary_bot_id in (payload.get("knowledgeBotIds") or [])
            for action in m.actions or [] if action.get("type") == "inbox_event"
            for payload in action.get("payloads", []) if isinstance(payload, dict)
        ):
            refs = []
        revoked = sum(id(ref) not in live_refs for ref in refs)
        refs = [ref for ref in refs if id(ref) in live_refs]
        notice = ('\n\n部分知识来源已撤销或不再可访问，相关引用未加入本次请求；请重新选择有效资料，不能依据缺失原文推断。' if revoked else '')
        entry = _HistoryEntry({"role": m.role, "content": m.content + quoted_context(refs) + notice})
        entry.message_id = m.id
        entry.tool_actor_id = m.bot_id
        decisions=[{'tool':action.get('tool'),'status':action['type'].removeprefix('confirm_'),
            'decision':(action.get('receipt') or {}).get('decision'),
            'executed':action['type']=='confirm_completed' and (action.get('receipt') or {}).get('status')=='completed'}
            for action in m.actions or [] if m.role=='assistant' and isinstance(action.get('type'),str)
            and action['type'].startswith('confirm_') and action['type']!='confirm_required']
        if decisions:
            entry['content']+='\n服务端审批记录：'+json.dumps(decisions,ensure_ascii=False)
            if any(not ((action.get('confirmation') or {}).get('toolMessageId') and (action.get('confirmation') or {}).get('providerToolName')) for action in m.actions or []):
                entry.note={'messageId':m.id,'approvalDecisions':decisions}
        if m.role == "user":
            scope = [
                {k: payload[k] for k in ("id", "source", "projectId", "project_id", "runId", "clientMessageId")
                 if payload.get(k) is not None}
                for action in m.actions or [] if action.get("type") == "inbox_event"
                for payload in action.get("payloads", []) if isinstance(payload, dict)
            ]
            entry.note = {"messageId": m.id, "sourceEvents": scope, "message": m.content,
                          "references": [{k: ref[k] for k in ("id", "kind", "sourceId", "projectId", "version", "contentHash", "snapshotId", "start", "end") if k in ref}
                                         for ref in refs]}
            if revoked:
                entry.note["revokedReferenceCount"] = revoked
            if scope:
                entry["content"] = "消息来源 " + json.dumps(scope, ensure_ascii=False) + "\n" + entry["content"]
        if m.tool_calls:
            targets = {}
            for call in m.tool_calls:
                target = (call.get("function") or {}).get("name")
                if target in {"invoke_tool", "tool_invoke"}:
                    target = _parse_tool_args(call).get("name")
                targets[call.get("id")] = target
            entry["tool_calls"] = m.tool_calls
        # 工具结果回填：从 actions 里取 tool_call_id
        if m.role == "tool" and m.actions:
            tcid = m.actions[0].get("tool_call_id")
            if tcid:
                entry["tool_call_id"] = tcid
            name = m.actions[0].get("name")
            if name:
                entry["name"] = name
            detail = _receipt(m.actions[0].get("detail"))
            try:
                body = _receipt(json.loads(m.content))
            except (ValueError, TypeError, RecursionError):
                body = {}
            target = targets.get(tcid) or name
            # Trust also permits scratchpad writes. Only pure queries may
            # disappear into a read range; unknown and wrapped mutations stay.
            read = (target in READONLY_TOOLS and target != "scratchpad") or target in {"tool_search", "tool_schema_get"}
            entry.note = {"messageId": m.id, "tool_call_id": tcid, "name": target}
            entry.optional_read = read and not any(key in detail for key in ("error", "requiresVerification", "notReplayed"))
            if not entry.optional_read:
                entry.note["result"] = detail or body or {"status": "unknown", "requiresVerification": True, "notReplayed": True}
                if detail and body and detail != body:
                    entry.note["bodyEvidence"] = body
                if detail and detail != body:
                    entry["content"] += "\n工具回执 " + json.dumps(detail, ensure_ascii=False)
        history.append(entry)
    paired = _sanitize_history(history)
    kept = {id(m) for m in paired}
    result = []
    for m in history:
        if id(m) in kept:
            result.append(m)
        elif m.get("tool_calls") or m.get("role") == "tool":
            # A partial DB round cannot be sent as protocol messages. Keep
            # its identities and any observed receipts so it cannot be replayed.
            note = getattr(m, "note", None) or {
                "calls": [{"id": tc.get("id"), "name": (tc.get("function") or {}).get("name")}
                          for tc in m.get("tool_calls", [])],
                "status": "unknown", "requiresVerification": True,
            }
            placeholder = _HistoryEntry(role="assistant", content="未配对工具记录，执行前需核验 " + json.dumps(note, ensure_ascii=False))
            placeholder.message_id = getattr(m, "message_id", None)
            placeholder.note = note
            result.append(placeholder)
    return result

def _parse_tool_args(tc: dict[str, Any]) -> dict[str, Any]:
    """解析工具参数；失败时返回带 _parse_error 标记的空对象，由调用方回喂。"""
    fn = tc.get("function") or {}
    raw = fn.get("arguments") or "{}"
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
        return {"_parse_error": "arguments 必须是 JSON 对象", "_raw": str(raw)[:200]}
    except Exception as exc:  # noqa: BLE001
        return {"_parse_error": f"invalid_args_json: {exc}", "_raw": str(raw)[:200]}
