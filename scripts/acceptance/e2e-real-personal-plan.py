"""Real MiniMax + API + browser plan contract/recovery, no substituted responses."""
from real_acceptance_processes import node_binary
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import tempfile
import time

import requests
from dotenv import dotenv_values
from playwright.sync_api import sync_playwright, expect

root=Path(__file__).resolve().parents[2]
resume=os.environ.get('PERSONAL_PLAN_RESUME')
folder=Path(resume) if resume else Path(tempfile.mkdtemp(prefix='personal-plan-real-'))
report=Path('/tmp/personal-plan-real.json')
base='http://127.0.0.1:8127/api/v1'
web='http://127.0.0.1:5182'
state=json.loads(report.read_text()) if resume else {'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[],'phases':{}}
if resume:
    assert state['folder']==str(folder) and state.get('cleanedUp')
    if state.get('error'):
        state.setdefault('earlierAttempts',[]).append({'stage':state['stage'],'error':state.pop('error'),'codeHashes':state['codeHashes']})
    state['cleanedUp']=False
children=[]
def save(**updates):
    state.update(updates)
    report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
    response=requests.request(method,base+path,timeout=300,**kwargs)
    response.raise_for_status()
    return response
def wait_for(check,seconds,label):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if check():return
        time.sleep(.3)
    raise TimeoutError(label)
def start(name,args,cwd):
    log=folder/(name+'.log')
    with log.open('w') as output:
        os.chmod(log,0o600)
        process=subprocess.Popen(args,cwd=cwd,env=env,stdout=output,stderr=output)
    children.append(process)
    state['processes'].append({'name':name,'pid':process.pid,'log':str(log)})
    save()
    return process
def ready(process,url):
    assert process.poll() is None,'owned service exited'
    try:return requests.get(url,timeout=1).status_code==200
    except requests.RequestException:return False
for port in [8127,5182]:
    with socket.socket() as check:assert check.connect_ex(('127.0.0.1',port))!=0
env=dict(os.environ)
env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
node=node_binary()
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
    LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
    JOB_QUEUE_KEY='personal-plan:jobs',JOB_AGENT_QUEUE_KEY='personal-plan:agent',
    JOB_EVENTS_CHANNEL_PREFIX='personal-plan:events:',JOB_CANCEL_PREFIX='personal-plan:cancel:',
    API_CORS_ORIGINS=web,VITE_API_BASE='http://127.0.0.1:8127',GATE_ENGINE_NODE=node,
    PATH=str(Path(node).parent)+':'+env.get('PATH',''),
    PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),
    LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
paths=['services/api/app/personal_plan.py','services/api/app/routers/personal_agent.py','services/api/app/bot_runtime.py',
    'apps/ai-writing/src/features/agent-chat/planState.ts','apps/ai-writing/src/features/agent-chat/useAgentSession.ts',
    'apps/ai-writing/src/features/agent-chat/ChatThread.tsx']
save(codeHashes={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths})
api_args=[str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8127','--no-access-log']
try:
    server=start('api',api_args,root/'services/api')
    wait_for(lambda:ready(server,base+'/jobs'),30,'API startup')
    frontend=start('web',[node,str(root/'apps/ai-writing/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5182','--strictPort'],root/'apps/ai-writing')
    wait_for(lambda:ready(frontend,web),30,'Web startup')
    if resume:
        project={'id':state['projectId']};conv={'id':state['conversationId']};other={'id':state['otherConversationId']}
        if state.get('phases',{}).get('acceptedPlanFinal') and any(e.get('event')=='error' for e in state['phases']['acceptedPlanFinal']['events']):
            if not state.get('finalConversationId'):
                state['earlierConversationId']=conv['id']
                final=api('POST','/conversations',json={'title':'完整计划最终回执与恢复','projectId':project['id']}).json()
                state['finalConversationId']=final['id']
            conv={'id':state['finalConversationId']}
    else:
        project=api('POST','/projects',json={'title':'计划合同真实验收','format':'manju','market':'cn'}).json()
        conv=api('POST','/conversations',json={'title':'计划数组与刷新恢复','projectId':project['id']}).json()
        other=api('POST','/conversations',json={'title':'无计划的对照会话','projectId':project['id']}).json()
    save(conversationId=conv['id'],otherConversationId=other['id'],projectId=project['id'])
    def chat(label,prompt):
        if resume and label in state['phases']:return state['phases'][label]['events']
        save(stage=label)
        response=api('POST','/conversations/'+conv['id']+'/chat',json={'message':prompt,'clientMessageId':str(time.time_ns())})
        events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
        state['phases'][label]={'events':events}
        save()
        return events
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(web+'/agent?c='+conv['id'])
        expect(page.locator('.chat-thread')).to_be_visible(timeout=30000)
        if not resume:expect(page.locator('.chat-thread__plan')).to_have_count(0)
        bad={'goal':'非法数组验收','steps':[{'stage':'核对','agents':{}}]}
        events=chat('invalidAgents','只做计划参数合同验收，不派单、不写稿。请原样调用一次plan，参数JSON为'+json.dumps(bad,ensure_ascii=False)+
            '。即使agents对象类型看起来不合Schema也请交平台校验，不自行修正。若平台拒绝，立即停止，不声称计划已更新。')
        rejected=[e for e in events if e.get('event')=='error' and any(v.get('path')=='/steps/0/agents' and v.get('rule')=='type' for v in e.get('validation',{}).get('errors',[]))]
        if rejected:
            assert not any(e.get('event') in ['tool_call','tool_result','plan'] for e in events)
            if not resume:expect(page.locator('.chat-thread__plan')).to_have_count(0)
            state['invalidAgentsOutcome']='rejected_before_dispatch'
        else:
            assert not any(e.get('event')=='plan' and any(isinstance(s.get('agents'),dict) for s in e.get('steps',[])) for e in events)
            state['invalidAgentsOutcome']='provider_prevented_or_corrected; negative runtime branch offline only'
        save()
        probe='\n'.join(f'Row {i:02d}: retain record {i*17:04d}; source beta-{99-i:02d}.' for i in range(40))
        args={'goal':'计划字段与恢复验收','steps':[
            {'stage':'核对','name':'查证原文','agents':[],'requiresAck':False,'custom_contract_field':{'arbitrary_key':'中文😀保留','retention_probe':probe}},
            {'stage':'候选','name':'候选安排','agents':['orch.writing'],'requiresAck':True}]}
        phase='acceptedPlanVerified' if state.get('finalConversationId') else 'acceptedPlanFinal' if resume else 'acceptedPlan'
        events=chat(phase,'现在明确修正：只记录计划，不启动任何任务。仅调用一次plan，完整JSON为'+json.dumps(args,ensure_ascii=False)+
            '。agents保持数组，requiresAck保持布尔值，动态字段原样保留。收到结果后以平台JSON回执为准简短说明计划已记录、任务未启动。')
        assert not any(e.get('event')=='error' for e in events)
        call=next(e for e in events if e.get('event')=='tool_call' and e.get('tool')=='plan')
        result=next(e['detail'] for e in events if e.get('event')=='tool_result' and e.get('tool')=='plan')
        plan_event=next(e for e in events if e.get('event')=='plan')
        assert call['args']['steps']==result['steps']==plan_event['steps']
        actual=call['args']['steps']
        assert actual[0]['agents']==[] and actual[0]['requiresAck'] is False
        assert actual[0]['custom_contract_field']['arbitrary_key']=='中文😀保留'
        assert actual[1]==args['steps'][1]
        if actual!=args['steps']:
            state['modelArgumentDeviation']={'requestedSteps':args['steps'],'actualSteps':actual,'note':'Actual receipt preservation is verified independently of exact provider copying; keep this deviation.'}
        assert result['executionStatus']=='planned' and result['ok'] is True
        rows=api('GET','/conversations/'+conv['id']+'/messages').json()
        tool=next(row for row in reversed(rows) if row['role']=='tool' and row['actions'][0]['name']=='plan')
        assert json.loads(tool['content'])==result
        assert len(tool['content'].encode())<=6000
        steps=api('GET','/conversations/'+conv['id']+'/steps').json()['steps']
        persisted=next(s for s in reversed(steps) if s['kind']=='dispatch' and s['payload'].get('event')=='plan')
        assert persisted['payload']['steps']==actual
        assert len(tool['content'])>1200,'actual receipt must exercise micro-compaction threshold'
        digest=hashlib.sha256(tool['content'].encode()).hexdigest()
        latest_model=next(s for s in reversed(steps) if s['kind']=='model_call')
        assert any(row.get('hash')==digest for row in latest_model['payload']['manifest']['rows'])
        later=chat('afterAnotherTool','只调用一次list_projects(count_only=true)核对项目数量，然后停止。不要改计划、不要派单。')
        assert not any(e.get('event')=='error' for e in later)
        later_steps=api('GET','/conversations/'+conv['id']+'/steps').json()['steps']
        later_model=next(s for s in reversed(later_steps) if s['kind']=='model_call')
        assert any(row.get('hash')==digest for row in later_model['payload']['manifest']['rows']), 'full prior plan survives another actual tool round'
        card=page.locator('.chat-thread__plan')
        expect(card).to_be_visible(timeout=20000)
        expect(card).to_contain_text(args['goal'])
        expect(card).to_contain_text('实际执行以任务状态为准')
        expect(card.locator('li')).to_have_count(2)
        expect(card.locator('li').nth(0)).not_to_contain_text('需确认')
        expect(card.locator('li').nth(1)).to_contain_text('需确认')
        page.reload()
        expect(card).to_contain_text(args['goal'],timeout=20000)
        page.goto(web+'/agent?c='+other['id'])
        expect(page.locator('.chat-thread')).to_be_visible(timeout=20000)
        expect(card).to_have_count(0)
        page.goto(web+'/agent?c='+conv['id'])
        expect(card).to_contain_text(args['goal'],timeout=20000)
        assert not api('GET','/jobs').json()
        with sqlite3.connect(folder/'test.db') as db:
            assert not db.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
            assert db.execute('select count(*) from agentrun').fetchone()[0]==0
        # Release the browser's indefinite SSE requests before a graceful cold
        # restart. This tests durable reload, not an active-stream SIGKILL race.
        page.goto('about:blank')
        server.terminate();server.wait(20)
        server=start('api-restarted',api_args,root/'services/api')
        wait_for(lambda:ready(server,base+'/jobs'),30,'API cold restart')
        page.goto(web+'/agent?c='+conv['id'])
        expect(card).to_contain_text(args['goal'],timeout=20000)
        expect(card.locator('li')).to_have_count(2)
        screenshot=str(folder/'plan-restored.png')
        card.scroll_into_view_if_needed()
        page.screenshot(path=screenshot,full_page=True)
        assert not errors,errors
        steps_after=api('GET','/conversations/'+conv['id']+'/steps').json()['steps']
        assert next(s for s in steps_after if s['id']==persisted['id'])==persisted
        usages=[s['payload'] for s in steps_after if s['kind']=='usage']
        assert usages and all(row['model']=='MiniMax-M3.1-Flash' for row in usages)
        with sqlite3.connect(folder/'test.db') as db:
            total=db.execute('select model,count(*) from usageevent group by model').fetchall()
        assert len(total)==1 and total[0][0]=='MiniMax-M3.1-Flash'
        save(stage='verified',usage=usages,chatUsageRecords=len(usages),totalFixtureUsageRecords=total[0][1],receipt=result,receiptHash=digest,
            receiptBytes=len(tool['content'].encode()),persistedPlanStepId=persisted['id'],
            liveCardVerified=True,reloadVerified=True,conversationIsolationVerified=True,apiRestartVerified=True,
            completeReceiptInActualModelManifest=True,receiptPreservedAfterAnotherTool=True,noTasksStarted=True,pageErrors=errors,screenshot=screenshot)
        browser.close()
except Exception as error:
    save(error=type(error).__name__+': '+str(error)[:1600])
    raise
finally:
    for process in reversed(children):
        if process.poll() is None:process.terminate();process.wait(20)
    for record in state['processes']:
        process=next((p for p in children if p.pid==record['pid']),None)
        if process is not None:record['exitCode']=process.poll()
    closed=[]
    for port in [8127,5182]:
        with socket.socket() as check:closed.append(check.connect_ex(('127.0.0.1',port))!=0)
    save(cleanedUp=all(p.poll() is not None for p in children) and all(closed),portsClosed=closed)
print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords'],'invalidAgentsOutcome':state['invalidAgentsOutcome']}))
