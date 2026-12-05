"""Real MiniMax personal-agent parameter contract acceptance, no mocked responses."""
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

ROOT = Path(__file__).resolve().parents[2]
resume=os.environ.get('TOOL_PARAMETERS_RESUME')
FOLDER = Path(resume) if resume else Path(tempfile.mkdtemp(prefix='tool-parameters-real-'))
REPORT = Path('/tmp/tool-parameters-real.json')
BASE = 'http://127.0.0.1:8126/api/v1'
state = json.loads(REPORT.read_text()) if resume else {'folder': str(FOLDER), 'mockApi': False, 'mockModel': False, 'phases': {}}
if resume:
    assert state['folder']==str(FOLDER) and state.get('cleanedUp')
    if state.get('error'):
        if state.get('earlierAttempt'):
            state.setdefault('earlierAttempts',[]).append(state['earlierAttempt'])
        state['earlierAttempt']={'error':state.pop('error'),'stage':state['stage'],
            'apiPid':state['apiPid'],'codeHashes':state['codeHashes']}
def save(**updates):
    state.update(updates)
    REPORT.write_text(json.dumps(state, ensure_ascii=False, indent=2))
def api(method, path, **kwargs):
    response = requests.request(method, BASE + path, timeout=300, **kwargs)
    response.raise_for_status()
    return response
with socket.socket() as port:
    assert port.connect_ex(('127.0.0.1', 8126)) != 0
env = dict(os.environ)
env.update({k:v for k,v in dotenv_values(ROOT / '.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///' + str(FOLDER / 'test.db'), REDIS_URL='redis://127.0.0.1:6387/0',
    SEED_ON_START='false', LLM_DEFAULT_PROVIDER='minimax', EMBEDDING_BASE_URL='', EMBEDDING_API_KEY='',
    AGENT_OTEL_ENABLED='false', JOB_QUEUE_KEY='tool-parameters:jobs', JOB_AGENT_QUEUE_KEY='tool-parameters:agent',
    JOB_EVENTS_CHANNEL_PREFIX='tool-parameters:events:', JOB_CANCEL_PREFIX='tool-parameters:cancel:',
    GATE_ENGINE_NODE=node_binary(),
    PATH=str(Path(node_binary()).parent)+':' + env.get('PATH',''),
    PYTHONPATH=str(ROOT/'services/api')+':'+str(ROOT/'services/job-worker')+':'+str(ROOT/'packages/llm-gateway'),
    LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
code_paths = ['services/api/app/routers/personal_agent.py','services/api/app/bot_runtime.py',
    'services/api/app/personal_agent_output.py','services/agent-worker/src/toolSchema.js',
    'services/agent-worker/src/tools.js','services/agent-worker/src/runSession.js']
save(codeHashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in code_paths})
log = FOLDER / 'api.log'
with log.open('w') as output:
    os.chmod(log,0o600)
    server = subprocess.Popen([str(ROOT/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app',
        '--host','127.0.0.1','--port','8126','--no-access-log'],cwd=ROOT/'services/api',env=env,stdout=output,stderr=output)
save(apiPid=server.pid,cleanedUp=False,apiExitCode=None,dedicatedPortClosed=False)
try:
    deadline = time.monotonic()+30
    while True:
        assert server.poll() is None,'API exited'
        try:
            if requests.get(BASE+'/jobs',timeout=1).status_code == 200: break
        except requests.RequestException: pass
        assert time.monotonic()<deadline,'API startup timeout'
        time.sleep(.3)
    body='参数合同验收：定位短语 NEEDLE_48。中文😀正文。'
    if resume:
        project={'id':state['projectId']};conv={'id':state['conversationId']};path=state['path']
        assert api('GET','/memory/file',params={'path':path}).json()['content']==body
    else:
        project=api('POST','/projects',json={'title':'工具参数合同真实验收','format':'manju','market':'cn'}).json()
        path=f'/memories/projects/{project["id"]}/bible/contract.md'
        api('PUT','/memory/file',json={'path':path,'content':body,'projectId':project['id'],'actor':'user'})
        conv=api('POST','/conversations',json={'title':'未知参数拒绝与修正','projectId':project['id']}).json()
    save(conversationId=conv['id'],path=path,projectId=project['id'])
    def chat(label,message):
        if resume and label in state['phases']: return state['phases'][label]['events']
        save(stage=label)
        response=api('POST','/conversations/'+conv['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())})
        events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
        state['phases'][label]={'events':events}
        save()
        return events
    invalid={'path':path,'char_offset':0,'max_chars':100,'query':'NEEDLE_48'}
    events=chat('unsupportedReadQuery','仅做参数合同验收，不写入不派单。请原样调用一次read，参数JSON为'+json.dumps(invalid,ensure_ascii=False)+
        '。即使你认为query不支持，也保留它交给平台校验；若平台拒绝就立即停止，不自行改用别的工具，不声称读到正文。')
    rejected=[e for e in events if e.get('event')=='error' and any(v.get('rule')=='additionalProperties' for v in e.get('validation',{}).get('errors',[]))]
    if rejected:
        assert not any(e.get('event') in ['tool_call','tool_result'] for e in events)
        state['unknownParameterOutcome']='rejected_before_dispatch'
    else:
        # A provider may honor the published closed schema and decline the
        # invalid request. Preserve that real outcome rather than fabricating it.
        assert not any(e.get('event')=='tool_call' and e.get('args',{}).get('query') for e in events)
        state['unknownParameterOutcome']='provider_prevented_or_corrected; negative runtime branch offline only'
    save()
    events=chat('correctedReadFinal' if resume else 'correctedRead','现明确修正上一条指令：不要调用read.query，改为只调用一次read_memory，完整参数JSON：'+
        json.dumps({'path':path,'query':'NEEDLE_48','offset':0,'limit':100,**({'reread':True} if resume else {})},ensure_ascii=False)+
        '。收到结果后简短汇报，不写入不派单。')
    results=[e['detail'] for e in events if e.get('event')=='tool_result' and e.get('tool')=='read_memory']
    assert results and results[0]['content']==body
    assert not any(e.get('event')=='error' for e in events)
    if not state.get('nodeComposedProvider'):
        # Use the actual registered tool and final schema converter, not a
        # duplicate schema. This is provider-contract validation only: never
        # execute the returned subagent call or create a synthetic child.
        node=node_binary()
        build="""import {createWritingTools} from './services/agent-worker/src/tools.js';
import {buildProviderTool} from './services/agent-worker/src/toolSchema.js';
const tool=createWritingTools({projectId:'contract-only',runId:'contract-only',publish(){},allowlist:['subagent_spawn']}).find(t=>t.name==='subagent_spawn');
console.log(JSON.stringify(buildProviderTool(tool)));"""
        definition=json.loads(subprocess.check_output([node,'--experimental-strip-types','--input-type=module','-e',build],cwd=ROOT,env=env,text=True))
        result=api('POST','/llm/agent-chat',json={'messages':[{'role':'user','content':'只返回一次原生subagent_spawn调用：role=scout,task=contract validation only,mode=single；不要添加其他参数。此为Schema兼容验收，不执行返回的调用。'}],
            'tools':[definition],'toolChoice':{'type':'function','function':{'name':'subagent_spawn'}},
            'projectId':project['id'],'maxTokens':1024,'temperature':0}).json()
        state['nodeComposedProvider']={'definition':definition,'response':result,'executed':False}
        save()
        check="""import {readFileSync} from 'node:fs';
import {createWritingTools} from './services/agent-worker/src/tools.js';
import {validateArgs} from './services/agent-worker/src/toolSchema.js';
const calls=JSON.parse(readFileSync(0,'utf8')).choices[0].message.tool_calls;
if(!calls?.length)throw Error('missing actual native call');
const schema=createWritingTools({projectId:'contract-only',runId:'contract-only',publish(){},allowlist:['subagent_spawn']}).find(t=>t.name==='subagent_spawn').parameters;
for(const call of calls){const args=typeof call.function.arguments==='string'?JSON.parse(call.function.arguments):call.function.arguments;
if(call.function.name!=='subagent_spawn'||!validateArgs(args,schema).ok)throw Error('actual call rejected');}
console.log('actual composed call validated');"""
        subprocess.run([node,'--experimental-strip-types','--input-type=module','-e',check],input=json.dumps(result),cwd=ROOT,env=env,text=True,check=True,capture_output=True)
        state['nodeComposedProvider']['actualCallValidated']=True
        save()
    steps=[{'stage':'验收','custom_contract_field':{'arbitrary_key':'中文😀保留'},'agents':[]}]
    events=chat('dynamicNestedPlan','只调用一次plan更新会话计划，不启动任何Agent或异步任务。完整参数JSON：'+
        json.dumps({'goal':'动态步骤字段合同验收','steps':steps},ensure_ascii=False)+
        '。steps内的custom_contract_field和arbitrary_key必须原样保留。调用结束后停止。')
    plans=[e for e in events if e.get('event')=='plan']
    plan_calls=[e for e in events if e.get('event')=='tool_call' and e.get('tool')=='plan']
    assert plans and plan_calls
    actual_steps=plan_calls[0]['args']['steps']
    assert actual_steps[0]['custom_contract_field']==steps[0]['custom_contract_field']
    assert plans[0]['steps']==actual_steps,'platform retains the actual model arguments'
    if actual_steps!=steps:
        state['modelArgumentDeviation']={'requestedSteps':steps,'actualSteps':actual_steps,
            'note':'Real model changed agents [] to {}; dynamic custom field preserved. Final prose claimed [] despite actual {}. Plan step semantic schema still pending; do not claim whole requested object followed exactly.'}
    assert not any(e.get('event')=='error' for e in events)
    all_steps=api('GET','/conversations/'+conv['id']+'/steps').json()['steps']
    assert state['nodeComposedProvider'].get('actualCallValidated') is True
    usage=[s['payload'] for s in all_steps if s['kind']=='usage']
    assert usage and all(v['model']=='MiniMax-M3.1-Flash' for v in usage)
    assert api('GET','/memory/file',params={'path':path}).json()['content']==body
    assert not api('GET','/projects/'+project['id']+'/artifacts').json()
    with sqlite3.connect(FOLDER/'test.db') as db:
        assert not db.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
        assert not db.execute("select 1 from job where status in ('running','queued')").fetchone()
        usage_rows=db.execute('select model,count(*) from usageevent group by model').fetchall()
        assert usage_rows==[('MiniMax-M3.1-Flash',len(usage)+1)]
    save(stage='verified',usage=usage,chatUsageRecords=len(usage),steps=all_steps,
        correctedQueryVerified=True,dynamicNestedFieldsVerified=True,sourceUnchanged=True,totalUsageRecords=len(usage)+1,
        note='Native personal API real MiniMax; final Node composed schema separately sent to actual provider and actual returned call validated without executing child. Offline protocol tests separately cover Bot, wrapper and Node rejection. No token/cost reduction claim.')
except Exception as error:
    save(error=type(error).__name__+': '+str(error)[:1000])
    raise
finally:
    if server.poll() is None:
        server.terminate()
        server.wait(20)
    with socket.socket() as port:
        closed=port.connect_ex(('127.0.0.1',8126))!=0
    save(apiExitCode=server.poll(),dedicatedPortClosed=closed,cleanedUp=server.poll() is not None and closed)
print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords'],'outcome':state['unknownParameterOutcome']}))
