"""Real MiniMax, HTTP, browser, timer and cold-restart approval acceptance.

Private disposable database; no substituted API/model responses or external
recipients. Receipts/usage are retained privately, owned child groups are reaped.
"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
import time
from uuid import uuid4
import requests
from dotenv import dotenv_values
from playwright.sync_api import expect,sync_playwright
from real_acceptance_processes import node_binary,owned_process

ROOT=Path(__file__).resolve().parents[2]
FOLDER=Path(tempfile.mkdtemp(prefix='approval-authority-real-'))
REPORT=Path(os.environ.get('APPROVAL_AUTHORITY_REPORT','/tmp/approval-authority-real.json'))
NODE=node_binary()
PYTHON=str(ROOT/'services/api/.venv/bin/python')
BASE='http://127.0.0.1:8143/api/v1'
WEB='http://127.0.0.1:5193'
state={'mockApi':False,'mockModel':False,'phases':{},'folder':str(FOLDER),'processes':[]}
children=[]
stack=ExitStack()


def save(**values):
    state.update(values)
    REPORT.write_text(json.dumps(state,ensure_ascii=False,indent=2))
    os.chmod(REPORT,0o600)


def mark(name,**values):
    state['phases'][name]={'passed':True,**values};save(stage=name)


def api(method,path,**kwargs):
    result=requests.request(method,BASE+path,timeout=300,**kwargs)
    if not result.ok:raise RuntimeError('HTTP '+str(result.status_code)+' '+path+': '+result.text[:600])
    return result.json()


def wait_for(check,seconds,label):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if check():return
        time.sleep(.5)
    raise TimeoutError(label)


def start(name,args,env,cwd,owner=stack):
    with (FOLDER/(name+'.log')).open('w') as log:
        os.chmod(log.name,0o600)
        process=owner.enter_context(owned_process(args,cwd=cwd,env=env,stdout=log,stderr=log))
    children.append(process);state['processes'].append({'name':name,'pid':process.pid});save()
    return process


def ready(process,url):
    if process.poll() is not None:raise RuntimeError('Owned service exited; inspect private log')
    try:return requests.get(url,timeout=1).status_code==200
    except requests.RequestException:return False


def messages(cid):return api('GET','/conversations/'+cid+'/messages')


def message(cid,mid):return next(row for row in messages(cid) if row['id']==mid)


def routines(bid):
    with sqlite3.connect(FOLDER/'test.db') as connection:
        return connection.execute('select id,name from scheduledtask where bot_id=?',(bid,)).fetchall()


def idle(cid):
    with sqlite3.connect(FOLDER/'test.db') as connection:
        return connection.execute('select count(*) from inboxlease where conversation_id=?',(cid,)).fetchone()[0]==0


def chat(conv,label,text):
    wait_for(lambda:idle(conv['id']),300,'previous owned model continuation')
    response=requests.post(BASE+'/conversations/'+conv['id']+'/chat',json={'message':text,'clientMessageId':str(uuid4())},timeout=300)
    response.raise_for_status()
    events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
    state.setdefault('modelEvents',{})[label]=events;save()
    return events


def propose(conv,label):
    args={'name':label,'cron':'1h','prompt':'仅检查本项目进展，不向外部发消息'}
    text=('请调用一次 routine_create，严格使用完整参数 JSON：'+json.dumps(args,ensure_ascii=False)+
          '。我会在确认卡上决定；现在不要声称已创建。收到本次工具执行结果后只简短报告，不再调用任何创建工具。')
    chat(conv,label,text)
    found=[]
    def locate():
        found[:]=[row for row in messages(conv['id']) if any(action.get('type')=='confirm_required'
            and (action.get('args')or{}).get('name')==label for action in row.get('actions',[]))]
        return bool(found)
    wait_for(locate,300,'actual persisted model-generated confirmation')
    pending=found[-1]
    action=pending['actions'][0]
    assert action['tool']=='routine_create' and action['args']==args
    assert action['tool_call_id']
    assert action['toolMessageId']==action['confirmation']['toolMessageId']
    source=message(conv['id'],action['toolMessageId'])
    assert source['role']=='tool' and source['actions'][0]['tool_call_id']==action['tool_call_id']
    assert action['confirmation']['providerToolName']==source['actions'][0]['name']
    calls=[call for row in messages(conv['id']) for call in row.get('toolCalls',[])]
    assert any(call['id']==action['tool_call_id'] for call in calls),'Provider call identity not retained'
    return pending


def artifact_card(conv,artifact,body,label):
    args={'project_id':conv['projectId'],'artifact_id':artifact['id'],'expectedVersion':artifact['version'],'bodyMarkdown':body}
    chat(conv,label,'先用tool_search查询save_artifact，然后只调用一次save_artifact，完整参数JSON：'+json.dumps(args,ensure_ascii=False)+
        '。等待确认；收到执行结果后只报告实际版本，不重复写入，不调用未授权的读工具，也不宣称采纳或QA通过。')
    found=[]
    def locate():
        found[:]=[row for row in messages(conv['id']) if any(a.get('type')=='confirm_required' and a.get('tool')=='save_artifact'
            and a.get('args')==args for a in row.get('actions',[]))]
        return bool(found)
    wait_for(locate,300,'actual artifact proposal')
    return found[-1]


def extra_dispatch_and_version_checks(project):
    native_id='qc.de_ai'
    native=api('POST','/conversations',json={'source':'assistant','projectId':project['id'],'botId':native_id,'title':'岗位本人派单实测'})
    args={'project_id':project['id'],'instruction':'只核对本岗位工作范围，不要求正文产出；保留任务供人工查看'}
    chat(native,'nativeDefaultDispatch','只调用一次run_agent，严格参数JSON：'+json.dumps(args,ensure_ascii=False)+
        '。agent_id必须省略，由平台绑定当前岗位本人。收到安排的run_id后只报告已入队，不再调用派单工具，不宣称已完成审校。')
    wait_for(lambda:idle(native['id']),300,'native model follow-up')
    with sqlite3.connect(FOLDER/'test.db') as connection:
        runs=connection.execute('select id,agent_id,status from agentrun where conversation_id=?',(native['id'],)).fetchall()
        assert len(runs)==1 and runs[0][1]==native_id and runs[0][2]=='queued'
        assert connection.execute('select count(*) from job where result_ref=? and type=?',(runs[0][0],'agent.run')).fetchone()[0]==1
    calls=[call for row in messages(native['id']) for call in row.get('toolCalls',[]) if (call.get('function')or{}).get('name')=='run_agent']
    assert len(calls)==1
    raw=calls[0]['function']['arguments'];raw=json.loads(raw) if isinstance(raw,str) else raw
    assert not raw.get('agent_id'),'Actual provider supplied a target; implicit branch was not exercised'
    mark('nativeSelfDispatch',actualRole=native_id,providerOmittedAgentId=True,oneDurableRunAndJob=True,workerNotStarted=True)
    writer=api('POST','/bots',json={'name':'版本围栏验收同事','trustLevel':1,'toolAllowlist':['save_artifact'],
        'persona':'只按完整参数请求保存，等待确认，收到结果后不重复写入。'})
    conv=api('POST','/conversations',json={'source':'assistant','projectId':project['id'],'botId':writer['id'],'title':'改稿审批实测'})
    artifact=api('POST','/projects/'+project['id']+'/artifacts',json={'type':'manuscript','title':'审批版本稿件','status':'draft',
        'bodyMarkdown':'第一版作者原稿😀','viaOntologyAction':True})
    pending=artifact_card(conv,artifact,'较早提案内容','artifactBeforeAuthorEdit')
    edited=api('PATCH','/projects/'+project['id']+'/artifacts/'+artifact['id'],json={'expectedVersion':artifact['version'],
        'bodyMarkdown':'等待审批期间作者的新稿😀','viaOntologyAction':True})
    before=len(api('GET','/usage'))
    rejected=requests.post(BASE+'/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':pending['id']},timeout=60)
    assert rejected.status_code==409 and message(conv['id'],pending['id'])['actions'][0]['type']=='confirm_stale'
    assert len(api('GET','/usage'))==before
    current=next(row for row in api('GET','/projects/'+project['id']+'/artifacts') if row['id']==artifact['id'])
    assert current['bodyMarkdown']==edited['bodyMarkdown'] and current['version']==edited['version']
    fresh=artifact_card(conv,current,'重新发起后明确批准的稿件😀','artifactFreshVersion')
    completed=api('POST','/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':fresh['id']})
    assert completed['status']=='completed' and completed['toolResult']['versionAfter']==current['version']+1
    actual=next(row for row in api('GET','/projects/'+project['id']+'/artifacts') if row['id']==artifact['id'])
    assert actual['bodyMarkdown']=='重新发起后明确批准的稿件😀' and actual['version']==current['version']+1
    mark('actualArtifactVersionFence',authorEditPreserved=True,staleApprovalUsedNoModel=True,freshApprovalSavedExactVersion=True)



def consultation_check(project):
    target=api('POST','/bots',json={'name':'咨询目标同事','trustLevel':1,'toolAllowlist':['routine_create'],
        'persona':'只按明确请求创建一次例程，等待作者审批，收到结果后不重复调用。'})
    actor=api('POST','/bots',json={'name':'咨询发起同事','trustLevel':1,'toolAllowlist':['ask_bot'],
        'persona':'只提交一次咨询；提交成功后报告请求已排队，回答与审批在目标会话查看，不能虚构回答或重复咨询。'})
    conv=api('POST','/conversations',json={'source':'assistant','projectId':project['id'],'botId':actor['id'],'title':'持久咨询验收'})
    args={'bot_id':target['id'],'question':'请调用routine_create，完整参数JSON：'+json.dumps(
        {'name':'咨询中的目标审批','cron':'1h','prompt':'仅检查本项目，不外发消息'},ensure_ascii=False)+'。等待作者批准，不要声称已经创建。'}
    chat(conv,'consultationRequest','先用tool_search查询ask_bot，再只调用一次ask_bot，严格完整参数JSON：'+json.dumps(args,ensure_ascii=False)+
        '。我会批准咨询请求，收到结果后只报告已提交并等待目标会话，不再调用ask_bot，不虚构回答。')
    found=[]
    def locate():
        found[:]=[row for row in messages(conv['id']) if any(a.get('type')=='confirm_required' and a.get('tool')=='ask_bot' for a in row.get('actions',[]))]
        return bool(found)
    wait_for(locate,300,'actual consultation proposal')
    card=found[-1]
    result=api('POST','/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':card['id']})
    assert result['status']=='completed' and result['toolResult']['consultationStatus']=='pending'
    assert not result['toolResult'].get('answer')
    cid=result['toolResult']['consultation_conversation_id'];eid=result['toolResult']['consultation_event_id']
    with sqlite3.connect(FOLDER/'test.db') as connection:
        assert connection.execute('select conversation_id from agentevent where id=?',(eid,)).fetchone()[0]==cid
    wait_for(lambda:any(a.get('type')=='confirm_required' for row in messages(cid) for a in row.get('actions',[])),300,'consulted colleague actual pending approval')
    assert len(routines(target['id']))==0
    mark('durableConsultation',requestReceiptSeparateFromAnswer=True,actualTargetApprovalVisible=True,noFakeAnswer=True)



def read_packets(cid):
    result=[]
    for row in messages(cid):
        if row['role']!='tool':continue
        try:data=json.loads(row['content'])
        except (ValueError,TypeError):continue
        if isinstance(data,dict) and data.get('tool')=='read':result.append((row,data))
    return result


def read_reuse_check(project):
    path='/memories/projects/'+project['id']+'/bible/call-causality.md'
    body='原文定位与复用验证😀'*500
    api('PUT','/memory/file',json={'path':path,'content':body,'projectId':project['id'],'actor':'user'})
    bot=api('POST','/bots',json={'name':'原文复用核对同事','trustLevel':0,'toolAllowlist':['read'],
        'persona':'只读指定原文页；如工具未加载先tool_search。只读一次，收到JSON引用摘要就结束，不补读、不reread、不复述正文。'})
    conv=api('POST','/conversations',json={'source':'assistant','projectId':project['id'],'botId':bot['id'],'title':'读取引用真实验收'})
    args={'path':path,'char_offset':0,'max_chars':1200}
    chat(conv,'readFirstLiteral','只调用一次read，必要时先tool_search加载read；完整参数JSON：'+json.dumps(args,ensure_ascii=False)+
        '。不要复述正文，不要翻页或补读，收到工具结果就结束。')
    first=read_packets(conv['id']);assert len(first)==1
    row,data=first[0]
    assert data['content']==body[:data['endCharOffset']] and data['charOffset']==0 and data['endCharOffset']==1200
    args['expected_hash']=data['contentHash']
    chat(conv,'readLiteralReuse','只调用一次read核对同一页，必要时先tool_search，完整JSON：'+json.dumps(args,ensure_ascii=False)+
        '。reread必须省略；收到repeated/原文引用后结束，不补读、不翻页、不复述正文。')
    packets=read_packets(conv['id']);assert len(packets)==2
    repeat=packets[-1][1]
    assert repeat.get('repeated') and 'content' not in repeat
    assert all(len(ref['previousBodyHash'])==64 for ref in repeat['reusedRanges'])
    assert all(len(item['content'].encode())<=6000 for item,_ in packets)
    state['readReuse']={'conversationId':conv['id'],'args':args,'firstBytes':len(row['content'].encode()),
        'repeatBytes':len(packets[-1][0]['content'].encode()),'literalToolMessageId':row['id']}
    mark('readReuseBodyIdentity',literalPageMatches=True,bodyHashQualified=True,firstBytes=state['readReuse']['firstBytes'],repeatBytes=state['readReuse']['repeatBytes'])


def verify_read_after_restart():
    value=state['readReuse'];conv={'id':value['conversationId']}
    before=len(read_packets(conv['id']))
    chat(conv,'readReuseAfterRestart','只调用一次read，必要时先tool_search，完整JSON：'+json.dumps(value['args'],ensure_ascii=False)+
        '。reread必须省略。原文已在历史中；收到repeated引用后立即结束，不补读、不翻页、不复述原文。')
    packets=read_packets(conv['id']);assert len(packets)==before+1
    data=packets[-1][1]
    assert data.get('repeated') and 'content' not in data and not data.get('needsReread')
    assert all(len(ref['previousBodyHash'])==64 for ref in data['reusedRanges'])
    mark('readReuseColdRestart',literalEvidenceStillVisible=True,bodyHashQualified=True,repeatBytes=len(packets[-1][0]['content'].encode()))


def set_policy(page,mode,delay=1):
    page.goto(WEB+'/settings')
    select=page.get_by_label('审批方式',exact=True)
    expect(select).to_be_enabled(timeout=30000)
    select.select_option(mode)
    if mode=='timeout':page.get_by_label('自动审批等待分钟数',exact=True).fill(str(delay))
    with page.expect_response(lambda response:response.url.endswith('/settings/approval-policy') and response.request.method=='PATCH') as response:
        page.get_by_role('button',name='保存审批方式',exact=True).click()
    assert response.value.ok
    page.reload();expect(page.get_by_label('审批方式',exact=True)).to_have_value(mode,timeout=30000)
    if mode=='timeout':expect(page.get_by_label('自动审批等待分钟数',exact=True)).to_have_value(str(delay))
    return api('GET','/settings/approval-policy')


env=dict(os.environ)
env.update({key:value for key,value in dotenv_values(ROOT/'.env').items() if value is not None})
env.update(DATABASE_URL='sqlite:///'+str(FOLDER/'test.db'),SEED_ON_START='false',
    REDIS_URL='redis://127.0.0.1:6387/0',LLM_DEFAULT_PROVIDER='minimax',GATE_ENGINE_NODE=NODE,
    EMBEDDING_API_KEY='',EMBEDDING_BASE_URL='',AGENT_OTEL_ENABLED='false',
    FEISHU_APP_ID='',FEISHU_APP_SECRET='',FEISHU_DEFAULT_CHAT_ID='',
    PERSONAL_AGENT_AUTO_RESPOND='true',PERSONAL_AGENT_MAX_TURNS='8',
    PATH=str(Path(NODE).parent)+':'+env.get('PATH',''),
    PYTHONPATH=':'.join(str(ROOT/path) for path in ('services/api','services/job-worker','packages/llm-gateway')),
    JOB_QUEUE_KEY='approval-real:jobs',JOB_AGENT_QUEUE_KEY='approval-real:agents',
    JOB_EVENTS_CHANNEL_PREFIX='approval-real:events:',JOB_CANCEL_PREFIX='approval-real:cancel:',
    VITE_API_BASE='http://127.0.0.1:8143',API_CORS_ORIGINS=WEB,
    LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
assert env.get('MINIMAX_API_KEY'),'Actual MiniMax configuration required'
for port in (8143,5193):
    with socket.socket() as check:assert check.connect_ex(('127.0.0.1',port))!=0,'Acceptance port occupied'
paths=[str(path.relative_to(ROOT)) for directory in ('services/api/app',
    'apps/ai-writing/src')
    for path in (ROOT/directory).rglob('*') if path.is_file() and path.suffix in {'.py','.ts','.tsx'}]
paths+=['packages/domain/src/tool-call-causality.ts','packages/domain/package.json','services/agent-worker/src/nativeReadContext.js','services/agent-worker/src/readProgress.js','scripts/acceptance/e2e-real-confirmation-authority.py','scripts/acceptance/real_acceptance_processes.py','services/feishu/handler.py','packages/agent-runtime/agent-catalog.json','packages/agent-runtime/tool-policies.json',
    'packages/ontology/ontology-registry.json',
    'apps/ai-writing/src/features/settings/ApprovalPolicyPanel.tsx']
state['codeHashes']={path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in sorted(set(paths))}
args=[PYTHON,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8143','--no-access-log']
save(stage='starting')
try:
    api_stack=ExitStack();stack.enter_context(api_stack)
    server=start('api',args,env,ROOT/'services/api',api_stack)
    wait_for(lambda:ready(server,BASE+'/jobs'),45,'API readiness')
    frontend=start('web',[NODE,str(ROOT/'apps/ai-writing/node_modules/vite/bin/vite.js'),
        '--host','127.0.0.1','--port','5193','--strictPort'],env,ROOT/'apps/ai-writing')
    wait_for(lambda:ready(frontend,WEB),45,'browser app readiness')
    assert api('GET','/settings/approval-policy')['mode']=='manual'
    bad=requests.patch(BASE+'/settings/approval-policy',json={'mode':'timeout','timeoutMinutes':0},timeout=20)
    assert bad.status_code==422
    project=api('POST','/projects',json={'title':'审批工程真实验收','format':'male_long','market':'cn'})
    bot=api('POST','/bots',json={'name':'审批验收同事','persona':'仅按明确参数创建一次例程；工具执行后只报告结果，不重复调用。',
        'trustLevel':1,'toolAllowlist':['routine_create'],'restateBeforeAct':False})
    conv=api('POST','/conversations',json={'source':'assistant','projectId':project['id'],'botId':bot['id'],'title':'确认与恢复实测'})
    save(projectId=project['id'],botId=bot['id'],conversationId=conv['id'])
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        page=browser.new_page();page.set_default_timeout(30000)
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        selected=set_policy(page,'timeout',1)
        assert selected['mode']=='timeout' and selected['timeoutMinutes']==1 and selected['grantId']
        set_policy(page,'manual')
        mark('browserUserChoice',persistedAcrossReload=True,invalidDelayRejected=True)
        older=propose(conv,'较早待确认例程');newer=propose(conv,'较新待确认例程')
        assert len(routines(bot['id']))==0
        captured={}
        failed_reads={'enabled':False}
        def lose_snapshot(route):
            if failed_reads['enabled']:route.abort('failed')
            else:route.continue_()
        page.route('**/conversations/'+conv['id']+'/messages',lose_snapshot)
        def lose_response(route):
            captured['request']=route.request.post_data_json
            response=route.fetch(timeout=300000)
            captured['response']=response.json()
            save(lostResponse=captured)
            route.abort('failed')
        page.goto(WEB+'/agent?c='+conv['id'])
        expect(page.get_by_role('button',name='批准',exact=True)).to_have_count(2,timeout=30000)
        page.route('**/conversations/'+conv['id']+'/respond',lose_response,times=1)
        failed_reads['enabled']=True
        page.get_by_role('button',name='批准',exact=True).first.click(timeout=300000)
        deadline=time.monotonic()+300
        while not captured.get('response') and time.monotonic()<deadline:
            # Pump Playwright's event loop while its route.fetch is pending.
            page.wait_for_timeout(200)
        assert captured.get('response'),'actual response before deliberate transport loss'
        assert captured['request']['messageId']==older['id'],'Clicking old card approved a different message'
        assert captured['response']['status']=='completed' and captured['response']['executed']
        assert len(routines(bot['id']))==1 and routines(bot['id'])[0][1]=='较早待确认例程'
        assert message(conv['id'],older['actions'][0]['toolMessageId'])['actions'][0]['type']=='tool_result'
        assert message(conv['id'],newer['actions'][0]['toolMessageId'])['actions'][0]['type']=='confirm_pending'
        expect(page.get_by_role('status').filter(has_text='审批结果待核对，请先读取服务端结果。')).to_be_visible(timeout=30000)
        expect(page.get_by_role('button',name='批准',exact=True).first).to_be_disabled()
        page.get_by_role('button',name='重新核对结果',exact=True).click()
        page.wait_for_timeout(500)
        expect(page.get_by_role('button',name='批准',exact=True).first).to_be_disabled()
        failed_reads['enabled']=False
        page.get_by_role('button',name='重新核对结果',exact=True).click()
        expect(page.get_by_text('操作已完成',exact=True).first).to_be_visible(timeout=30000)
        page.reload();expect(page.get_by_text('操作已完成',exact=True).first).to_be_visible(timeout=30000)
        before=len(api('GET','/usage'))
        replay=api('POST','/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':older['id']})
        assert replay['replayed'] and replay['receipt']==captured['response']['receipt']
        assert len(api('GET','/usage'))==before and len(routines(bot['id']))==1
        page.get_by_role('button',name='编辑后批准',exact=True).click()
        page.locator('.chat-thread__confirm textarea').fill('   ')
        page.get_by_role('button',name='批准',exact=True).click()
        expect(page.get_by_text('请输入合法的 JSON 参数对象。',exact=True)).to_be_visible()
        assert len(routines(bot['id']))==1 and len(api('GET','/usage'))==before
        page.get_by_role('button',name='取消编辑',exact=True).click()
        rejected=api('POST','/conversations/'+conv['id']+'/respond',json={'approve':False,'messageId':newer['id']})
        assert rejected['status']=='rejected'
        mark('olderCardAndLostResponse',exactMessageId=True,actualEffectOnce=True,noReplayModelUsage=True,failedSnapshotKeepsCardBlocked=True,explicitReadRetryRecovers=True,emptyEditorRejected=True)
        revoked=propose(conv,'撤权后不可创建')
        api('PATCH','/bots/'+bot['id'],json={'status':'paused'})
        denied=requests.post(BASE+'/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':revoked['id']},timeout=60)
        assert denied.status_code==409 and message(conv['id'],revoked['id'])['actions'][0]['type']=='confirm_stale'
        assert len(routines(bot['id']))==1
        api('PATCH','/bots/'+bot['id'],json={'status':'active'})
        mark('currentRevocation',stalePersisted=True,noUnauthorizedEffect=True)
        extra_dispatch_and_version_checks(project)
        consultation_check(project)
        read_reuse_check(project)
        manual=propose(conv,'保留手动决定')
        set_policy(page,'timeout',1)
        automatic=propose(conv,'用户选择超时自动创建')
        assert automatic['actions'][0]['confirmation']['decisionMode']=='timeout'
        save(stage='waitingActualAutomaticTimer')
        wait_for(lambda:message(conv['id'],automatic['id'])['actions'][0]['type']=='confirm_completed',150,'actual one-minute approval timer')
        assert len(routines(bot['id']))==2
        assert message(conv['id'],manual['id'])['actions'][0]['type']=='confirm_required'
        wait_for(lambda:idle(conv['id']),300,'automatic action model follow-up')
        mark('actualAutomaticTimer',userOptInConsumed=True,ordinaryManualCardNotUpgraded=True)
        stopped=propose(conv,'关闭自动后不可创建')
        set_policy(page,'manual')
        save(stage='waitingDisabledTimer')
        deadline=time.monotonic()+85
        while time.monotonic()<deadline:
            assert len(routines(bot['id']))==2
            time.sleep(2)
        assert message(conv['id'],stopped['id'])['actions'][0]['type']=='confirm_required'
        page.goto(WEB+'/agent?c='+conv['id'])
        expect(page.get_by_text('自动审批已停用，等待手动处理',exact=True)).to_be_visible(timeout=30000)
        mark('disabledTimer',disabledGrantNotConsumed=True)
        page.goto('about:blank');api_stack.close()
        api_stack=ExitStack();stack.enter_context(api_stack)
        server=start('api-restarted',args,env,ROOT/'services/api',api_stack)
        wait_for(lambda:ready(server,BASE+'/jobs'),45,'same-database cold restart')
        assert api('GET','/settings/approval-policy')['mode']=='manual'
        replay=api('POST','/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':older['id']})
        assert replay['replayed'] and len(routines(bot['id']))==2
        # A pending original manual card remains valid across a same-code restart.
        completed=api('POST','/conversations/'+conv['id']+'/respond',json={'approve':True,'messageId':manual['id']})
        assert completed['status']=='completed' and len(routines(bot['id']))==3
        mark('coldRestart',originalPendingContractValid=True,receiptReplayNoDuplicate=True,policyPersisted=True)
        verify_read_after_restart()
        assert not errors,errors
        browser.close()
    usage=api('GET','/usage')
    assert usage and all(row['model'].startswith('MiniMax') for row in usage)
    assert state['codeHashes']=={path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in state['codeHashes']}
    save(stage='verified',usage=usage,chatUsageRecords=len(usage),sourceCodeHashesMatched=True)
    print(json.dumps({'stage':state['stage'],'usageRecords':len(usage),'phases':list(state['phases'])}))
except BaseException as error:
    save(error=type(error).__name__+': '+str(error))
    try:save(usage=api('GET','/usage'))
    except Exception:pass
    raise
finally:
    stack.close()
    save(cleanedUp=all(process.poll() is not None for process in children))
