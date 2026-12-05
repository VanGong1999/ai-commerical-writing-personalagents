"""Bounded personal-agent handoff metadata; never a task completion receipt."""
import hashlib
import json
from contextlib import contextmanager
from sqlmodel import select
from .personal_read_reuse import frames,bodies,identity



class PersonalProjectUnavailable(ValueError):
    code='context_source_unavailable'


@contextmanager
def personal_project_dispatch(session,conv):
    """Compose source authorization with lease checks on EVERY actual attempt."""
    from sqlmodel import Session
    from .models import Project,Conversation
    from .agent_inbox import dispatch_guard
    ancestor=dispatch_guard.get()
    project_id,user_id,conversation_id=conv.project_id,conv.user_id,conv.id
    bind=session.get_bind()
    def check():
        if ancestor:ancestor()
        if not project_id:return
        with Session(bind) as observer:
            authorized=observer.exec(select(Project.id).join(Conversation,Conversation.project_id==Project.id).where(
                Conversation.id==conversation_id,Conversation.user_id==user_id,
                Project.id==project_id,Project.user_id==user_id,Project.deleted_at.is_(None))).first()
        if not authorized:
            raise PersonalProjectUnavailable('项目来源已撤销或不可访问；已停止模型派发，请核对项目权限后重新发起请求。')
    check()
    token=dispatch_guard.set(check)
    try:yield
    finally:dispatch_guard.reset(token)

class BudgetDeliveryMessage(dict):
    source_slot='budget_delivery'


class BudgetDeliveryContext(list):
    pass


def encoded(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def handoff_bytes(value):
    # Bound both the compact wire JSON and SQLAlchemy's default ASCII JSON storage.
    return max(len(encoded(value).encode('utf-8')),len(json.dumps(value,allow_nan=False).encode('utf-8')))


def bound_handoff(value):
    result={**value,'artifacts':list(value.get('artifacts',[])),
            'coverage':{**value.get('coverage',{}),'sources':list(value.get('coverage',{}).get('sources',[]))}}
    while handoff_bytes(result)>8192 and (result['coverage']['sources'] or result['artifacts']):
        if result['coverage']['sources']:
            result['coverage']['sources'].pop(0);result['coverage']['truncated']=True
        else:
            result['artifacts'].pop();result['artifactsTruncated']=True
    if handoff_bytes(result)>8192:
        raise ValueError('budget_handoff_too_large')
    return result


def build_handoff(messages,*,conversation_id,reason,phase,turn=None,max_turns=None,artifacts=None,artifact_state='not_inspected'):
    sources=[]
    for _,call_id,data in frames(messages):
        literal=bodies(data,call_id)
        if not literal:continue
        source={'sourceKey':hashlib.sha256(encoded(identity(data)).encode()).hexdigest(),
                'toolCallId':call_id,'contentHash':data.get('contentHash') or data.get('hash'),'offsetUnit':'unicode_codepoint',
                'ranges':[[body['start'],body['end']] for body in literal[:16]]}
        if len(literal)>16:source['truncated']=True
        if isinstance(data.get('path'),str) and len(data['path'])<=512:source['path']=data['path']
        if data.get('tool')=='read_artifact':
            source.update(artifactId=data['artifact_id'],version=data['artifact']['version'],field=data['field'])
        sources.append(source)
    result={'version':1,'conversationId':conversation_id,'phase':phase,'reason':reason,'complete':False,
            'message':'已保存阶段交接；读取区间仅为当前可观察的字面结果，未覆盖范围和剩余验收仍未确认，不代表全文或任务已完成。',
            'budget':{'turn':turn,'maxTurns':max_turns,'turnLimitScope':'user_turn'},
            'artifactState':artifact_state,'artifacts':list(artifacts or [])[:32],
            'coverage':{'scope':'current_visible_literal_ranges','uncovered':'unknown','sources':sources[-32:],
                        'truncated':len(sources)>32 or any(row.get('truncated') for row in sources)},
            'next':'先核对本轮工具回执和已保存稿件版本，再按未覆盖范围拆分请求；不要直接重放写入，也不要把本交接当成批准或验收通过。'}
    if len(artifacts or [])>32:result['artifactsTruncated']=True
    return bound_handoff(result)


def handoff_for_turn(session,conv,actor,turn_id,messages,reason,phase,turn,max_turns):
    from .models import Project,Artifact,RunStep,Conversation
    artifacts=[];state='not_applicable';truncated=False
    if conv.project_id:
        owned=session.exec(select(Project.id).join(Conversation,Conversation.project_id==Project.id).where(
            Conversation.id==conv.id,Conversation.user_id==conv.user_id,
            Project.id==conv.project_id,Project.user_id==conv.user_id,Project.deleted_at.is_(None))).first()
        state='unavailable' if not owned else 'observed_current_metadata_only'
        if owned:
            artifact=RunStep.payload['detail']['artifact']
            rows=list(session.exec(select(artifact['id'].as_string(),artifact['projectId'].as_string()).where(
                RunStep.conversation_id==conv.id,RunStep.turn_id==turn_id,RunStep.actor==actor,RunStep.kind=='tool_result',
                RunStep.payload['detail']['error'].as_string().is_(None),RunStep.payload['detail']['ok'].as_boolean().is_not(False)
            ).order_by(RunStep.seq.desc()).limit(65)))
            truncated=len(rows)>64
            ids=[]
            for artifact_id,project_id in rows[:64]:
                if isinstance(artifact_id,str) and project_id==conv.project_id and artifact_id not in ids:
                    ids.append(artifact_id)
            if ids:
                artifacts=[{'id':row[0],'version':row[1],'type':row[2]} for row in session.exec(
                    select(Artifact.id,Artifact.version,Artifact.type).where(Artifact.project_id==conv.project_id,
                        Artifact.id.in_(ids),Artifact.deleted_at.is_(None)).order_by(Artifact.id).limit(33))]
    result=build_handoff([] if state=='unavailable' else messages,conversation_id=conv.id,reason=reason,phase=phase,turn=turn,max_turns=max_turns,
                         artifacts=artifacts,artifact_state=state)
    if state=='unavailable':result['sourceUnavailable']=True
    if truncated:result['artifactsTruncated']=True
    return bound_handoff(result)


def prepare_delivery_context(messages,*,remaining_turns,input_tokens,size,optional_fits=None):
    if not ((remaining_turns is not None and remaining_turns<=2) or size(messages)>=input_tokens*.8):
        return messages
    hint=BudgetDeliveryMessage(role='system',content='【预算收尾】接近本轮上下文或回合上限。优先核对已有交付，明确实际读取范围、未覆盖和未验收部分及下一步；未知范围保持未知。不要扩展任务、重复读取或为收尾额外创建稿件，不把部分结果说成全部完成。')
    index=1 if messages and messages[0].get('role')=='system' else 0
    candidate=[*messages[:index],hint,*messages[index:]]
    included=optional_fits(messages,candidate) if optional_fits else size(candidate)<=input_tokens
    result=BudgetDeliveryContext(candidate if included else messages)
    result.budget_delivery_hint='included' if included else 'omitted_budget'
    result.budget_delivery_reason='turn_budget' if remaining_turns is not None and remaining_turns<=2 else 'context_budget'
    if getattr(messages,'read_progress_omitted',False):result.read_progress_omitted=True
    return result
