"""CAS transitions and bounded receipts in the original approval message."""
from copy import deepcopy
import json
from sqlalchemy import update
from sqlmodel import select
from ...models import Message, utcnow
from ...agent_inbox import check_owner, fence_turn_writes
from .contracts import digest, reject

STATES = {'confirm_'+state for state in ('completed','failed','denied','stale','uncertain','rejected','executing')}


def compact_detail(value):
    def trim(item, depth=0):
        if depth > 6:return '[omitted]'
        if isinstance(item,dict):return {str(key):trim(child,depth+1) for key,child in list(item.items())[:40]}
        if isinstance(item,(list,tuple)):return [trim(child,depth+1) for child in item[:20]]
        if isinstance(item,str):return item[:1600]
        if item is None or isinstance(item,(bool,int,float)):return item
        return str(item)[:160]
    result=trim(value)
    if len(json.dumps(result,ensure_ascii=False,default=str).encode('utf-8'))>16000:
        return {'summary':'工具结果较大，请查看对应产物或运行记录。','resultHash':digest(result)}
    return result


def transition(session, conv, pending, action, state, receipt, *, commit=True):
    check_owner(session,conv.id)
    previous=deepcopy(pending.actions)
    updated=[{**deepcopy(item),'type':'confirm_'+state,'receipt':deepcopy(receipt)} if item==action else item
             for item in previous]
    fence_turn_writes(session)
    changed=session.execute(update(Message).where(Message.id==pending.id,Message.conversation_id==conv.id,
        Message.actions==previous).values(actions=updated).execution_options(synchronize_session=False))
    if changed.rowcount!=1:
        session.rollback();reject('confirmation_decision_changed')
    if commit:session.commit()
    session.refresh(pending)
    return next(item for item in pending.actions if item.get('receipt')==receipt)


def update_placeholder(session,conv,action,text,detail,*,rejected=False):
    proof=action.get('confirmation') or {}
    tcid=proof.get('providerCallId');identity=proof.get('toolMessageId')
    raw_name=proof.get('providerToolName')
    if not tcid or not identity or not isinstance(raw_name,str) or not raw_name:return
    rows=session.exec(select(Message).where(Message.id==identity,Message.conversation_id==conv.id,Message.role=='tool'))
    for row in rows:
        from .bindings import pending_slot
        index=pending_slot(row,conv.id,proof.get('actorId'),tcid,proof.get('tool') or action['tool'],raw_name=raw_name)
        if index is None:return
        acts=list(row.actions or [])
        row.content=text
        name=proof.get('tool') or action['tool']
        acts[index]={'type':'tool_result','tool':name,'name':name,
                     'tool_call_id':tcid,'rejected':rejected,'detail':compact_detail(detail)}
        row.actions=acts;session.add(row)
        return


def response(pending,action,*,replayed=False):
    receipt=action.get('receipt')or{}
    status=action['type'].removeprefix('confirm_')
    return {'ok':status in {'completed','rejected'},'approved':bool(receipt.get('decision')),
        'executed':status=='completed','status':status,'replayed':replayed,'messageId':pending.id,
        'confirmationId':(action.get('confirmation')or{}).get('id'),'receipt':receipt,
        'toolResult':receipt.get('detail')or{},'reply':receipt.get('text')or'执行结果待核对，请先查看对应产物或运行记录。'}
