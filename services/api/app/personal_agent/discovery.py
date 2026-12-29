"""discovery tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
import json
from ..models import utcnow
from .catalog import _TOOL_INDEX
from .contracts import ToolServices

_INTENTS = {
    "list_schedules": ("查看提醒","有哪些提醒","我的闹钟","提醒列表","查看定时"),
    "manage_schedule": ("暂停","取消","恢复","改期","删除","修改"),
    "schedule_task": ("每天","每周","定期","定时提醒","周期提醒"),
    "follow_up": ("一次提醒","稍后提醒","分钟后","小时后"),
    "rollback_artifact": ("退回","上个版本","恢复旧版","撤销修改","回滚"),
    "list_artifact_versions": ("版本记录","历史版本","改稿历史"),
    "search_agents": ("找同事","找人","找作者","找岗位"),
    "create_fleet": ("并行协作","组队","多人协作","编组"),
    "start_async_task": ("多书","多章","前置任务","跨阶段"),
}


def _rank(query, name, description):
    from ..memory_service import _cjk_bigrams
    from ..tool_catalog_meta import TOOL_META
    if not query:
        return 1
    if query == name:
        return 10000
    label = TOOL_META.get(name, {}).get("label", "")
    hay = f"{name} {label} {description}".casefold()
    words = query[:160].split()
    score = sum(20 if word in name else 8 for word in words if word in hay)
    score += sum(1 for term in set(_cjk_bigrams(words)) if term in hay)
    if any(term in query for term in _INTENTS.get(name, ())):
        if name == "manage_schedule":
            if any(noun in query for noun in ("定时", "提醒", "闹钟", "跟进")):
                score += 200
        else:
            score += 100
    return score


async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name in {"search_tools", "tool_search"}:
        query = str(args.get("query") or "").strip().lower()
        limit = min(12, max(1, int(args.get("limit") or 8)))
        hits = []
        from .confirmations.dispatch import current_scope
        scope = current_scope()
        definitions = ({tool['function']['name']:tool for tool in scope['tools']}
                       if scope else _TOOL_INDEX)
        for tname, tdef in definitions.items():
            if tname in {"search_tools", "invoke_tool", "tool_invoke"}:
                continue
            desc = str((tdef.get("function") or {}).get("description") or "")
            score = _rank(query, tname, desc)
            if score:
                hits.append((score, {"name": tname, "description": desc[:120]}))
        hits = [item for _, item in sorted(hits, key=lambda row: -row[0])[:limit]]
        load = [h["name"] for h in hits[:5] if h["name"] != "tool_search"]
        detail["tools"] = hits
        detail["load"] = load
        if not hits:
            return f"没有匹配「{query}」的工具。下一步：换关键词（如 memory / fleet / crawl）。", detail
        return (
            "工具："
            + "；".join(f"{h['name']} — {h['description']}" for h in hits)
            + "。下一轮将加载："
            + ", ".join(load)
            + "；请直接按函数名调用。",
            detail,
        )

    if name == "scratchpad":
        op = str(args.get("op") or "get").lower()
        key = str(args.get("key") or "note")
        pad = dict(conv.scratchpad or {})
        if op == "set":
            pad[key] = str(args.get("value") or "")
            pad["_updated"] = utcnow().isoformat()
            conv.scratchpad = pad
            conv.updated_at = utcnow()
            session.add(conv)
            session.commit()
            detail["scratchpad"] = {key: pad[key]}
            return f"已写入 scratchpad[{key}]。", detail
        if op == "clear":
            conv.scratchpad = {}
            session.add(conv)
            session.commit()
            return "已清空会话 scratchpad。", detail
        detail["scratchpad"] = pad
        if not pad:
            return "scratchpad 为空。", detail
        return "scratchpad：" + json.dumps(pad, ensure_ascii=False)[:800], detail


