"""Actual personal-agent read reuse with API restart and controlled context compaction; real MiniMax."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
resume_first=os.environ.get('PERSONAL_ARTIFACT_RESUME_FIRST')
folder=Path(resume_first) if resume_first else Path(tempfile.mkdtemp(prefix='personal-artifact-real-'))
report=Path('/tmp/personal-artifact-real.json')
base='http://127.0.0.1:8122/api/v1'
state=json.loads(report.read_text()) if resume_first else {'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[]}
if resume_first:
 assert state['folder']==str(folder) and state['stage']=='firstRead'
 state['earlierFirstError']=state.pop('error',None)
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8122))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='personal-artifact:jobs',JOB_AGENT_QUEUE_KEY='personal-artifact:agent',JOB_EVENTS_CHANNEL_PREFIX='personal-artifact:events:',JOB_CANCEL_PREFIX='personal-artifact:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8122','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 if resume_first:
  conv={'id':state['conversationId']}
  with sqlite3.connect(folder/'test.db') as connection:
   project={'id':connection.execute('select project_id from conversation where id=?',(conv['id'],)).fetchone()[0]}
  artifact=api('GET','/projects/'+project['id']+'/artifacts')[0]
  assert artifact['version']==1
  path=artifact['id'];body=artifact['bodyMarkdown']
 else:
  project=api('POST','/projects',json={'title':'个人助手可见正文与重启复用','format':'manju','market':'cn'})
  body='中文😀段落。'*7000
  artifact=api('POST','/projects/'+project['id']+'/artifacts',json={'type':'other','title':'个人助手长稿','bodyMarkdown':body,'bodyJson':{'notes':body}})
  path=artifact['id']
  conv=api('POST','/conversations',json={'title':'个人助手可见正文复用真实验收','projectId':project['id']})
 def chat(label,message):
  save(stage=label,conversationId=conv['id'],path=path)
  response=requests.post(base+'/conversations/'+conv['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())},timeout=300)
  response.raise_for_status()
  events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
  rows=api('GET','/conversations/'+conv['id']+'/messages')
  steps=api('GET','/conversations/'+conv['id']+'/steps')['steps']
  state[label]={'events':events,'messages':rows,'steps':steps};save()
  return events,rows,steps
 def read_results(events):
  return [event['detail'] for event in events if event.get('event')=='tool_result' and event.get('tool')=='read_artifact' and isinstance(event.get('detail'),dict)]
 first_args={'project_id':project['id'],'artifact_id':path,'offset':0,'limit':4000,'field':'bodyMarkdown','expectedVersion':1}
 first_events,first_rows,first_steps=chat('firstRead','只读核查，不派单不写入。实际执行一次read_artifact，参数JSON为：'+json.dumps(first_args,ensure_ascii=False)+'。不要替换键名。之后简短报告nextOffset/contentHash，不复述正文。')
 first=next(value for value in read_results(first_events) if isinstance(value.get('bodyMarkdown'),str))
 assert first['bodyMarkdown']==body[:first['endCharOffset']]
 version=first['contentHash'];end=first['endCharOffset'];partial_start=end-600
 first_message=next(row for row in first_rows if row['role']=='tool' and row['content']==json.dumps(first,ensure_ascii=False,separators=(',',':')))
 assert not [job for job in api('GET','/jobs') if job['status']=='running']
 with sqlite3.connect(folder/'test.db') as db:assert not db.execute("SELECT 1 FROM agentevent WHERE status IN ('pending','processing')").fetchone()
 server.terminate();server.wait(15)
 server=start('api-restarted',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8122','--no-access-log'],env,root/'services/api')
 wait_for(ready,30,'API restart')
 repeat_prompt=(f'只读核查同一稿件，project_id={project["id"]},artifact_id={path}，版本1。严格顺序实际执行四次read_artifact，不并行：'
  '先field="bodyMarkdown",offset=0,limit=4000,expectedVersion=1，观察repeated和reusedRanges；'
  '再同参数加reread=true，确认恢复完整正文；'
  f'再field="bodyMarkdown",offset={partial_start},limit=4000,expectedVersion=1，不传reread，观察部分重叠textSegments；'
  '最后field="bodyJson",offset=0,limit=4000,expectedVersion=1，读取JSON文本。全部不传query，不写入不派单，简短报告。')
 repeat_events,repeat_rows,repeat_steps=chat('afterRestart',repeat_prompt)
 results=read_results(repeat_events)
 repeated=next(value for value in results if value.get('field')=='bodyMarkdown' and value.get('charOffset')==0 and value.get('repeated') is True)
 restored=next(value for value in results if value.get('field')=='bodyMarkdown' and value.get('charOffset')==0 and isinstance(value.get('bodyMarkdown'),str))
 sparse=next(value for value in results if value.get('charOffset')==partial_start and value.get('sparse') is True)
 json_page=next(value for value in results if value.get('field')=='bodyJson' and isinstance(value.get('bodyJson'),str))
 assert restored['bodyMarkdown']==first['bodyMarkdown']
 assert sparse['textSegments']==[{'offset':end,'endCharOffset':sparse['endCharOffset'],'text':body[end:sparse['endCharOffset']]}]
 assert json_page['contentHash']!=version
 first_call_id=first_message['actions'][0]['tool_call_id']
 assert repeated['reusedRanges'][0]['previousToolCallId']==first_call_id
 first_hash=__import__('hashlib').sha256(first_message['content'].encode()).hexdigest()
 repeat_manifests=[step['payload']['manifest'] for step in repeat_steps if step['kind']=='model_call' and step['id'] not in {row['id'] for row in first_steps}]
 assert any(any(row.get('id')==first_message['id'] and row.get('hash')==first_hash for row in manifest['rows']) for manifest in repeat_manifests)
 save(restartVerified=True,firstReadMessageId=first_message['id'],firstReadCallId=first_call_id,
      fullBytes=len(first_message['content'].encode()),repeatBytes=len(json.dumps(repeated,ensure_ascii=False,separators=(',',':')).encode()),
      sparseBytes=len(json.dumps(sparse,ensure_ascii=False,separators=(',',':')).encode()))
 changed_body='新版针PERSONAL43。'+body
 changed=api('PATCH','/projects/'+project['id']+'/artifacts/'+path,json={'expectedVersion':1,'bodyMarkdown':changed_body})
 assert changed['version']==2
 change_prompt=(f'只读，project_id={project["id"]},artifact_id={path}。严格顺序实际执行三次read_artifact：'
  f'第一次field="bodyMarkdown",offset={end},limit=4000,expectedVersion=1，验证旧位置拒绝。'
  '第二次field="bodyMarkdown",offset=0,limit=4000,query="新版针PERSONAL43",expectedVersion=2，重新定位新版。'
  '第三次与第二次参数完全相同，不传reread，观察repeated引用。之后简短报告，不写入不派单。')
 changed_events,changed_rows,changed_steps=chat('afterVersionChange',change_prompt)
 changed_results=read_results(changed_events)
 conflict=next(value for value in changed_results if value.get('error')=='artifact_version_conflict')
 assert conflict['currentVersion']==2 and 'bodyMarkdown' not in conflict
 v2first=next(value for value in changed_results if isinstance(value.get('bodyMarkdown'),str))
 assert v2first['bodyMarkdown']==changed_body[:v2first['endCharOffset']] and v2first['artifact']['version']==2
 assert any(value.get('repeated') and value.get('artifact',{}).get('version')==2 for value in changed_results)
 v2_message=next(row for row in changed_rows if row['role']=='tool' and row['content']==json.dumps(v2first,ensure_ascii=False,separators=(',',':')))
 v2_hash=__import__('hashlib').sha256(v2_message['content'].encode()).hexdigest()
 save(versionChangeVerified=True,v2ReadMessageId=v2_message['id'])
 # Controlled author-history pressure; no fabricated assistant/model/API reply.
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
 compact_args={'project_id':project['id'],'artifact_id':path,'field':'bodyMarkdown','offset':0,'limit':4000,'expectedVersion':2}
 compact_events,compact_rows,compact_steps=chat('afterCompaction','只读核查，不派单不写入。调用read_artifact，参数JSON原样为：'+json.dumps(compact_args,ensure_ascii=False)+'。不要使用camelCase替换project_id/artifact_id；不要传reread或query。不执行其它读取，完成后简短报告。')
 fresh=next(value for value in read_results(compact_events) if value.get('field')=='bodyMarkdown' and value.get('charOffset')==0)
 assert fresh.get('bodyMarkdown')==changed_body[:fresh['endCharOffset']] and fresh.get('repeated') is not True
 calls=[step for step in compact_steps if step['kind']=='model_call' and step['id'] not in {row['id'] for row in changed_steps}]
 assert calls and calls[0]['payload']['manifest']['omitted']==0
 assert not any(row.get('hash')==v2_hash for row in calls[0]['payload']['manifest']['rows'])
 assert any(row.get('id')==v2_message['id'] and row.get('status') in ['removed','summarized'] for row in calls[0]['payload']['manifest']['changes'])
 assert next(row for row in compact_rows if row['id']==v2_message['id'])['content']==v2_message['content']
 all_details=[value for phase in [first_events,repeat_events,changed_events,compact_events] for value in read_results(phase)]
 assert all(len(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode())<=6000 for value in all_details)
 usage=[step['payload'] for step in compact_steps if step['kind']=='usage']
 assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert len(api('GET','/projects/'+project['id']+'/artifacts'))==1
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),maxToolResultBytes=max(len(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()) for value in all_details),compactionVerified=True,syntheticAuthorHistoryLoad=True,
      note='All assistant/model/API responses are real. Only explicitly labeled user-history load is a controlled compaction fixture. Restart and dropped-context reads use the same persisted database; bytes are not billing/token savings.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords'],'conversationId':conv['id'],'fullBytes':state['fullBytes'],'repeatBytes':state['repeatBytes']}))
except Exception as error:
 save(error=type(error).__name__+': '+str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
