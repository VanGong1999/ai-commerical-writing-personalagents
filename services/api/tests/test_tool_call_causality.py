"""Distinct accepted provider batches may reuse IDs; effects and reads stay local."""
import asyncio
import json
import pytest
from fastapi import HTTPException
from sqlmodel import Session,select
from app import models as m
from app.agent_inbox import conversation_owner
from app.personal_agent.confirmations.proposal import save_bot_confirmation
from app.personal_agent.confirmations.execution import execute_confirmation
from app.personal_agent.confirmations.contracts import verify_confirmation
from test_confirmation_execution import database
from test_personal_read_progress import pair,page,observe


def create_cards(database,raw_name="routine_create"):
    engine,cid,bid=database
    with Session(engine) as session:
        conv=session.get(m.Conversation,cid);bot=session.get(m.Bot,bid)
        cards=[]
        for name in ['first request','second request']:
            args={'name':name,'cron':'1h','prompt':'核对当前项目'}
            raw_args=args if raw_name=='routine_create' else {'name':'routine_create','args':args}
            call={'id':'reused-provider-id','type':'function','function':{'name':raw_name,'arguments':json.dumps(raw_args)}}
            session.add(m.Message(conversation_id=cid,role='assistant',bot_id=bid,tool_calls=[call]));session.commit()
            card=save_bot_confirmation(session,conv,bot,[call],0,'routine_create',args,'请确认','propose')
            tool=session.exec(select(m.Message).where(m.Message.conversation_id==cid,m.Message.role=='tool').order_by(m.Message.created_at.desc())).first()
            cards.append((card.id,tool.id))
        return cards


@pytest.mark.parametrize('approve',[True,False])
def test_old_card_only_updates_its_original_provider_result(database,approve):
    engine,cid,_=database
    (old,old_tool),(new,new_tool)=create_cards(database)
    async def run():
        with Session(engine) as session:
            async with conversation_owner(session,cid):
                return await execute_confirmation(session,session.get(m.Conversation,cid),session.get(m.Message,old),approve=approve)
    result=asyncio.run(run());assert result['status']==('completed' if approve else 'rejected')
    with Session(engine) as session:
        assert session.get(m.Message,old_tool).actions[0]['type']=='tool_result'
        assert session.get(m.Message,new_tool).actions[0]['type']=='confirm_pending'
        assert session.get(m.Message,new).actions[0]['type']=='confirm_required'
        assert len(list(session.exec(select(m.ScheduledTask))))==int(approve)


def test_proposal_records_its_exact_tool_message_and_rejects_rebinding(database):
    engine,cid,_=database
    (mid,tid),(_,other_tool)=create_cards(database)
    with Session(engine) as session:
        card=session.get(m.Message,mid);action=dict(card.actions[0])
        assert action['confirmation']['toolMessageId']==tid
        action['toolMessageId']=other_tool;card.actions=[action];session.add(card);session.commit()
        with pytest.raises(HTTPException):verify_confirmation(session,session.get(m.Conversation,cid),card)


def test_deleted_original_tool_message_denies_before_any_effect(database):
    engine,cid,_=database
    (mid,tid),(_,other_tool)=create_cards(database)
    with Session(engine) as session:
        session.delete(session.get(m.Message,tid));session.commit()
    async def run():
        with Session(engine) as session:
            async with conversation_owner(session,cid):
                with pytest.raises(HTTPException):
                    await execute_confirmation(session,session.get(m.Conversation,cid),session.get(m.Message,mid),approve=True)
    asyncio.run(run())
    with Session(engine) as session:
        assert list(session.exec(select(m.ScheduledTask)))==[]
        assert session.get(m.Message,other_tool).actions[0]['type']=='confirm_pending'


def test_reused_ids_across_complete_rounds_keep_valid_history_and_read_coverage():
    from app.personal_agent.history import _sanitize_history
    from app.personal_read_reuse import causal_results,reuse_tool_result
    from app.personal_read_pages import encoded
    history=pair('reused',page())+pair('reused',page(1200,2400))
    assert len(causal_results(history))==2
    clean=_sanitize_history(history)
    assert not any(row.get('failedRead') for row in clean)
    assert len(causal_results(clean))==2
    assert observe(page(),clean)['newUnits']==0
    _,detail=reuse_tool_result('read',{},encoded(page()),page(),clean)
    assert not detail.get('content')


def test_shared_pairing_vectors_keep_batch_identity():
    from pathlib import Path
    from app.tool_call_causality import paired_calls
    path=Path(__file__).resolve().parents[3]/'scripts/checks/fixtures/tool-call-causality.json'
    for case in json.loads(path.read_text()):
        assert [list(pair) for pair in paired_calls(case['messages'])]==case['pairs'],case['name']


def test_reused_body_reference_identifies_the_exact_literal_body():
    from app.personal_read_reuse import reuse_tool_result,verify_visible_references
    from app.personal_read_pages import encoded
    history=pair('reused',page())+pair('reused',{'tool':'list_projects','projects':[]})
    # The different tool declaration is legitimate; it must not erase the read.
    text,result=reuse_tool_result('read',{},encoded(page()),page(),history)
    ref=result['reusedRanges'][0]
    assert len(ref['previousBodyHash'])==64
    valid=history+pair('check',result)
    assert not json.loads(verify_visible_references(valid)[-1]['content']).get('needsReread')
    bad={**result,'reusedRanges':[{**ref,'previousBodyHash':'0'*64}]}
    invalid=history+pair('check',bad)
    assert json.loads(verify_visible_references(invalid)[-1]['content'])['needsReread']


def test_legacy_reference_without_body_identity_cannot_guess_a_reused_id():
    from app.personal_read_reuse import verify_visible_references
    result={key:value for key,value in page().items() if key!='content'}
    result.update(reuseVersion=1,repeated=True,reusedRanges=[{'offset':0,'endCharOffset':1200,'previousToolCallId':'reused'}])
    history=pair('reused',page())+pair('reused',{'tool':'list_projects','projects':[]})+pair('check',result)
    assert json.loads(verify_visible_references(history)[-1]['content'])['needsReread']


def test_unbound_legacy_rejection_never_guesses_a_result_and_is_visible_in_history(database):
    from app.personal_agent.history import _load_history
    engine,cid,bid=database
    (_,first_tool),(_,second_tool)=create_cards(database)
    with Session(engine) as session:
        legacy=m.Message(conversation_id=cid,role='assistant',bot_id=bid,content='旧提案，是否执行？',actions=[
            {'type':'confirm_required','tool':'routine_create','args':{},'tool_call_id':'reused-provider-id'}])
        session.add(legacy);session.commit();mid=legacy.id
    async def run():
        with Session(engine) as session:
            async with conversation_owner(session,cid):
                return await execute_confirmation(session,session.get(m.Conversation,cid),session.get(m.Message,mid),approve=False)
    assert asyncio.run(run())['status']=='rejected'
    with Session(engine) as session:
        assert all(session.get(m.Message,identity).actions[0]['type']=='confirm_pending' for identity in [first_tool,second_tool])
        history=_load_history(session,cid)
        recorded=next(row for row in history if getattr(row,'message_id',None)==mid)
        assert 'rejected' in recorded['content'] and recorded.note['approvalDecisions'][0]['executed'] is False


@pytest.mark.parametrize('change',['actor','name','completed','paused'])
def test_stale_source_does_not_overwrite_a_changed_or_completed_result(database,change):
    from copy import deepcopy
    engine,cid,bid=database
    (mid,tid),_=create_cards(database)
    with Session(engine) as session:
        source=session.get(m.Message,tid)
        if change=='actor':
            other=m.Bot(owner_user_id=session.get(m.Conversation,cid).user_id,name='其它同事')
            session.add(other);source.bot_id=other.id
        else:
            action=deepcopy(source.actions[0])
            if change=='name':action['name']='write_memory'
            if change=='completed':action.update(type='tool_result',detail={'routine_id':'already-recorded'})
            if change=='paused':action['type']='paused_for_confirm'
            source.actions=[action]
        source.content='应保留的当前工具记录';session.add(source);session.commit()
        original=(source.content,deepcopy(source.actions))
    async def run():
        with Session(engine) as session:
            async with conversation_owner(session,cid):
                with pytest.raises(HTTPException):
                    await execute_confirmation(session,session.get(m.Conversation,cid),session.get(m.Message,mid),approve=True)
    asyncio.run(run())
    with Session(engine) as session:
        source=session.get(m.Message,tid)
        assert (source.content,source.actions)==original
        assert list(session.exec(select(m.ScheduledTask)))==[]


@pytest.mark.parametrize('before,after',[('routine_create','invoke_tool'),('invoke_tool','tool_invoke'),('tool_invoke','routine_create')])
def test_raw_wrapper_spelling_cannot_change_after_proposal(database,before,after):
    from copy import deepcopy
    engine,cid,_=database
    (mid,tid),_=create_cards(database,raw_name=before)
    with Session(engine) as session:
        card=session.get(m.Message,mid)
        verify_confirmation(session,session.get(m.Conversation,cid),card)
        source=session.get(m.Message,tid);changed=deepcopy(source.actions[0]);changed['name']=after
        source.actions=[changed];session.add(source);session.commit();original=(source.content,deepcopy(source.actions))
    async def run():
        with Session(engine) as session:
            async with conversation_owner(session,cid):
                with pytest.raises(HTTPException):
                    await execute_confirmation(session,session.get(m.Conversation,cid),session.get(m.Message,mid),approve=True)
    asyncio.run(run())
    with Session(engine) as session:
        assert list(session.exec(select(m.ScheduledTask)))==[]
        source=session.get(m.Message,tid);assert (source.content,source.actions)==original


@pytest.mark.parametrize('left,right',[('A','B'),(None,'B'),('A',None)])
def test_stored_history_never_attributes_another_actor_receipt(database,left,right):
    from app.personal_agent.history import _load_history
    engine,cid,bid=database
    with Session(engine) as session:
        other=m.Bot(owner_user_id=session.get(m.Conversation,cid).user_id,name='另一位同事')
        session.add(other);session.commit()
        actors={'A':bid,'B':other.id,None:None}
        session.add(m.Message(conversation_id=cid,role='assistant',bot_id=actors[left],tool_calls=[
            {'id':'same','function':{'name':'list_projects','arguments':'{}'}}]));session.commit()
        session.add(m.Message(conversation_id=cid,role='tool',bot_id=actors[right],content='OTHER_ACTOR_PRIVATE_RESULT',actions=[
            {'type':'tool_result','name':'list_projects','tool_call_id':'same'}]));session.commit()
        history=_load_history(session,cid)
        assert not any(row.get('role')=='tool' for row in history)
        assert not any('OTHER_ACTOR_PRIVATE_RESULT' in row.get('content','') for row in history)
        assert any('未配对工具记录' in row.get('content','') for row in history)


@pytest.mark.parametrize('second',['plain text','{}','{"status":"failed"}'])
def test_legacy_reference_counts_protocol_pairs_even_without_decoded_evidence(second):
    from app.personal_read_reuse import verify_visible_references
    old=page();summary={key:value for key,value in old.items() if key!='content'}
    summary.update(reuseVersion=1,repeated=True,reusedRanges=[{'offset':0,'endCharOffset':1200,'previousToolCallId':'same'}])
    other=[{'role':'assistant','tool_calls':[{'id':'same','function':{'name':'list_projects','arguments':'{}'}}]},
        {'role':'tool','tool_call_id':'same','content':second}]
    history=pair('same',old)+other+pair('summary',summary)
    assert json.loads(verify_visible_references(history)[-1]['content'])['needsReread']


@pytest.mark.parametrize('qualifier',[None,'','short','0'*64])
def test_malformed_or_wrong_body_hash_cannot_leave_successful_claim_visible(qualifier):
    from app.personal_read_reuse import verify_visible_references
    summary={key:value for key,value in page().items() if key!='content'}
    summary.update(reuseVersion=1,repeated=True,complete=True,reusedRanges=[
        {'offset':0,'endCharOffset':1200,'previousToolCallId':'missing','previousBodyHash':qualifier}])
    result=verify_visible_references(pair('summary',summary))
    data=json.loads(result[-1]['content'])
    assert data['needsReread'] and data['repeated'] is False and data['complete'] is False
    assert len(result[-1]['content'].encode())<=6000
