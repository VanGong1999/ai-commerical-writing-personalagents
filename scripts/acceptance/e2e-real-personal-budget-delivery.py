"""Real personal-agent turn/context budget handoff and browser recovery."""
from real_acceptance_processes import node_binary
import hashlib,json,os,socket,sqlite3,subprocess,tempfile,time
from pathlib import Path
import requests
from dotenv import dotenv_values
from playwright.sync_api import sync_playwright,expect

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='personal-budget-real-'))
report=Path(os.environ.get('PERSONAL_BUDGET_REPORT','/tmp/personal-budget-real-final.json'))
base='http://127.0.0.1:8129/api/v1';web='http://127.0.0.1:5184'
state={'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[],'phases':{}};children=[]
def save(**values):
 state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=300,**kwargs);response.raise_for_status();return response
def wait_for(check,seconds,label):
 deadline=time.monotonic()+seconds
 while time.monotonic()<deadline:
  result=check()
  if result:return result
  time.sleep(.3)
 raise TimeoutError(label)
def start(name,args,environment,cwd):
 log=folder/(name+'.log')
 with log.open('w') as output:
  os.chmod(log,0o600);process=subprocess.Popen(args,cwd=cwd,env=environment,stdout=output,stderr=output)
 children.append(process);state['processes'].append({'name':name,'pid':process.pid,'log':str(log)});save()
 return process
def ready(process,url):
 assert process.poll() is None,'Owned service exited'
 try:return requests.get(url,timeout=1).status_code==200
 except requests.RequestException:return False
for port in [8129,5184]:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',port))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
node=node_binary()
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='personal-budget:jobs',JOB_AGENT_QUEUE_KEY='personal-budget:agent',JOB_EVENTS_CHANNEL_PREFIX='personal-budget:events:',JOB_CANCEL_PREFIX='personal-budget:cancel:',
 GATE_ENGINE_NODE=node,PATH=str(Path(node).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),
 LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}',PERSONAL_AGENT_MAX_TURNS='2',
 VITE_API_BASE='http://127.0.0.1:8129',API_CORS_ORIGINS=web)
paths=['services/api/app/personal_budget_delivery.py','services/api/app/routers/personal_agent.py',
 'services/api/app/bot_runtime.py','services/api/app/context_manifest.py','services/api/app/settings.py',
 'services/api/app/llm_service.py','packages/llm-gateway/llm_gateway/client.py']
save(codeHashes={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths})
api_args=[str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8129','--no-access-log']
try:
 server=start('api',api_args,env,root/'services/api');wait_for(lambda:ready(server,base+'/jobs'),30,'API startup')
 frontend=start('web',[node,str(root/'apps/ai-writing/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5184','--strictPort'],env,root/'apps/ai-writing')
 wait_for(lambda:ready(frontend,web),30,'Web startup')
 project=api('POST','/projects',json={'title':'个人助手预算交接验收','format':'manju','market':'cn'}).json()
 conv=api('POST','/conversations',json={'title':'分页未完成与预算交接','projectId':project['id']}).json()
 path=f'/memories/projects/{project["id"]}/bible/budget-read.md';body='原文编号段落😀。'*1000
 api('PUT','/memory/file',json={'path':path,'content':body,'projectId':project['id'],'actor':'user'})
 save(projectId=project['id'],conversationId=conv['id'],path=path)
 def chat(label,message):
  save(stage=label)
  response=api('POST','/conversations/'+conv['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())})
  events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
  state['phases'][label]={'events':events};save();return events
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
  page.on('pageerror',lambda error:errors.append(str(error)))
  page.goto(web+'/agent?c='+conv['id']);expect(page.locator('.chat-thread')).to_be_visible(timeout=30000)
  instructions=[{'path':path,'offset':i*400,'limit':400} for i in range(5)]
  prompt=('只读，不派单不写入。严格逐轮调用read_memory，每条模型回复只调用一次工具；收到上一页结果再读下一页。'
   '先依次读取前两页，再尽可能继续后三页；遇到平台回合上限必须保留实际已读/未覆盖范围，不称全文完成。完整参数依次为：'+json.dumps(instructions,ensure_ascii=False)+
   '。不要tool_search，不改参数，不复述正文。')
  events=chat('turnLimit',prompt)
  results=[e['detail'] for e in events if e.get('event')=='tool_result' and e.get('tool')=='read_memory']
  assert len(results)==2,'two actual sequential read pages before configured turn boundary'
  for i,row in enumerate(results):
   assert row['charOffset']==i*400 and row['endCharOffset']==i*400+400
   assert row['content']==body[i*400:i*400+400]
  handoffs=[e for e in events if e.get('event')=='budget_handoff']
  stopped=next(e for e in handoffs if e['phase']=='limit_reached' and e['reason']=='turn_budget')
  assert stopped['complete'] is False and stopped['coverage']['uncovered']=='unknown'
  assert sorted(r['ranges'] for r in stopped['coverage']['sources'])==[[[0,400]],[[400,800]]]
  assert next(e for e in events if e.get('event')=='done')['complete'] is False
  steps=api('GET','/conversations/'+conv['id']+'/steps').json()['steps']
  persisted=[s for s in steps if s['kind']=='budget_handoff']
  assert len(persisted)>=2
  assert handoffs==[s['payload'] for s in persisted],'live and stored checkpoint must be identical'
  assert all(len(json.dumps(s['payload']).encode())<=8192 for s in persisted)
  assert all(len(json.dumps(s['payload'],ensure_ascii=False,separators=(',',':')).encode())<=8192 for s in persisted)
  calls=[s for s in steps if s['kind']=='model_call'];assert len(calls)==2
  assert all(s['payload']['manifest'].get('budgetDeliveryHint')=='included' for s in calls)
  assert all(any(slot.get('source')=='budget_delivery' for slot in s['payload']['manifest']['slots']) for s in calls)
  usage=api('GET','/usage').json();assert len(usage)==2 and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
  expect(page.get_by_text('预算阶段交接',exact=True).first).to_be_visible(timeout=15000)
  expect(page.get_by_text('本轮已达到回合上限',exact=False).first).to_be_visible(timeout=15000)
  page.reload();expect(page.get_by_text('预算阶段交接',exact=True).first).to_be_visible(timeout=15000)
  screenshot=str(folder/'turn-handoff.png');page.screenshot(path=screenshot,full_page=True)
  page.goto('about:blank')
  server.terminate();server.wait(20)
  small=dict(env);small['LLM_MODEL_CONTEXT_WINDOWS']='{"MiniMax-M3.1-Flash":12000}'
  server=start('api-small-window',api_args,small,root/'services/api');wait_for(lambda:ready(server,base+'/jobs'),30,'API cold restart')
  refused=chat('contextLimit','继续核对第三页，但必须服从平台预算；若窗口不足，保存交接并停止，不重放前两页。')
  assert any(e.get('event')=='error' and e.get('code')=='context_budget_exceeded' for e in refused)
  assert not any(e.get('event')=='tool_call' for e in refused)
  context=next(e for e in refused if e.get('event')=='budget_handoff' and e['phase']=='limit_reached')
  assert context['reason']=='context_budget' and context['complete'] is False
  assert len(api('GET','/usage').json())==2,'pre-provider rejection must not be billed'
  steps_after=api('GET','/conversations/'+conv['id']+'/steps').json()['steps']
  assert len([s for s in steps_after if s['kind']=='model_call'])==2
  page.goto(web+'/agent?c='+conv['id']);expect(page.get_by_text('预算阶段交接',exact=True).first).to_be_visible(timeout=15000)
  page.reload();expect(page.get_by_text('预算阶段交接',exact=True).first).to_be_visible(timeout=15000)
  final_screenshot=str(folder/'context-handoff.png');page.screenshot(path=final_screenshot,full_page=True)
  assert not errors,errors
  browser.close()
 assert api('GET','/memory/file',params={'path':path}).json()['content']==body
 assert not api('GET','/projects/'+project['id']+'/artifacts').json()
 with sqlite3.connect(folder/'test.db') as db:
  assert not db.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
  assert db.execute('select count(*) from usageevent').fetchone()[0]==2
  assert db.execute("select max(length(cast(payload as blob))) from runstep where kind='budget_handoff'").fetchone()[0]<=8192
 save(stage='verified',usage=usage,chatUsageRecords=2,turnHandoff=stopped,contextHandoff=context,
  persistedHandoffs=[s for s in steps_after if s['kind']=='budget_handoff'],
  realSequentialPages=True,hintInActualRequests=True,contextRejectedBeforeProvider=True,coldRestartVerified=True,
  browserLiveVerified=True,browserReloadVerified=True,sourceUnchanged=True,pageErrors=errors,
  screenshots=[screenshot,final_screenshot],
  note='Actual MiniMax/HTTP/browser. Isolated max2 user-turn tool-loop attempts, then cold API with smaller deployment window12000; production defaults unchanged. Two actual pages, unknown remaining scope, no model call on local budget refusal. Legacy fallback/Bot/gateway error controls separately exercised offline, not counted as provider calls.')
except Exception as error:
 save(error=type(error).__name__+': '+str(error)[:1600]);raise
finally:
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(20)
 for record,process in zip(state['processes'],children):record['exitCode']=process.poll()
 closed=[]
 for port in [8129,5184]:
  with socket.socket() as check:closed.append(check.connect_ex(('127.0.0.1',port))!=0)
 save(cleanedUp=all(p.poll() is not None for p in children) and all(closed),portsClosed=closed)
print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords'],'conversationId':state['conversationId']}))
