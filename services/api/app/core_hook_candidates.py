"""Normalize model-produced core hook candidates before persistence."""
from typing import Any


def _unwrap_list(value: Any) -> list[str]:
    """LLM 偶发把数组包成 {item: [...]}（可多层）→ 递归拍平为字符串数组。"""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        out: list[str] = []
        for v in value:
            if isinstance(v, str):
                out.append(v)
            else:
                out.extend(_unwrap_list(v))
        return [s for s in out if s]
    if isinstance(value, dict):
        if "item" in value:
            return _unwrap_list(value["item"])
        if "items" in value:
            return _unwrap_list(value["items"])
    return []


def _normalize_core_hook_candidate(item: dict[str, Any]) -> dict[str, Any]:
    """核心梗候选字段归一：
    - tags / opening_beats / risk_flags 拍平 {item: []} 包装
    - motivation 缺失时用「冲突线（危机）+ 追剧点（four_step）」兜底推导
    保证强采纳门禁（CoreHookAdoption）可用，且不篡改原始文案。"""
    if item.get("candidate") and isinstance(item.get("candidate"), dict):
        item = dict(item["candidate"])
    out = dict(item)
    for key in ("tags", "opening_beats", "openingBeats", "risk_flags", "riskFlags"):
        if key in out:
            out[key] = _unwrap_list(out.get(key))
    mot = out.get("motivation")
    if not (isinstance(mot, str) and mot.strip()):
        four = out.get("four_step") or out.get("fourStep") or {}
        if isinstance(four, dict):
            parts: list[str] = []
            if out.get("crisis"):
                parts.append(f"冲突线：{out.get('crisis')}")
            chase = four.get("hook_point") or four.get("hookPoint")
            if chase:
                parts.append(f"追剧点：{chase}")
            if parts:
                out["motivation"] = "；".join(parts)
    return out
