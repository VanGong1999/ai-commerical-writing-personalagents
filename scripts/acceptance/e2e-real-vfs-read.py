"""Actual MiniMax native VFS raw ranges and cross-memory reuse; no mocked responses."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='vfs-read-real-'))
report=Path('/tmp/vfs-read-real.json')
base='http://127.0.0.1:8115/api/v1'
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8115))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='vfs-read:jobs',JOB_AGENT_QUEUE_KEY='vfs-read:agent',JOB_EVENTS_CHANNEL_PREFIX='vfs-read:events:',JOB_CANCEL_PREFIX='vfs-read:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8115','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8115',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false')
 node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 project=api('POST','/projects',json={'title':'VFS精确原文与跨工具读取复用','format':'manju','market':'cn'})
 path=f'/memories/projects/{project["id"]}/bible/vfs-fixture.md'
 body='中😀文\r\n'*800
 api('PUT','/memory/file',json={'path':path,'content':body,'projectId':project['id'],'actor':'user'})
 task=(f'只读核查项目文件，不委派、不修改任何内容。目标路径{path}。严格顺序执行四次读取，每次收到结果后再执行下一次，不并行：'
  '第一步fs_read(path=目标路径,char_offset=0,max_chars=1000)，确认contentFormat=raw；'
  '第二步fs_read(path=同一路径,char_offset=600,max_chars=1000,expected_hash=第一步contentHash)，观察textSegments新增区间；'
  '第三步memory_get(path=同一路径,charOffset=600,expectedHash=同一contentHash)，观察跨工具复用的reusedRanges；'
  '第四步fs_read(path=同一路径,char_offset=600,max_chars=1000,expected_hash=同一hash,reread=true)，确认完整原文恢复。'
  '不传query。完成后执行FormatSelected、ChunkPolicy和done_check，不创建稿件。')
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='native-vfs',runId=run['id'],path=path)
 def completed():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax VFS/memory overlap')
 reads=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name') in ['fs_read','memory_get']]
 calls=[step['payload'] for step in replay['steps'] if step['kind']=='tool_call' and step['payload'].get('name') in ['fs_read','memory_get']]
 save(runStatus=replay['run']['status'],reads=reads,calls=calls)
 assert replay['run']['status']=='succeeded' and len(reads)>=4
 values=[json.loads(read['result']) for read in reads]
 first=next(v for v in values if v.get('charOffset')==0 and isinstance(v.get('content'),str))
 sparse=next(v for v in values if v.get('charOffset')==600 and v.get('contentFormat')=='raw' and v.get('sparse') is True)
 full=next(v for v in values if v.get('charOffset')==600 and v.get('contentFormat')=='raw' and isinstance(v.get('content'),str))
 memory=next(json.loads(v['result']) for v in reads if v['name']=='memory_get')
 assert first['content']==body[:1000] and first['offset']==1
 assert sparse['textSegments']==[{'offset':1000,'endCharOffset':1600,'text':body[1000:1600]}]
 assert sparse['offset']==121 and sparse['charOffset']==600
 assert full['content']==body[600:1600] and full['offset']==121
 assert memory['sparse'] is True and memory['contentHash']==sparse['contentHash']
 assert memory['textSegments']==[{'offset':1600,'endCharOffset':memory['endCharOffset'],'text':body[1600:memory['endCharOffset']]}]
 assert any(r['previousToolCallId'] for r in memory['reusedRanges'])
 sparse_bytes=len(json.dumps(sparse,ensure_ascii=False,separators=(',',':')).encode())
 full_bytes=len(json.dumps(full,ensure_ascii=False,separators=(',',':')).encode())
 assert sparse_bytes<full_bytes and sparse_bytes<=8192
 usage=api('GET','/usage');assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),sparseBytes=sparse_bytes,fullBytes=full_bytes,
      byteSavings=full_bytes-sparse_bytes,note='Real MiniMax fs_read/memory_get four sequential reads and explicit reread; UTF8 bytes, not measured billing/token savings.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runId':run['id'],'sparseBytes':sparse_bytes,'fullBytes':full_bytes}))
except Exception as error:
 save(error=str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
