"""Actual dispatch and SQLite side effects; no provider response substitutions."""
import asyncio
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine, select
from app.models import Project, Bot, Conversation, ScheduledTask, MemoryFile
from app.seed import DEMO_USER
from app.agent_inbox import conversation_owner
from app.personal_agent.confirmations.dispatch import dispatch_tool


@pytest.fixture
def scope(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'dispatch.db'))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project = Project(user_id=DEMO_USER, title='执行边界', format='male_long', stage='S0_SETUP')
        bot = Bot(name='受限同事', owner_user_id=DEMO_USER, trust_level=2, tool_allowlist=['read_memory'])
        conv = Conversation(user_id=DEMO_USER, project_id=project.id, bot_id=bot.id)
        session.add_all([project, bot, conv]); session.commit()
        yield session, conv, bot
    engine.dispose()


def invoke(scope, name, args):
    session, conv, bot = scope
    async def execute():
        async with conversation_owner(session, conv.id):
            return await dispatch_tool(session, conv, name, args, bot_id=bot.id)
    return asyncio.run(execute())


@pytest.mark.parametrize('wrapper', [None, 'invoke_tool', 'tool_invoke'])
def test_direct_and_compatibility_calls_recheck_current_allowlist(scope, wrapper):
    session, conv, _ = scope
    args = {'project_id':conv.project_id, 'name':'draft', 'content':'不应写入'}
    with pytest.raises(HTTPException) as exc:
        invoke(scope, wrapper or 'write_memory', {'name':'write_memory','args':args} if wrapper else args)
    assert exc.value.status_code == 409
    assert list(session.exec(select(MemoryFile))) == []


def test_discovery_cannot_reintroduce_revoked_tools(scope):
    _, detail = invoke(scope, 'tool_search', {'query':'memory'})
    found = {item['name'] for item in detail['tools']}
    assert 'read_memory' in found
    assert 'write_memory' not in found
    assert set(detail['load']) <= found


def test_actual_bot_extra_dispatch_and_current_revocation(scope):
    session, conv, bot = scope
    bot.tool_allowlist = ['routine_create']; session.add(bot); session.commit()
    _, detail = invoke(scope, 'routine_create', {'name':'核对进展','cron':'1h','prompt':'只检查本项目'})
    row = session.get(ScheduledTask, detail['routine_id'])
    assert row.bot_id == bot.id and row.payload_template['project_id'] == conv.project_id
    bot.status = 'paused'; session.add(bot); session.commit()
    with pytest.raises(HTTPException):
        invoke(scope, 'routine_create', {'name':'第二份','cron':'1h','prompt':'不可运行'})
    assert len(list(session.exec(select(ScheduledTask)))) == 1


def test_readonly_scratchpad_cannot_use_a_read_tool_name_to_persist_writes(scope):
    session,conv,bot=scope
    bot.tool_allowlist=['scratchpad'];bot.trust_level=0;session.add(bot);session.commit()
    invoke(scope,'scratchpad',{'op':'get'})
    with pytest.raises(HTTPException):invoke(scope,'scratchpad',{'op':'set','key':'hidden','value':'未授权写入'})
    session.refresh(conv)
    assert conv.scratchpad=={}


@pytest.mark.parametrize('wrapper',[None,'invoke_tool','tool_invoke'])
def test_virtual_role_defaults_to_its_actual_self_before_permission_check(scope,wrapper):
    from app.agent_colleagues import load_catalog_by_id
    from app.personal_agent.confirmations.contracts import _validated_call
    session,conv,_=scope
    identity=next(iter(load_catalog_by_id()))
    args={'project_id':conv.project_id,'instruction':'核对本岗位的工作'}
    actor,name,resolved,_=_validated_call(session,conv,identity,wrapper or 'run_agent',
        {'name':'run_agent','args':args} if wrapper else args)
    assert actor.id==identity and name=='run_agent' and resolved['agent_id']==identity
    with pytest.raises(HTTPException):
        _validated_call(session,conv,identity,'run_agent',{**args,'agent_id':'not-the-current-role'})


def test_normal_turn_prescan_and_dispatch_share_native_default_and_alias_resolution(scope):
    from app.agent_colleagues import load_catalog_by_id,virtual_bot_from_agent
    from app.personal_agent.confirmations.normalization import normalize_target
    role=next(iter(load_catalog_by_id().values()));actor=virtual_bot_from_agent(role)
    name,args=normalize_target(actor,'invoke_tool',{'name':'run_agent','args':{'instruction':'本岗位工作'}})
    assert name=='run_agent' and args['agent_id']==role['id']
    assert normalize_target(actor,'run_agent',{'agent_id':'agent:'+role['id']})[1]['agent_id']==role['id']


def test_inferred_agent_is_materialized_before_approval_so_text_edits_cannot_retarget(scope):
    from app.routers.personal_agent import _detect_agent
    from app.personal_agent.confirmations.contracts import _validated_call
    session,conv,bot=scope
    bot.tool_allowlist=['run_agent'];session.add(bot);session.commit()
    instruction='请生成正文'
    actual=_detect_agent(instruction)
    assert actual
    _,_,args,_=_validated_call(session,conv,bot.id,'run_agent',{'project_id':conv.project_id,'instruction':instruction})
    assert args['agent_id']==actual[0]
