"""Current capability dispatch shared by live Bot turns and approved actions."""
from contextlib import contextmanager
from contextvars import ContextVar
from ...agent_inbox import check_owner
from .catalog import actor_and_tools
from .contracts import _validated_call,digest
from .targets import admit_mutation_targets

_scope = ContextVar('personal_tool_authority', default=None)


def current_scope():
    return _scope.get()


@contextmanager
def tool_scope(actor, tools, *, knowledge_action=None, evidence=None, admitted=None):
    token = _scope.set({'actor':actor, 'tools':tools,'knowledge_action':knowledge_action,'evidence':evidence,'admitted':admitted})
    try:
        yield
    finally:
        _scope.reset(token)


async def dispatch_tool(session, conv, name, args, *, bot_id=None, knowledge_action=None, evidence=None):
    check_owner(session, conv.id)
    actor, name, args, selected = _validated_call(session, conv, bot_id, name, args,knowledge_action=knowledge_action,evidence=evidence)
    admit_mutation_targets(session,conv,name,args,actor=actor)
    _, tools = actor_and_tools(session, conv, bot_id)
    if knowledge_action:tools=[selected]
    from ...bot_runtime import execute_bot_tool
    from ...routers.personal_agent import _execute_supervisor_tool
    with tool_scope(actor, tools,knowledge_action=knowledge_action,evidence=evidence,admitted=(name,digest(args))):
        if actor is not None:
            result = await execute_bot_tool(name, args, session, conv, actor)
            if result is not None:
                return result
        return await _execute_supervisor_tool(name, args, session, conv)
