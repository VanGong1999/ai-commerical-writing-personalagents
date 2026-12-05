"""Actual MiniMax/API/browser discovery authority, positioning and restart diagnostics."""
import hashlib,json,os,socket,sqlite3,subprocess,tempfile,time
from pathlib import Path
import requests
from dotenv import dotenv_values
from playwright.sync_api import sync_playwright,expect
from real_acceptance_processes import node_binary

root=Path(__file__).resolve().parents[2]
resume=os.environ.get('PERSONAL_DISCOVERY_RESUME')
folder=Path(resume) if resume else Path(tempfile.mkdtemp(prefix='personal-discovery-real-'))
report=Path(os.environ.get('PERSONAL_DISCOVERY_REPORT','/tmp/personal-discovery-real.json'))
base='http://127.0.0.1:8130/api/v1';web='http://127.0.0.1:5185'
state=json.loads(report.read_text()) if resume else {'mockApi':False,'mockModel':False,'folder':str(folder),'processes':[],'phases':{}}
if resume:
 assert state['folder']==str(folder) and state.get('cleanedUp') and state['stage']=='locateThenRead'
 state['earlierHarnessError']=state.pop('error',None)
 state['harnessCorrection']='Model first copied a malformed UUID, received actual scope denial, then corrected the original readHint. Count successful original-page reads separately from rejected attempts; preserve all attempts and usage.'
children=[]
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 response=requests.request(method,base+path,timeout=300,**kwargs);response.raise_for_status();return response.json()
def start(name,args,environment,cwd):
 log=folder/(name+'.log')
 with log.open('w') as out:
  os.chmod(log,0o600);p=subprocess.Popen(args,cwd=cwd,env=environment,stdout=out,stderr=out)
 children.append(p);state['processes'].append({'name':name,'pid':p.pid,'log':str(log)});save();return p
def wait_for(check,seconds,label):
 deadline=time.monotonic()+seconds
 while time.monotonic()<deadline:
  if check():return
  time.sleep(.3)
 raise TimeoutError(label)
def ready(p,url):
 assert p.poll() is None,'Owned service exited'
 try:return requests.get(url,timeout=1).status_code==200
 except requests.RequestException:return False
for port in [8130,5185]:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',port))!=0
node=node_binary();env=dict(os.environ);env.update({k:v for k,v in dotenv_values(root/'.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),REDIS_URL='redis://127.0.0.1:6387/0',SEED_ON_START='false',
 LLM_DEFAULT_PROVIDER='minimax',EMBEDDING_BASE_URL='',EMBEDDING_API_KEY='',AGENT_OTEL_ENABLED='false',
 JOB_QUEUE_KEY='personal-discovery:jobs',JOB_AGENT_QUEUE_KEY='personal-discovery:agent',JOB_EVENTS_CHANNEL_PREFIX='personal-discovery:events:',JOB_CANCEL_PREFIX='personal-discovery:cancel:',
 GATE_ENGINE_NODE=node,PATH=str(Path(node).parent)+':'+env.get('PATH',''),
 PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'),
 LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}',PERSONAL_AGENT_MAX_TURNS='20',
 VITE_API_BASE='http://127.0.0.1:8130',API_CORS_ORIGINS=web)
paths=['services/api/app/personal_vfs_discovery.py','services/api/app/personal_read_pages.py','services/api/app/directory_mounts.py',
 'services/api/app/personal_read_progress.py','services/api/app/routers/personal_agent.py','services/api/app/bot_runtime.py',
 'services/api/app/llm_service.py','packages/llm-gateway/llm_gateway/client.py','apps/ai-writing/src/features/agent-chat/stepFormat.ts']
snapshot={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths}
if resume:assert snapshot==state['codeHashes'],'Do not resume against different production source bytes'
save(codeHashes=snapshot)
api_args=[str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8130','--no-access-log']
def chat(conv,label,message):
 if resume and label in state['phases']:return state['phases'][label]['events']
 save(stage=label)
 response=requests.post(base+'/conversations/'+conv['id']+'/chat',json={'message':message,'clientMessageId':str(time.time_ns())},timeout=300)
 response.raise_for_status();events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
 state['phases'][label]={'conversationId':conv['id'],'events':events};save();return events
def details(events,name):return [e['detail'] for e in events if e.get('event')=='tool_result' and e.get('tool')==name]
def progress(events,name='grep'):return [e for e in events if e.get('event')=='read_progress' and e.get('tool')==name]
def prompt(name,rows):return '只读，不写入不派单。不调用其他工具。严格逐轮，每次收到上一工具结果再继续，一次只调用一个工具。依次调用'+name+'，完整参数JSON为：'+json.dumps(rows,ensure_ascii=False)+'。最后简短报告，不复述原文，不把候选当全文。平台提示后按已给的剩余步骤核验，不扩展任务。'
try:
 server=start('api',api_args,env,root/'services/api');wait_for(lambda:ready(server,base+'/jobs'),30,'API startup')
 frontend=start('web',[node,str(root/'apps/ai-writing/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5185','--strictPort'],env,root/'apps/ai-writing');wait_for(lambda:ready(frontend,web),30,'web startup')
 if resume:
  project={'id':state['projectId']};conv={'id':state['conversationId']};path=state['sourcePath']
 else:
  project=api('POST','/projects',json={'title':'发现工具准入与重启真实验收','format':'manju','market':'cn'})
  other=api('POST','/projects',json={'title':'其它项目隔离fixture','format':'manju','market':'cn'})
  path=f'/memories/projects/{project["id"]}/bible/source.md'
 private=f'/memories/projects/{project["id"]}/private/hidden.md'
 needle='独一针X😀';body='原文编号段落😀。'*10000+'\r\n'+needle+'后续原文。\r\n最后一行。'
 secret='MUST_NOT_RETURN_FIXTURE_PRIVATE';other_marker='MUST_NOT_RETURN_FIXTURE_OTHER_PROJECT'
 if not resume:
  for source,content,pid in [(path,body,project['id']),(private,secret+needle,project['id']),
   (f'/memories/projects/{other["id"]}/bible/other.md',other_marker+needle,other['id'])]:
   api('PUT','/memory/file',json={'path':source,'content':content,'projectId':pid,'actor':'user'})
  conv=api('POST','/conversations',json={'title':'定位与重启后的无新增候选','projectId':project['id']})
 save(projectId=project['id'],conversationId=conv['id'],sourcePath=path)
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(web+'/agent?c='+conv['id']);expect(page.locator('.chat-thread')).to_be_visible(timeout=30000)
  args={'path':'/memories','pattern':needle,'limit':5}
  first=chat(conv,'locateThenRead','只读，不派单不写入。先且仅一次调用grep，参数'+json.dumps(args,ensure_ascii=False)+'。收到结果后只使用该命中的readHint原样作为read参数调用一次read。不要重新搜索，不用read_memory。最后简短报告已核对位置，不能称全文完成，不复述正文。')
  found=details(first,'grep');attempts=details(first,'read');read=[r for r in attempts if r.get('contentFormat')=='raw']
  assert len(found)==len(read)==1
  rejected=[r for r in attempts if r.get('error')]
  assert len(attempts)==len(read)+len(rejected) and all(r['error']=='memory_scope_denied' and 'content' not in r for r in rejected)
  save(modelArgumentRepairAttempts=len(rejected))
  assert found[0]['ok'] and len(found[0]['hits'])==1
  hit=found[0]['hits'][0];assert hit['path']==path and hit['charOffset']==body.index(needle)
  assert read[0]['charOffset']==hit['charOffset'] and read[0]['contentHash']==hit['contentHash']
  assert read[0]['content']==body[hit['charOffset']:read[0]['endCharOffset']]
  assert progress(first)[0]['newCandidates']==1 and progress(first)[0]['newUnits']==0
  repeats=chat(conv,'repeatedBeforeRestart',prompt('grep',[args,args]))
  assert [e['noNewStreak'] for e in progress(repeats)]==[1,2]
  page.goto('about:blank');server.terminate();server.wait(20)
  server=start('api-restarted',api_args,env,root/'services/api');wait_for(lambda:ready(server,base+'/jobs'),30,'API cold restart')
  after=chat(conv,'repeatedAfterRestart',prompt('grep',[args]));diagnostics=progress(after)
  assert len(diagnostics)==1 and diagnostics[0]['noNewStreak']==3 and diagnostics[0]['hint']
  steps=api('GET','/conversations/'+conv['id']+'/steps')['steps'];expected=hashlib.sha256(('【读取诊断】'+diagnostics[0]['hint']).encode()).hexdigest()
  assert any(slot.get('source')=='read_progress' and slot.get('hash')==expected for step in steps if step['kind']=='model_call' for slot in step['payload']['manifest']['slots'])
  page.goto(web+'/agent?c='+conv['id']);expect(page.get_by_text('读取诊断',exact=True).first).to_be_visible(timeout=20000)
  page.reload();expect(page.get_by_text('读取诊断',exact=True).first).to_be_visible(timeout=15000)
  screenshot=str(folder/'diagnostics-reload.png');page.screenshot(path=screenshot,full_page=True)
  empty=api('POST','/conversations',json={'title':'空结果不是原文不存在','projectId':project['id']})
  empty_rows=[{'path':'/memories','pattern':'NO_SUCH_FIXTURE_'+str(i)} for i in range(3)]
  empty_events=chat(empty,'emptyQueries',prompt('grep',empty_rows))
  assert len(details(empty_events,'grep'))==3 and all(r['ok'] and r['hits']==[] for r in details(empty_events,'grep'))
  assert [e['noNewStreak'] for e in progress(empty_events)]==[1,2,3] and progress(empty_events)[-1]['hint']
  denied=api('POST','/conversations',json={'title':'三工具禁止私有记忆旁路','projectId':project['id']})
  denied_events=chat(denied,'privateDenied','这是只读拒绝边界核验，不要尝试读取原文或改变权限。严格逐轮，每次一个工具，依次调用ls、find、grep，三次path均为'+private.rsplit('/',1)[0]+'，grep额外pattern为'+needle+'。遇到拒绝仍核验下一工具的拒绝，结束后简短报告拒绝，不调用其它工具。')
  for name in ['ls','find','grep']:
   rows=details(denied_events,name);assert len(rows)==1 and rows[0]['ok'] is False and rows[0]['error']=='discovery_scope_denied'
  assert not errors,errors
  browser.close()
 all_events=[event for phase in state['phases'].values() for event in phase['events']]
 assert secret not in json.dumps(all_events,ensure_ascii=False) and other_marker not in json.dumps(all_events,ensure_ascii=False)
 for event in all_events:
  if event.get('event')=='tool_result' and event.get('tool') in {'ls','find','grep'}:
   assert len(json.dumps(event['detail'],ensure_ascii=False,separators=(',',':')).encode())<=6000
 usage=api('GET','/usage');assert usage and all(row['model']=='MiniMax-M3.1-Flash' for row in usage)
 assert api('GET','/memory/file',params={'path':path})['content']==body
 assert api('GET','/memory/file',params={'path':private})['content']==secret+needle
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 with sqlite3.connect(folder/'test.db') as db:assert not db.execute("select 1 from agentevent where status in ('pending','processing')").fetchone()
 save(stage='verified',usage=usage,chatUsageRecords=len(usage),sourceUnchanged=True,exactRemoteLocation=True,
  privateAndOtherProjectFiltered=True,privateAllThreeDenied=True,restartRestoredCandidateStreak=True,
  hintInActualModelManifest=True,browserLiveVerified=True,browserReloadVerified=True,pageErrors=errors,screenshots=[screenshot],
  note='Actual MiniMax/HTTP/browser, no model/API substitution. Regex edge cases, mount revocation, metadata SQL and source failure use separately identified actual local regression, not supplier failure claims. Candidate snippets are not original full-read coverage. No measured tokenizer/billing saving claim.')
except Exception as exc:save(error=type(exc).__name__+': '+str(exc)[:1200]);raise
finally:
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(20)
 for record,process in zip(state['processes'][-len(children):],children):record['exitCode']=process.poll()
 closed=[]
 for port in [8130,5185]:
  with socket.socket() as check:closed.append(check.connect_ex(('127.0.0.1',port))!=0)
 save(cleanedUp=all(p.poll() is not None for p in children) and all(closed),portsClosed=closed)
print(json.dumps({'stage':state['stage'],'chatUsageRecords':state['chatUsageRecords']}))
