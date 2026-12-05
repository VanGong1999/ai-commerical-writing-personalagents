"""Author-selected, version-bound rechecks of previously delivered manuscripts."""
import hashlib
import json
from typing import Annotated
from uuid import UUID,NAMESPACE_URL,uuid5
from fastapi import HTTPException
from pydantic import BaseModel,ConfigDict,Field
from sqlmodel import Session,select
from .gate_bridge import call_gate
from .knowledge_colleague import owned_project
from .models import AgentRun,Artifact,AsyncTaskGroup,Job,Project,RunStep
from .project_lifecycle import guard_project_write
from .queue import enqueue_job,publish_job_event

class RevalidationRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    requestId: UUID
    sourceOwnerRunId: str=Field(min_length=1,max_length=300)
    expectedSourceProof: str=Field(pattern=r'^[a-f0-9]{64}$')
    expectedDefinitionHash: str=Field(pattern=r'^[a-f0-9]{64}$')
    artifactVersions: dict[str,Annotated[int,Field(strict=True,ge=1)]]=Field(max_length=100)

def _changed(message):
    return HTTPException(409,{'code':'revalidation_selection_changed','message':message})

def _source(session,run_id,owner):
    run=session.get(AgentRun,run_id,populate_existing=True)
    if not run:raise HTTPException(404,'run not found')
    owned_project(session,run.project_id,owner)
    if run.status not in {'succeeded','failed','dead','cancelled'}:
        raise _changed('原任务仍在执行，请等待终态后重新验收。')
    steps=list(session.exec(select(RunStep).where(RunStep.run_id==run_id).order_by(RunStep.seq)))
    success=next((s for s in reversed(steps) if s.kind=='receipt' and not s.payload.get('child_run_id')
                  and s.actor=='agent:'+run.agent_id and s.payload.get('terminalResult',{}).get('runId')==run_id
                  and s.payload['terminalResult'].get('status')=='succeeded'),None)
    if not success:raise _changed('缺少可核对的原生成功收据，请通过当前岗位重新派单。')
    result=success.payload['terminalResult']
    if (result.get('steerRevision') or None)!=(run.input_json.get('steerRevision') or None):
        raise _changed('原任务指令已变更，请先核对原任务。')
    source_proof=hashlib.sha256(json.dumps([success.id,result],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return run,steps,result,source_proof

def revalidation_context(session,run_id,owner):
    run,steps,result,proof=_source(session,run_id,owner)
    rows={a.id:a for a in session.exec(select(Artifact).where(Artifact.project_id==run.project_id)
                                       .execution_options(populate_existing=True))}
    groups={};unavailable=[]
    for identity in result.get('artifactIds',[]):
        row=rows.get(identity);version=result.get('outputVersions',{}).get(identity)
        if not row or type(version) is not int or version<1:
            unavailable.append({'id':identity,'title':row.title if row else identity,
                                'reason':'原交付稿件已缺失' if not row else '原交付缺少版本证明'})
            continue
        writer=run.id;agent_id=run.agent_id;reason=''
        creator=row.created_by_run_id
        if creator in result.get('descendantRunIds',[]):
            admission=next((s for s in reversed(steps) if s.kind=='subagent' and s.payload.get('phase')=='admitted'
                            and s.payload.get('spawned_run_id')==creator),None)
            child=next((s for s in reversed(steps) if s.kind=='receipt' and s.payload.get('child_run_id')==creator
                        and s.payload.get('nestedTerminalResult',{}).get('status')=='succeeded'),None)
            terminal=any(s.kind=='run_end' and s.payload.get('child_run_id')==creator and s.payload.get('status')=='succeeded' for s in steps)
            child_result=child.payload['nestedTerminalResult'] if child else {}
            if (not admission or not child or not terminal or identity not in child_result.get('artifactIds',[])
                    or child_result.get('outputVersions',{}).get(identity)!=version):
                reason='原子任务的交付来源不完整，请核对原任务。'
            else:writer=creator;agent_id=admission.payload.get('agent_id')
        elif creator!=run.id and identity not in run.input_json.get('reuseArtifactIds',[]):
            reason='原交付创建者无法核对，请重新派单。'
        group=groups.get(writer)
        if not group:
            policy=call_gate('__revalidation_policy__',agent_id)
            group={'sourceOwnerRunId':writer,'agentId':agent_id,'name':policy['name'],
                   'definitionHash':policy['definitionHash'],'eligible':policy['eligible'],'reason':policy['reason'],'artifacts':[]}
            groups[writer]=group
        if reason or row.deleted_at or row.status in {'archived','rejected'}:
            group.update(eligible=False,reason=reason or '交付稿件已删除、归档或拒绝，请先核对。')
        group['artifacts'].append({'id':row.id,'title':row.title,'type':row.type,'version':row.version,
                                   'deliveredVersion':version,'status':row.status})
    for group in groups.values():
        if len(group['artifacts'])>100:group.update(eligible=False,reason='此组超过100份稿件，请先拆分交付范围再验收。')
        if unavailable:group.update(eligible=False,reason='原交付中有缺失或无版本证明的稿件，请先核对完整交付。')
    return {'sourceRunId':run.id,'projectId':run.project_id,'sourceProof':proof,'groups':list(groups.values()),
            'unavailableArtifacts':unavailable,
            'reason':'原交付不完整，请先核对以下缺失项。' if unavailable else '' if groups else '没有带版本证明的已保存稿件可重新验收。'}

def _response(group):
    return group.plan_json['response']

def submit_revalidation(session:Session,run_id,owner,body:RevalidationRequest):
    source=session.get(AgentRun,run_id)
    if not source:raise HTTPException(404,'run not found')
    owned_project(session,source.project_id,owner)
    guard_project_write(session,source.project_id)
    identity=str(uuid5(NAMESPACE_URL,json.dumps(['revalidation',owner,run_id,str(body.requestId)])))
    request=body.model_dump(mode='json')
    prior=session.get(AsyncTaskGroup,identity)
    if prior:
        if prior.user_id!=owner or prior.plan_json.get('authorRequest')!=request:raise _changed('同一请求已用于另一组选定版本。')
        return _response(prior)
    context=revalidation_context(session,run_id,owner)
    selected=next((g for g in context['groups'] if g['sourceOwnerRunId']==body.sourceOwnerRunId),None)
    if (context['sourceProof']!=body.expectedSourceProof or not selected or not selected['eligible']
            or selected['definitionHash']!=body.expectedDefinitionHash
            or {a['id']:a['version'] for a in selected['artifacts']}!=body.artifactVersions):
        raise _changed('来源、岗位规则或所选稿件版本已变化，请刷新后重新选择。')
    from .routers.jobs import _ensure_budget
    _ensure_budget(session,source.project_id)
    project=session.get(Project,source.project_id)
    binding={'sourceRootRunId':run_id,'sourceOwnerRunId':body.sourceOwnerRunId,'sourceProof':context['sourceProof'],
             'agentId':selected['agentId'],'definitionHash':selected['definitionHash'],'artifactVersions':body.artifactVersions}
    input_json={'format':project.format,'task':'仅验收作者选定的已保存稿件。先用 artifact_list 核对确切 ID 与版本，按当前岗位技能运行必需门禁与 done_check。禁止新建、修改、发送、派生任务或写入记忆；不合格时报告具体缺口，不创作替代稿。',
                'reuseArtifactIds':list(body.artifactVersions),'reuseArtifactVersions':body.artifactVersions,'revalidationOf':binding}
    # Preserve only concrete body location, never old tool authority or eval overrides.
    chosen=list(session.exec(select(Artifact).where(Artifact.id.in_(body.artifactVersions))))
    episodes={a.body_json.get('episodeNo') for a in chosen if isinstance(a.body_json,dict) and type(a.body_json.get('episodeNo')) is int}
    if len(episodes)==1:input_json['episodeNo']=episodes.pop()
    run=AgentRun(project_id=source.project_id,agent_id=selected['agentId'],input_json=input_json,status='queued',task_group_id=identity,
                 label='重新验收 · '+selected['name'])
    job=Job(type='agent.run',project_id=source.project_id,user_id=owner,result_ref=run.id,task_group_id=identity,
            payload={'runId':run.id,'agentId':run.agent_id,'input':input_json,'securityMode':'readonly','revalidation':binding})
    response={'groupId':identity,'runId':run.id,'jobId':job.id,'sourceRunId':run_id}
    group=AsyncTaskGroup(id=identity,user_id=owner,title='稿件重新验收 · '+selected['name'],kind='single',max_concurrency=1,
                         goal='按当前岗位规则只读验收选定版本；保留原任务和原稿。',plan_json={'authorRequest':request,'response':response})
    session.add_all([run,job,group]);session.commit()
    enqueue_job(job.id,{'type':job.type,'payload':job.payload,'runId':run.id})
    publish_job_event(job.id,{'type':'status','status':'queued','jobId':job.id,'runId':run.id})
    return response

def revalidation_admission(session,run_id,job_id,owner):
    run=session.get(AgentRun,run_id);job=session.get(Job,job_id)
    if not run or not job or job.result_ref!=run_id or job.user_id!=owner:raise HTTPException(404,'revalidation not found')
    owned_project(session,run.project_id,owner)
    binding=job.payload.get('revalidation')
    if not isinstance(binding,dict) or run.input_json.get('revalidationOf')!=binding:raise _changed('重新验收的作者准入不可核对。')
    context=revalidation_context(session,binding['sourceRootRunId'],owner)
    group=next((g for g in context['groups'] if g['sourceOwnerRunId']==binding['sourceOwnerRunId']),None)
    if (not group or not group['eligible'] or group['definitionHash']!=binding['definitionHash']
            or context['sourceProof']!=binding['sourceProof']
            or {a['id']:a['version'] for a in group['artifacts']}!=binding['artifactVersions']):
        raise _changed('作者选择的稿件、来源或当前岗位规则已变化。')
    return binding
