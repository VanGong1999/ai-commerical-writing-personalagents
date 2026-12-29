"""Owned proposal, colleague, skill and task-group targets and their versions."""
from sqlmodel import select
from ... import models as m
from ...agent_colleagues import bot_id_aliases
from ...knowledge_colleague import owns_bot,colleague
from .authority import agent_id_allowed
from .target_records import record,owned_project,stale,bot_values
from .target_roles import role_target


def resource_targets(session,conv,name,args,actor):
    result=[]
    if name == 'manage_schedule':
        from ..timers import matches_conversation
        task = session.get(m.ScheduledTask, args['task_id'], populate_existing=True)
        if not task or not matches_conversation(task, conv):
            stale()
        result.append(['timer', task.model_dump()])
    if name in {'schedule_task','follow_up','manage_schedule'}:
        result.append(['scheduled_delivery',conv.source,conv.external_chat_id if conv.source=='feishu' else None])
    if name=='create_project':
        from ..projects import creation_target
        title,fmt,existing=creation_target(session,conv,args)
        result.append(['project_creation',title,fmt,
            record(session,m.Project,existing.id,('id','user_id','format','stage','deleted_at')) if existing else None])
    if args.get('proposal_id'):
        row=record(session,m.TaskProposal,args['proposal_id'],('id','project_id','status'))
        if not row:stale()
        owned_project(session,conv,row['project_id'])
        if conv.project_id and row['project_id']!=conv.project_id:stale()
        # Approved proposals are read back through the existing durable job
        # receipt; misc.approve_proposal never dispatches them a second time.
        if row['status'] not in {'pending','approved'}:stale()
        # Read authored text/actions only after checking the metadata owner.
        current=record(session,m.TaskProposal,row['id'],('id','type','message','project_id','status','actions'))
        if actor and any(action.get('type')=='agent.run' and not agent_id_allowed(action.get('agentId')or'',actor.allowed_agent_ids)
                         for action in current['actions']):stale()
        result.append(['proposal',current])
        for action in current['actions']:
            if action.get('type')=='agent.run' and action.get('agentId'):
                result.append(role_target(session,conv,action['agentId'],row['project_id'],actor))
    if name in {'bot_update','ask_bot','delegate_to_bot','report_to'}:
        from ...bot_runtime import _resolve_bot_ref
        from ...bot_registry import CHIEF_BOT_ID
        identity=args.get('bot_id') or (CHIEF_BOT_ID if name=='report_to' else None)
        target=_resolve_bot_ref(session,identity,args.get('bot_name'))
        if not owns_bot(target,conv.user_id):stale()
        target=session.get(m.Bot,target.id,populate_existing=True) or target
        if name!='bot_update':target=colleague(session,target.id,conv.user_id,conv.project_id)
        result.append(['bot_target',bot_values(target)])
    if name in {'skill_update','skill_run'}:
        from ...bot_registry import slash_to_skill
        if actor is None:stale()
        if args.get('skill_id'):skill=session.get(m.BotSkill,args['skill_id'],populate_existing=True)
        else:
            token=args.get('slash') or args.get('name') or ''
            skill=slash_to_skill(session,'/'+str(token).lstrip('/'),bot_id=actor.id)
            if skill:session.refresh(skill)
        if not skill or (skill.bot_id and skill.bot_id not in bot_id_aliases(actor.id)):stale()
        result.append(['skill',{key:getattr(skill,key) for key in ('id','bot_id','name','slash','version','steps_md','trust_stage','clean_runs','inputs','evidence_required','confirm_when')}])
    if args.get('task_group_id'):
        group=record(session,m.AsyncTaskGroup,args['task_group_id'],('id','user_id','conversation_id','status','kind','approval_mode','max_concurrency'))
        if not group or group['user_id']!=conv.user_id:stale()
        group['plan']=record(session,m.AsyncTaskGroup,group['id'],('plan_json',))['plan_json']
        plan=group['plan'] if isinstance(group['plan'],dict) else {}
        if actor:
            for task in plan.get('tasks',[]):
                identity=(task.get('agent_id') or task.get('agentId')) if isinstance(task,dict) else None
                if identity and not agent_id_allowed(identity,actor.allowed_agent_ids):stale()
        runs=session.execute(select(m.AgentRun.id,m.AgentRun.project_id,m.AgentRun.agent_id,m.AgentRun.status,
            m.AgentRun.lease_version,m.AgentRun.attempt).where(m.AgentRun.task_group_id==group['id']).order_by(m.AgentRun.id)).all()
        for pid in sorted({run.project_id for run in runs if run.project_id}):owned_project(session,conv,pid)
        if actor and any(not agent_id_allowed(run.agent_id,actor.allowed_agent_ids) for run in runs):stale()
        # Membership and current run identities are bound, not only group.updated_at.
        result.append(['task_group',group,[tuple(run) for run in runs]])
        session.get(m.AsyncTaskGroup,group['id'],populate_existing=True)
    return result
