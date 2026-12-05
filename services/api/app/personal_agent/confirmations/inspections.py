"""Filter current inspection scope before loading or serializing task details."""
from fastapi import HTTPException
from sqlmodel import select
from ...models import AsyncTaskGroup
from .control import inspection_actor
from .targets import snapshots


def may_inspect(session,conv,*,run_id=None,group_id=None):
    actor=inspection_actor(session,conv)
    args={'run_id':run_id} if run_id else {'task_group_id':group_id}
    try:snapshots(session,conv,'check_async_task',args,actor=actor,validate_versions=False)
    except HTTPException:return False
    return True


def scoped_groups(session,conv,conversation_id,limit=20):
    from ...task_daemon import serialize_group
    query=select(AsyncTaskGroup.id).where(AsyncTaskGroup.user_id==conv.user_id)
    if conversation_id:query=query.where(AsyncTaskGroup.conversation_id==conversation_id)
    result=[]
    for identity in session.exec(query.order_by(AsyncTaskGroup.created_at.desc())):
        if not may_inspect(session,conv,group_id=identity):continue
        result.append(serialize_group(session,session.get(AsyncTaskGroup,identity)))
        if len(result)>=limit:break
    return result
