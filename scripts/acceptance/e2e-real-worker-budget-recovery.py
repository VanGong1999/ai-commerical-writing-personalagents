"""Retry the existing real exhausted fixture twice; no new provider allowance."""
from real_acceptance_processes import node_binary
import json,os,socket,subprocess,time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2];report=Path('/tmp/worker-budget-real.json')
state=json.loads(report.read_text());assert state['stage']=='verified' and state['cleanedUp']
folder=Path(state['folder']);base='http://127.0.0.1:8128/api/v1';children=[]
def save(**updates):state.update(updates);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=30,**kwargs);response.raise_for_status();return response.json()
def wait_for(check,seconds):
 deadline=time.monotonic()+seconds
 while time.monotonic()<deadline:
  result=check()
  if result:return result
  time.sleep(.3)
 raise TimeoutError('real retry did not reach exhausted boundary')
with socket.socket() as port:assert port.connect_ex(('127.0.0.1',8128))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
node=node_binary()
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='worker-budget:jobs',JOB_AGENT_QUEUE_KEY='worker-budget:agent',JOB_EVENTS_CHANNEL_PREFIX='worker-budget:events:',JOB_CANCEL_PREFIX='worker-budget:cancel:',
 GATE_ENGINE_NODE=node,PATH=str(Path(node).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),
 LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
def start(name,args,environment,cwd):
 log=folder/(name+'.log')
 with log.open('w') as output:
  os.chmod(log,0o600);process=subprocess.Popen(args,cwd=cwd,env=environment,stdout=output,stderr=output)
 children.append(process);state['processes'].append({'name':name,'pid':process.pid,'log':str(log)});save()
 return process
try:
 save(cleanedUp=False)
 server=start('recovery-api',[str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8128','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30)
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8128',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false',AGENT_MAX_PROMPT_TOKENS='1',AGENT_MAX_TURNS='2',AGENT_COMPACT_TRIGGER_TOKENS='60000',AGENT_LLM_COMPACTION='false',AGENT_SESSION_ROOT=str(folder/'sessions'))
 worker=start('recovery-node',[node,'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 job=next(j for j in api('GET','/jobs') if j.get('resultRef')==state['runId'])
 original=api('GET','/runs/'+state['runId']+'/replay')
 original_handoffs=[s for s in original['steps'] if s['kind']=='budget_handoff']
 previous=next(s for s in original_handoffs if s['payload']['phase']=='limit_reached')
 results=[]
 for attempt in range(2):
  retried=api('POST','/jobs/'+job['id']+'/retry')
  assert retried['status']=='queued'
  def ended():
   assert worker.poll() is None
   replay=api('GET','/runs/'+state['runId']+'/replay')
   recovered=[s for s in replay['steps'] if s['kind']=='budget_handoff' and s['payload'].get('recoveryBoundary')]
   current=next(j for j in api('GET','/jobs') if j['id']==job['id'])
   return (replay,recovered,current) if recovered and current['status'] in ['failed','dead'] and replay['run']['status']=='failed' else None
  replay,recovered,current=wait_for(ended,60)
  assert len(recovered)==1
  assert recovered[0]['payload']['previousHandoffStepId']==previous['id']
  assert recovered[0]['payload']['coverage']['uncovered']=='unknown'
  assert not recovered[0]['payload']['coverage']['sources']
  assert len(api('GET','/usage'))==state['chatUsageRecords']==1
  assert len([s for s in replay['steps'] if s['kind']=='model_call'])==1
  results.append({'attempt':attempt+1,'recoveryStepId':recovered[0]['id'],'status':current['status'],'usageCount':1})
  save(recoveryAttempts=results)
 assert results[0]['recoveryStepId']==results[1]['recoveryStepId']
 save(recoveryVerified=True,secondRetryNoDuplicate=True,noProviderRequestsOnRecovery=True,recoveryReplay=replay)
except Exception as error:
 save(recoveryError=type(error).__name__+': '+str(error)[:1200]);raise
finally:
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(20)
 for record in state['processes']:
  match=next((p for p in children if p.pid==record['pid']),None)
  if match is not None:record['exitCode']=match.poll()
 with socket.socket() as port:closed=port.connect_ex(('127.0.0.1',8128))!=0
 save(cleanedUp=all(p.poll() is not None for p in children) and closed)
print(json.dumps({'recoveryVerified':state['recoveryVerified'],'usageCount':state['chatUsageRecords'],'secondRetryNoDuplicate':True}))
