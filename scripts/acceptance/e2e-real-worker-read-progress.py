"""Actual MiniMax sequential reading and no-new-evidence diagnostics; no mocked responses."""
from real_acceptance_processes import node_binary
import hashlib, json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='worker-read-progress-real-'))
report=Path(os.environ.get('WORKER_READ_PROGRESS_REPORT','/tmp/worker-read-progress-real.json'))
base='http://127.0.0.1:8123/api/v1'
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8123))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='worker-read-progress:jobs',JOB_AGENT_QUEUE_KEY='worker-read-progress:agent',JOB_EVENTS_CHANNEL_PREFIX='worker-read-progress:events:',JOB_CANCEL_PREFIX='worker-read-progress:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8123','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8123',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false',AGENT_STAGNANT_TURNS='4',AGENT_COMPACT_TRIGGER_TOKENS='60000',AGENT_LLM_COMPACTION='false',AGENT_SESSION_ROOT=str(folder/'sessions'))
 node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 project=api('POST','/projects',json={'title':'只读分页与无新信息诊断','format':'manju','market':'cn'})
 body='中😀文段。'*1000
 artifact=api('POST','/projects/'+project['id']+'/artifacts',json={'type':'other','title':'只读分页稿件','bodyMarkdown':body,'bodyJson':{'note':'只读验收'}})
 path=artifact['id']
 task=(f'只读核查，不委派、不写入、不创建产物。artifactId={path}，版本1。先tool_search发现artifact_list和memory_search。'
  '严格顺序，不并行，每收到一次工具结果后再发下一次，不能将多次调用放同一回复。'
  '第一阶段连续五次artifact_list，固定artifactId=目标ID,expectedVersion=1,full=true,bodyField="markdown",bodyLimit=300；bodyOffset依次0、300、600、900、1200。'
  '第二阶段同参数bodyOffset=0连续三次，不传reread，观察第三次读取诊断。'
  '第三阶段同参数bodyOffset=1500读取新增正文一次。'
  '第四阶段连续三次memory_search，query分别="ZERO_FIND45_1"、"ZERO_FIND45_2"、"ZERO_FIND45_3"；观察空命中诊断，不据此断定稿件没有该内容。'
  '第五阶段按第二阶段参数bodyOffset=0，加reread=true恢复原文一次。'
  '最后完成FormatSelected、ChunkPolicy和done_check，简短报告已读范围与未覆盖部分，不复述全文。不要调用其它工具或提前结束。')
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='worker-read-progress',runId=run['id'],path=path)
 def completed():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax read progress')
 reads=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='artifact_list']
 calls=[step['payload'] for step in replay['steps'] if step['kind']=='tool_call' and step['payload'].get('name')=='artifact_list']
 progress=[step['payload'] for step in replay['steps'] if step['kind']=='read_progress']
 save(runStatus=replay['run']['status'],reads=reads,calls=calls,readProgress=progress,replay=replay)
 assert replay['run']['status']=='succeeded',replay['run']['status']
 initial=[]
 for offset in [0,300,600,900,1200]:
  call=next(call for call in calls if call.get('args',{}).get('bodyOffset',0)==offset)
  result=next(read for read in reads if read['id']==call['id'])
  page=json.loads(result['result'])['artifacts'][0]
  assert page['bodyMarkdown'].encode('utf-16-le')==body.encode('utf-16-le')[offset*2:(offset+300)*2]
  diagnostic=next(p for p in progress if p['toolCallId']==call['id'])
  assert diagnostic['newUnits']==300 and diagnostic['status']=='new_evidence'
  initial.append(call)
 assert len({call['turn_id'] for call in initial})==5,'five genuinely separate model turns required'
 repeated=next(p for p in progress if p['tool']=='artifact_list' and p['status']=='no_new_evidence' and p['noNewStreak']==3)
 empty=next(p for p in progress if p['tool']=='memory_search' and p['status']=='empty' and p['noNewStreak']==3)
 intentional=next(p for p in progress if p['status']=='intentional_reread')
 assert repeated.get('hint') and empty.get('hint') and not intentional.get('hint')
 assert intentional['noNewStreak']==0
 hint_requests=[]
 for diagnostic in [repeated,empty]:
  expected=hashlib.sha256(('【读取诊断】'+diagnostic['hint']).encode()).hexdigest()
  matching=[step['id'] for step in replay['steps'] if step['kind']=='model_call' and any(row.get('hash')==expected for row in step['payload'].get('manifest',{}).get('rows',[]))]
  assert matching,'hint must reach actual provider request manifests'
  hint_requests.append({'status':diagnostic['status'],'hash':expected,'modelCallIds':matching})

 assert any(p['tool']=='artifact_list' and p['newUnits']==300 and p['noNewStreak']==0 and p['toolCallId'] not in {call['id'] for call in initial} for p in progress)
 assert all('content' not in p and 'text' not in p and body[:20] not in json.dumps(p,ensure_ascii=False) for p in progress)
 usage=api('GET','/usage');assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert len(api('GET','/projects/'+project['id']+'/artifacts'))==1
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),stagnantLimit=4,separateInitialReadTurns=5,
  repeatedHintVerified=True,emptyHintVerified=True,intentionalRereadVerified=True,hintsInActualRequests=hint_requests,
  note='Actual HTTP API/Node/MiniMax, no mocked replies. Five new artifact ranges in five separate model turns survive the old four-turn no-artifact/no-gate limit, then three repeats and three empty searches produce soft model hints, new range and explicit reread advance. Existing maxTurns/token/error budgets remain.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runId':run['id'],'separateInitialReadTurns':5,'stagnantLimit':4}))
except Exception as error:
 save(error=(type(error).__name__+': '+str(error))[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
