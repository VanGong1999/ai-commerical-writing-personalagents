"""Pin current delegate roles, including scoped custom instructions and sources."""
from sqlmodel import select
from fastapi import HTTPException
from ... import models as m
from ...agent_colleagues import load_catalog_by_id,agent_id_from_bot_id
from ...knowledge_colleague import resolve_agent
from .authority import agent_id_allowed
from .target_records import stale,bot_values,document


def role_target(session,conv,identity,project_id,actor):
    if not isinstance(identity,str) or not identity:stale()
    identity=agent_id_from_bot_id(identity)
    if actor and not agent_id_allowed(identity,actor.allowed_agent_ids):stale()
    # Native tasks may create a new project later. Their current catalog/schema
    # is in the API/Gate fingerprint; custom roles require an existing scope.
    if not project_id and identity in load_catalog_by_id():
        return ['delegate_role',None,load_catalog_by_id()[identity]]
    try:role=resolve_agent(session,identity,project_id,conv.user_id)
    except HTTPException:stale()
    result=['delegate_role',project_id,role]
    if role.get('custom'):
        bot=session.get(m.Bot,identity,populate_existing=True)
        skills=session.execute(select(m.BotSkill.id,m.BotSkill.name,m.BotSkill.version,m.BotSkill.steps_md)
            .where(m.BotSkill.bot_id==identity).order_by(m.BotSkill.id)).all()
        result.extend([bot_values(bot),[tuple(row) for row in skills],
            [document(session,conv,doc) for doc in sorted(bot.execution['documentIds'])]])
    return result


def role_targets(session,conv,name,args,actor):
    pid=args.get('project_id') or conv.project_id
    targets=[]
    if name=='run_agent':targets=[(args.get('agent_id'),pid)]
    elif name=='subagent_spawn':
        from ..catalog import _SUBAGENT_ROLE_AGENT
        targets=[(_SUBAGENT_ROLE_AGENT.get(args.get('role')or'worker','orch.batch_writer'),pid)]
    elif name in {'start_studio_batch','start_async_task','create_fleet'}:
        key={'start_studio_batch':'steps','start_async_task':'tasks','create_fleet':'members'}[name]
        for item in args.get(key) or []:
            if isinstance(item,str):targets.append((item,pid))
            elif isinstance(item,dict):
                target_pid=item.get('project_id') or item.get('projectId') or (None if item.get('new_project_title') or item.get('newProjectTitle') else pid)
                targets.append((item.get('agent_id') or item.get('agentId'),target_pid))
        if name=='start_async_task' and not targets and args.get('agent_id'):targets.append((args['agent_id'],pid))
    # Repeated members still execute as separate tasks, but their role contract
    # needs only one metadata snapshot per scope in this approval digest.
    return [role_target(session,conv,identity,project_id,actor) for identity,project_id in dict.fromkeys(targets)]
