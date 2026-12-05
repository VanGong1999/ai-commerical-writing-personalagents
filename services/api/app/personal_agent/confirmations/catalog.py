"""Resolve the actual current actor and its existing tool definitions."""
from ...models import Bot
from ...knowledge_colleague import colleague
from ..catalog import SUPERVISOR_TOOLS_ALL
from .authority import filter_definitions


def actor_and_tools(session, conversation, identity):
    if identity is None:
        return None, SUPERVISOR_TOOLS_ALL
    # Refresh physical system Bots too: get_bot/colleague may otherwise reuse an identity-map row.
    session.get(Bot, identity, populate_existing=True)
    actor = colleague(session, identity, conversation.user_id, conversation.project_id)
    from ...bot_runtime import BOT_EXTRA_TOOLS
    return actor, filter_definitions(actor, SUPERVISOR_TOOLS_ALL, BOT_EXTRA_TOOLS)


def authority_values(actor, conversation):
    scope = {'owner': conversation.user_id, 'conversation': conversation.id,
             'project': conversation.project_id, 'boundBot': conversation.bot_id,
             'kind': conversation.kind, 'team': conversation.team_id,
             'members': conversation.member_bot_ids, 'rules': conversation.group_rules}
    if actor is None:
        return {**scope, 'actor': 'personal-supervisor'}
    return {**scope, 'actor': actor.id, 'actorOwner': actor.owner_user_id,
            **{key: getattr(actor, key) for key in ('status', 'is_system', 'role_kind', 'trust_level',
                'tool_allowlist', 'allowed_agent_ids', 'delegate_only', 'restate_before_act', 'execution', 'veto_window_min',
                'persona','tone','duties','never_do','model_profile','weekly_token_budget')}}


def definition(tools, name):
    return next((tool for tool in tools if (tool.get('function') or {}).get('name') == name), None)
