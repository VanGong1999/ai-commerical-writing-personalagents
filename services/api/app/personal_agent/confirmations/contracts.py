"""Prepare at proposal time, then verify the same contract under current authority."""
from copy import deepcopy
from datetime import timedelta,timezone,datetime
from fastapi import HTTPException
from ...models import Conversation,utcnow,new_id
from ...acceptance_environment import acceptance_environment,canonical_hash,AcceptanceEnvironmentError
from ...personal_agent_output import validate_tool_batch,IncompleteAgentOutput
from ...context_refs import refs_from_evidence
from .catalog import actor_and_tools,authority_values,definition
from .authority import tool_denial
from .targets import snapshots
from .normalization import normalize_target
from .bindings import provider_binding

IMMUTABLE_ARGUMENTS={'project_id','projectId','artifact_id','artifactId','agent_id','agentId','bot_id','botId',
    'routine_id','run_id','doc_id','path','name','expectedVersion','expected_hash','version_id','tasks','steps','members',
    'task_id','action','proposal_id','skill_id','slash','bot_name','task_group_id','parent_run_id','op','key'}


def reject(code='confirmation_stale',status=409):
    raise HTTPException(status,detail={'code':code,'message':'审批合同或当前授权已变化，请核对当前内容后重新发起。'})


def digest(value):
    def jsonable(item):
        if isinstance(item,datetime):return (item.replace(tzinfo=timezone.utc)if item.tzinfo is None else item.astimezone(timezone.utc)).isoformat()
        if isinstance(item,dict):return {key:jsonable(child)for key,child in item.items()}
        if isinstance(item,(list,tuple)):return [jsonable(child)for child in item]
        return item
    try:return canonical_hash(jsonable(value))
    except (ValueError,TypeError):reject('confirmation_invalid_parameters',422)


def current_api_hash():
    try:return acceptance_environment()['hash']
    except AcceptanceEnvironmentError:reject('confirmation_runtime_unavailable',503)


def _validated_call(session,conv,identity,name,args,*,knowledge_action=None,evidence=None):
    try:
        if knowledge_action:
            from .knowledge import validated_self_dispatch
            actor,tools=validated_self_dispatch(session,conv,identity,name,args,knowledge_action,evidence)
        else:
            actor,tools=actor_and_tools(session,conv,identity)
    except HTTPException:
        reject('confirmation_permission_changed')
    if actor and not knowledge_action:
        target_name,target_args=normalize_target(actor,name,args)
        if tool_denial(actor,target_name or '',target_args if isinstance(target_args,dict) else {}):
            reject('confirmation_permission_changed')
    try:
        validate_tool_batch([{'function':{'name':name,'arguments':args}}],tools)
        name,args=normalize_target(actor,name,args)
        validate_tool_batch([{'function':{'name':name,'arguments':args}}],tools)
        selected=definition(tools,name)
        if selected is None:reject()
        if actor and not knowledge_action and tool_denial(actor,name,args):reject('confirmation_permission_changed')
    except IncompleteAgentOutput:reject('confirmation_invalid_parameters',422)
    return actor,name,deepcopy(args),selected


def prepare_confirmation(session,conv,action,*,bot_id=None,evidence=None):
    if action.get('type')!='confirm_required' or action.get('tool')=='pipeline_stage_ack':return deepcopy(action)
    knowledge=action if action.get('knowledgeDispatch') else None
    actor,name,args,schema=_validated_call(session,conv,bot_id,action.get('tool'),action.get('args')or{},knowledge_action=knowledge,evidence=evidence)
    refs=refs_from_evidence(evidence or [])
    binding=provider_binding(session,conv,action,bot_id,tool=name)
    now=utcnow()
    from .policy import read_policy
    from ...trust_policy import requires_confirm
    policy=read_policy(session,conv.user_id)
    mode='timeout' if policy['mode']=='timeout' else 'manual'
    veto_minutes=None
    if policy['mode']=='veto' and actor and actor.trust_level>=3 and action.get('veto_window'):
        need,reason=requires_confirm(tool_name=name,trust_level=actor.trust_level,args=args,restate_before_act=actor.restate_before_act)
        if need and reason=='veto_window' and type(actor.veto_window_min) is int and 1<=actor.veto_window_min<=1440:
            mode='veto';veto_minutes=actor.veto_window_min
    metadata={**binding,'version':1,'kind':'knowledge_self_dispatch' if knowledge else 'tool','id':new_id(),'conversationId':conv.id,'owner':conv.user_id,'projectId':conv.project_id,
        'actorId':bot_id,'tool':name,'argsHash':digest(args),'schemaHash':digest(schema),
        'authorityHash':digest(authority_values(actor,conv)),'targetsHash':digest(snapshots(session,conv,name,args,actor=actor,refs=refs)),
        'references':[{key:ref.get(key)for key in ('id','kind','sourceId','projectId','version','contentHash','snapshotId')}for ref in refs],
        'apiHash':current_api_hash(),'createdAt':now.isoformat(),
        'expiresAt':(now+max(timedelta(hours=24),timedelta(minutes=(policy['timeoutMinutes'] if mode=='timeout' else veto_minutes or 0)+60))).isoformat(),
        'decisionMode':mode,'timeoutMinutes':policy['timeoutMinutes'] if mode=='timeout' else None,
        'vetoWindowMinutes':veto_minutes,'approvalGrant':policy if mode!='manual' else None}
    return {**deepcopy(action),'tool':name,'args':args,'confirmation':metadata}


def verify_confirmation(session,conv,pending,*,edited_args=None):
    current=session.get(Conversation,conv.id,populate_existing=True)
    if current is None or pending.conversation_id!=current.id:reject()
    action=next((a for a in pending.actions or []if a.get('type')=='confirm_required'),None)
    if not action or not isinstance(action.get('confirmation'),dict):reject('confirmation_legacy')
    proof=action['confirmation']
    if proof.get('version')!=1 or proof.get('conversationId')!=current.id or proof.get('owner')!=current.user_id or proof.get('projectId')!=current.project_id or proof.get('actorId')!=pending.bot_id:reject()
    try:
        expires=datetime.fromisoformat(proof['expiresAt'])
        expires=expires.replace(tzinfo=timezone.utc)if expires.tzinfo is None else expires.astimezone(timezone.utc)
    except (ValueError,TypeError,KeyError):reject()
    if utcnow().replace(tzinfo=timezone.utc)>=expires:reject('confirmation_expired')
    if current_api_hash()!=proof.get('apiHash'):reject('confirmation_contract_changed')
    original=action.get('args')or{}
    if digest(original)!=proof.get('argsHash'):reject('confirmation_arguments_changed')
    knowledge=action if proof.get('kind')=='knowledge_self_dispatch' else None
    if bool(knowledge)!=bool(action.get('knowledgeDispatch')):reject()
    actor,name,args,schema=_validated_call(session,current,pending.bot_id,action.get('tool'),original,knowledge_action=knowledge,evidence=pending.evidence)
    binding=provider_binding(session,current,action,pending.bot_id,tool=name,verifying=True)
    if any(proof.get(key)!=value for key,value in binding.items()):reject('confirmation_tool_source_changed')
    if digest(schema)!=proof.get('schemaHash') or digest(authority_values(actor,current))!=proof.get('authorityHash'):reject('confirmation_permission_changed')
    refs=proof.get('references')or[]
    if digest(snapshots(session,current,name,args,actor=actor,refs=refs))!=proof.get('targetsHash'):reject('confirmation_target_changed')
    if edited_args is not None:
        if not isinstance(edited_args,dict):reject('confirmation_invalid_parameters',422)
        if action.get('editable') is False:reject('confirmation_not_editable')
        if not isinstance(edited_args,dict) or any(key in IMMUTABLE_ARGUMENTS and edited_args[key]!=args.get(key)for key in edited_args):reject('confirmation_target_changed')
        args.update(deepcopy(edited_args));actor,name,args,schema=_validated_call(session,current,pending.bot_id,name,args)
        if digest(snapshots(session,current,name,args,actor=actor,refs=refs))!=proof.get('targetsHash'):reject('confirmation_target_changed')
    return {'tool':name,'args':args,'actor':actor,'action':action,'contract':proof}
