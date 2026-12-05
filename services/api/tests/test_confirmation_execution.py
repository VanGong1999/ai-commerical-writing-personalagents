"""Durable decisions, actual Bot operations and provider-call pairing on SQLite."""
import asyncio
from copy import deepcopy
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine, select
from app import models as m
from app.seed import DEMO_USER
from app.agent_inbox import conversation_owner
from app.personal_agent.confirmations.contracts import prepare_confirmation
from app.personal_agent.confirmations.execution import execute_confirmation


@pytest.fixture
def database(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'approval.db'))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project=m.Project(user_id=DEMO_USER,title='审批实测',format='male_long',stage='S0_SETUP')
        bot=m.Bot(owner_user_id=DEMO_USER,name='例程同事',trust_level=1,tool_allowlist=['routine_create','write_memory'])
        conv=m.Conversation(user_id=DEMO_USER,project_id=project.id,bot_id=bot.id)
        session.add_all([project,bot,conv]);session.commit()
        yield engine,conv.id,bot.id
    engine.dispose()


def propose(database,tool='routine_create',args=None):
    engine,cid,bid=database
    with Session(engine) as session:
        conv=session.get(m.Conversation,cid)
        args=args if args is not None else {'name':'本项目检查','cron':'1h','prompt':'检查本项目'}
        selected=m.Message(conversation_id=cid,role='tool',bot_id=bid,content='等待确认',
            actions=[{'type':'confirm_pending','name':tool,'tool_call_id':'provider-original-id'}])
        paused=m.Message(conversation_id=cid,role='tool',bot_id=bid,content='同轮挂起',
            actions=[{'type':'paused_for_confirm','name':'read_memory','tool_call_id':'provider-paused-id'}])
        session.add_all([selected,paused]);session.commit()
        action=prepare_confirmation(session,conv,{'type':'confirm_required','tool':tool,'args':args,
            'tool_call_id':'provider-original-id','toolMessageId':selected.id,'paused_tool_call_ids':['provider-paused-id']},bot_id=bid)
        pending=m.Message(conversation_id=cid,role='assistant',bot_id=bid,content='请确认',actions=[action])
        session.add(pending);session.commit()
        return pending.id,selected.id,paused.id


def decide(database,mid,*,approve=True,edited_args=None):
    engine,cid,_=database
    async def run():
        with Session(engine) as session:
            async with conversation_owner(session,cid):
                return await execute_confirmation(session,session.get(m.Conversation,cid),
                    session.get(m.Message,mid),approve=approve,edited_args=edited_args)
    return asyncio.run(run())


def test_bot_extra_executes_once_and_cold_session_replays_exact_receipt(database):
    mid,tid,paused=propose(database)
    result=decide(database,mid)
    assert result['status']=='completed' and result['executed'] is True and result['replayed'] is False
    replay=decide(database,mid)
    assert replay['replayed'] and replay['receipt']==result['receipt']
    with Session(database[0]) as session:
        rows=list(session.exec(select(m.ScheduledTask)))
        assert len(rows)==1 and rows[0].bot_id==database[2]
        message=session.get(m.Message,mid)
        assert message.actions[0]['type']=='confirm_completed'
        assert session.get(m.Message,tid).actions[0]['tool_call_id']=='provider-original-id'
        assert session.get(m.Message,tid).actions[0]['detail']['routine_id']==rows[0].id
        # A single approval never executes its paused sibling calls.
        assert session.get(m.Message,paused).actions[0]['type']=='paused_for_confirm'
    with pytest.raises(HTTPException):decide(database,mid,edited_args={'prompt':'different retry'})


def test_revoked_card_is_durably_denied_without_side_effect(database):
    mid,tid,_=propose(database)
    with Session(database[0]) as session:
        bot=session.get(m.Bot,database[2]);bot.status='paused';session.add(bot);session.commit()
    with pytest.raises(HTTPException) as exc:decide(database,mid)
    assert exc.value.status_code==409
    with Session(database[0]) as session:
        assert list(session.exec(select(m.ScheduledTask)))==[]
        assert session.get(m.Message,mid).actions[0]['type']=='confirm_stale'
        assert session.get(m.Message,tid).actions[0]['detail']['error']=='confirmation_permission_changed'


def test_approval_is_not_success_when_actual_tool_declines_high_frequency(database):
    mid,_,_=propose(database,args={'name':'过频','cron':'5m','prompt':'检查'})
    result=decide(database,mid)
    assert result['approved'] and not result['executed'] and result['status']=='failed'
    assert decide(database,mid)['replayed']
    with Session(database[0]) as session:assert list(session.exec(select(m.ScheduledTask)))==[]


def test_rejection_is_terminal_and_cannot_later_become_approval(database):
    mid,_,_=propose(database)
    rejected=decide(database,mid,approve=False)
    assert rejected['status']=='rejected' and not rejected['executed']
    assert decide(database,mid,approve=False)['replayed']
    with pytest.raises(HTTPException):decide(database,mid)


def test_interrupted_claim_is_uncertain_and_never_reexecutes(database):
    mid,_,_=propose(database)
    with Session(database[0]) as session:
        pending=session.get(m.Message,mid);action=deepcopy(pending.actions[0])
        action.update(type='confirm_executing',receipt={'decision':True,'effectiveArgsHash':action['confirmation']['argsHash'],'attemptId':'lost-attempt'})
        pending.actions=[action];session.add(pending);session.commit()
    result=decide(database,mid)
    assert result['status']=='uncertain' and not result['executed']
    assert decide(database,mid)['replayed']
    with Session(database[0]) as session:assert list(session.exec(select(m.ScheduledTask)))==[]


def test_proposal_message_persists_contract_before_any_response(database):
    from app.routers.personal_agent import _append_message
    engine,cid,bid=database
    with Session(engine) as session:
        source=_append_message(session,cid,'tool','等待确认',bot_id=bid,actions=[{'type':'confirm_pending','name':'routine_create','tool_call_id':'provider-before-persist'}])
        msg=_append_message(session,cid,'assistant','请确认',bot_id=bid,actions=[{
            'type':'confirm_required','tool':'routine_create','args':{'name':'检查','cron':'1h','prompt':'核对'},
            'tool_call_id':'provider-before-persist','toolMessageId':source.id}])
        assert msg.actions[0]['confirmation']['actorId']==bid
        assert msg.actions[0]['tool_call_id']=='provider-before-persist'


def test_ambiguous_cards_require_original_message_id(database):
    from app.routers.personal_agent import _pending_approval
    first=propose(database)[0];second=propose(database)[0]
    with Session(database[0]) as session:
        conv=session.get(m.Conversation,database[1])
        with pytest.raises(HTTPException) as exc:_pending_approval(session,conv,None)
        assert exc.value.status_code==409
        assert _pending_approval(session,conv,first).id==first
        assert _pending_approval(session,conv,second).id==second


def test_bot_confirmation_pairs_exact_call_even_when_sibling_has_same_name(database):
    from app.personal_agent.confirmations.proposal import save_bot_confirmation
    engine,cid,bid=database
    with Session(engine) as session:
        bot=session.get(m.Bot,bid);conv=session.get(m.Conversation,cid)
        calls=[{'id':identity,'function':{'name':'routine_create','arguments':'{}'}}
               for identity in ('paused-first','actual-selected')]
        msg=save_bot_confirmation(session,conv,bot,calls,1,'routine_create',
            {'name':'检查','cron':'1h','prompt':'核对'},'请确认','trust_propose')
        assert msg.actions[0]['tool_call_id']=='actual-selected'
        assert msg.actions[0]['paused_tool_call_ids']==['paused-first']
        rows=list(session.exec(select(m.Message).where(m.Message.role=='tool')))
        actions={row.actions[0]['tool_call_id']:row.actions[0] for row in rows}
        assert actions['paused-first']['type']=='paused_for_confirm'
        assert actions['actual-selected']['type']=='confirm_pending'


def test_changed_memory_after_proposal_does_not_overwrite_author(database):
    _,cid,_=database
    with Session(database[0]) as session:pid=session.get(m.Conversation,cid).project_id
    mid,_,_=propose(database,'write_memory',{'project_id':pid,'name':'note','content':'待批准笔记'})
    from app.memory_service import cas_write_memory
    with Session(database[0]) as session:
        cas_write_memory(session,path=f'/memories/projects/{pid}/note.md',content='作者较新笔记',project_id=pid,actor='user')
        session.commit()
    with pytest.raises(HTTPException):decide(database,mid)
    with Session(database[0]) as session:
        assert session.get(m.MemoryFile,f'/memories/projects/{pid}/note.md').content=='作者较新笔记'


def test_completion_classifier_uses_actual_batch_and_delegation_receipt_names():
    from app.personal_agent.confirmations.execution import outcome
    assert outcome('start_studio_batch',{'taskGroupId':'actual-group','runIds':['actual-run']})=='completed'
    assert outcome('delegate_to_bot',{'target_bot_id':'role','target_conversation_id':'actual-conversation'})=='completed'
    assert outcome('start_studio_batch',{'hint':'请补参数'})=='uncertain'


def test_replay_without_repeating_edited_body_reads_known_effect_not_original_proposal(database):
    mid,_,_=propose(database)
    completed=decide(database,mid,edited_args={'prompt':'作者编辑后明确批准的内容'})
    assert completed['status']=='completed'
    replay=decide(database,mid)
    assert replay['replayed'] and replay['receipt']==completed['receipt']
    with Session(database[0]) as session:
        rows=list(session.exec(select(m.ScheduledTask)))
        assert len(rows)==1 and rows[0].prompt=='作者编辑后明确批准的内容'
    with pytest.raises(HTTPException):decide(database,mid,edited_args={'prompt':'另一个不同的编辑'})


def test_two_real_sessions_cannot_execute_the_same_approval_twice(database):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.agent_inbox import InboxBusy
    mid,_,_=propose(database)
    barrier=Barrier(2)
    def concurrent_decision():
        barrier.wait(timeout=10)
        try:return decide(database,mid)
        except InboxBusy:return {'status':'busy'}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:concurrent_decision(),range(2)))
    assert any(item.get('status')=='completed' for item in results)
    assert all(item.get('status') in {'completed','busy'} for item in results)
    with Session(database[0]) as session:
        assert len(list(session.exec(select(m.ScheduledTask))))==1
        assert session.get(m.Message,mid).actions[0]['type']=='confirm_completed'


@pytest.mark.parametrize('kind',['rejected','uncertain','stale'])
def test_terminal_receipt_and_provider_placeholder_commit_together(database,kind):
    from sqlalchemy import event
    mid,tid,_=propose(database)
    engine,cid,bid=database
    with Session(engine) as setup:
        if kind=='uncertain':
            card=setup.get(m.Message,mid);action=deepcopy(card.actions[0]);action['type']='confirm_executing'
            action['receipt']={'decision':True};card.actions=[action];setup.add(card)
        if kind=='stale':
            bot=setup.get(m.Bot,bid);bot.status='paused';setup.add(bot)
        setup.commit()
    split=[]
    async def run():
        with Session(engine) as session:
            def observe(committed):
                with Session(engine) as reader:
                    card=reader.get(m.Message,mid);placeholder=reader.get(m.Message,tid)
                    if card.actions[0]['type']=='confirm_'+kind and placeholder.actions[0]['type']=='confirm_pending':split.append(True)
            event.listen(session,'after_commit',observe)
            async with conversation_owner(session,cid):
                try:return await execute_confirmation(session,session.get(m.Conversation,cid),session.get(m.Message,mid),approve=kind!='rejected')
                except HTTPException:
                    if kind!='stale':raise
    asyncio.run(run())
    assert not split,'Another database reader observed a terminal receipt with the provider result still pending'
