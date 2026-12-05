"""Actual MiniMax native overlapping KB reads; no mock API/model responses."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='sparse-read-real-'))
report=Path('/tmp/sparse-read-real.json')
base='http://127.0.0.1:8114/api/v1'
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8114))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='sparse-read:jobs',JOB_AGENT_QUEUE_KEY='sparse-read:agent',JOB_EVENTS_CHANNEL_PREFIX='sparse-read:events:',JOB_CANCEL_PREFIX='sparse-read:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8114','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 worker=start('python-worker',[python,'-c','import asyncio;from main import main_loop;asyncio.run(main_loop())'],env,root/'services/job-worker')
 marker='SPARSEREAD558812'
 body=''.join('中😀文段。' for _ in range(600))
 body=body[:1000]+marker+'新增区间预算7319元。'+body[1000:]
 doc=api('POST','/kb/docs',params={'title':'部分重叠读取真实验收','doc_type':'notes'},data={'content':body})
 save(docId=doc['id'],stage='ingest')
 def ingested():
  return next((j for j in api('GET','/jobs') if j['type']=='kb.ingest' and j['status'] in ['succeeded','failed','dead']),None)
 job=wait_for(ingested,240,'real MiniMax ingest');assert job['status']=='succeeded',job.get('error')
 assert not [j for j in api('GET','/jobs') if j['status']=='running']
 worker.terminate();worker.wait(15)
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8114',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false')
 node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 project=api('POST','/projects',json={'title':'部分重叠读取与显式重读验收','format':'manju','market':'cn'})
 task=(f'由你自己只读核查，不委派、不写稿件或记忆。上传文档ID是{doc["id"]}。'
  '严格按顺序进行三次kb_read，sourceScope全部为documents，不传query：'
  '第一次offset=0,limit=1200。检查返回后，第二次offset=600,limit=1200，带第一次返回的expectedHash。'
  '检查第二次textSegments新增范围和reusedRanges已读引用。第三次使用第二次完全相同的参数加reread=true，恢复该范围的完整正文。'
  '每次收到结果之后再执行下一次，不要并行读取。确认三次完成后执行FormatSelected、ChunkPolicy和done_check，不创建稿件。')
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='native-reads',runId=run['id'])
 def completed():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax overlapping reads')
 reads=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='kb_read']
 calls=[step['payload'] for step in replay['steps'] if step['kind']=='tool_call' and step['payload'].get('name')=='kb_read']
 save(runStatus=replay['run']['status'],reads=reads,calls=calls)
 assert replay['run']['status']=='succeeded' and len(reads)>=3
 values=[json.loads(read['result']) for read in reads]
 first=next(v for v in values if v.get('offset')==0 and isinstance(v.get('text'),str))
 sparse=next(v for v in values if v.get('offset')==600 and v.get('sparse') is True)
 full=next(v for v in values if v.get('offset')==600 and isinstance(v.get('text'),str))
 # Body is compared in Python Unicode code points, matching API offset units.
 assert sparse['textSegments']==[{'offset':1200,'endCharOffset':1800,'text':body[1200:1800]}]
 assert sparse['reusedRanges'][0]['offset']==600 and sparse['reusedRanges'][0]['endCharOffset']==1200
 assert full['text']==body[600:1800] and first['text']==body[:1200]
 sparse_bytes=len(json.dumps(sparse,ensure_ascii=False,separators=(',',':')).encode())
 full_bytes=len(json.dumps(full,ensure_ascii=False,separators=(',',':')).encode())
 assert sparse_bytes<full_bytes and sparse_bytes<=8192
 memory_path=f'/memories/projects/{project["id"]}/bible/sparse-fixture.md'
 memory_body='中😀文段。'*1800
 api('PUT','/memory/file',json={'path':memory_path,'content':memory_body,'projectId':project['id'],'actor':'user'})
 memory_task=(f'只读核查项目记忆，不委派、不修改任何内容。目标路径{memory_path}。'
  '严格顺序：先memory_get(path=目标路径,charOffset=0)；收到结果后调用bible_read(path=同一路径,charOffset=600,expectedHash=第一次contentHash)；'
  '收到结果后观察textSegments和reusedRanges，再memory_get(path=同一路径,charOffset=600,expectedHash=同一哈希,reread=true)。'
  '不传query；每次收到结果再进行下一步，不并行。完成后执行FormatSelected、ChunkPolicy和done_check，不创建稿件。')
 memory_run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':memory_task}})
 save(stage='native-memory',memoryRunId=memory_run['id'])
 def memory_done():
  value=api('GET','/runs/'+memory_run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 memory_replay=wait_for(memory_done,600,'actual MiniMax memory overlap')
 memory_reads=[step['payload'] for step in memory_replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name') in ['memory_get','bible_read']]
 memory_values=[json.loads(read['result']) for read in memory_reads]
 save(memoryReads=memory_reads,memoryRunStatus=memory_replay['run']['status'])
 assert memory_replay['run']['status']=='succeeded'
 memory_first=next(v for v in memory_values if v.get('charOffset')==0 and isinstance(v.get('content'),str))
 memory_sparse=next(v for v in memory_values if v.get('charOffset')==600 and v.get('sparse') is True)
 memory_full=next(v for v in memory_values if v.get('charOffset')==600 and isinstance(v.get('content'),str))
 memory_end=memory_sparse['endCharOffset'];first_end=memory_first['endCharOffset']
 assert memory_sparse['textSegments']==[{'offset':first_end,'endCharOffset':memory_end,'text':memory_body[first_end:memory_end]}]
 assert memory_full['content']==memory_body[600:memory_end]
 assert memory_sparse['hash']==memory_full['hash'] and memory_sparse['writeHashVerified'] is True
 memory_sparse_bytes=len(json.dumps(memory_sparse,ensure_ascii=False,separators=(',',':')).encode())
 memory_full_bytes=len(json.dumps(memory_full,ensure_ascii=False,separators=(',',':')).encode())
 assert memory_sparse_bytes<memory_full_bytes and memory_sparse_bytes<=8192
 save(memorySparseBytes=memory_sparse_bytes,memoryFullBytes=memory_full_bytes,memoryByteSavings=memory_full_bytes-memory_sparse_bytes)
 usage=api('GET','/usage');assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),sparseBytes=sparse_bytes,fullBytes=full_bytes,
      byteSavings=full_bytes-sparse_bytes,note='Serialized UTF8 byte reduction, not a provider token or billing reduction claim; real model/API and explicit reread.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runId':run['id'],'sparseBytes':sparse_bytes,'fullBytes':full_bytes}))
except Exception as error:
 save(error=str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
