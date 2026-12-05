"""Actual SQLite/current schemas and API/Gate identity; no substituted model/API."""
from copy import deepcopy
from datetime import timedelta
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine
from app import models as m
from app.seed import DEMO_USER
from app.personal_agent.catalog import _TOOL_INDEX
from app.personal_agent.confirmations.contracts import prepare_confirmation, verify_confirmation


@pytest.fixture
def pending(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'contracts.db'))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project = m.Project(user_id=DEMO_USER, title='审批作品', format='male_long', stage='S0_SETUP')
        bot = m.Bot(name='改稿同事', owner_user_id=DEMO_USER, trust_level=1, tool_allowlist=['save_artifact'])
        conv = m.Conversation(user_id=DEMO_USER, project_id=project.id, bot_id=bot.id)
        artifact = m.Artifact(project_id=project.id, type='manuscript', title='第一章', body_markdown='原稿', version=1)
        session.add_all([project, bot, conv, artifact]); session.commit()
        ids = {'bot':bot.id,'conversation':conv.id,'artifact':artifact.id,'project':project.id}
        tool_message=m.Message(conversation_id=conv.id,role='tool',bot_id=bot.id,actions=[{'type':'confirm_pending','name':'save_artifact','tool_call_id':'original-call'}])
        session.add(tool_message);session.commit()
        action = prepare_confirmation(session, conv, {'type':'confirm_required','tool':'save_artifact','tool_call_id':'original-call','toolMessageId':tool_message.id,
            'args':{'project_id':project.id,'artifact_id':artifact.id,'expectedVersion':1,'bodyMarkdown':'待批准新稿'}}, bot_id=bot.id)
        message = m.Message(conversation_id=conv.id, role='assistant', bot_id=bot.id, content='请核对新稿', actions=[action])
        session.add(message); session.commit(); ids['message']=message.id
    try: yield engine,ids
    finally: engine.dispose()


def verify(engine,ids,**extra):
    with Session(engine) as session:
        return verify_confirmation(session,session.get(m.Conversation,ids['conversation']),session.get(m.Message,ids['message']),**extra)


def test_contract_binds_identity_schema_policy_target_and_original_call(pending):
    engine,ids=pending
    with Session(engine) as session:
        action=session.get(m.Message,ids['message']).actions[0]
        assert action['tool_call_id']=='original-call'
        assert action['confirmation']['version']==1
        assert len(action['confirmation']['apiHash'])==64
    checked=verify(engine,ids)
    assert checked['tool']=='save_artifact' and checked['args']['expectedVersion']==1


def test_knowledge_report_self_dispatch_binds_actual_role_and_sources(pending):
    engine, ids = pending
    with Session(engine) as session:
        bot = session.get(m.Bot, ids['bot'])
        doc = m.KnowledgeDoc(user_id=DEMO_USER, title='授权资料', doc_type='text', storage_uri='inline:来源')
        session.add(doc)
        bot.tool_allowlist = ['kb_search','kb_read','artifact_create','gate_run','done_check']
        bot.execution = {'enabled':True,'projectId':ids['project'],'formats':['male_long'],'documentIds':[doc.id]}
        session.add(bot); session.commit()
        conv = session.get(m.Conversation, ids['conversation'])
        action = prepare_confirmation(session, conv, {'type':'confirm_required','tool':'run_agent',
            'args':{'project_id':conv.project_id,'agent_id':bot.id,'instruction':'核对已授权资料'},
            'knowledgeDispatch':True,'knowledgeSources':[],'editable':False}, bot_id=bot.id)
        message = m.Message(conversation_id=conv.id, role='assistant', bot_id=bot.id, actions=[action])
        session.add(message); session.commit()
        checked = verify_confirmation(session,conv,message)
        assert checked['contract']['kind'] == 'knowledge_self_dispatch'
        with pytest.raises(HTTPException):
            verify_confirmation(session,conv,message,edited_args={'instruction':'换个任务'})
        bot.execution = {**bot.execution,'documentIds':['no-longer-owned']}
        session.add(bot); session.commit()
        with pytest.raises(HTTPException):
            verify_confirmation(session,conv,message)


@pytest.mark.parametrize('change',[{'status':'paused'},{'tool_allowlist':['read_artifact']},{'trust_level':0}])
def test_current_bot_revocation_invalidates_old_approval(pending,change):
    engine,ids=pending
    with Session(engine) as session:
        bot=session.get(m.Bot,ids['bot'])
        for key,value in change.items():setattr(bot,key,value)
        session.add(bot);session.commit()
    with pytest.raises(HTTPException) as error:verify(engine,ids)
    assert error.value.status_code==409


def test_target_edit_and_conversation_switch_invalidate_snapshot(pending):
    engine,ids=pending
    with Session(engine) as session:
        artifact=session.get(m.Artifact,ids['artifact']);artifact.version=2;artifact.body_markdown='较新作者稿'
        session.add(artifact);session.commit()
    with pytest.raises(HTTPException):verify(engine,ids)
    with Session(engine) as session:
        conv=session.get(m.Conversation,ids['conversation']);conv.project_id=None
        session.add(conv);session.commit()
    with pytest.raises(HTTPException):verify(engine,ids)


def test_schema_change_and_legacy_missing_contract_cannot_be_approved(pending):
    engine,ids=pending
    schema=_TOOL_INDEX['save_artifact']['function']['parameters'];saved=deepcopy(schema)
    try:
        schema['description']='changed current tool contract'
        with pytest.raises(HTTPException):verify(engine,ids)
    finally:schema.clear();schema.update(saved)
    with Session(engine) as session:
        message=session.get(m.Message,ids['message']);action=dict(message.actions[0]);action.pop('confirmation')
        message.actions=[action];session.add(message);session.commit()
    with pytest.raises(HTTPException):verify(engine,ids)


def test_edits_must_keep_bound_target_and_validate_actual_schema(pending):
    engine,ids=pending
    assert verify(engine,ids,edited_args={'bodyMarkdown':'作者明确调整的新稿'})['args']['bodyMarkdown']=='作者明确调整的新稿'
    for edit in ({'artifact_id':'another'},{'project_id':'other'},{'expectedVersion':2},{'unknown_parameter':True}):
        with pytest.raises(HTTPException):verify(engine,ids,edited_args=edit)


def test_contract_expiry_is_not_silence_as_consent(pending):
    engine,ids=pending
    with Session(engine) as session:
        message=session.get(m.Message,ids['message']);action=deepcopy(message.actions[0]);action['confirmation']['expiresAt']=(m.utcnow()-timedelta(seconds=1)).isoformat()
        message.actions=[action];session.add(message);session.commit()
    with pytest.raises(HTTPException):verify(engine,ids)
