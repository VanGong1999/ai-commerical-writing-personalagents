"""Actual personal-agent MiniMax bounded source pages; no mocked model/API replies."""
from real_acceptance_processes import node_binary
import json, os, socket, sqlite3, subprocess, tempfile, time
from pathlib import Path
import requests
from dotenv import dotenv_values

root=Path(__file__).resolve().parents[2]
folder=Path(tempfile.mkdtemp(prefix='personal-read-real-'))
report=Path('/tmp/personal-read-real.json')
base='http://127.0.0.1:8116/api/v1'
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
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',8116))!=0
env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='personal-read:jobs',JOB_AGENT_QUEUE_KEY='personal-read:agent',JOB_EVENTS_CHANNEL_PREFIX='personal-read:events:',JOB_CANCEL_PREFIX='personal-read:cancel:',
 GATE_ENGINE_NODE=node_binary(),PATH=str(Path(node_binary()).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
python=str(root/'services/api/.venv/bin/python')
try:
 server=start('api',[python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8116','--no-access-log'],env,root/'services/api')
 def ready():
  assert server.poll() is None,'API exited'
  try:return requests.get(base+'/jobs',timeout=1).status_code==200
  except requests.RequestException:return False
 wait_for(ready,30,'API startup')
 project=api('POST','/projects',json={'title':'个人助手有界精确原文验收','format':'manju','market':'cn'})
 path=f'/memories/projects/{project["id"]}/bible/personal-fixture.md'
 body='中文😀段落。'*10000
 body=body[:12000]+'PERSONALLOC77128预算7319元。'+body[12000:]
 api('PUT','/memory/file',json={'path':path,'content':body,'projectId':project['id'],'actor':'user'})
 conv=api('POST','/conversations',json={'title':'个人助手有界读取真实MiniMax验收','projectId':project['id']})
 message=(f'本次只读核查，不委派、不写记忆、不写稿件。目标路径{path}。按顺序实际调用工具，每次收到结果后再继续：'
  '第一步read(path=目标路径,char_offset=0,max_chars=4000)，观察整份JSON的nextCharOffset/contentHash；'
  '第二步read(path=同一路径,char_offset=第一步nextCharOffset,max_chars=4000,expected_hash=第一步contentHash)；'
  '第三步read_memory(path=同一路径,query="PERSONALLOC77128",limit=4000,expected_hash=同一contentHash)定位较后位置；'
  '第四步负向测试read_memory(path=同一路径,offset=0,limit=100,expected_hash="'+'f'*64+'")，应报告版本已变化，不能自动换用当前hash重试。'
  '不要读取整个文件，完成后简要说明实际观察，不复述大量原文。')
 save(stage='personal-chat',conversationId=conv['id'],path=path)
 response=requests.post(base+'/conversations/'+conv['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())},timeout=300)
 response.raise_for_status()
 events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
 messages=api('GET','/conversations/'+conv['id']+'/messages')
 steps=api('GET','/conversations/'+conv['id']+'/steps')['steps']
 tools=[m for m in messages if m['role']=='tool']
 read_messages=[]
 for row in tools:
  try:value=json.loads(row['content'])
  except (ValueError,TypeError):continue
  if value.get('tool') in ['read','read_memory'] and isinstance(value.get('content'),str):read_messages.append((row,value))
 save(events=events,toolMessages=tools,steps=steps)
 generic=[value for row,value in read_messages if value.get('tool')=='read']
 memory=[value for row,value in read_messages if value.get('tool')=='read_memory']
 assert len(generic)>=2 and memory,'model did not execute the requested actual reads'
 first=next(value for value in generic if value['charOffset']==0)
 second=next(value for value in generic if value['charOffset']==first['nextCharOffset'])
 assert first['content']==body[:first['endCharOffset']]
 assert second['content']==body[second['charOffset']:second['endCharOffset']]
 assert first['endCharOffset']<4000 and second['endCharOffset']<len(body)
 located=next(value for value in memory if 'PERSONALLOC77128' in value['content'])
 assert located['offset']>10000 and located['content']==body[located['offset']:located['endCharOffset']]
 assert any('记忆版本已变化' in row['content'] for row in tools)
 assert all(len(row['content'].encode())<=6000 for row,value in read_messages)
 model_calls=[step['payload'] for step in steps if step['kind']=='model_call']
 preserved=[]
 import hashlib
 for row,value in read_messages:
  digest=hashlib.sha256(row['content'].encode()).hexdigest()
  matches=[item for call in model_calls for item in call.get('manifest',{}).get('rows',[]) if item.get('id')==row['id'] and item.get('hash')==digest]
  if matches:preserved.append(row['id'])
 assert read_messages[0][0]['id'] in preserved,'actual model input did not preserve the first bounded JSON page'
 usage=[step['payload'] for step in steps if step['kind']=='usage']
 assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',chatUsageRecords=len(usage),usage=usage,sourceCodepoints=len(body),
      actualReadPageBytes=[len(row['content'].encode()) for row,value in read_messages],preservedToolMessageIds=preserved,
      note='Actual personal-agent HTTP/SSE and MiniMax calls, Unicode continuation, late query and negative version test; not a deduplication or billing-reduction claim.')
 # A second real user turn exercises UTF8-safe metadata discovery and its cursor.
 for index in range(10):
  listed_path=f'/memories/projects/{project["id"]}/bible/{index}'+ '中'*60+'.md'
  api('PUT','/memory/file',json={'path':listed_path,'content':'中'*120,'projectId':project['id'],'actor':'user'})
 listing_prompt=('只读核查当前项目记忆列表，不读正文、不写入、不委派。先调用read_memory(file_offset=0)，不传path。'
  '收到结果后，使用其中nextFileOffset再次调用read_memory(file_offset=该值)，不传path。只列两页即可。'
  '检查files是否返回可容纳的子集、hasMore和nextFileOffset是否可继续，简短报告，不抄录长文件名。')
 response=requests.post(base+'/conversations/'+conv['id']+'/chat',json={'message':listing_prompt,'clientMessageId':str(time.time_ns())},timeout=300)
 response.raise_for_status()
 listing_events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
 listing_results=[event['detail'] for event in listing_events if event.get('event')=='tool_result' and event.get('tool')=='read_memory' and event.get('detail',{}).get('files')]
 assert len(listing_results)>=2,'real model did not fetch two metadata pages'
 first_listing=next(value for value in listing_results if value['fileOffset']==0)
 next_listing=next(value for value in listing_results if value['fileOffset']==first_listing['nextFileOffset'])
 assert first_listing['hasMore'] and first_listing['returnedFileCount']<first_listing['totalFileCount']
 assert not set(row['path'] for row in first_listing['files']) & set(row['path'] for row in next_listing['files'])
 listing_messages=api('GET','/conversations/'+conv['id']+'/messages')
 listing_bytes=[]
 for row in listing_messages:
  if row['role']=='tool':
   try:value=json.loads(row['content'])
   except ValueError:continue
   if isinstance(value,dict) and 'fileOffset' in value:listing_bytes.append(len(row['content'].encode()))
 assert listing_bytes and all(size<=6000 for size in listing_bytes)
 final_steps=api('GET','/conversations/'+conv['id']+'/steps')['steps']
 final_usage=[step['payload'] for step in final_steps if step['kind']=='usage']
 assert final_usage and all(row['model']=='MiniMax-M3.1-Flash' for row in final_usage)
 save(listingEvents=listing_events,listingResults=listing_results,listingPageBytes=listing_bytes,
      finalSteps=final_steps,usage=final_usage,chatUsageRecords=len(final_usage))
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(15)
 save(cleanedUp=True)
 print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords'],'conversationId':conv['id'],'pageBytes':state['actualReadPageBytes']}))
except Exception as error:
 save(error=str(error)[:1200],processStates=[{'pid':p.pid,'exitCode':p.poll()} for p in children]);raise
