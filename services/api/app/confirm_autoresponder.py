"""Execute only current proposal-time user choices for unattended approval."""
from __future__ import annotations
import asyncio
import logging
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy import and_,or_
from sqlmodel import Session,select
from .db import engine
from .models import Conversation,Message,utcnow
from .settings import get_settings
from .personal_agent.confirmations.contracts import verify_confirmation
from .personal_agent.confirmations.automatic import automatic_due

logger=logging.getLogger('confirm-autoresponder')
_tasks=[]
_inflight={}


def _candidate_rows(session,now,*,after=None,limit=100):
    query=select(Message).where(Message.created_at>now-timedelta(days=2),
        Message.actions[0]['type'].as_string()=='confirm_required',
        Message.actions[0]['confirmation']['decisionMode'].as_string().in_(['timeout','veto']))
    if after:
        query=query.where(or_(Message.created_at>after[0],and_(Message.created_at==after[0],Message.id>after[1])))
    return list(session.exec(query.order_by(Message.created_at,Message.id).limit(limit)))


def due_confirmations(session,now,*,rows=None):
    due=[]
    for pending in _candidate_rows(session,now) if rows is None else rows:
        conv=session.get(Conversation,pending.conversation_id,populate_existing=True)
        if conv is None:continue
        try:
            checked=verify_confirmation(session,conv,pending)
            if automatic_due(session,conv,checked,now):due.append((conv.id,pending.id))
        except HTTPException:
            # Revoked, expired, stale or unavailable runtime: never auto-approve.
            continue
    return due


async def _respond(cid,mid):
    from .routers.personal_agent import respond_conversation_impl
    try:
        with Session(engine) as session:
            conv=session.get(Conversation,cid)
            if conv:
                await respond_conversation_impl(session,conv,approve=True,message_id=mid,automatic=True)
    except HTTPException:
        logger.info('automatic approval no longer authorized')
    except Exception:
        logger.exception('automatic approval failed')


async def _loop():
    cursor=None
    while True:
        await asyncio.sleep(20)
        if not get_settings().personal_agent_auto_respond:continue
        try:
            with Session(engine) as session:
                now=utcnow()
                rows=_candidate_rows(session,now,after=cursor)
                cursor=(rows[-1].created_at,rows[-1].id) if rows else None
                due=due_confirmations(session,now,rows=rows)
            for cid,mid in due:
                if mid in _inflight or len(_inflight)>=8:continue
                task=asyncio.create_task(_respond(cid,mid))
                _inflight[mid]=task
                task.add_done_callback(lambda done,key=mid:_inflight.pop(key,None))
        except Exception:
            logger.exception('approval scan failed')


def start_confirm_autoresponder():
    if not _tasks:_tasks.append(asyncio.create_task(_loop()))


async def stop_confirm_autoresponder():
    tasks=[*_tasks,*_inflight.values()]
    for task in tasks:task.cancel()
    await asyncio.gather(*tasks,return_exceptions=True)
    _tasks.clear();_inflight.clear()
