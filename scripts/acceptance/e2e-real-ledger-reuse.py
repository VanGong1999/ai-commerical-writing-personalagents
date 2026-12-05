"""Actual MiniMax ledger entry text reuse with fresh episode statistics; no mocked responses."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='ledger-reuse-real-'))
report=Path('/tmp/ledger-reuse-real.json')
base='http://127.0.0.1:8118/api/v1'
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8118))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='ledger-reuse:jobs',JOB_AGENT_QUEUE_KEY='ledger-reuse:agent',JOB_EVENTS_CHANNEL_PREFIX='ledger-reuse:events:',JOB_CANCEL_PREFIX='ledger-reuse:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8118','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8118',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false')
 node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 project=api('POST','/projects',json={'title':'伏笔台账正文复用与逾期状态','format':'manju','market':'cn'})
 path=f'/memories/projects/{project["id"]}/foreshadow_ledger.json'
 body='中😀文段。'*800
 ledger={'entries':[{'id':'hook','text':body,'status':'open','plantEp':1,'dueEp':5}]}
 api('PUT','/memory/file',json={'path':path,'content':json.dumps(ledger,ensure_ascii=False),'projectId':project['id'],'actor':'user'})
 task=('只读核查当前项目伏笔台账，不委派、不写入、不回收条目。请使用payoff_ledger_read，若尚未载入则先tool_search发现该工具。'
  '严格顺序执行四次读取，每次收到结果再继续，不并行：'
  '第一次entryIndex=0,textOffset=0,textLimit=1000,currentEp=2；记录contentHash及overdueCount；'
  '第二次entryIndex=0,textOffset=500,textLimit=1000,currentEp=8,expectedHash=第一次contentHash；观察entries[0].textSegments和最新overdueCount；'
  '第三次entryIndex=0,textOffset=500,textLimit=1000,currentEp=9,query="中",expectedHash=同一hash；观察条目正文引用，同时核对currentEp=9；'
  '第四次与第二次参数完全相同（currentEp=8，不传query），加reread=true，恢复该条目范围的完整text。'
  '之后完成FormatSelected、ChunkPolicy和done_check，不创建稿件或记忆。不要调用payoff_ledger更新台账。')
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='native-ledger',runId=run['id'],path=path)
 def completed():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax ledger entry reuse')
 reads=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='payoff_ledger_read']
 calls=[step['payload'] for step in replay['steps'] if step['kind']=='tool_call' and step['payload'].get('name')=='payoff_ledger_read']
 save(runStatus=replay['run']['status'],reads=reads,calls=calls)
 assert replay['run']['status']=='succeeded' and len(reads)>=4
 values=[json.loads(read['result']) for read in reads]
 first=next(value for value in values if value.get('currentEp')==2)
 second=next(value for value in values if value.get('currentEp')==8 and value.get('entries',[{}])[0].get('sparse'))
 third=next(value for value in values if value.get('currentEp')==9)
 restored=next(value for value in values if value.get('currentEp')==8 and isinstance(value.get('entries',[{}])[0].get('text'),str))
 assert first['overdueCount']==0 and first['healthy'] is True
 assert second['overdueCount']==1 and second['healthy'] is False and second['overdue']==['hook']
 assert second['entries'][0]['textSegments']==[{'offset':1000,'endCharOffset':1500,'text':body[1000:1500]}]
 assert third['query']=='中' and third['entries'][0]['repeated'] is True and 'text' not in third['entries'][0]
 assert third['overdueCount']==1 and third['currentEp']==9
 assert restored['entries'][0]['text']==body[500:1500] and restored['overdueCount']==1
 sparse_bytes=len(json.dumps(second,ensure_ascii=False,separators=(',',':')).encode())
 full_bytes=len(json.dumps(restored,ensure_ascii=False,separators=(',',':')).encode())
 assert sparse_bytes<full_bytes and all(len(value['result'].encode())<=8192 for value in reads)
 usage=api('GET','/usage');assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),sparseBytes=sparse_bytes,fullBytes=full_bytes,
      repeatedBytes=len(json.dumps(third,ensure_ascii=False,separators=(',',':')).encode()),
      byteSavings=full_bytes-sparse_bytes,note='Real MiniMax entry text partial/full reuse while currentEp/overdue metadata updates, explicit reread; UTF8 bytes, not measured provider token or billing reduction.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runId':run['id'],'sparseBytes':sparse_bytes,'fullBytes':full_bytes}))
except Exception as error:
 save(error=str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
