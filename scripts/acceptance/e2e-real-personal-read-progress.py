"""Actual personal-agent read reuse with API restart and controlled context compaction; real MiniMax."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
resume=os.environ.get('PERSONAL_READ_PROGRESS_RESUME')
folder=Path(resume) if resume else Path(tempfile.mkdtemp(prefix='personal-read-progress-real-'))
report=Path('/tmp/personal-read-progress-real.json')
base='http://127.0.0.1:8125/api/v1'
state=json.loads(report.read_text()) if resume else {'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[]}
if resume:
 assert state['folder']==str(folder) and state['stage']=='emptyQueries'
 state['earlierHarnessError']='The fixture passed query to read, whose schema/executor do not implement it. Real result was repeated coverage, not empty. Continue same conversation with read_memory, retain the unsupported-field attempt.'
 state.pop('error',None)
children=[]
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
if not resume:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8125))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='personal-read-progress:jobs',JOB_AGENT_QUEUE_KEY='personal-read-progress:agent',JOB_EVENTS_CHANNEL_PREFIX='personal-read-progress:events:',JOB_CANCEL_PREFIX='personal-read-progress:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 if resume:
  class ExistingProcess:
   def __init__(self,record):
    self.pid=record['pid'];proc=Path('/proc')/str(self.pid)
    assert b'app.main:app' in proc.joinpath('cmdline').read_bytes()
    assert ('DATABASE_URL=sqlite:///'+str(folder/'test.db')).encode() in proc.joinpath('environ').read_bytes().split(b'\0')
   def poll(self):
    proc=Path('/proc')/str(self.pid)
    return 'exited; inherited status unavailable' if not proc.exists() or proc.joinpath('stat').read_text().rsplit(')',1)[1].split()[0]=='Z' else None
   def terminate(self):os.kill(self.pid,15)
   def wait(self,timeout):return wait_for(lambda:self.poll() is not None,timeout,'owned inherited API exit')
  live=[record for record in state['processes'] if Path('/proc',str(record['pid'])).exists() and Path('/proc',str(record['pid']),'stat').read_text().rsplit(')',1)[1].split()[0]!='Z']
  assert len(live)==1
  server=ExistingProcess(live[0]);children.append(server)
 else:
  server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8125','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 if resume:
  conv={'id':state['conversationId']};path=state['path']
  with sqlite3.connect(folder/'test.db') as connection:
   project={'id':connection.execute('select project_id from conversation where id=?',(conv['id'],)).fetchone()[0]}
   assert not connection.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
  body=api('GET','/memory/file',params={'path':path})['content']
 else:
  project=api('POST','/projects',json={'title':'个人助手可见正文与重启复用','format':'manju','market':'cn'})
  path=f'/memories/projects/{project["id"]}/bible/reuse-fixture.md'
  body='中文😀段落。'*7000
  api('PUT','/memory/file',json={'path':path,'content':body,'projectId':project['id'],'actor':'user'})
  conv=api('POST','/conversations',json={'title':'个人助手可见正文复用真实验收','projectId':project['id']})
 def chat(label,message):
  if resume and label in state:return state[label]['events'],state[label]['messages'],state[label]['steps']
  save(stage=label,conversationId=conv['id'],path=path)
  response=requests.post(base+'/conversations/'+conv['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())},timeout=300)
  response.raise_for_status()
  events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
  rows=api('GET','/conversations/'+conv['id']+'/messages')
  steps=api('GET','/conversations/'+conv['id']+'/steps')['steps']
  state[label]={'events':events,'messages':rows,'steps':steps};save()
  return events,rows,steps
 def read_results(events):
  return [event['detail'] for event in events if event.get('event')=='tool_result' and event.get('tool') in ['read','read_memory'] and isinstance(event.get('detail'),dict)]
 def read_args(offset=0,**extra):return {'path':path,'char_offset':offset,'max_chars':400,**extra}
 def request_reads(instructions):
  return '只读，不派单不写入。严格顺序，每收到一次结果再调用下一次，不并行。每次调用read的完整参数JSON依次为：'+json.dumps(instructions,ensure_ascii=False)+'。不要改参数键名，不复述正文，完成后简短报告。'
 def diagnostics(events):return [event for event in events if event.get('event')=='read_progress']
 def new_calls(steps,previous):
  old={row['id'] for row in previous}
  return [row for row in steps if row['kind']=='model_call' and row['id'] not in old]
 def hint_slots(call):return [slot for slot in call['payload']['manifest']['slots'] if slot.get('source')=='read_progress']
 first_events,first_rows,first_steps=chat('firstRead',request_reads([read_args()]))
 first=next(value for value in read_results(first_events) if isinstance(value.get('content'),str))
 assert first['content']==body[:first['endCharOffset']]
 first_message=next(row for row in first_rows if row['role']=='tool' and row['content']==json.dumps(first,ensure_ascii=False,separators=(',',':')))
 assert diagnostics(first_events)[0]['newUnits']==400
 version=first['contentHash']
 if not resume:
  assert not [job for job in api('GET','/jobs') if job['status']=='running']
  with sqlite3.connect(folder/'test.db') as db:assert not db.execute("SELECT 1 FROM agentevent WHERE status IN ('pending','processing')").fetchone()
  server.terminate();server.wait(15)
  server=start('api-restarted',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8125','--no-access-log'],env,root/'services/api')
  wait_for(ready,30,'API restart')
 repeated_events,repeated_rows,repeated_steps=chat('afterRestart',request_reads([read_args(expected_hash=version)]*3))
 repeat_progress=diagnostics(repeated_events)
 assert [value['noNewStreak'] for value in repeat_progress]==[1,2,3]
 assert all(value['newUnits']==0 for value in repeat_progress)
 assert repeat_progress[-1].get('hint')
 repeated_calls=new_calls(repeated_steps,first_steps)
 assert hint_slots(repeated_calls[-1])
 hint_hash=__import__('hashlib').sha256(('【读取诊断】'+repeat_progress[-1]['hint']).encode()).hexdigest()
 assert any(slot['hash']==hint_hash for slot in hint_slots(repeated_calls[-1]))
 repeat_results=read_results(repeated_events)
 assert all(value.get('repeated') for value in repeat_results)
 assert all(len(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode())<=6000 for value in repeat_results)
 advanced_events,advanced_rows,advanced_steps=chat('newRange',request_reads([read_args(400,expected_hash=version)]))
 assert diagnostics(advanced_events)[0]['newUnits']==400
 assert not hint_slots(new_calls(advanced_steps,repeated_steps)[-1])
 if resume:
  reset_events,reset_rows,reset_steps=chat('resetAfterUnsupportedQuery',request_reads([read_args(800,expected_hash=version)]))
  assert diagnostics(reset_events)[0]['newUnits']==400
  baseline_steps=reset_steps
 else:
  baseline_steps=advanced_steps
 empty_args={'path':path,'offset':0,'limit':400,'query':'NO_MATCH_PERSONAL47','expected_hash':version}
 empty_prompt='只读，不写入不派单。严格顺序三次调用read_memory（不是read），每次参数JSON相同：'+json.dumps(empty_args,ensure_ascii=False)+'。每收到一次结果再执行下一次，不并行；完成后简短报告空命中，不能推断整份原文不存在。'
 empty_events,empty_rows,empty_steps=chat('emptyQueriesCorrected',empty_prompt)
 assert [value['noNewStreak'] for value in diagnostics(empty_events)]==[1,2,3]
 assert all(value['status']=='empty' for value in diagnostics(empty_events))
 assert hint_slots(new_calls(empty_steps,baseline_steps)[-1])
 reread_events,reread_rows,reread_steps=chat('intentionalReread',request_reads([read_args(expected_hash=version,reread=True)]))
 assert diagnostics(reread_events)[0]['status']=='intentional_reread'
 assert diagnostics(reread_events)[0]['noNewStreak']==0
 assert not hint_slots(new_calls(reread_steps,empty_steps)[-1])
 # Leave a reference-only latest tool round. Real compaction may retain it,
 # but must remove its now-nonvisible literal body source before new reads.
 ref_events,ref_rows,ref_steps=chat('latestReference',request_reads([read_args(expected_hash=version)]))
 assert read_results(ref_events)[0].get('repeated') is True
 reread_detail=next(value for value in read_results(reread_events) if value.get('content')==first['content'])
 reread_message=next(row for row in reread_rows if row['role']=='tool' and row['content']==json.dumps(reread_detail,ensure_ascii=False,separators=(',',':')) and row['id'] not in {r['id'] for r in empty_rows})
 old_literal_hash=__import__('hashlib').sha256(reread_message['content'].encode()).hexdigest()
 load_code="""from sqlmodel import Session
from app.db import engine
from app.models import Message
import sys
with Session(engine) as session:
 for index in range(12):
  session.add(Message(conversation_id=sys.argv[1],role='user',content='受控验收历史载荷，不包含新任务：'+str(index)+'x'*1800))
 session.commit()
"""
 subprocess.run([python,'-c',load_code,conv['id']],env=env,cwd=root/'services/api',check=True)
 compact_events,compact_rows,compact_steps=chat('afterCompaction',request_reads([read_args(expected_hash=version)]))
 restored=read_results(compact_events)[0]
 assert restored.get('content')==first['content'] and not restored.get('repeated')
 assert diagnostics(compact_events)[0]['newUnits']==400
 compact_calls=new_calls(compact_steps,ref_steps)
 assert compact_calls and not hint_slots(compact_calls[0])
 assert not any(row.get('hash')==old_literal_hash for row in compact_calls[0]['payload']['manifest']['rows'])
 assert any(row.get('id')==reread_message['id'] and row.get('status') in ['removed','summarized'] for row in compact_calls[0]['payload']['manifest']['changes'])
 assert next(row for row in compact_rows if row['id']==reread_message['id'])['content']==reread_message['content']
 progress_steps=[step for step in compact_steps if step['kind']=='read_progress']
 assert len(progress_steps)==(15 if resume else 11)
 assert all('content' not in step['payload'] and 'text' not in step['payload'] for step in progress_steps)
 assert sum(row['role']=='user' for row in compact_rows)==(21 if resume else 19),'only actual requests and twelve labeled author-history load records'
 usage=[step['payload'] for step in compact_steps if step['kind']=='usage']
 assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),restartVerified=True,
      repeatedHintVerified=True,emptyHintVerified=True,advancingClearsHint=True,rereadClearsHint=True,
      compactionVerified=True,syntheticAuthorHistoryLoad=True,persistedReadProgress=len(progress_steps),
      hintHash=hint_hash,fullBytes=len(first_message['content'].encode()),
      repeatedBytes=len(json.dumps(repeat_results[0],ensure_ascii=False,separators=(',',':')).encode()),
      note='All provider/API responses real. API restart restores causal counts from same actual history; system progress slot is budgeted and hash-matched in actual request manifest; new range and explicit nonempty reread clear it; controlled author-only ASCII history causes actual compaction and default full reread. Tool JSON and original author ledger retained; no fabricated user/model messages except explicitly labeled author-history pressure fixture. Plain-text searches and full cross-provider matrix remain outside this JSON-read batch.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords'],'conversationId':conv['id'],'fullBytes':state['fullBytes'],'repeatedBytes':state['repeatedBytes']}))
except Exception as error:
 save(error=type(error).__name__+': '+str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
