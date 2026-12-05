"""Real API/Python/Node/MiniMax check of stale full-text source admission."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='index-source-real-'))
report=Path('/tmp/index-source-real.json')
base='http://127.0.0.1:8113/api/v1'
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8113))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='index-source:jobs',JOB_AGENT_QUEUE_KEY='index-source:agent',JOB_EVENTS_CHANNEL_PREFIX='index-source:events:',JOB_CANCEL_PREFIX='index-source:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8113','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 worker=start('python-worker',[python,'-c','import asyncio;from main import main_loop;asyncio.run(main_loop())'],env,root/'services/job-worker')
 marker='SOURCEVALID771982'
 doc=api('POST','/kb/docs',params={'title':'来源失效真实验收','doc_type':'notes'},data={'content':f'第1章\n{marker}记录灯塔维修原预算7319元。\n'})
 save(docId=doc['id'],stage='ingest')
 def ingested():
  return next((j for j in api('GET','/jobs') if j['type']=='kb.ingest' and j['status'] in ['succeeded','failed','dead']),None)
 job=wait_for(ingested,240,'real MiniMax ingest');assert job['status']=='succeeded',job.get('error')
 assert not [j for j in api('GET','/jobs') if j['status']=='running']
 worker.terminate();worker.wait(15)
 before=api('GET','/kb/search',params={'q':marker});assert any(m['docId']==doc['id'] for m in before['matches'])
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8113',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false')
 node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 project=api('POST','/projects',json={'title':'全文索引来源版本验收','format':'manju','market':'cn'})
 def run_search(label):
  task=(f'你自己只读核查，不委派、不写稿件或记忆。先调用kb_search(query="{marker}",sourceScope="documents",limit=5)。'
   '根据本次实际返回说明是否找到正文片段，不凭记忆补全。之后完成FormatSelected、ChunkPolicy和done_check，不创建稿件。')
  run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
  save(stage=label,activeRunId=run['id'])
  def done():
   replay=api('GET','/runs/'+run['id']+'/replay')
   return replay if replay['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
  replay=wait_for(done,600,'real native '+label)
  state[label]={'runId':run['id'],'status':replay['run']['status'],'searches':[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='kb_search']};save()
  assert replay['run']['status']=='succeeded' and state[label]['searches']
  return state[label]
 first=run_search('beforeMutation');assert any(marker in value['result'] for value in first['searches'])
 with sqlite3.connect(folder/'test.db') as db:
  uri=db.execute('SELECT storage_uri FROM knowledgedoc WHERE id=?',(doc['id'],)).fetchone()[0]
  proof=db.execute('SELECT owner,uri_hash,source_hash,file_json FROM kb_index_bindings WHERE doc_id=?',(doc['id'],)).fetchone()
 # Deliberately mutate source bytes while leaving DB hash and actual FTS intact.
 path=Path(uri);assert path.is_file();path.write_text('第1章\n来源现在是新版本，旧预算已撤回。\n')
 after=api('GET','/kb/search',params={'q':marker});assert not after['matches'] and not after['docs']
 with sqlite3.connect(folder/'test.db') as db:
  retained=db.execute('SELECT raw FROM kb_fts WHERE doc_id=?',(doc['id'],)).fetchone()[0]
 assert marker in retained
 last=run_search('afterMutation')
 assert all(json.loads(value['result']).get('hits') == [] for value in last['searches'])
 # Assert model-facing result contains no old source body, not just API UI matches.
 assert all('7319' not in value['result'] for value in last['searches'])
 usage=api('GET','/usage');assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',apiBefore=before,apiAfter=after,retainedOldFts=True,physicalFileMutated=True,
      bindingProof={'owner':proof[0],'uriHash':proof[1],'sourceHash':proof[2],'file':json.loads(proof[3])},usage=usage,chatUsageRecords=len(usage))
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runs':[first['runId'],last['runId']]}))
except Exception as error:
 save(error=str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
