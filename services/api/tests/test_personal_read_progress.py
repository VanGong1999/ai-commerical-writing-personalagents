import json
from app.personal_read_pages import encoded
from app.personal_read_progress import diagnose_read_result, prepare_read_progress, ReadProgressMessage
from app.personal_read_reuse import reuse_tool_result


def page(start=0,end=1200,tool='read',hash='a'*64):
    return {'tool':tool,'path':'/memories/projects/p/bible/a.md','contentHash':hash,
            'offsetUnit':'unicode_codepoint','charOffset':start,'endCharOffset':end,'content':'中'*(end-start),
            **({'contentFormat':'raw'} if tool=='read' else {'coverage':'exact_character_page'})}


def pair(id,data,args=None,name=None):
    return [{'role':'assistant','tool_calls':[{'id':id,'function':{'name':name or data['tool'],'arguments':encoded(args or {})}}]},
            {'role':'tool','tool_call_id':id,'content':encoded(data)}]


def observe(data,history,args=None,name=None):
    calls=[*history,pair('current',data,args,name)[0]]
    return diagnose_read_result(name or data['tool'],args or {},encoded(data),calls,call_id='current')


def test_new_ranges_aliases_repeats_and_versions_are_distinguished():
    first=page();history=pair('first',first)
    assert observe(first,[])['newUnits']==1200
    assert observe(page(600,1800),history)['newUnits']==600
    for i in range(1,4):
        current=page(0,1200,tool='read_memory')
        value=observe(current,history)
        assert value['newUnits']==0 and value['noNewStreak']==i
        history+=pair('repeat'+str(i),current)
    prepared=prepare_read_progress([{'role':'system','content':'platform'},*history])
    assert sum(isinstance(message,ReadProgressMessage) for message in prepared)==1
    assert '读取诊断' in prepared[1]['content']
    assert observe(page(hash='b'*64),history)['newUnits']==1200
    history+=pair('new',page(1200,2400))
    assert not any(isinstance(message,ReadProgressMessage) for message in prepare_read_progress(prepared[:1]+history))


def test_references_sparse_bodies_and_missing_context_only_use_visible_literals():
    first=page();history=pair('first',first)
    text,sparse=reuse_tool_result('read',{},encoded(page(600,1800)),page(600,1800),history)
    assert sparse['sparse']
    assert diagnose_read_result('read',{},text,[*history,pair('current',json.loads(text))[0]],call_id='current')['newUnits']==600
    text,repeated=reuse_tool_result('read',{},encoded(first),first,history)
    assert repeated['repeated']
    assert diagnose_read_result('read',{},text,[*history,pair('current',json.loads(text))[0]],call_id='current')['newUnits']==0
    assert observe(first,[])['newUnits']==1200
    assert observe(first,[{'role':'user','content':encoded(first)}])['newUnits']==1200


def test_intentional_nonempty_reread_clears_but_empty_reread_does_not():
    history=pair('first',page())
    assert observe(page(),history,{'reread':True})['status']=='intentional_reread'
    empty={**page(0,0),'matched':False}
    for i in range(1,4):
        value=observe(empty,history,{'reread':True})
        assert value['status']=='empty' and value['noNewStreak']==i
        history+=pair('empty'+str(i),empty,{'reread':True})
    assert observe({'tool':'read','error':'read_io_error'},history) is None


def test_failed_or_duplicate_same_batch_declarations_do_not_restore_fake_coverage():
    failed=pair('failed',page());failed[1]['failedRead']=True
    assert observe(page(),failed)['newUnits']==1200
    duplicate=pair('same',page());duplicate[0]['tool_calls'].insert(0,{'id':'same','function':{'name':'write','arguments':'{}'}})
    assert observe(page(),duplicate)['newUnits']==1200
    assert reuse_tool_result('read',{},encoded(page()),page(),duplicate)[1].get('content')


def test_directory_metadata_advances_but_never_counts_as_read_body():
    directory={'tool':'read_memory','files':[{'path':'/memories/projects/p/bible/a.md','hash':'h','preview':'中'*120}]}
    assert observe(directory,[])['newCandidates']==1
    history=pair('list',directory)
    assert observe(directory,history)['newCandidates']==0
    assert observe(page(),history)['newUnits']==1200


def test_budget_includes_platform_hint_and_recomputes_it_after_forced_compaction():
    from app.routers.personal_agent import _budget_personal_request
    from llm_gateway.budget import request_tokens
    history=[]
    for i in range(4):history+=pair('r'+str(i),page())
    messages=[{'role':'system','content':'platform'},{'role':'user','content':'开始读取'},*history,{'role':'user','content':'继续核对'}]
    large={'inputTokens':50000,'outputTokens':1000,'model':'test'}
    prepared=_budget_personal_request(messages,[],budget=large)
    assert any(isinstance(message,ReadProgressMessage) for message in prepared)
    def tokens(candidate):
        return request_tokens({'messages':candidate,'tools':[],'model':'test','max_tokens':1000,'tool_choice':'auto','temperature':0.2})
    small={**large,'inputTokens':tokens(messages)-1}
    compacted=_budget_personal_request(messages,[],budget=small)
    assert tokens(compacted)<=small['inputTokens']
    assert not any(isinstance(message,ReadProgressMessage) for message in compacted)
    assert [message['content'] for message in prepared if message['role']=='user']==[message['content'] for message in messages if message['role']=='user']


import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize('entry',['chief','bot'])
@pytest.mark.parametrize('mode',['rounds','batch'])
async def test_both_execution_entries_persist_progress_and_deliver_one_budgeted_platform_hint(monkeypatch,entry,mode):
    from types import SimpleNamespace
    from sqlmodel import Session,SQLModel,create_engine
    from sqlalchemy.pool import StaticPool
    from app import bot_registry,bot_runtime
    from app.models import Conversation,Bot
    from app.routers import personal_agent as pa
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    history,steps,events,requests=[],[],[],[]
    def append(session,cid,role,content,**kwargs):
        value={'role':role,'content':content}
        if kwargs.get('tool_calls'):value['tool_calls']=kwargs['tool_calls']
        if role=='tool':value['tool_call_id']=kwargs['actions'][0]['tool_call_id']
        history.append(value)
    async def chat(messages,**kwargs):
        requests.append(messages)
        count=(4 if len(requests)==1 else 0) if mode=='batch' else (1 if len(requests)<=4 else 0)
        calls=[{'id':f'call-{len(requests)}-{i}','function':{'name':'read','arguments':encoded({'path':page()['path'],'char_offset':0,'max_chars':1200})}} for i in range(count)]
        return SimpleNamespace(content='' if calls else '核对完成',tool_calls=calls,raw={'choices':[{'finish_reason':'tool_calls' if calls else 'stop'}]})
    async def execute(*args,**kwargs):return encoded(page()),page()
    async def emit(name,data):events.append((name,data))
    monkeypatch.setattr(pa,'chat_completion',chat);monkeypatch.setattr(bot_runtime,'chat_completion',chat)
    monkeypatch.setattr(pa,'_execute_supervisor_tool',execute)
    monkeypatch.setattr(pa,'_load_history',lambda *args,**kwargs:list(history))
    monkeypatch.setattr(pa,'_append_message',append)
    monkeypatch.setattr(pa,'_append_run_step',lambda session,cid,kind,data,**kwargs:steps.append((kind,data)))
    monkeypatch.setattr(pa,'_audit_safe',lambda *args,**kwargs:None)
    monkeypatch.setattr(pa,'_core_facts_block',lambda *args,**kwargs:'')
    monkeypatch.setattr(pa,'_tools_for_loaded',lambda *args,**kwargs:[pa._TOOL_INDEX['read']])
    monkeypatch.setattr(bot_runtime,'build_bot_system_prompt',lambda *args,**kwargs:('platform',[]))
    monkeypatch.setattr(bot_runtime,'tools_for_bot',lambda *args,**kwargs:[pa._TOOL_INDEX['read']])
    monkeypatch.setattr(bot_registry,'seed_system_bots',lambda *args:[])
    if entry=='chief':monkeypatch.setattr(bot_registry,'get_bot',lambda *args:None)
    with Session(engine) as session:
        conv=Conversation(user_id='test',source='assistant');session.add(conv);session.commit()
        if entry=='chief':await pa._run_supervisor_impl(session,conv,emit)
        else:
            bot=Bot(id='test-bot',name='Test',owner_user_id='test',trust_level=2,tool_allowlist=['read'])
            session.add(bot);session.commit()
            await bot_runtime._run_bot_turn_impl(session,conv,bot,emit,skip_inbox=True)
    assert len(requests)==(2 if mode=='batch' else 5)
    progress=[value for kind,value in steps if kind=='read_progress']
    assert [row['noNewStreak'] for row in progress]==[0,1,2,3]
    assert sum(isinstance(message,ReadProgressMessage) for message in requests[-1])==1
    assert all(message['role']!='user' for message in history)
    assert all(len(value['content'].encode())<=6000 for value in history if value['role']=='tool')
    assert [name for name,data in events].count('read_progress')==4
    tool_results=[json.loads(message['content']) for message in history if message['role']=='tool']
    assert all(value.get('repeated') is True for value in tool_results[1:])
    engine.dispose()


def test_duplicate_receipts_and_negative_body_flags_never_establish_evidence():
    history=pair('source',page());history.append(dict(history[-1]))
    assert observe(page(),history)['newUnits']==1200
    assert reuse_tool_result('read',{},encoded(page()),page(),history)[1].get('content')
    for flag in [{'ok':False},{'isError':True},{'error':'failed'}]:
        failed=pair('source',{**page(),**flag})
        assert observe(page(),failed)['newUnits']==1200
        assert reuse_tool_result('read',{},encoded(page()),page(),failed)[1].get('content')


def test_live_diagnostic_requires_the_unique_current_causal_receipt_and_cadence_is_every_third():
    current=pair('current',page())
    assert diagnose_read_result('read',{},encoded(page()),[],call_id='current') is None
    duplicate=[dict(current[0])];duplicate[0]={**current[0],'tool_calls':current[0]['tool_calls']*2}
    assert diagnose_read_result('read',{},encoded(page()),duplicate,call_id='current') is None
    assert diagnose_read_result('read',{},encoded(page()),current,call_id='current') is None
    history=pair('source',page())
    for i in range(1,7):
        result=observe(page(),history)
        assert bool(result.get('hint')) is (i%3==0)
        history+=pair('repeat'+str(i),page())


def test_artifact_field_version_and_manifest_platform_slot_are_explicit():
    from app.context_manifest import context_manifest
    def artifact(field='bodyMarkdown',version=1):
        return {'tool':'read_artifact','projectId':'p','artifact_id':'a','artifact':{'id':'a','projectId':'p','version':version},
                'field':field,'coverage':'exact_character_page','contentHash':'a'*64,'offsetUnit':'unicode_codepoint',
                'charOffset':0,'endCharOffset':600,field:'中'*600}
    history=pair('first',artifact())
    assert observe(artifact('bodyJson'),history)['newUnits']==600
    assert observe(artifact(version=2),history)['newUnits']==600
    for i in range(3):history+=pair('same'+str(i),artifact())
    prepared=prepare_read_progress([{'role':'system','content':'platform'},*history])
    manifest=context_manifest(prepared,history,[],[{'name':'platform','text':'platform'}],[])
    slot=next(item for item in manifest['slots'] if item['source']=='read_progress')
    assert any(row['source']=='read_progress' and row['hash']==slot['hash'] for row in manifest['rows'])


def test_optional_hint_cannot_overflow_an_otherwise_fitting_current_request():
    from app.routers.personal_agent import _budget_personal_request
    from app.context_manifest import context_manifest
    from llm_gateway.budget import request_tokens
    history=[{'role':'user','content':'当前任务需保留完整原文证据'}]
    for i in range(4):history+=pair('r'+str(i),page())
    messages=[{'role':'system','content':'platform'},*history]
    from app.llm_service import get_gateway,_chat_messages
    limit=get_gateway().estimate_chat_request_tokens(_chat_messages(messages),resolved_model='test',url='',temperature=.2,max_tokens=1000,tools=[],tool_choice='auto',extra_body=None)
    fitted=_budget_personal_request(messages,[],budget={'model':'test','inputTokens':limit,'outputTokens':1000})
    assert list(fitted)==messages
    assert not any(isinstance(message,ReadProgressMessage) for message in fitted)
    manifest=context_manifest(fitted,history,[],[{'name':'platform','text':'platform'}],[])
    assert manifest['readProgressHint']=='omitted_budget'
