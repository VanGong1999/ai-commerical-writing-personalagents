import json
import pytest
from app.personal_budget_delivery import build_handoff, bound_handoff, BudgetDeliveryMessage
from app.routers import personal_agent as pa


def pair(call,start=0,end=3):
    page={'tool':'read_memory','path':'/memories/projects/p/bible/a.md','contentHash':'a'*64,
          'coverage':'exact_character_page','offsetUnit':'unicode_codepoint','charOffset':start,'endCharOffset':end,'content':'中😀文'}
    return [{'role':'assistant','tool_calls':[{'id':call,'function':{'name':'read_memory','arguments':'{}'}}]},
            {'role':'tool','tool_call_id':call,'content':json.dumps(page,ensure_ascii=False)}]


def test_handoff_uses_only_literal_paired_receipts_and_keeps_proving_ids():
    messages=pair('r0')+pair('r1',3,6)
    result=build_handoff(messages,conversation_id='c',reason='turn_budget',phase='limit_reached',turn=2,max_turns=2)
    assert result['complete'] is False
    assert result['coverage']['uncovered']=='unknown'
    assert [(s['toolCallId'],s['ranges']) for s in result['coverage']['sources']]==[('r0',[[0,3]]),('r1',[[3,6]])]
    assert '中😀文' not in json.dumps(result,ensure_ascii=False)
    assert len(json.dumps(result,ensure_ascii=False).encode())<=8192
    assert not build_handoff([{'role':'user','content':messages[1]['content']}],conversation_id='c',reason='context_budget',phase='limit_reached')['coverage']['sources']


def test_duplicate_or_failed_receipts_cannot_create_budget_coverage():
    history=pair('same');history.append(dict(history[-1]))
    assert build_handoff(history,conversation_id='c',reason='context_budget',phase='limit_reached')['coverage']['sources']==[]
    failed=pair('failed');packet=json.loads(failed[-1]['content']);packet['ok']=False;failed[-1]['content']=json.dumps(packet)
    assert build_handoff(failed,conversation_id='c',reason='context_budget',phase='limit_reached')['coverage']['sources']==[]


def test_final_envelope_fields_are_counted_in_utf8_handoff_cap():
    value=build_handoff([],conversation_id='c',reason='turn_budget',phase='limit_reached',
        artifacts=[{'id':str(i)+'中'*100,'version':1,'type':'other'} for i in range(32)])
    fitted=bound_handoff({**value,'event':'budget_handoff','bot_id':'b'*200,'turnId':'t'*200})
    assert len(json.dumps(fitted,ensure_ascii=False,separators=(',',':')).encode())<=8192


def test_optional_budget_hint_is_a_platform_message_and_never_evicts_user_text():
    messages=[{'role':'system','content':'platform'},{'role':'user','content':'exact actual user quote'}]
    large={'model':'test','inputTokens':20000,'outputTokens':1000}
    prepared=pa._budget_personal_request(messages,[],budget=large,remaining_turns=2)
    assert any(isinstance(m,BudgetDeliveryMessage) for m in prepared)
    assert prepared[-1] is messages[-1]
    assert getattr(prepared,'budget_delivery_hint')=='included'
    from app.llm_service import get_gateway,_chat_messages
    base=get_gateway().estimate_chat_request_tokens(_chat_messages(messages),resolved_model='test',url='',temperature=.2,max_tokens=1000,tools=[],tool_choice='auto',extra_body=None)
    tiny=pa._budget_personal_request(messages,[],budget={'model':'test','inputTokens':base,'outputTokens':1000},remaining_turns=2)
    assert not any(isinstance(m,BudgetDeliveryMessage) for m in tiny)
    assert getattr(tiny,'budget_delivery_hint')=='omitted_budget'
    assert tiny[-1] is messages[-1]


@pytest.mark.asyncio
@pytest.mark.parametrize('path',['chief','bot'])
@pytest.mark.parametrize('mode',['turn','context','upstream','revoked'])
async def test_both_supervisors_persist_incomplete_handoff_on_budget_boundary(monkeypatch,path,mode):
    from types import SimpleNamespace
    from sqlalchemy.pool import StaticPool
    from sqlmodel import SQLModel,Session,create_engine,select
    from app import bot_runtime,bot_registry
    from app.models import Conversation,Bot,RunStep,Project
    from app.settings import Settings
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    settings=Settings(personal_agent_max_turns=1)
    events=[];requests=[]
    async def chat(*args,**kwargs):
        requests.append(args[0])
        if mode=='upstream':
            from llm_gateway.client import ContextWindowError
            raise ContextWindowError('provider context rejection')
        return SimpleNamespace(content='',tool_calls=[{'id':'plan','function':{'name':'plan','arguments':'{"goal":"仅计划","steps":[{"stage":"核对","agents":[]}]}'}}],raw={'choices':[{'finish_reason':'tool_calls'}]},model='offline-protocol')
    async def emit(event,data):
        events.append((event,data))
        if mode=='revoked' and event=='budget_handoff' and data['phase']=='warning':
            from datetime import datetime,timezone
            project.deleted_at=datetime.now(timezone.utc);session.add(project);session.commit()
    monkeypatch.setattr(pa,'chat_completion',chat);monkeypatch.setattr(bot_runtime,'chat_completion',chat)
    monkeypatch.setattr(pa,'get_settings',lambda:settings);monkeypatch.setattr(bot_runtime,'get_settings',lambda:settings)
    monkeypatch.setattr(pa,'MAX_TURNS',1);monkeypatch.setattr(bot_runtime,'MAX_TURNS',1)
    monkeypatch.setattr(bot_registry,'seed_system_bots',lambda *args:[])
    monkeypatch.setattr(bot_registry,'get_bot',lambda *args:None)
    monkeypatch.setattr(pa,'_core_facts_block',lambda *args:'')
    monkeypatch.setattr(pa,'_tools_for_loaded',lambda *args:[])
    monkeypatch.setattr(bot_runtime,'build_bot_system_prompt',lambda *args:('system',[]))
    monkeypatch.setattr(bot_runtime,'tools_for_bot',lambda *args:[])
    if mode=='context':
        def refuse(*args,**kwargs):
            error=pa.ContextBudgetExceeded('预算不足');error.visible_messages=pair('read');raise error
        monkeypatch.setattr(pa,'_budget_personal_request',refuse)
    with Session(engine) as session:
        project=Project(user_id=settings.demo_user_id,title='test',format='manju',stage='S0_SETUP')
        if mode=='revoked':session.add(project);session.commit()
        conv=Conversation(user_id=settings.demo_user_id,source='assistant',project_id=project.id if mode=='revoked' else None)
        session.add(conv);session.commit()
        if path=='chief':await pa._run_supervisor_impl(session,conv,emit)
        else:await bot_runtime._run_bot_turn_impl(session,conv,Bot(id='test',name='test'),emit,skip_inbox=True)
        saved=session.exec(select(RunStep).where(RunStep.kind=='budget_handoff')).all()
        assert any(row.payload['phase']=='limit_reached' and row.payload['complete'] is False for row in saved)
    live=[data for name,data in events if name=='budget_handoff']
    assert live
    assert live==[row.payload for row in saved]
    assert all(len(json.dumps(data).encode())<=8192 for data in live)
    if mode in {'context','revoked'}:
        assert not requests
        if mode=='revoked':
            assert saved[-1].payload['sourceUnavailable'] is True
            assert any(name=='error' and data.get('code')=='context_source_unavailable' for name,data in events)
    elif mode=='upstream':
        assert len(requests)==1
        assert any(name=='error' and data.get('code')=='context_length_exceeded' for name,data in events)
    else:
        assert len(requests)==1
        assert any(isinstance(m,BudgetDeliveryMessage) for m in requests[0])
        assert next(data for name,data in events if name=='done')['complete'] is False


def test_artifact_checkpoint_projects_only_own_turn_metadata_without_loading_bodies():
    from sqlalchemy import event
    from sqlalchemy.pool import StaticPool
    from sqlmodel import SQLModel,Session,create_engine
    from app.models import Project,Conversation,Artifact,RunStep
    from app.personal_budget_delivery import handoff_for_turn
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project=Project(user_id='u',title='test',format='manju',stage='S0_SETUP')
        conv=Conversation(user_id='u',project_id=project.id)
        own=Artifact(project_id=project.id,type='other',title='own',version=3,body_markdown='PRIVATE_BODY')
        other=Artifact(project_id=project.id,type='other',title='other')
        session.add_all([project,conv,own,other]);session.commit()
        for i,(actor,turn_id,row) in enumerate([('chief','turn',own),('other','turn',other),('chief','older',other)]):
            session.add(RunStep(conversation_id=conv.id,actor=actor,turn_id=turn_id,seq=i,kind='tool_result',payload={
                'detail':{'artifact':{'id':row.id,'projectId':project.id,'version':1,'bodyMarkdown':'PRIVATE_BODY'}}}))
        session.commit()
        statements=[]
        def observe(conn,cursor,statement,parameters,context,executemany):statements.append(statement)
        event.listen(engine,'before_cursor_execute',observe)
        try:checkpoint=handoff_for_turn(session,conv,'chief','turn',[],'context_budget','limit_reached',1,20)
        finally:event.remove(engine,'before_cursor_execute',observe)
        assert checkpoint['artifacts']==[{'id':own.id,'version':3,'type':'other'}]
        assert 'PRIVATE_BODY' not in json.dumps(checkpoint)
        assert not any(s.lstrip().lower().startswith('select runstep.payload') for s in statements),'Do not fetch the whole persisted tool body for metadata'


def test_loaded_history_duplicate_receipts_remain_ambiguous_for_all_read_proofs():
    from sqlalchemy.pool import StaticPool
    from sqlmodel import SQLModel,Session,create_engine
    from app.models import Conversation,Message
    from app.personal_read_reuse import causal_results
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        conv=Conversation(user_id='u');session.add(conv);session.commit()
        call,receipt=pair('duplicate')
        for m in [call,receipt,receipt]:
            session.add(Message(conversation_id=conv.id,role=m['role'],content=m.get('content',''),
                tool_calls=m.get('tool_calls'),actions=[{'tool_call_id':'duplicate','name':'read_memory'}] if m['role']=='tool' else []))
        session.commit()
        loaded=pa._load_history(session,conv.id)
        assert not causal_results(loaded)
        checkpoint=build_handoff(loaded,conversation_id=conv.id,reason='turn_budget',phase='limit_reached')
        assert checkpoint['coverage']['sources']==[]
        assert session.get(Message,session.exec(__import__('sqlmodel').select(Message.id).where(Message.role=='tool')).first()).content==receipt['content']


def test_revoked_project_checkpoint_does_not_export_old_read_proofs():
    from datetime import datetime,timezone
    from sqlalchemy.pool import StaticPool
    from sqlmodel import SQLModel,Session,create_engine
    from app.models import Project,Conversation
    from app.personal_budget_delivery import handoff_for_turn
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project=Project(user_id='u',title='test',format='manju',stage='S0_SETUP',deleted_at=datetime.now(timezone.utc))
        conv=Conversation(user_id='u',project_id=project.id);session.add_all([project,conv]);session.commit()
        result=handoff_for_turn(session,conv,'chief','turn',pair('private'),'turn_budget','warning',1,2)
        assert result['artifactState']=='unavailable'
        assert result['coverage']['sources']==[]
        assert result['sourceUnavailable'] is True


def test_bound_handoff_also_fits_actual_database_json_serializer():
    value=build_handoff([m for i in range(40) for m in pair('r'+str(i))],conversation_id='c',reason='turn_budget',phase='warning')
    final=bound_handoff({**value,'event':'budget_handoff','bot_id':'b'*200,'hintIncluded':True})
    assert len(json.dumps(final).encode('utf-8'))<=8192
    assert len(json.dumps(final,ensure_ascii=False,separators=(',',':')).encode('utf-8'))<=8192


@pytest.mark.parametrize('change',['deleted','owner','binding'])
def test_project_dispatch_guard_rechecks_after_wait_and_restores_ancestor(change):
    from datetime import datetime,timezone
    from sqlalchemy.pool import StaticPool
    from sqlmodel import SQLModel,Session,create_engine
    from app.models import Project,Conversation
    from app.agent_inbox import dispatch_guard
    from app import personal_budget_delivery as delivery
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    checks=[]
    ancestor=lambda:checks.append('lease')
    token=dispatch_guard.set(ancestor)
    try:
        with Session(engine) as session:
            project=Project(user_id='u',title='test',format='manju',stage='S0_SETUP')
            conv=Conversation(user_id='u',project_id=project.id);session.add_all([project,conv]);session.commit()
            with delivery.personal_project_dispatch(session,conv):
                dispatch_guard.get()()
                with Session(engine) as editor:
                    row=editor.get(Project,project.id)
                    if change=='deleted':row.deleted_at=datetime.now(timezone.utc)
                    elif change=='owner':row.user_id='other'
                    else:
                        conversation=editor.get(Conversation,conv.id);conversation.project_id=None;editor.add(conversation)
                    editor.add(row);editor.commit()
                with pytest.raises(delivery.PersonalProjectUnavailable):dispatch_guard.get()()
            assert dispatch_guard.get() is ancestor
            with pytest.raises(delivery.PersonalProjectUnavailable):
                with delivery.personal_project_dispatch(session,conv):pytest.fail('must not enter dispatch')
        assert len(checks)>=3
    finally:dispatch_guard.reset(token)


def test_optional_hint_measures_the_actual_minimax_gateway_payload(monkeypatch):
    from app import llm_service
    from llm_gateway import ChatMessage,GatewaySettings,LLMGateway
    from llm_gateway.budget import request_tokens
    gateway=LLMGateway(GatewaySettings(minimax_reasoning_effort='low'))
    monkeypatch.setattr(llm_service,'get_gateway',lambda:gateway)
    monkeypatch.setattr(llm_service,'_primary_route',lambda:None)
    messages=[{'role':'system','content':'platform'},{'role':'user','content':'exact actual user quote'}]
    budget={'model':'MiniMax-M3.1-Flash','inputTokens':880,'outputTokens':1000}
    fitted=pa._budget_personal_request(messages,[],budget=budget,remaining_turns=2)
    payload=gateway._build_chat_payload([ChatMessage(role=m['role'],content=m.get('content')) for m in fitted],
        resolved_model=budget['model'],url='',temperature=.2,max_tokens=1000,tools=[],tool_choice='auto',extra_body=None)
    assert request_tokens(payload)<=budget['inputTokens']
    from app.personal_budget_delivery import prepare_delivery_context
    hinted=prepare_delivery_context(messages,remaining_turns=2,input_tokens=20000,size=lambda _:0)
    old=request_tokens({'messages':hinted,'tools':[],'model':budget['model'],'max_tokens':1000,'tool_choice':'auto','temperature':.2})
    assert old<=budget['inputTokens']
    assert gateway.estimate_chat_request_tokens(llm_service._chat_messages(hinted),resolved_model=budget['model'],url='',temperature=.2,max_tokens=1000,tools=[],tool_choice='auto',extra_body=None)>budget['inputTokens']
    assert fitted.budget_delivery_hint=='omitted_budget'
    assert fitted[-1] is messages[-1]


def test_optional_hint_preserves_an_admissible_smaller_fallback(monkeypatch):
    from app import llm_service
    from llm_gateway import GatewaySettings,LLMGateway
    gateway=LLMGateway(GatewaySettings(llm_model_context_windows={'fallback':1800},llm_context_safety_margin_tokens=0))
    monkeypatch.setattr(llm_service,'get_gateway',lambda:gateway)
    monkeypatch.setattr(llm_service,'_primary_route',lambda:{'base_url':'https://primary.invalid','provider_id':'primary','model':'MiniMax-M3.1-Flash'})
    monkeypatch.setattr(llm_service,'_fallbacks_for',lambda *args:[{'base_url':'https://fallback.invalid','provider_id':'fallback','model':'fallback'}])
    messages=[{'role':'system','content':'platform'},{'role':'user','content':'exact actual user quote'}]
    fitted=pa._budget_personal_request(messages,[],budget={'model':'MiniMax-M3.1-Flash','inputTokens':20000,'outputTokens':1000},remaining_turns=2)
    assert fitted.budget_delivery_hint=='omitted_budget'
    assert list(fitted)==messages


def test_optional_read_progress_hint_also_preserves_a_viable_fallback(monkeypatch):
    from app import llm_service
    from app.personal_read_progress import ReadProgressMessage,prepare_read_progress
    from llm_gateway import GatewaySettings,LLMGateway
    messages=[{'role':'system','content':'platform'},{'role':'user','content':'keep literal pages'}]
    for i in range(4):messages+=pair('r'+str(i))
    prepared=prepare_read_progress(messages)
    gateway=LLMGateway(GatewaySettings(_env_file=None))
    def size(value):return gateway.estimate_chat_request_tokens(llm_service._chat_messages(value),resolved_model='fallback',url='https://fallback.invalid',temperature=.2,max_tokens=1000,tools=[],tool_choice='auto',extra_body=None)
    assert size(prepared)>size(messages)
    gateway.settings.llm_model_context_windows={'fallback':size(messages)+1000+gateway.settings.llm_context_safety_margin_tokens}
    monkeypatch.setattr(llm_service,'get_gateway',lambda:gateway)
    monkeypatch.setattr(llm_service,'_primary_route',lambda:{'base_url':'https://primary.invalid','provider_id':'primary','model':'MiniMax-M3.1-Flash'})
    monkeypatch.setattr(llm_service,'_fallbacks_for',lambda *args:[{'base_url':'https://fallback.invalid','provider_id':'fallback','model':'fallback'}])
    fitted=pa._budget_personal_request(messages,[],budget={'model':'MiniMax-M3.1-Flash','inputTokens':20000,'outputTokens':1000})
    assert not any(isinstance(m,ReadProgressMessage) for m in fitted)
    assert fitted.read_progress_omitted is True
    assert list(fitted)==messages
