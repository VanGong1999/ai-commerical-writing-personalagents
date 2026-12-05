"""Actual MiniMax artifact UTF-16 position and stale-version rejection; no mocked responses."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
resume=os.environ.get('ARTIFACT_POSITION_RESUME')
folder=Path(resume) if resume else Path(tempfile.mkdtemp(prefix='artifact-position-real-'))
report=Path('/tmp/artifact-position-real.json')
base='http://127.0.0.1:8120/api/v1'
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
if not resume:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8120))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='artifact-position:jobs',JOB_AGENT_QUEUE_KEY='artifact-position:agent',JOB_EVENTS_CHANNEL_PREFIX='artifact-position:events:',JOB_CANCEL_PREFIX='artifact-position:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 if not resume:
  server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8120','--no-access-log'],env,root/'services/api')
  def ready():
   assert server.poll() is None,'API exited'
   try:return requests.get(base+'/jobs',timeout=1).status_code==200
   except requests.RequestException:return False
  wait_for(ready,30,'API startup')
  nodeenv=dict(env)
  for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
   if b'=' in item:
    key,value=item.split(b'=',1);nodeenv[key.decode()]=value.decode()
  nodeenv.update(API_BASE='http://127.0.0.1:8120',AGENT_SUBAGENT_FORK='true',AGENT_OTEL_ENABLED='false')
  node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],nodeenv,root/'services/agent-worker')
  project=api('POST','/projects',json={'title':'稿件改版后拒绝旧定位','format':'manju','market':'cn'})
  body='中😀文段。'*14000+'😀针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针'+'尾部。'*2000
  art=api('POST','/projects/'+project['id']+'/artifacts',json={'type':'other','title':'待核查长稿','bodyMarkdown':body,'bodyJson':{'notes':'😀JSON定位针'}})
 else:
  state=json.loads(report.read_text())
  assert state['folder']==str(folder)
  class ExistingProcess:
   def __init__(self,pid):self.pid=pid
   def poll(self):
    proc=Path('/proc')/str(self.pid)
    return 0 if not proc.exists() or proc.joinpath('stat').read_text().split()[2]=='Z' else None
   def terminate(self):
    import signal
    os.kill(self.pid,signal.SIGTERM)
   def wait(self,timeout):return wait_for(lambda:self.poll() is not None,timeout,'owned process exit')
  for item in state['processes']:
   proc=Path('/proc')/str(item['pid'])
   command=proc.joinpath('cmdline').read_bytes()
   assert b'app.main:app' in command or b'src/index.js' in command
   children.append(ExistingProcess(item['pid']))
  first=json.loads(folder.joinpath('first-replay.json').read_text())
  project={'id':first['run']['projectId']}
  art=api('GET','/projects/'+project['id']+'/artifacts')[0]
  assert art['version']==1
  body=art['bodyMarkdown']
 task=('只读核查当前项目稿件，不委派、不写入、不创建产物。先tool_search发现artifact_list。'
  '严格顺序执行：1) artifact_list({artifactId:"'+art['id']+'",query:"😀针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针",bodyField:"markdown",bodyLimit:100})定位；'
  '2) 原样使用matches[0].readHint读取；3) 原样使用bodyCoverage.markdown.readHint读下一页。'
  '必须核对expectedVersion=1、UTF-16坐标、正文出现定位针。然后执行FormatSelected、ChunkPolicy和done_check完成，不必读取其余全文。')
 def run_task(task):
  run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
  save(activeRunId=run['id'])
  def completed():
   value=api('GET','/runs/'+run['id']+'/replay')
   return value if value['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
  result=wait_for(completed,600,'actual MiniMax artifact positioning')
  assert result['run']['status']=='succeeded',result['run']['status']
  return result
 if not resume:
  first=run_task(task)
  folder.joinpath('first-replay.json').write_text(json.dumps(first,ensure_ascii=False))
 def reads(replay):
  return [step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name')=='artifact_list']
 first_reads=reads(first)
 values=[json.loads(read['result']) for read in first_reads]
 located=next(v for v in values if v.get('artifacts') and v['artifacts'][0].get('matches'))
 match=located['artifacts'][0]['matches'][0]
 assert match['offset']==len(body[:body.index('😀针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针针')].encode('utf-16-le'))//2
 assert match['readHint']['expectedVersion']==1
 pages=[v['artifacts'][0] for v in values if v.get('artifacts') and 'bodyMarkdown' in v['artifacts'][0]]
 actual_query=next(step['payload']['args']['query'] for step in first['steps'] if step['kind']=='tool_call' and step['payload'].get('name')=='artifact_list' and 'query' in step['payload'].get('args',{}))
 planned_query='😀'+'针'*254
 save(plannedQueryUTF16=256,actualQueryUTF16=len(actual_query.encode('utf-16-le'))//2,modelShortenedQuery=actual_query!=planned_query)
 assert len(pages)>=2 and actual_query in pages[0]['bodyMarkdown']
 assert pages[0]['bodyCoverage']['markdown']['readHint']['expectedVersion']==1
 assert pages[1]['bodyCoverage']['markdown']['offset']==pages[0]['bodyCoverage']['markdown']['nextOffset']
 changed=api('PATCH','/projects/'+project['id']+'/artifacts/'+art['id'],json={'expectedVersion':1,'bodyMarkdown':'新版ONLY20261205。'+body})
 assert changed['version']==2
 task2=('只读核查，不委派不写入。发现artifact_list后严格顺序：第一次使用以下旧版定位参数：'+json.dumps(match['readHint'],ensure_ascii=False)+
  '。应返回artifact_version_conflict且无正文。随后指定同一artifactId，以query="新版ONLY20261205",bodyField="markdown"重新定位，'
  '再复制新matches[0].readHint读取当前版本。最后执行FormatSelected、ChunkPolicy和done_check完成。')
 second=run_task(task2)
 second_reads=reads(second)
 second_values=[json.loads(read['result']) for read in second_reads]
 conflict=next(v for v in second_values if v.get('error')=='artifact_version_conflict')
 assert conflict['currentVersion']==2 and 'artifacts' not in conflict
 assert any(v.get('artifacts') and v['artifacts'][0].get('version')==2 and '新版ONLY20261205' in v['artifacts'][0].get('bodyMarkdown','') for v in second_values)
 usage=api('GET','/usage');assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert len(api('GET','/projects/'+project['id']+'/artifacts'))==1
 save(stage='verified',firstRunId=first['run']['id'],secondRunId=second['run']['id'],
  firstReads=first_reads,secondReads=second_reads,usage=usage,chatUsageRecords=len(usage),
  sourceCodepoints=len(body),sourceUTF16Units=len(body.encode('utf-16-le'))//2,
  note='Final code acceptance includes a long literal at minimum requested bodyLimit 100, adjusted hint contains the entire ACTUAL query. Model shortened a repeated 256-unit prompt literal; actualQueryUTF16 records actual tested length, maximum 256-unit edge is offline only. Actual MiniMax and HTTP API/Node Worker. Controlled long manuscript fixture, UTF-16 emoji tail locating, same-version continuation, author edit to v2, stale v1 rejection then current-version relocation. No API/model response mocks. Artifact response-byte budget and text reuse remain separate work.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':len(usage),'firstRunId':first['run']['id'],'secondRunId':second['run']['id']}))
except Exception as error:
 save(error=(type(error).__name__+': '+str(error))[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
