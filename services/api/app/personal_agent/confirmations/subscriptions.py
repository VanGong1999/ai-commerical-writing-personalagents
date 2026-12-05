"""Subscriptions carry routing identity, never enduring permission to dispatch."""
from fastapi import HTTPException
from sqlalchemy import update
from ...models import Conversation
from ...bot_registry import CHIEF_BOT_ID
from ...trust_policy import requires_confirm
from .contracts import _validated_call
from .targets import admit_mutation_targets


def admit_subscription(session,conversation_id,run,message,*,continuation=False):
    conv=session.get(Conversation,conversation_id,populate_existing=True)
    if not conv or conv.kind=='group':return False,None
    session.execute(update(Conversation).where(Conversation.id==conv.id).values(id=conv.id))
    name='run_agent' if continuation else 'steer_agent'
    pointer=' 上一版产物：'+'; '.join(f'/projects/{run.project_id}/artifacts/{a}' for a in (run.output_artifact_ids or [])[:3]) if run.output_artifact_ids else ''
    args=({'project_id':run.project_id,'agent_id':run.agent_id,'instruction':message+pointer,'parent_run_id':run.id}
          if continuation else {'run_id':run.id,'message':message})
    try:
        actor,name,args,_=_validated_call(session,conv,conv.bot_id or CHIEF_BOT_ID,name,args)
        # The prior run must also be owned and inside the current Agent scope.
        admit_mutation_targets(session,conv,'steer_agent',{'run_id':run.id},actor=actor)
        admit_mutation_targets(session,conv,name,args,actor=actor)
    except HTTPException:return False,None
    need,_=requires_confirm(tool_name=name,trust_level=actor.trust_level,args=args,restate_before_act=actor.restate_before_act)
    return not need,{'tool':name,'args':args,'actorId':actor.id} if need else None


async def present_subscription_requests(session,conv,events,emit):
    requests=[ev.payload['requestedDispatch'] for ev in events if isinstance(ev.payload.get('requestedDispatch'),dict)]
    if not requests:return None
    from ...routers.personal_agent import _append_message
    from .targets import snapshots
    replies=[]
    for request in requests:
        try:
            actor,name,args,_=_validated_call(session,conv,request['actorId'],request['tool'],request['args'])
            snapshots(session,conv,name,args,actor=actor)
            text='请确认订阅任务的追加指令或继续执行。'
            pending=_append_message(session,conv.id,'assistant',text,bot_id=actor.id,
                actions=[{'type':'confirm_required','tool':name,'args':args}],final_reply=True)
            await emit('confirm',{'messageId':pending.id,'actions':pending.actions,'message':text,'botId':actor.id})
            replies.append(text)
        except HTTPException:
            text='订阅任务的当前授权或目标已变化，未继续执行，请核对后重新发起。'
            _append_message(session,conv.id,'assistant',text,final_reply=True)
            await emit('error',{'message':text,'code':'subscription_permission_changed'})
            replies.append(text)
    return '\n'.join(replies)
