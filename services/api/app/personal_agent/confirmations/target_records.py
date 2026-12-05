"""Metadata reads and ownership checks shared by approval target selectors."""
from fastapi import HTTPException
from sqlmodel import select
from ... import models as m
import hashlib

BOT_FIELDS=('id','owner_user_id','name','aliases','persona','tone','duties','never_do','status','is_system',
    'role_kind','trust_level','tool_allowlist','allowed_agent_ids','delegate_only','restate_before_act',
    'execution','veto_window_min','model_profile','weekly_token_budget','notify_policy')


def bot_values(bot):
    return {key:getattr(bot,key) for key in BOT_FIELDS}


def stale():
    raise HTTPException(409,detail={'code':'confirmation_target_changed','message':'审批目标、版本或来源已变化，请核对当前内容后重新发起。'})


def record(session,model,identity,fields):
    table=model.__table__
    columns=[table.c[key] for key in fields]
    row=session.execute(select(*columns).where(table.c[list(table.primary_key.columns.keys())[0]]==identity)).mappings().first()
    return dict(row) if row is not None else None


def owned_project(session,conv,identity):
    row=record(session,m.Project,identity,('id','user_id','format','stage','deleted_at'))
    if not row or row['user_id']!=conv.user_id or row['deleted_at'] is not None:stale()
    return row


def document(session,conv,identity):
    row=record(session,m.KnowledgeDoc,identity,('id','user_id','hash','status'))
    if not row or row['user_id']!=conv.user_id:stale()
    source=record(session,m.KnowledgeDoc,identity,('storage_uri',))['storage_uri']
    return {**row,'storageIdentityHash':hashlib.sha256(str(source).encode()).hexdigest()}


def owned_run(session,conv,identity):
    row=record(session,m.AgentRun,identity,('id','project_id','conversation_id','agent_id','status','lease_version','attempt','control_signal','task_group_id'))
    if not row:stale()
    if row['project_id']:owned_project(session,conv,row['project_id'])
    else:
        mailbox=record(session,m.Conversation,row['conversation_id'],('id','user_id'))
        if not mailbox or mailbox['user_id']!=conv.user_id:stale()
    session.get(m.AgentRun,identity,populate_existing=True)
    return row
