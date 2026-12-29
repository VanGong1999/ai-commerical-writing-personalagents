"""Bot 信任分级与不可逆操作审批策略。"""

from __future__ import annotations

from typing import Any

# 0=只读 1=只能提方案 2=可执行可逆 3=岗位+否决窗口
TRUST_READONLY = 0
TRUST_PROPOSE = 1
TRUST_REVERSIBLE = 2
TRUST_OWN_ROLE = 3

# 不可逆 / 高风险工具（执行前需审批，除非信任等级足够且否决窗口生效）
IRREVERSIBLE_TOOLS = frozenset(
    {
        "adopt_artifact",
        "start_studio_batch",
        "create_fleet",
        "start_async_task",
        "schedule_task",
        "manage_schedule",
        "routine_create",
        "routine_update",
        "bot_create",
        "bot_update",
        "delegate_to_bot",
        "halt_pipeline",
    }
)

# 正文类 agent 前缀：写产物需确认
PROSE_AGENT_PREFIXES = ("prose.", "orch.batch", "qc.bible_guard")

# 只读工具（信任 0 也可用）
READONLY_TOOLS = frozenset(
    {
        "search_tools",
        "tool_search",
        "search_agents",
        "search_knowledge",
        "list_projects",
        "list_schedules",
        "get_project",
        "list_artifacts",
        "read_artifact",
        "list_artifact_versions",
        "list_agents",
        "get_stage_graph",
        "list_proposals",
        "read_memory",
        "scratchpad",
        "ls",
        "read",
        "grep",
        "find",
        "agent_status",
        "agent_ps",
        "agent_inspect",
        "check_async_task",
        "list_async_tasks",
        "show_memories",
        "catch_up",
        "restate_intent",
        "skill_list",
        "skill_run",
        "routine_list",
        "bot_list",
        "bot_inspect",
        "routine_audit",
        "chat_audit",
        "navigate",
        "plan",
    }
)


def trust_label(level: int) -> str:
    return {
        0: "只读观察",
        1: "提方案待批",
        2: "可执行可逆操作",
        3: "拥有岗位（否决窗口）",
    }.get(level, f"level-{level}")


def tools_allowed_for_trust(level: int, allowlist: list[str] | None = None) -> set[str] | None:
    """返回允许的工具集合；None 表示不额外限制（由 allowlist 决定）。"""
    if allowlist:
        base = set(allowlist)
    else:
        base = None
    if level <= TRUST_READONLY:
        allowed = set(READONLY_TOOLS)
        return allowed if base is None else allowed & base
    return base


def is_readonly_call(name: str,args:dict | None=None) -> bool:
    if name=='scratchpad':return str((args or {}).get('op')or'get').lower()=='get'
    return name in READONLY_TOOLS


def requires_confirm(
    *,
    tool_name: str,
    trust_level: int,
    args: dict[str, Any] | None = None,
    restate_before_act: bool = False,
) -> tuple[bool, str]:
    """返回 (是否需要确认, 原因)。

    信任 3：不可逆工具走否决窗口（仍发确认卡，但可超时自动放行）。
    信任 0/1：几乎所有写操作都需确认。
    """
    args = args or {}
    if tool_name in {'invoke_tool','tool_invoke'}:
        target=args.get('name')
        if not isinstance(target,str) or target in {'invoke_tool','tool_invoke'} or not isinstance(args.get('args',{}),dict):
            return True,'工具包装无效，请修正目标'
        return requires_confirm(tool_name=target,trust_level=trust_level,args=args.get('args',{}),restate_before_act=restate_before_act)
    if tool_name=='record_writing_feedback':
        # This route only persists a validated, explicit current author statement.
        return False, ""

    if trust_level <= TRUST_READONLY:
        if not is_readonly_call(tool_name,args):
            return True, f"信任等级 {trust_level}（只读）：{tool_name} 需审批"
        return False, ""

    if tool_name == "run_agent":
        agent_id = str(args.get("agent_id") or "")
        if any(agent_id.startswith(p) for p in PROSE_AGENT_PREFIXES):
            if trust_level < TRUST_OWN_ROLE:
                return True, f"正文类 Agent {agent_id} 需审批"
        if trust_level <= TRUST_PROPOSE:
            return True, "信任等级 1：执行前需审批"
        return False, ""

    if tool_name == "cowrite" and trust_level < TRUST_REVERSIBLE:
        return True, "共写需审批"

    if tool_name in IRREVERSIBLE_TOOLS:
        if trust_level >= TRUST_OWN_ROLE:
            return True, "veto_window"  # 仍弹卡，但 confirm_autoresponder 可自动放行
        return True, f"不可逆操作 {tool_name} 需审批"

    if trust_level <= TRUST_PROPOSE and not is_readonly_call(tool_name,args):
        return True, f"信任等级 1：{tool_name} 需审批"

    return False, ""


def veto_window_applies(confirm_reason: str, trust_level: int) -> bool:
    return trust_level >= TRUST_OWN_ROLE and confirm_reason == "veto_window"
