"""Real MiniMax/API/Node budget interruption and durable partial-read checkpoint."""
from real_acceptance_processes import node_binary
import hashlib,json,os,socket,sqlite3,subprocess,tempfile,time
from pathlib import Path
import requests
from dotenv import dotenv_values
from playwright.sync_api import sync_playwright,expect

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='worker-budget-real-'))
report=Path('/tmp/worker-budget-real.json')
base='http://127.0.0.1:8128/api/v1';web='http://127.0.0.1:5183'
state={'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[]};children=[]
nested_mode=os.environ.get('WORKER_BUDGET_NESTED')
assert nested_mode in [None,'fork','inline']
state['case']=nested_mode or 'root'
previous=os.environ.get('WORKER_BUDGET_PREVIOUS_REPORT')
if previous:state['earlierAttempt']=json.loads(Path(previous).read_text())
def save(**values):
 state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=30,**kwargs);response.raise_for_status();return response.json()
def wait_for(check,seconds,label):
 deadline=time.monotonic()+seconds
 while time.monotonic()<deadline:
  result=check()
  if result:return result
  time.sleep(.3)
 raise TimeoutError(label)
def start(name,args,env,cwd):
 log=folder/(name+'.log')
 with log.open('w') as out:
  os.chmod(log,0o600);process=subprocess.Popen(args,cwd=cwd,env=env,stdout=out,stderr=out)
 children.append(process);state['processes'].append({'name':name,'pid':process.pid,'log':str(log)});save()
 return process
def ready(process,url):
 assert process.poll() is None,'Owned service exited'
 try:return requests.get(url,timeout=1).status_code==200
 except requests.RequestException:return False
for port in [8128,5183]:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',port))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
node=node_binary()
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='worker-budget:jobs',JOB_AGENT_QUEUE_KEY='worker-budget:agent',JOB_EVENTS_CHANNEL_PREFIX='worker-budget:events:',JOB_CANCEL_PREFIX='worker-budget:cancel:',
 GATE_ENGINE_NODE=node,PATH=str(Path(node).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),
 LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}',VITE_API_BASE='http://127.0.0.1:8128',API_CORS_ORIGINS=web)
paths=['services/agent-worker/src/budgetDelivery.js','services/agent-worker/src/contextCompaction.js',
 'services/agent-worker/src/runSession.js','services/agent-worker/src/tools.js','services/agent-worker/src/runStepLog.js',
 'apps/ai-writing/src/features/agent-chat/stepFormat.ts','services/agent-worker/src/apiClient.js','services/api/app/routers/jobs.py']
save(codeHashes={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths})
try:
 server=start('api',[str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8128','--no-access-log'],env,root/'services/api')
 wait_for(lambda:ready(server,base+'/jobs'),30,'API ready')
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8128',AGENT_SUBAGENT_FORK='false' if nested_mode=='inline' else 'true',AGENT_OTEL_ENABLED='false',
  AGENT_MAX_PROMPT_TOKENS='1',AGENT_MAX_TURNS='2',AGENT_COMPACT_TRIGGER_TOKENS='60000',AGENT_LLM_COMPACTION='false',AGENT_SESSION_ROOT=str(folder/'sessions'))
 worker=start('node-worker',[node,'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 frontend=start('web',[node,str(root/'apps/ai-writing/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5183','--strictPort'],env,root/'apps/ai-writing')
 wait_for(lambda:ready(frontend,web),30,'Web ready')
 project=api('POST','/projects',json={'title':'预算边界阶段交接验收','format':'manju','market':'cn'})
 body='中文😀段落。'*1000
 artifact=api('POST','/projects/'+project['id']+'/artifacts',json={'type':'other','title':'预算只读来源','bodyMarkdown':body})
 args={'artifactId':artifact['id'],'expectedVersion':1,'full':True,'bodyField':'markdown','bodyOffset':0,'bodyLimit':300}
 task=('只读核对，不委派、不创建或修改稿件。必须先调用一次artifact_list，完整参数JSON为'+json.dumps(args,ensure_ascii=False)+
  '。收到结果后才能在下一次模型回复读取第二页bodyOffset=300；每次模型回复只能调用一次工具。预算将尽时如实交接，不能声称全文已读或任务通过验收。')
 if nested_mode:
  task='只委派一次，不自行读取或写入。仅调用一次subagent_spawn(role="scout",required=true,task=以下完整只读任务)，然后如实交接失败，不重试或另开分支。子任务：'+task
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='waiting-budget-stop',runId=run['id'],projectId=project['id'],artifactId=artifact['id'])
 def terminal():
  assert worker.poll() is None,'Worker exited'
  replay=api('GET','/runs/'+run['id']+'/replay')
  return replay if replay['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(terminal,240,'real budget interruption')
 save(stage='inspect',replay=replay)
 assert replay['run']['status']=='failed',replay['run']['status']
 reads=[s for s in replay['steps'] if s['kind']=='tool_result' and s['payload'].get('name')=='artifact_list']
 assert len(reads)==1,'one actual page before budget rejection'
 packet=json.loads(reads[0]['payload']['result'])['artifacts'][0]
 assert packet['bodyMarkdown'].encode('utf-16-le')==body.encode('utf-16-le')[:600]
 handoffs=[s for s in replay['steps'] if s['kind']=='budget_handoff']
 warning=next(s['payload'] for s in handoffs if s['payload']['phase']=='warning')
 checkpoint=next(s['payload'] for s in handoffs if s['payload']['phase']=='limit_reached' and
  (bool(s['payload'].get('child_run_id')) if nested_mode else not s['payload'].get('child_run_id')))
 assert warning['hintIncluded'] is True
 assert checkpoint['reason']=='prompt_budget' and checkpoint['complete'] is False
 assert checkpoint['coverage']['sources'][0]['ranges']==[[0,300]]
 assert checkpoint['coverage']['sources'][0]['offsetUnit']=='UTF-16'
 assert checkpoint['coverage']['uncovered']=='unknown'
 assert not checkpoint['artifacts'],'source artifact is not a run-created delivery'
 assert checkpoint['artifactState']=='observed_versions_only'
 assert api('GET','/runs/'+run['id']+'/artifact-metadata')=={'artifacts':[],'hasMore':False}
 assert len(json.dumps(checkpoint,ensure_ascii=False,separators=(',',':')).encode())<=8192
 assert not any(s['kind']=='done_check' and s['payload'].get('ok') for s in replay['steps'])
 expected_hint="import {budgetWarning} from './services/agent-worker/src/budgetDelivery.js';console.log(budgetWarning({used:0,limit:1,turn:0,maxTurns:2}).message.content);"
 hint=subprocess.check_output([node,'--experimental-strip-types','--input-type=module','-e',expected_hint],cwd=root,text=True).rstrip('\n')
 hint_hash=hashlib.sha256(hint.encode()).hexdigest()
 model_calls=[s for s in replay['steps'] if s['kind']=='model_call']
 assert len(model_calls)==(2 if nested_mode else 1)
 assert any(row.get('hash')==hint_hash for row in model_calls[0]['payload']['manifest']['rows'])
 usage=api('GET','/usage');assert len(usage)==(2 if nested_mode else 1) and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 if nested_mode:
  parent=next(s['payload'] for s in handoffs if s['payload']['phase']=='limit_reached' and not s['payload'].get('child_run_id'))
  assert parent['runId']==run['id'] and not parent['coverage']['sources'],'parent cannot borrow child visible reads'
  assert checkpoint['runId']==checkpoint['child_run_id'] and checkpoint['parent_run_id']==run['id']
  assert api('GET','/runs/'+run['id']+'/artifact-metadata',params={'child_run_id':checkpoint['runId'],'parent_run_id':run['id']})=={'artifacts':[],'hasMore':False}
 assert api('GET','/projects/'+project['id']+'/artifacts')==[artifact]
 job=next(j for j in api('GET','/jobs') if j.get('resultRef')==run['id'])
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
  page.on('pageerror',lambda error:errors.append(str(error)))
  page.goto(web+'/jobs')
  row=page.locator('tr[data-job-id="'+job['id']+'"]')
  row.get_by_role('button',name='执行详情',exact=True).click()
  expect(page.get_by_text('预算阶段交接',exact=True).first).to_be_visible(timeout=15000)
  expect(page.get_by_text('已保存阶段交接；读取范围仅是当前可观察证据，未覆盖范围与剩余验收尚未确认。最终交付状态以验收回执为准。',exact=False).first).to_be_visible()
  page.reload()
  row=page.locator('tr[data-job-id="'+job['id']+'"]')
  row.get_by_role('button',name='执行详情',exact=True).click()
  expect(page.get_by_text('预算阶段交接',exact=True).first).to_be_visible(timeout=15000)
  assert not errors,errors
  screenshot=str(folder/'budget-handoff.png');page.screenshot(path=screenshot,full_page=True)
  browser.close()
 with sqlite3.connect(folder/'test.db') as db:
  assert not db.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),totalIncludingEarlierUsageRecords=len(usage)+state.get('earlierAttempt',{}).get('totalIncludingEarlierUsageRecords',state.get('earlierAttempt',{}).get('chatUsageRecords',0)),checkpoint=checkpoint,hintHash=hint_hash,
  hintInActualRequest=True,readRangeVerified=True,noSecondModelRequest=True,sourceUnchanged=True,
  browserVerified=True,browserReloadVerified=True,pageErrors=errors,screenshot=screenshot,
  note='Isolated fixture weighted prompt limit1 and parent maxTurns2, production limits unchanged. One real MiniMax call per run and actual read, then durable non-success checkpoint before hard stop. Nested cases separately verify parent/child scope and metadata binding. No mocked model/API replies, no new artifact or second provider call per run.')
except Exception as error:
 save(error=type(error).__name__+': '+str(error)[:1600]);raise
finally:
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(20)
 for record,process in zip(state['processes'],children):record['exitCode']=process.poll()
 closed=[]
 for port in [8128,5183]:
  with socket.socket() as check:closed.append(check.connect_ex(('127.0.0.1',port))!=0)
 save(cleanedUp=all(p.poll() is not None for p in children) and all(closed),portsClosed=closed)
print(json.dumps({'stage':state['stage'],'runId':state['runId'],'chatUsageRecords':state['chatUsageRecords']}))
