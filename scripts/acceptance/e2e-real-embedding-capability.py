"""Actual MiniMax + API/Python/Node integration; no fabricated API/model replies."""
from real_acceptance_processes import node_binary
import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
report=Path(os.environ.get('E2E_REPORT','/tmp/embedding-real.json'))
base='http://127.0.0.1:8112/api/v1'
replay_final=os.environ.get('EMBEDDING_E2E_REPLAY_FINAL')=='1'
resume=os.environ.get('EMBEDDING_E2E_RESUME_CORPUS')=='1' or replay_final
class ExistingProcess:
 def __init__(self,pid,folder):
  self.pid=pid
  values=(Path('/proc')/str(pid)/'environ').read_bytes().split(b'\0')
  assert ('DATABASE_URL=sqlite:///'+str(folder/'embedding.db')).encode() in values
 def poll(self):
  try:
   status=(Path('/proc')/str(self.pid)/'stat').read_text().rsplit(')',1)[1].split()[0]
   return 'exited (status unavailable)' if status=='Z' else None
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
 assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('embedding-real-')
 state['earlierHarnessError']=state.pop('error',None)
 if replay_final:
  state['previousVerification']={key:state.get(key) for key in ['processes','parentRunId','usageEvidence','explicitActualProbe','apiRetrieval','totalChatUsageRecords','cleanedUp']}
  state['processes']=[];children=[]
 else:
  children=[ExistingProcess(record['pid'],folder) for record in state['processes']]
  assert len(children)==2 and all(process.poll() is None for process in children)
else:
 folder=Path(tempfile.mkdtemp(prefix='embedding-real-'))
 Path('/tmp/embedding-real-dir').write_text(str(folder))
 state={'mockModel':False,'mockApi':False,'provider':'MiniMax','folder':str(folder),'processes':[]}
 children=[]
corpus=folder/'methodology'
(corpus/'00-meta').mkdir(parents=True,exist_ok=True);(corpus/'02-manju').mkdir(exist_ok=True)
(corpus/'02-manju/fixture-method.md').write_text('# 漫剧冲突核查验收\n\n先核对人物目标，再观察阻碍和代价。例子：林舟修理灯塔，预算7319元，发现图纸错误后先确认结构，再与同伴修正。完成后核对结果与前文承诺是否一致。\n')
(corpus/'00-meta/search-index.json').write_text(json.dumps({'articles':[{'id':'fixture-manju-source','path':'02-manju/fixture-method.md','title':'漫剧冲突核查验收','category':'02-manju','tags':['冲突','核查'],'authority':'controlled-acceptance-fixture','summary':'人物目标、阻碍、代价与结果的来源核查','relatedSkills':[],'relatedAgents':[]}]},ensure_ascii=False))
state.update(controlledCorpus=True,configuredKnowledgeRoot=str(corpus),bundledPrivateCorpusRestored=False)

def save(**values):
 state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))

def api(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=30,**kwargs);response.raise_for_status();return response.json()

def start(name,args,env,cwd):
 log=folder/(name+'.log')
 if log.exists():log=folder/(name+'-'+str(time.time_ns())+'.log')
 with log.open('w') as output:
  os.chmod(log,0o600);process=subprocess.Popen(args,env=env,cwd=cwd,stdout=output,stderr=output)
 children.append(process);state['processes'].append({'name':name,'pid':process.pid,'log':str(log)});save()
 return process

def wait_for(condition,timeout,label):
 deadline=time.monotonic()+timeout
 while time.monotonic()<deadline:
  value=condition()
  if value:return value
  time.sleep(.2)
 raise TimeoutError(label+'; tracked processes '+str([(p.pid,p.poll()) for p in children]))

def terminal(identity):
 row=next(j for j in api('GET','/jobs') if j['id']==identity)
 return row if row['status'] in ['succeeded','failed','dead','cancelled'] else None

if not resume or replay_final:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8112))!=0,'Dedicated port occupied'
env=dict(os.environ)
env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'embedding.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',KNOWLEDGE_ROOT=str(corpus),EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='embedding-real:jobs',JOB_AGENT_QUEUE_KEY='embedding-real:agent',JOB_EVENTS_CHANNEL_PREFIX='embedding-real:events:',
 JOB_CANCEL_PREFIX='embedding-real:cancel:',GATE_ENGINE_NODE=node_binary(),
 PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'))
env['LLM_MODEL_CONTEXT_WINDOWS']='{"MiniMax-M3.1-Flash":65536}'
python=str(root/'services/api/.venv/bin/python')
try:
 if resume and not replay_final:
  assert not [job for job in api('GET','/jobs') if job['status']=='running']
  state['earlierZeroCountJobs']=[job for job in api('GET','/jobs') if job['type']=='knowledge.vector_ingest']
  for process in reversed(children):process.terminate();process.wait(timeout=15)
 server=start('api-corpus' if resume else 'api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8112','--no-access-log'],env,root/'services/api')
 def ready():
  if server.poll() is not None:raise RuntimeError('API exited '+str(server.returncode))
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 # Observe actual event publication without replacing the function or replies.
 events=folder/'events.jsonl'
 child="""import asyncio,json
from pathlib import Path
import kb_pipeline
original=kb_pipeline.publish_job_event
def observed(identity,event):
 with Path(%r).open('a') as output:output.write(json.dumps({'jobId':identity,**event},ensure_ascii=False)+'\\n')
 return original(identity,event)
kb_pipeline.publish_job_event=observed
from main import main_loop
asyncio.run(main_loop())
""" % str(events)
 worker=start('python-worker-corpus' if resume else 'python-worker',[python,'-c',child],env,root)
 doc=api('GET','/kb/docs/'+state['docId']) if resume else api('POST','/kb/docs',params={'title':'独立向量能力真实验收','doc_type':'notes'},data={'content':
 '第1章 委托\n林舟接到灯塔维修委托，预算7319元。\n第2章 决策\n林舟先检查图纸，发现梁柱标注错误。\n第3章 收束\n同伴修正图纸并修好灯塔，预算仍为7319元。\n'})
 save(stage='ingest',docId=doc['id'])
 ingest=wait_for(lambda:next((j for j in api('GET','/jobs') if j['type']=='kb.ingest' and j['status'] in ['succeeded','failed','dead']),None),180,'actual MiniMax auto-tag')
 assert ingest['status']=='succeeded',ingest.get('error')
 published=[json.loads(line) for line in events.read_text().splitlines()]
 assert any('词汇哈希' in event.get('text','') and '进程内缓存' in event.get('text','') for event in published)
 assert not any('已向量化' in event.get('text','') for event in published)
 knowledge=api('POST','/kb/knowledge/reindex')['jobId']
 indexed=wait_for(lambda:terminal(knowledge),180,'persistent methodology index')
 assert indexed['status']=='succeeded',indexed.get('error')
 index_receipt=json.loads(indexed['resultRef'])
 assert index_receipt['backend']=='sqlite' and index_receipt['embedding']['semantic'] is False
 metadata=json.loads((corpus/'00-meta/search-index.json').read_text())
 articles=metadata.get('articles',[]) if isinstance(metadata,dict) else metadata
 target=next(a for a in articles if '02-manju' in str(a.get('category') or a.get('path')) and a.get('title') and a.get('path') and (corpus/a['path']).is_file())
 query=target['title']
 found=api('GET','/kb/knowledge/search',params={'q':query,'mode':'vector','format':'manju','limit':8})
 assert found['hits'] and any(h['id']==target['id'] for h in found['hits'])
 assert found['vectorInfo']['semantic'] is False and all(h['embedding']['semantic'] is False for h in found['hits'])
 save(ingestJob=ingest,indexJob=indexed,indexReceipt=index_receipt,query=query,targetId=target['id'],apiRetrieval=found,
      crossProcessSqliteRetrieval=True,ingestEvents=published)
 # Stop the now-idle Python verification worker so this scenario does not also
 # execute the optional automatic run.digest queued by the following native run.
 assert not [j for j in api('GET','/jobs') if j['status']=='running']
 worker.terminate();worker.wait(timeout=15)
 worker_records=state['processes']+state.get('previousVerification',{}).get('processes',[])
 worker_log='\n'.join(Path(record['log']).read_text() for record in worker_records if record['name'].startswith('python-worker'))
 embedding_requests=sum('HTTP Request: POST' in line and '/embeddings ' in line for line in worker_log.splitlines())
 assert embedding_requests==0
 save(defaultEmbeddingHttpRequests=embedding_requests,pythonWorkerStoppedAfterTerminalJobs=True)
 node_env=dict(env)
 for item in Path('/tmp/writing-real-worker.env').read_bytes().split(b'\0'):
  if b'=' in item:
   key,value=item.split(b'=',1);node_env[key.decode()]=value.decode()
 node_env.update(API_BASE='http://127.0.0.1:8112',AGENT_OTEL_ENABLED='false',AGENT_SUBAGENT_FORK='true',
                 JOB_AGENT_QUEUE_KEY='embedding-real:agent',JOB_EVENTS_CHANNEL_PREFIX='embedding-real:events:',JOB_CANCEL_PREFIX='embedding-real:cancel:')
 node=start('node-worker',[node_binary(),'--experimental-strip-types','src/index.js'],node_env,root/'services/agent-worker')
 project=api('POST','/projects',json={'title':'真实向量能力和工具反馈验收','format':'manju','market':'cn'})
 task=(f'由你自己只读核查，不委派、不写稿件或记忆。先kb_search(query={json.dumps(query,ensure_ascii=False)},sourceScope="methodology",mode="vector",limit=5)。'
       '核对返回vectorInfo.semantic=false，明确这次是词汇哈希而非语义embedding。'
       f'然后用检索返回的完整来源id调用kb_read，sourceScope="methodology",offset=0,limit=700，不传query；应读到来源原文。优先选择id {target["id"]}。'
       '完成搜索和原文读取后执行FormatSelected、ChunkPolicy和done_check。不要生成稿件。')
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='native-model',parentRunId=run['id'],projectId=project['id'])
 def completed():
  replay=api('GET','/runs/'+run['id']+'/replay')
  return replay if replay['run']['status'] in ['succeeded','failed','dead','cancelled'] else None
 replay=wait_for(completed,600,'actual MiniMax search/read')
 usage=api('GET','/usage')
 results=[step['payload'] for step in replay['steps'] if step['kind']=='tool_result' and step['payload'].get('name') in ['kb_search','kb_read']]
 save(runStatus=replay['run']['status'],toolResults=results,usageEvidence=usage)
 assert replay['run']['status']=='succeeded' and usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 searches=[json.loads(value['result']) for value in results if value['name']=='kb_search']
 assert any(value.get('vectorInfo',{}).get('semantic') is False for value in searches)
 reads=[json.loads(value['result']) for value in results if value['name']=='kb_read']
 assert any(value.get('text') for value in reads)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 # The explicit negative probe is a separate real HTTP request using a dedicated
 # embedding configuration; it never changes the application's disabled config.
 sys.path.insert(0,str(root/'services/api'));sys.path.insert(0,str(root/'packages/llm-gateway'))
 from app.settings import get_settings
 from llm_gateway import LLMGateway,GatewaySettings
 from llm_gateway import client as client_module
 import httpx
 settings=get_settings();probe={}
 async def inspect(response):
  await response.aread();probe['httpStatus']=response.status_code
  try:
   body=response.json();data=body.get('data') if isinstance(body,dict) else None
   probe['dataCount']=len(data) if isinstance(data,list) else None
   business=body.get('base_resp') if isinstance(body,dict) else None
   if isinstance(business,dict):probe['businessCode']=str(business.get('status_code'))[:32]
  except ValueError:probe['invalidJson']=True
 async def live_probe():
  client=httpx.AsyncClient(event_hooks={'response':[inspect]});client_module._shared_client=client
  try:
   gateway=LLMGateway(GatewaySettings(embedding_base_url=settings.effective_minimax_base_url,
       embedding_api_key=settings.effective_minimax_api_key,embedding_model='text-embedding-3-small',request_timeout_s=20))
   try:
    vectors=await gateway.embed(['向量能力协议核查'])
    probe.update(acceptedVectors=True,count=len(vectors),dimension=len(vectors[0]));assert len(vectors)==1 and vectors[0]
   except (ValueError,httpx.HTTPStatusError) as error:
    probe.update(acceptedVectors=False,errorCode=getattr(error,'code',type(error).__name__))
  finally:await client.aclose();client_module._shared_client=None
 asyncio.run(live_probe());assert probe.get('httpStatus') is not None
 save(explicitActualProbe=probe,stage='verified',totalChatUsageRecords=len(usage),
      note='Actual MiniMax auto-tag plus native agent search/read, actual separate unsupported embedding probe, zero default embedding requests; no mock API/model responses. Optional run.digest remains queued and is outside this scenario.')
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(timeout=15)
 for record,process in zip(state['processes'],children):record['exitCode']=process.poll()
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'runId':run['id'],'chatUsageRecords':len(usage),'defaultEmbeddingHttpRequests':embedding_requests,'probe':probe}))
except Exception as error:
 save(error=str(error)[:1600],processStates=[{'pid':process.pid,'exitCode':process.poll()} for process in children]);raise
