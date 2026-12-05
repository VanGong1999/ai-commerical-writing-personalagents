from real_acceptance_processes import node_binary
import json,os,socket,subprocess,time,hashlib
from pathlib import Path
import requests
from dotenv import dotenv_values
root=Path(__file__).resolve().parents[2]
report=Path('/tmp/personal-read-progress-real.json');state=json.loads(report.read_text());assert state['stage']=='verified' and state['cleanedUp']
folder=Path(state['folder']);base='http://127.0.0.1:8125/api/v1'
with socket.socket() as sock:existing=sock.connect_ex(('127.0.0.1',8125))==0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',LLM_DEFAULT_PROVIDER='minimax',
 EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',GATE_ENGINE_NODE=node_binary(),
 PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),
 LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}',AGENT_OTEL_ENABLED='false')
if existing:
 record=state['processes'][-1];proc=Path('/proc')/str(record['pid'])
 assert b'app.main:app' in proc.joinpath('cmdline').read_bytes() and b'8125' in proc.joinpath('cmdline').read_bytes().split(b'\0')
 assert ('DATABASE_URL=sqlite:///'+str(folder/'test.db')).encode() in proc.joinpath('environ').read_bytes().split(b'\0')
 class ExistingProcess:
  pid=record['pid']
  def terminate(self):os.kill(self.pid,15)
  def wait(self,timeout):
   end=time.monotonic()+timeout
   while time.monotonic()<end:
    proc=Path('/proc')/str(self.pid)
    if not proc.exists() or proc.joinpath('stat').read_text().rsplit(')',1)[1].split()[0]=='Z':return 'inherited exit status unavailable'
    time.sleep(.1)
   raise TimeoutError('owned API exit')
 server=ExistingProcess()
else:
 log=folder/'api-final-budget.log'
 with log.open('w') as stream:
  os.chmod(log,0o600);server=subprocess.Popen([str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8125','--no-access-log'],env=env,cwd=root/'services/api',stdout=stream,stderr=stream)
 state['processes'].append({'name':'api-final-budget','pid':server.pid,'log':str(log)})
state.update(stage='final-budget-recheck',cleanedUp=False)
report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
for _ in range(100):
 try:
  if requests.get(base+'/jobs',timeout=1).status_code==200:break
 except requests.RequestException:pass
 time.sleep(.2)
else:raise RuntimeError('final API readiness')
first=next(event['detail'] for event in state['firstRead']['events'] if event.get('event')=='tool_result' and event.get('tool')=='read')
args={'path':state['path'],'char_offset':0,'max_chars':400,'expected_hash':first['contentHash']}
if state.get('finalBudgetRecheck',{}).get('events'):
 state['earlierBudgetRecheck']=state['finalBudgetRecheck']
 state['earlierBudgetRecheck']['note']='Old pressure conversation correctly rejected a further essential request before its third provider call; actual two source repeats completed. This is not an optional-hint omission test.'
import sqlite3
with sqlite3.connect(folder/'test.db') as db:
 project_id=db.execute('select project_id from conversation where id=?',(state['conversationId'],)).fetchone()[0]
 assert not db.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
created=requests.post(base+'/conversations',json={'title':'最终预算代码最小提示复验','projectId':project_id},timeout=30);created.raise_for_status();fresh=created.json()
message='只读，不写入不派单。严格顺序四次调用read，第一次交付原文，之后三次重复，每收到结果再继续，不并行，参数JSON每次相同：'+json.dumps(args,ensure_ascii=False)+'。完成后简短报告，不复述正文。'
response=requests.post(base+'/conversations/'+fresh['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())},timeout=300);response.raise_for_status()
events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
state['finalBudgetRecheck']={'events':events,'conversationId':fresh['id']};report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
progress=[event for event in events if event.get('event')=='read_progress'];assert [event['noNewStreak'] for event in progress]==[0,1,2,3]
steps=requests.get(base+'/conversations/'+fresh['id']+'/steps',timeout=30).json()['steps']
prior={step['id'] for step in state['afterCompaction']['steps']};calls=[step for step in steps if step['kind']=='model_call' and step['id'] not in prior]
expected=hashlib.sha256(('【读取诊断】'+progress[-1]['hint']).encode()).hexdigest()
assert any(slot.get('source')=='read_progress' and slot.get('hash')==expected for slot in calls[-1]['payload']['manifest']['slots'])
assert not [job for job in requests.get(base+'/jobs',timeout=30).json() if job['status']=='running']
state['finalBudgetRecheck'].update(steps=steps,verified=True,hintHash=expected)
all_usage=requests.get(base+'/usage',timeout=30).json();state['usage']=all_usage;state['chatUsageRecords']=len(all_usage)
old_steps=requests.get(base+'/conversations/'+state['conversationId']+'/steps',timeout=30).json()['steps']
state['persistedReadProgress']=sum(step['kind']=='read_progress' for step in [*old_steps,*steps])
state['earlierBudgetRecheck']['steps']=old_steps
server.terminate();server.wait(15)
state.update(stage='verified',cleanedUp=True,finalBudgetCodeRechecked=True);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
print(json.dumps({'finalBudgetCodeRechecked':True,'chatUsageRecords':state['chatUsageRecords'],'progressEvents':state['persistedReadProgress']}))
