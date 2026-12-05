"""At-most-once model follow-up; the durable action result survives failure."""
from ...models import utcnow
from .execution import execute_confirmation
from .receipts import transition


async def respond_owned(session,conv,pending,*,approve,emit=None,edited_args=None,automatic=False):
    result=await execute_confirmation(session,conv,pending,approve=approve,edited_args=edited_args,automatic=automatic)
    result['events']=[]
    if result.get('status')!='completed' or result.get('replayed'):
        return result
    action=next(a for a in pending.actions if a.get('type')=='confirm_completed')
    receipt={**action['receipt'],'continuation':{'status':'started','startedAt':utcnow().isoformat()}}
    action=transition(session,conv,pending,action,'completed',receipt)
    events=[]
    async def collect(event,data):
        events.append({'event':event,**data})
        if emit:await emit(event,data)
    try:
        if pending.bot_id:
            from .catalog import actor_and_tools
            from ...bot_runtime import run_bot_turn
            actor,_=actor_and_tools(session,conv,pending.bot_id)
            reply=await run_bot_turn(session,conv,actor,collect,skip_inbox=True)
        else:
            from ...routers.personal_agent import _run_supervisor
            reply=await _run_supervisor(session,conv,collect)
        state='failed' if any(item.get('event')=='error' for item in events) else 'completed'
        continuation={'status':state,'reply':str(reply or '')[:2400],'finishedAt':utcnow().isoformat()}
    except Exception:
        session.rollback()
        reply=None
        continuation={'status':'failed','error':'confirmation_continuation_failed','finishedAt':utcnow().isoformat()}
    # The model may have made more messages/commits, but it never replaces the
    # approved message's resource receipt or grants a retry of the mutation.
    session.refresh(pending)
    action=next(a for a in pending.actions if a.get('type')=='confirm_completed')
    receipt={**action['receipt'],'continuation':continuation}
    transition(session,conv,pending,action,'completed',receipt)
    return {**result,'receipt':receipt,'events':events,'reply':reply or result['reply'],
            '_supervisor_reply':reply,'continuationFailed':continuation['status']=='failed'}
