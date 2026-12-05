"""One capability decision for tool visibility, discovery and actual dispatch.

Platform discovery never grants its invoked target. Feedback only records an
explicit current author statement through the existing validated feedback route.
"""
from ...models import Bot
from ...bot_registry import EGG_BOT_ID
from ...trust_policy import TRUST_READONLY,is_readonly_call

DISCOVERY = frozenset({'tool_search', 'search_tools', 'tool_invoke', 'invoke_tool'})
AUTHOR_FEEDBACK = frozenset({'record_writing_feedback'})
EGG_ONLY = frozenset({'bot_create', 'bot_update', 'bot_list', 'bot_inspect', 'routine_audit', 'chat_audit'})


def agent_id_allowed(agent_id: str, patterns: list[str] | None) -> bool:
    if not patterns:
        return True
    from ...agent_colleagues import agent_id_from_bot_id
    agent_id=agent_id_from_bot_id(agent_id)
    patterns=[pattern.removeprefix('agent:') for pattern in patterns]
    return any(pattern == agent_id or (pattern.endswith('.*') and agent_id.startswith(pattern[:-1])) for pattern in patterns)


def tool_denial(bot: Bot | None, name: str, args: dict | None = None, *, check_targets: bool = True) -> str:
    if bot is None or bot.status != 'active':
        return '当前同事已暂停、归档或不可用'
    args = args or {}
    if bot.trust_level<=TRUST_READONLY and name=='scratchpad' and not is_readonly_call(name,args):
        return '只读同事只能查看会话便签，不能修改或清空'
    from ...agent_colleagues import is_agent_colleague_id, agent_id_from_bot_id
    self_dispatch = name == 'run_agent' and bot.is_system and is_agent_colleague_id(bot.id)
    if self_dispatch and check_targets and agent_id_from_bot_id(args.get('agent_id')) != bot.id:
        return '目录同事只能派发给当前岗位本人'
    if name not in DISCOVERY | AUTHOR_FEEDBACK:
        if bot.tool_allowlist and name not in bot.tool_allowlist and not self_dispatch:
            return '该工具不在当前同事的授权列表'
        if bot.trust_level <= TRUST_READONLY and not is_readonly_call(name,args):
            return '当前同事为只读观察，不能执行写入或派单'
    if name in EGG_ONLY and bot.id != EGG_BOT_ID and bot.role_kind != 'designer':
        return '当前同事没有同事管理与审计权限'
    if bot.delegate_only and name == 'cowrite':
        return '当前同事只负责委派，不能直接共写'
    targets = []
    if name == 'run_agent':
        targets.append(args.get('agent_id') or args.get('agentId'))
    elif name == 'subagent_spawn':
        from ..catalog import _SUBAGENT_ROLE_AGENT
        targets.append(_SUBAGENT_ROLE_AGENT.get(args.get('role') or 'worker','orch.batch_writer'))
    elif name in {'create_fleet', 'start_async_task', 'start_studio_batch', 'subagent_spawn'}:
        for key in ('members', 'tasks', 'steps'):
            values = args.get(key)
            for item in values if isinstance(values,list) else []:
                if isinstance(item, str):
                    targets.append(item)
                elif isinstance(item, dict):
                    targets.append(item.get('agent_id') or item.get('agentId'))
        if name in {'start_async_task', 'subagent_spawn'} and (args.get('agent_id') or args.get('agentId')):
            targets.append(args.get('agent_id') or args.get('agentId'))
        elif name == 'start_async_task' and not targets:
            targets.append(None)
    if check_targets and bot.allowed_agent_ids:
        for identity in targets:
            if not isinstance(identity, str) or not identity:
                return '请明确当前授权范围内的 agent_id'
            if not agent_id_allowed(identity, bot.allowed_agent_ids):
                return '计划包含当前同事无权派发的 Agent'
    return ''


def filter_definitions(bot: Bot, core_tools: list[dict], extra_tools: list[dict]) -> list[dict]:
    result, seen = [], set()
    for definition in [*core_tools, *extra_tools]:
        name = (definition.get('function') or {}).get('name')
        # Target-specific checks run at actual dispatch, not while listing a schema.
        if not name or name in seen:
            continue
        if tool_denial(bot, name, {}, check_targets=False):
            continue
        seen.add(name)
        result.append(definition)
    return result
