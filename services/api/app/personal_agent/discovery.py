"""discovery tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
import json
from ..models import utcnow
from .catalog import _TOOL_INDEX
from .contracts import ToolServices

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
            hay = f"{tname} {desc}".lower()
            if not query or any(w in hay for w in query.split()):
                hits.append({"name": tname, "description": desc[:120]})
        hits = hits[:limit]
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


