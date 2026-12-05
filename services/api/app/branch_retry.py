"""Author-selected branch recovery. Plans come from acknowledged native calls."""
import json
from typing import Annotated
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import select
from .models import AgentRun, Artifact, RunStep
from .tool_policies import declared_tool_effect
from .retained_artifacts import retained_candidates

class BranchRetry(BaseModel):
    model_config = ConfigDict(extra='forbid')
    requestId: UUID
    branchId: str = Field(min_length=1, max_length=200)
    sourceChildRunId: str = Field(min_length=1, max_length=300)
    expectedOutcomeId: str = Field(min_length=1, max_length=300)
    expectedLeaseVersion: int = Field(ge=0)
    retainedArtifactVersions: dict[str, Annotated[int, Field(strict=True, ge=1)]] = Field(default_factory=dict, max_length=100)

def _object(value):
    if isinstance(value,str):
        try:value=json.loads(value)
        except (ValueError,TypeError):return {}
    return value if isinstance(value,dict) else {}

def _list(value):
    return value if isinstance(value,list) else []

def _uncertain(steps):
    pending={}
    for step in steps:
        p=step.payload or {};key=(p.get('child_run_id'),p.get('turn_id') or step.turn_id,p.get('id'))
        if step.kind in {'tool_call','bash'}:
            name=p.get('name')
            # Historical missing calls cannot prove the operation was a read.
            if declared_tool_effect(name,p.get('args'))!='none':pending[key]=p
        if step.kind=='tool_result':
            result=_object(p.get('result'))
            if any(v.get('requiresVerification') is True or v.get('error')=='mutation_result_unknown' or
                   v.get('status') in {'mutation_result_unknown','unknown_after_interrupt'} for v in (p,result)):return True
            pending.pop(key,None)
    return bool(pending)

def branch_context(session,job):
    run=session.get(AgentRun,job.result_ref) if job.result_ref else None
    if not run or run.project_id!=job.project_id:return {'runId':None,'expectedLeaseVersion':0,'branches':[]}
    steps=list(session.exec(select(RunStep).where(RunStep.run_id==run.id).order_by(RunStep.seq)).all())
    latest={};outcomes={};terminals={}
    for step in steps:
        p=step.payload or {}
        if step.kind=='subagent' and p.get('spawning_run_id')==run.id:
            if p.get('phase')=='admitted' and isinstance(p.get('branchId'),str):latest[p['branchId']]=step
            elif p.get('status'):outcomes[p.get('spawned_run_id')]=step
        if step.kind=='run_end' and p.get('child_run_id'):terminals[p['child_run_id']]=step
    rows={a.id:a for a in session.exec(select(Artifact).where(Artifact.project_id==run.project_id,Artifact.deleted_at.is_(None))).all()}
    running_unknown=any(s.payload.get('spawned_run_id') not in terminals for s in latest.values())
    uncertain=_uncertain(steps)
    branches=[]
    for branch_id,admission in latest.items():
        a=admission.payload;child=a['spawned_run_id'];outcome=outcomes.get(child);o=outcome.payload if outcome else {}
        item={'branchId':branch_id,'sourceChildRunId':child,'expectedOutcomeId':outcome.id if outcome else '',
              'task':a.get('task') or '', 'eligible':False,'reason':'','inputIndex':a.get('inputIndex')}
        reason=''
        if job.status not in {'failed','dead','cancelled'} or run.status not in {'failed','dead','cancelled'}:reason='仅失败或取消的父任务可重试分支'
        elif o.get('status') not in {'failed','cancelled'} or o.get('withheld'):reason='仅已核验失败的分支可重新执行'
        elif child not in terminals or terminals[child].payload.get('status')!=o.get('status'):reason='分支终态尚未核验'
        elif (a.get('parentSteerRevision') or None)!=(run.input_json.get('steerRevision') or None):reason='作者指令已变更，请重新派单'
        elif running_unknown or uncertain or o.get('errorCode') in {'mutation_result_unknown','RUN_STEP_PERSIST_FAILED','child_terminal_unverified'}:reason='存在未确认执行或写入，请先核对原任务'
        retained=retained_candidates(steps,admission,rows,run.project_id)
        source=None
        for observation in reversed(steps):
            p=observation.payload or {}
            if observation.kind!='tool_result' or p.get('child_run_id') or p.get('name')!='subagent_spawn':continue
            report=_object(p.get('result'));reports=[report]+_list(report.get('results'))+_list(report.get('failed'))
            if not any(isinstance(r,dict) and r.get('branchId')==branch_id and r.get('runId')==child for r in reports):continue
            source=next((s for s in reversed(steps) if s.seq<observation.seq and s.kind=='tool_call' and not s.payload.get('child_run_id')
                         and s.payload.get('id')==p.get('id') and s.payload.get('name')=='subagent_spawn'),None)
            if source:break
        args=source.payload.get('args') if source else None
        if source and a.get('sourceCallId'):
            source=next((s for s in steps if s.kind=='tool_call' and not s.payload.get('child_run_id') and
                         s.payload.get('id')==a['sourceCallId'] and s.payload.get('name')=='subagent_spawn'),None)
            args=source.payload.get('args') if source else None
        index=a.get('inputIndex');tasks=_list(args.get('tasks')) if isinstance(args,dict) and args.get('mode')=='parallel' else [args.get('task')] if isinstance(args,dict) else []
        if not isinstance(args,dict) or type(index) is not int or not 0<=index<len(tasks) or tasks[index]!=a.get('task'):
            reason=reason or '缺少可核对的原始委派参数'
        pins={}
        if isinstance(args,dict):
            refs=_list(args.get('contextRefs'))
            ids=[v.split('#')[0] for v in _list(args.get('artifactIds')) if isinstance(v,str)]+[r.get('sourceId') for r in refs if isinstance(r,dict)]
            for identity in ids:
                row=rows.get(identity)
                if not row or row.status in {'archived','rejected'}:reason=reason or '委派来源已不可用'
                else:pins[identity]=row.version
            for ref in refs:
                if not isinstance(ref,dict) or pins.get(ref.get('sourceId'))!=ref.get('version'):reason=reason or '委派引用版本已变更，请重新派单'
        for sibling in outcomes.values():
            if sibling.payload.get('status')=='succeeded' and not sibling.payload.get('withheld'):
                for identity,version in (sibling.payload.get('outputVersions') or {}).items():
                    row=rows.get(identity)
                    if not row or row.version!=version or row.status in {'archived','rejected'}:reason=reason or '已保留分支产物已变化，请先核对'
                    else:pins[identity]=version
        item['resumeEligible']=False
        if retained['details']:
            item['retainedArtifacts']=retained['details']
            writable=isinstance(args,dict) and args.get('role') in {'worker','custom'}
            item.update(resumeEligible=not reason and writable and retained['valid'],
                retainedArtifactVersions=retained['versions'],retainedArtifactOwners=retained['owners'])
            if not retained['valid'] or not writable:reason=reason or '已有候选的来源或版本不可核验，请先核对原任务'
            else:reason=reason or '分支已写入产物，请核对现有版本后继续修订和校验'
        item.update(eligible=not reason,reason=reason)
        if source and isinstance(args,dict):item.update(sourceCallId=source.payload['id'],args=args,artifactVersionPins=pins,
            parentSteerRevision=run.input_json.get('steerRevision'))
        branches.append(item)
    return {'runId':run.id,'expectedLeaseVersion':run.lease_version,'branches':branches}

def public_context(value):
    return {**value,'branches':[{k:v for k,v in b.items() if k not in {'args','sourceCallId','parentSteerRevision','retainedArtifactOwners'}} for b in value['branches']]}
