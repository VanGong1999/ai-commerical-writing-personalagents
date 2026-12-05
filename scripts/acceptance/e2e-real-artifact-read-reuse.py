"""Actual MiniMax Node pause/restart/same-run source receipt restoration; no mocked responses."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
report=Path('/tmp/artifact-read-real.json')
base='http://127.0.0.1:8121/api/v1'
resume=os.environ.get('ARTIFACT_READ_RESUME_HELD')=='1'
class ExistingProcess:
 def __init__(self,record,folder):
  self.pid=record['pid'];p=Path('/proc')/str(self.pid)
  values=p.joinpath('environ').read_bytes().split(b'\0')
  if record['name']=='api':assert ('DATABASE_URL=sqlite:///'+str(folder/'test.db')).encode() in values
  else:assert b'API_BASE=http://127.0.0.1:8121' in values and ('AGENT_SESSION_ROOT='+str(folder/'sessions')).encode() in values
 def poll(self):
  try:return 'exited (status unavailable)' if (Path('/proc')/str(self.pid)/'stat').read_text().rsplit(')',1)[1].split()[0]=='Z' else None
  except FileNotFoundError:return 'exited (status unavailable)'
 def terminate(self):os.kill(self.pid,15)
 def wait(self,timeout):
  deadline=time.monotonic()+timeout
  while self.poll() is None:
   if time.monotonic()>deadline:raise subprocess.TimeoutExpired(str(self.pid),timeout)
   time.sleep(.05)
  return self.poll()
if resume:
 state=json.loads(report.read_text());folder=Path(state['folder']).resolve()
 assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('artifact-read-real-')
 assert state['stage']=='first-read'
 state['earlierHarnessError']=state.pop('error',None)
 children=[ExistingProcess(record,folder) for record in state['processes']]
 assert len(children)==2 and all(child.poll() is None for child in children)
else:
 folder=Path(tempfile.mkdtemp(prefix='artifact-read-real-'))
 state={'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[]};children=[]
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
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8121))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='artifact-read:jobs',JOB_AGENT_QUEUE_KEY='artifact-read:agent',JOB_EVENTS_CHANNEL_PREFIX='artifact-read:events:',JOB_CANCEL_PREFIX='artifact-read:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=children[0] if resume else start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8121','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 nodeenv=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
 nodeenv.update(API_BASE='http://127.0.0.1:8121',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false')
 nodeenv.update(AGENT_SESSION_ROOT=str(folder/'sessions'),AGENT_LEASE_TTL_S='10',AGENT_WORKER_CONCURRENCY='1',
                 AGENT_COMPACT_TRIGGER_TOKENS='60000',AGENT_LLM_COMPACTION='false')
 if resume:
  node=children[1];path=state['path'];body='中😀文段。'*8000
  run=api('GET','/runs/'+state['runId']+'/replay')['run']
  project=api('GET','/projects/'+run['projectId'])
  marker=folder/'before-second-model.json';assert marker.is_file()
 else:
  project=api('POST','/projects',json={'title':'稿件读取预算与重启复用','format':'manju','market':'cn'})
  body='中😀文段。'*8000
  artifact=api('POST','/projects/'+project['id']+'/artifacts',json={'type':'other','title':'分页读取长稿','bodyMarkdown':body,'bodyJson':{'notes':body}})
  path=artifact['id']
  marker=folder/'before-second-model.json'
  observer=folder/'held-node.mjs'
  observer.write_text("""import {writeFileSync,existsSync} from 'node:fs';
 const {api}=await import(%s);
 const original=api.agentChat;
 api.agentChat=async(payload,options={})=>{
  const hasBody=payload.messages?.some(message=>{
   if(message.role!=='tool'||typeof message.content!=='string')return false;
   try{const value=JSON.parse(message.content);return value.artifacts?.some(row=>row.id===process.env.NATIVE_READ_PATH&&typeof row.bodyMarkdown==='string'&&row.bodyCoverage?.markdown?.offset===0);}catch{return false;}
  });
  if(hasBody&&!existsSync(process.env.NATIVE_READ_MARKER)){
   writeFileSync(process.env.NATIVE_READ_MARKER,JSON.stringify({pid:process.pid,runId:payload.runId,actualProviderCallHeld:true}));
   await new Promise((resolve,reject)=>{
    if(options.signal?.aborted)reject(options.signal.reason);
    else options.signal?.addEventListener('abort',()=>reject(options.signal.reason),{once:true});
   });
  }
  return original(payload,options);
 };
 await import(%s);
 """ % (json.dumps((root/'services/agent-worker/src/apiClient.js').as_uri()),json.dumps((root/'services/agent-worker/src/index.js').as_uri())))
  nodeenv.update(NATIVE_READ_PATH=path,NATIVE_READ_MARKER=str(marker))
  node=start('node-held',[node_binary(),'--experimental-strip-types',str(observer)],nodeenv,root/'services/agent-worker')
  task=(f'只读核查，不委派、不写入。稿件artifactId={path}，版本1。先tool_search发现artifact_list。中途可能暂停恢复，已有第一步结果则继续第二步，不要重来。'
   '严格顺序，不并行：第一步artifact_list(artifactId=目标ID,full=true,bodyField="markdown",bodyOffset=0,bodyLimit=1800,expectedVersion=1)；'
   '第二步参数完全相同，观察bodyCoverage.markdown.repeated及引用；'
   '第三步相同参数加reread=true，恢复完整bodyMarkdown；'
   '第四步同版本同字段bodyOffset=900,bodyLimit=1800，不带reread，观察textSegments；'
   '第五步同ID同版本bodyField="json",bodyOffset=0,bodyLimit=8000，核对JSON正文和游标；'
   '第六步同ID同版本full=true,bodyOffset=0,bodyLimit=8000，不指定bodyField，核对markdown和json两字段的实际覆盖。'
   '最后完成FormatSelected、ChunkPolicy和done_check。只读，不另建稿件。')
  run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
  save(stage='first-read',runId=run['id'],path=path)
  wait_for(marker.exists,180,'first actual read persisted before held next model request')
 before=api('GET','/runs/'+run['id']+'/replay')
 before_reads=[step['payload'] for step in before['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='artifact_list']
 first_read=next(read for read in before_reads if isinstance(json.loads(read['result']).get('artifacts',[{}])[0].get('bodyMarkdown'),str))
 first_packet=json.loads(first_read['result']);first=first_packet['artifacts'][0]
 assert first['bodyMarkdown'].encode('utf-16-le')==body.encode('utf-16-le')[:first['bodyCoverage']['markdown']['end']*2]
 paused_request=api('POST','/tasks/runs/'+run['id']+'/pause')
 def paused():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status']=='paused' else None
 paused_state=wait_for(paused,60,'real heartbeat pause and durable release')
 assert not [job for job in api('GET','/jobs') if job['status']=='running']
 node.terminate();node.wait(15)
 save(stage='paused',pauseRequest=paused_request,beforeRestart=before,pausedRun=paused_state['run'],firstRead=first_read,firstWorkerPid=node.pid)
 resumed=api('POST','/tasks/runs/'+run['id']+'/resume')
 restarted=start('node-restarted',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
 save(stage='resumed',resumeRequest=resumed,restartedWorkerPid=restarted.pid)
 def completed():
  value=api('GET','/runs/'+run['id']+'/replay')
  return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax same-run recovery read reuse')
 reads=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='artifact_list']
 save(runStatus=replay['run']['status'],reads=reads,replay=replay)
 assert replay['run']['status']=='succeeded'
 packets=[json.loads(read['result']) for read in reads]
 assert all(len(read['result'].encode())<=8192 for read in reads)
 values=[row for packet in packets for row in packet.get('artifacts',[])]
 repeated=next(value for value in values if value.get('bodyCoverage',{}).get('markdown',{}).get('offset')==0 and value['bodyCoverage']['markdown'].get('repeated') is True)
 assert repeated['bodyCoverage']['markdown']['previousToolCallId']==first_read['id']
 restored=[value for value in values if value.get('bodyCoverage',{}).get('markdown',{}).get('offset')==0 and isinstance(value.get('bodyMarkdown'),str)]
 assert len(restored)>=2 and any(value['bodyMarkdown']==first['bodyMarkdown'] for value in restored[1:])
 sparse=next(value for value in values if value.get('bodyCoverage',{}).get('markdown',{}).get('offset')==900 and value['bodyCoverage']['markdown'].get('sparse') is True)
 coverage=sparse['bodyCoverage']['markdown']
 expected=body.encode('utf-16-le')[first['bodyCoverage']['markdown']['end']*2:coverage['end']*2].decode('utf-16-le')
 assert coverage['textSegments']==[{'offset':first['bodyCoverage']['markdown']['end'],'endCharOffset':coverage['end'],'text':expected}]
 assert any('json' in value.get('bodyCoverage',{}) and ('bodyJson' in value or 'bodyJsonText' in value) for value in values)
 assert any(set(value.get('bodyCoverage',{}))=={'markdown','json'} for value in values)
 calls=[step['payload'] for step in replay['steps'] if step['kind']=='model_call' and step['id'] not in {row['id'] for row in before['steps']}]
 assert any(any(row.get('id')==first_read['id'] for row in call.get('manifest',{}).get('rows',[])) for call in calls)
 usage=api('GET','/usage');assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert len(api('GET','/projects/'+project['id']+'/artifacts'))==1
 full_bytes=len(first_read['result'].encode());repeat_bytes=len(next(read['result'] for read in reads if json.loads(read['result']).get('artifacts',[{}])[0]==repeated).encode())
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),fullBytes=full_bytes,repeatBytes=repeat_bytes,
      sparseBytes=len(next(read['result'] for read in reads if json.loads(read['result']).get('artifacts',[{}])[0]==sparse).encode()),
      pauseAndNodeRestartVerified=True,sameRunRecovered=True,
      note='UTF-16 artifact markdown and JSON, full 8192 UTF8-byte envelopes, same-run restored literal proofs, repeated and partial text references, explicit reread. Actual API/Node/MiniMax with real pause/release, process restart and same-run resume; observer holds before a provider call and never fabricates replies. Not SIGKILL stress or maximum context load acceptance.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'runId':run['id'],'fullBytes':full_bytes,'repeatBytes':repeat_bytes}))
except Exception as error:
 save(error=type(error).__name__+': '+str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
