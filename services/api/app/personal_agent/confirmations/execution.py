"""An approval executes one action; model continuation is deliberately separate."""
from copy import deepcopy
from fastapi import HTTPException
from ...agent_inbox import check_owner, fence_turn_writes
from ...models import Message, utcnow, new_id
from ...context_refs import reference_turn, include_turn_refs, refs_from_evidence
from .effects import outcome
from .contracts import verify_confirmation,digest,reject
from .dispatch import dispatch_tool
from .receipts import STATES,transition,response,compact_detail,update_placeholder


async def execute_confirmation(session,conv,pending,*,approve,edited_args=None,automatic=False):
    check_owner(session,conv.id)
    session.refresh(pending)
    action=next((a for a in pending.actions or [] if a.get('type')=='confirm_required' or a.get('type') in STATES),None)
    if action is None:return {'ok':False,'error':'no pending confirmation'}
    original=deepcopy(action)
    if action.get('type')!='confirm_required':
        receipt=action.get('receipt')or{}
        effective={**(action.get('args')or{}),**(edited_args or {})}
        if receipt.get('decision')!=approve or (approve and edited_args is not None and receipt.get('effectiveArgsHash')!=digest(effective)):
            reject('confirmation_decision_changed')
        if action['type']=='confirm_executing':
            receipt={**receipt,'status':'uncertain','text':'上次执行在记录结果前中断，结果待核对；不会自动重复执行。',
                     'detail':{'error':'confirmation_execution_interrupted'},'finishedAt':utcnow().isoformat()}
            action=transition(session,conv,pending,action,'uncertain',receipt,commit=False)
            update_placeholder(session,conv,action,receipt['text'],receipt['detail']);session.commit()
        return response(pending,action,replayed=True)
    if not approve:
        receipt={'decision':False,'status':'rejected','text':'已拒绝该操作。','detail':{'rejected':True},'finishedAt':utcnow().isoformat()}
        action=transition(session,conv,pending,action,'rejected',receipt,commit=False)
        update_placeholder(session,conv,action,receipt['text'],receipt['detail'],rejected=True);session.commit()
        return response(pending,action)
    try:
        checked=verify_confirmation(session,conv,pending,edited_args=edited_args)
    except HTTPException as exc:
        if exc.status_code==409:
            code=exc.detail.get('code','confirmation_stale') if isinstance(exc.detail,dict) else 'confirmation_stale'
            receipt={'decision':True,'effectiveArgsHash':digest({**(action.get('args')or{}),**(edited_args or {})}),
                     'status':'stale','text':'原审批已失效，未执行工具。请核对当前内容后重新发起。',
                     'detail':{'error':code},'finishedAt':utcnow().isoformat()}
            action=transition(session,conv,pending,action,'stale',receipt,commit=False)
            update_placeholder(session,conv,action,receipt['text'],receipt['detail']);session.commit()
        raise
    if automatic:
        from .automatic import require_automatic
        require_automatic(session,conv,checked,utcnow())
    receipt={'decision':True,'status':'executing','attemptId':new_id(),
             'effectiveArgsHash':digest(checked['args']),'startedAt':utcnow().isoformat()}
    action=transition(session,conv,pending,action,'executing',receipt)
    # Recheck after the durable claim. Do not manufacture a fresh contract for an
    # old proposal or rebind old prose to whatever version happens to be current.
    probe=Message(conversation_id=conv.id,bot_id=pending.bot_id,role='assistant',actions=[original],evidence=pending.evidence)
    try:
        # SQLite's writer fence protects the fresh target checks through the
        # admitted operation's first commit, in addition to tool-specific CAS.
        fence_turn_writes(session)
        checked=verify_confirmation(session,conv,probe,edited_args=edited_args)
    except HTTPException as exc:
        if exc.status_code==409:
            receipt={**receipt,'status':'stale','text':'执行前审批目标或授权已变化，未执行工具。',
                     'detail':{'error':'confirmation_admission_changed'},'finishedAt':utcnow().isoformat()}
            action=transition(session,conv,pending,action,'stale',receipt,commit=False)
            update_placeholder(session,conv,action,receipt['text'],receipt['detail']);session.commit()
        raise
    if automatic:
        try:require_automatic(session,conv,checked,utcnow())
        except HTTPException:
            # Withdrawal cancels unattended execution, preserving the human decision.
            transition(session,conv,pending,action,'required',{})
            raise
    try:
        with reference_turn(conv.id,None,session=session,owner=conv.user_id):
            include_turn_refs(conv.id,refs_from_evidence(pending.evidence or []))
            text,detail=await dispatch_tool(session,conv,checked['tool'],checked['args'],bot_id=pending.bot_id,
                knowledge_action=original if checked['contract'].get('kind')=='knowledge_self_dispatch' else None,
                evidence=pending.evidence)
        status=outcome(checked['tool'],detail)
    except Exception:
        session.rollback()
        text,detail,status='工具执行结果待核对；不会自动重复执行。',{'error':'confirmation_execution_interrupted'},'uncertain'
    receipt={**receipt,'status':status,'text':str(text)[:2400],'detail':compact_detail(detail),'finishedAt':utcnow().isoformat()}
    action=transition(session,conv,pending,action,status,receipt,commit=False)
    update_placeholder(session,conv,action,receipt['text'],receipt['detail'])
    session.commit()
    from ...routers.personal_agent import _audit_safe,_append_run_step
    _audit_safe(session,conv,checked['tool'],checked['args'],receipt['text'],receipt['detail'],bot=checked['actor'])
    _append_run_step(session,conv.id,'tool_result' if status=='completed' else 'error',
        {'event':'tool_result','tool':checked['tool'],'detail':receipt['detail'],'toolCallId':action.get('tool_call_id'),
         'confirmationStatus':status},actor=pending.bot_id or 'chief')
    session.commit()
    return response(pending,action)
