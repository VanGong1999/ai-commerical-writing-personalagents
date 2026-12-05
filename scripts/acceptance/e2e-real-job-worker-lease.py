"""Real process heartbeat/recovery and MiniMax KB analysis, with no mocked responses."""
from real_acceptance_processes import node_binary
import json
import os
import signal
import socket
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
report=Path(os.environ.get('E2E_REPORT','/tmp/job-worker-lease-real.json'))
base='http://127.0.0.1:8111/api/v1'
resume_recovery=os.environ.get('LEASE_E2E_RESUME_RECOVERY')=='1'
resume=os.environ.get('LEASE_E2E_RESUME')=='1' or resume_recovery

class ExistingProcess:
 def __init__(self,pid,folder):
  self.pid=pid
  process=Path('/proc')/str(pid)
  if process.exists():
   values=(process/'environ').read_bytes().split(b'\0')
   assert ('DATABASE_URL=sqlite:///'+str(folder/'lease.db')).encode() in values
 def poll(self):
  try:
   value=(Path('/proc')/str(self.pid)/'stat').read_text().rsplit(')',1)[1].split()[0]
   return 'exited (status unavailable)' if value=='Z' else None
  except FileNotFoundError:return 'exited (status unavailable)'
 def send_signal(self,value):os.kill(self.pid,value)
 def terminate(self):self.send_signal(signal.SIGTERM)
 def wait(self,timeout):
  deadline=time.monotonic()+timeout
  while self.poll() is None:
   if time.monotonic()>deadline:raise subprocess.TimeoutExpired(str(self.pid),timeout)
   time.sleep(.05)
  return self.poll()

if resume:
 state=json.loads(report.read_text());folder=Path(state['folder']).resolve()
 assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('job-worker-lease-real-')
 if state.get('error'):state['earlierHarnessError']=state.pop('error')
 children=[ExistingProcess(p['pid'],folder) for p in state['processes']]
 if resume_recovery:
  assert len(children)==3 and children[0].poll() is None and children[1].poll() is not None and children[2].poll() is None
 else:assert len(children)==2 and all(p.poll() is None for p in children)
else:
 folder=Path(tempfile.mkdtemp(prefix='job-worker-lease-real-'))
 Path('/tmp/job-worker-lease-real-dir').write_text(str(folder))
 state={'mockModel':False,'mockApi':False,'provider':'MiniMax','folder':str(folder),'processes':[]}
 children=[]

def save(**values):
 state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))

def api(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=30);response.raise_for_status();return response.json()

def request(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=30,**kwargs);response.raise_for_status();return response.json()

def job(identity):return next(j for j in api('GET','/jobs') if j['id']==identity)

def wait_for(condition,timeout,label):
 deadline=time.monotonic()+timeout
 while time.monotonic()<deadline:
  result=condition()
  if result:return result
  time.sleep(.15)
 raise TimeoutError(label+'; tracked processes '+str([(p.pid,p.poll()) for p in children]))

def start(name,args,env,cwd):
 log=folder/(name+'.log')
 with log.open('w') as output:
  os.chmod(log,0o600);process=subprocess.Popen(args,env=env,cwd=cwd,stdout=output,stderr=output)
 children.append(process);state['processes'].append({'name':name,'pid':process.pid,'log':str(log)});save()
 return process

if not resume:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8111))!=0,'Dedicated port occupied'
env=dict(os.environ)
env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'lease.db'),REDIS_URL='redis://127.0.0.1:6387/0',
 LLM_DEFAULT_PROVIDER='minimax',SEED_ON_START='false',AGENT_OTEL_ENABLED='false',JOB_WORKER_LEASE_SECONDS='6',
 JOB_QUEUE_KEY='lease-real:jobs',JOB_AGENT_QUEUE_KEY='lease-real:agent',JOB_EVENTS_CHANNEL_PREFIX='lease-real:events:',
 JOB_CANCEL_PREFIX='lease-real:cancel:',GATE_ENGINE_NODE=node_binary(),
 PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'))
env['LLM_MODEL_CONTEXT_WINDOWS']='{"MiniMax-M3.1-Flash":65536}'
python=str(root/'services/api/.venv/bin/python')
try:
 server=children[0] if resume else start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8111','--no-access-log'],env,root/'services/api')
 def ready():
  if server.poll() is not None:raise RuntimeError('API terminated')
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 doc=api('GET','/kb/docs')[0] if resume else request('POST','/kb/docs',params={'title':'真实 Worker 失联恢复验收','doc_type':'notes'},data={'content':
 '第1章 委托\n林舟接到修复旧灯塔的委托，预算7319元。\n第2章 阻碍\n暴雨切断道路，林舟发现旧图纸有误，选择先确认结构再施工。\n第3章 完成\n林舟与同伴修正图纸，灯塔恢复，预算保持7319元。\n'})
 marker=folder/'before-model'
 # A scheduling fault barrier pauses before the real provider call; no model reply
 # or API response is substituted. The first process is killed before inference.
 held="""import asyncio,time
from pathlib import Path
import kb_pipeline
real=kb_pipeline.chat_completion
async def held(*args,**kwargs):
 Path(%r).write_text('before real provider call')
 while True:time.sleep(.05)
kb_pipeline.chat_completion=held
from main import main_loop
asyncio.run(main_loop())
""" % str(marker)
 first=children[1] if resume else start('worker-held',[python,'-c',held],env,root)
 if not resume_recovery:wait_for(marker.exists,60,'pre-model fault barrier during ingest auto-tag')
 ingest=next(j for j in api('GET','/jobs') if j['type']=='kb.ingest')
 analysis=ingest['id']
 save(stage='held',docId=doc['id'],ingestJobId=analysis,recoveryJobId=analysis,
      primaryRecoveryJobType='kb.ingest',barrierStage='auto_tag',harnessCorrection=('Retained original live API/worker; ingest calls auto_tag before standalone analysis.' if resume else None))
 def lease():
  with sqlite3.connect(folder/'lease.db') as connection:
   connection.row_factory=sqlite3.Row
   row=connection.execute('SELECT * FROM jobworkerlease WHERE job_id=?',(analysis,)).fetchone()
   return dict(row) if row else None
 if resume_recovery:
  old=state['heartbeatObserved']['initial']
  children[-1].terminate();children[-1].wait(timeout=15)
  save(reaperTimestampPrecisionFix=True,earlierRecoveryFailure=state.get('earlierHarnessError'))
  second=start('worker-recovery-fixed',[python,str(root/'services/job-worker/main.py')],env,root)
 else:
  old=lease();assert old
  second=start('worker-recovery',[python,str(root/'services/job-worker/main.py')],env,root)
  deadline=time.monotonic()+8
  while time.monotonic()<deadline:
   assert first.poll() is None and second.poll() is None
   assert job(analysis)['status']=='running','another startup stole live work'
   time.sleep(.2)
  live=lease();assert live['execution_id']==old['execution_id'] and live['heartbeat_at']>old['heartbeat_at']
  assert not api('GET','/usage'),'the held worker must not have called a chat model'
  callback=requests.patch(base+'/jobs/'+analysis+'/status',json={'status':'succeeded'},timeout=15)
  assert callback.status_code==409 and job(analysis)['status']=='running'
  save(oldStatusCallbackRejected=True)
  save(liveWorkerPreserved=True,heartbeatObserved={'initial':old,'afterBlockedWait':live},beforeKillChatModelCalls=0,embeddingPreparation='Ingest embedding HTTP requests are real but not included in chat UsageEvent counts.')
  first.send_signal(signal.SIGKILL);first.wait(timeout=10);save(killedWorkerPid=first.pid)
 failed=wait_for(lambda:job(analysis) if job(analysis)['status']=='failed' else None,35,'expired execution recovery')
 assert '心跳' in failed['error'] and lease() is None
 restored=api('GET','/kb/docs/'+doc['id']);assert restored['status']=='failed'
 save(stage='recovered',recoveredJob=failed,recoveredDocStatus=restored['status'])
 retried=request('POST','/jobs/'+analysis+'/retry')
 assert retried['status']=='queued'
 save(stage='real-model-retry')
 terminal=wait_for(lambda:job(analysis) if job(analysis)['status'] in ['succeeded','failed','dead','cancelled'] else None,1200,'actual MiniMax retry')
 assert terminal['status']=='succeeded',terminal.get('error')
 assert terminal['payload']['workerExecutionId']!=old['execution_id']
 assert api('GET','/kb/docs/'+doc['id'])['status']=='ready'
 save(retriedIngestJob=terminal)
 skip_analysis=os.environ.get('LEASE_E2E_SKIP_ANALYSIS')=='1'
 if not skip_analysis:
  standalone=request('POST','/kb/docs/'+doc['id']+'/analyze',json={'analysisScope':'sample'})['jobId']
  save(stage='real-analysis',standaloneAnalysisJobId=standalone)
  analyzed=wait_for(lambda:job(standalone) if job(standalone)['status'] in ['succeeded','failed','dead','cancelled'] else None,1200,'full unmodified actual MiniMax analysis')
  usage=api('GET','/usage')
  reports=api('GET','/kb/docs/'+doc['id']+'/reports')
  save(finalJob=terminal,standaloneAnalysisJob=analyzed,usageEvidence=usage,reportCount=len(reports),reports=reports)
  assert analyzed['status']=='succeeded',analyzed.get('error')
  assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
  assert len(reports)>=10 and lease() is None
  assert api('GET','/kb/docs/'+doc['id'])['status']=='ready'
 else:
  usage=api('GET','/usage');assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
  save(finalJob=terminal,usageEvidence=usage,standaloneAnalysisSkipped=True,reportCount=0)
 save(stage='verified',totalModelCalls=len(usage),apiToWorkerDispatchWithoutRedis=True,
 note='Two real Python workers and real API on a fresh SQLite database. First worker is held before any provider request, heartbeats while its event loop is blocked, then is intentionally killed. Recovery worker fails only the expired execution; author API retry runs real ingest/auto-tag. The default also runs the full unmodified standalone report pipeline; standaloneAnalysisSkipped explicitly labels lifecycle-only final verification.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(timeout=15)
 for record,process in zip(state['processes'],children):record['exitCode']=process.poll()
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'jobId':analysis,'modelCalls':len(usage)}))
except Exception as error:
 save(error=str(error)[:1600],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
