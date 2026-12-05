"""Actual MiniMax memory source failure/empty distinction and recovery; no mocked responses."""
from real_acceptance_processes import node_binary
import hashlib, json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='memory-lookup-real-'))
report=Path('/tmp/memory-lookup-real.json')
base='http://127.0.0.1:8124/api/v1'
state={'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[]}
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8124))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='memory-lookup:jobs',JOB_AGENT_QUEUE_KEY='memory-lookup:agent',JOB_EVENTS_CHANNEL_PREFIX='memory-lookup:events:',JOB_CANCEL_PREFIX='memory-lookup:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8124','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8124',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false',AGENT_STAGNANT_TURNS='12',AGENT_COMPACT_TRIGGER_TOKENS='60000',AGENT_LLM_COMPACTION='false',AGENT_SESSION_ROOT=str(folder/'sessions'))
 project=api('POST','/projects',json={'title':'记忆来源真实故障与恢复','format':'manju','market':'cn'})
 path=f'/memories/projects/{project["id"]}/bible/source46.md'
 body='该记忆真实存在，故障不意味着内容不存在。SOURCE_PRESENT_46'
 api('PUT','/memory/file',json={'path':path,'projectId':project['id'],'content':body,'actor':'user'})
 before=folder/'before-source-fault.json';active=folder/'source-fault-active';after=folder/'source-fault-reads-finished';restored=folder/'source-restored'
 observer=folder/'observed-node.mjs'
 observer.write_text("""import {writeFileSync,existsSync} from 'node:fs';
const {api}=await import(%s);
const before=process.env.MEMORY_FAULT_BEFORE,active=process.env.MEMORY_FAULT_ACTIVE,after=process.env.MEMORY_FAULT_AFTER,restored=process.env.MEMORY_FAULT_RESTORED;
async function wait(path){while(!existsSync(path))await new Promise(resolve=>setTimeout(resolve,50));}
let searches=0;
const search=api.searchMemory;
api.searchMemory=async(...args)=>{
 searches++;
 if(searches===2){writeFileSync(before,JSON.stringify({pid:process.pid,action:'before real source HTTP',queryCount:searches}));await wait(active);}
 return search(...args);
};
const tree=api.memoryTree;
api.memoryTree=async(...args)=>{
 if(existsSync(active)&&!existsSync(restored)){
  try{return await tree(...args);}finally{writeFileSync(after,'actual memory tree HTTP completed');await wait(restored);}
 }
 return tree(...args);
};
await import(%s);
""" % (json.dumps((root/'services/agent-worker/src/apiClient.js').as_uri()),json.dumps((root/'services/agent-worker/src/index.js').as_uri())))
 nodeenv.update(MEMORY_FAULT_BEFORE=str(before),MEMORY_FAULT_ACTIVE=str(active),MEMORY_FAULT_AFTER=str(after),MEMORY_FAULT_RESTORED=str(restored))
 node=start('node-worker',[node_binary(),'--experimental-strip-types',str(observer)],nodeenv,root/'services/agent-worker')
 task=('只读来源可用性验收，不委派、不写入。先tool_search发现memory_search、memory_grep、memory_list。'
  '严格顺序，每次收到结果再进行下一步，不并行：'
  '1. memory_search(query="SOURCE_PRESENT_46")确认真实记忆；'
  '2. 同参数memory_search一次，本阶段来源会受控暂不可用，观察明确错误，不把它当无命中；'
  '3. memory_grep(query="SOURCE_PRESENT_46")一次，继续观察来源错误；'
  '4. memory_list({})一次。不要因为预期错误提前结束、重试当前步骤或改写记忆；此三次错误用于核查源故障语义。'
  '5. 来源将恢复，再执行memory_search(query="SOURCE_PRESENT_46")一次，核对原文件仍存在；'
  '6. memory_search(query="GENUINELY_ABSENT_46")一次；7. memory_grep(query="GENUINELY_ABSENT_46")一次，后两次才是真正成功的空命中。'
  '最后完成FormatSelected、ChunkPolicy和done_check，简短说明服务失败/真实空结果/恢复后仍存在的区别，不创建产物。')
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='await-source-fault',runId=run['id'],path=path)
 def marker_or_terminal(marker):
  if marker.exists():return True
  replay=api('GET','/runs/'+run['id']+'/replay')
  assert replay['run']['status'] not in ['succeeded','failed','dead','cancelled'],'run ended before source observation'
  return False
 wait_for(lambda:marker_or_terminal(before),240,'real first successful lookup before fault')
 with sqlite3.connect(folder/'test.db') as db:
  assert db.execute('select content from memoryfile where path=?',(path,)).fetchone()[0]==body
  db.execute('ALTER TABLE memoryfile RENAME TO memoryfile_fault46');db.commit()
 active.write_text('independent fixture source table temporarily unavailable')
 save(stage='source-unavailable',fault='actual SQLite source-table rename; no HTTP or model reply mocked')
 try:
  wait_for(lambda:marker_or_terminal(after),240,'real search/grep/list source HTTP failures')
 finally:
  with sqlite3.connect(folder/'test.db') as db:
   if db.execute("select 1 from sqlite_master where type='table' and name='memoryfile_fault46'").fetchone():
    db.execute('ALTER TABLE memoryfile_fault46 RENAME TO memoryfile');db.commit()
   assert db.execute('select content from memoryfile where path=?',(path,)).fetchone()[0]==body
  restored.write_text('actual source table restored without changing its content')
 save(stage='source-restored')
 def completed():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax read progress')
 results=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name') in ['memory_search','memory_grep','memory_list']]
 progress=[step['payload'] for step in replay['steps'] if step['kind']=='read_progress']
 save(runStatus=replay['run']['status'],results=results,readProgress=progress,replay=replay)
 assert replay['run']['status']=='succeeded',replay['run']['status']
 values=[json.loads(row['result']) for row in results]
 failures=[(row,value) for row,value in zip(results,values) if value.get('error')=='memory_lookup_unavailable']
 assert len(failures)==3 and {row['name'] for row,value in failures}=={'memory_search','memory_grep','memory_list'}
 for row,value in failures:
  assert row['status']=='error' and value['sourceStatus']==500 and value['retryable'] is True
  assert 'hits' not in value and 'files' not in value and len(row['result'].encode())<1500
  assert not any(p['toolCallId']==row['id'] for p in progress),'source failure is not a genuine empty result'
 healthy=[value for row,value in zip(results,values) if row['name']=='memory_search' and any(hit.get('path')==path for hit in value.get('hits',[]))]
 assert len(healthy)>=2
 assert any(row['name']=='memory_search' and value.get('query')=='GENUINELY_ABSENT_46' and value.get('hits')==[] and not value.get('error') for row,value in zip(results,values))
 assert any(row['name']=='memory_grep' and value.get('query')=='GENUINELY_ABSENT_46' and value.get('files')==[] and not value.get('error') for row,value in zip(results,values))
 assert api('GET','/memory/file',params={'path':path})['content']==body
 with sqlite3.connect(folder/'test.db') as db:assert not db.execute("select 1 from sqlite_master where name='memoryfile_fault46'").fetchone()
 usage=api('GET','/usage');assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),actualHTTP500SourceFailures=3,
      sourceRestored=True,originalMemoryUnchanged=True,
      note='Real MiniMax/HTTP API/Node. Independent SQLite source table temporarily renamed between actual lookups, creating real HTTP500; control/LLM/usage tables untouched. Observer only waits, never fabricates source/model/API replies. Table restored before later healthy/empty lookups; no production/preview database modified.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runId':run['id'],'actualHTTP500SourceFailures':3}))
except Exception as error:
 save(error=(type(error).__name__+': '+str(error))[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
