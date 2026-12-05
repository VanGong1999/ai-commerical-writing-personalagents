"""Real-provider branch retry. Run against an isolated API/Worker, with AGENT_SUBAGENT_FORK=true.
Set E2E_ALLOW_CHILD_TERMINATION=1 to terminate only the child created by this test.
Optional E2E_WAIT_FOR_BROWSER=1 waits for confirmation through /runs. No model mocks."""
import requests,time,json,os,signal,uuid
from urllib.parse import urlsplit
from pathlib import Path
ORIGIN=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(ORIGIN).hostname in {'127.0.0.1','localhost'}, 'Use a local isolated test API'
assert os.environ.get('E2E_ALLOW_CHILD_TERMINATION')=='1', 'Set E2E_ALLOW_CHILD_TERMINATION=1 for this fault-injection test'
BASE=ORIGIN+'/api/v1'
report={'provider':os.environ.get('E2E_PROVIDER_LABEL','configured real provider'),'test':'real-provider selected branch retry with child process fault'}
progress=Path(os.environ.get('E2E_REPORT','/tmp/real-branch-retry-report.json'))
def save(**kw):
 report.update(kw);progress.write_text(json.dumps(report,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 r=requests.request(method,BASE+path,json=body,timeout=25)
 if not r.ok:raise RuntimeError(f'{method} {path} HTTP {r.status_code}: {r.text[:400]}')
 return r.json()
project=api('POST','/projects',{'title':'真实 MiniMax 分支故障恢复验收 '+str(int(time.time())),'format':'manju','market':'cn'})
task='本次验收必须且只能调用一次 subagent_spawn，role=scout，mode=parallel，tasks=["核查本项目的格式与分段范围，调用 gate_run FormatSelected 和 ChunkPolicy，通过后用不超过60字汇报，不搜索网络不读知识库不写产物。","独立复核本项目格式与分段范围，调用 gate_run FormatSelected 和 ChunkPolicy，通过后用不超过60字汇报，不搜索网络不读知识库不写产物。"]。不要改成单分支。你也需运行 FormatSelected、ChunkPolicy 与 done_check。子分支失败时如实结束本次父任务，禁止重新委派或替它重做。'
parent=api('POST','/runs',{'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
rid=parent['id'];save(projectId=project['id'],parentRunId=rid,stage='waiting_for_real_child_model_request')
deadline=time.time()+480;target=None
while time.time()<deadline:
 replay=api('GET','/runs/'+rid+'/replay');steps=replay['steps']
 admits=[s for s in steps if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('spawning_run_id')==rid]
 chosen=next((s for s in admits if s['payload'].get('inputIndex')==1),None)
 if chosen:
  target=chosen['payload']['spawned_run_id']
  start=next((s for s in steps if s['kind']=='run_start' and s['payload'].get('child_run_id')==target),None)
  requested=any(s['kind']=='model_call' and s['payload'].get('child_run_id')==target for s in steps)
  tool_started=any(s['kind']=='tool_call' and s['payload'].get('child_run_id')==target for s in steps)
  if start and requested and not tool_started:
   pid=start['payload']['processId'];cmd=Path(f'/proc/{pid}/cmdline').read_bytes()
   assert b'nestedEntry.js' in cmd,cmd
   ppid=int(next(line.split()[1] for line in Path(f'/proc/{pid}/status').read_text().splitlines() if line.startswith('PPid:')))
   assert ('API_BASE='+ORIGIN).encode()+b'\0' in Path(f'/proc/{ppid}/environ').read_bytes()
   os.kill(pid,signal.SIGKILL)
   save(stage='waiting_for_failed_parent',failedChildRunId=target,terminatedTestProcessId=pid)
   print('Injected SIGKILL into isolated child after real model request',flush=True);break
 if replay['run']['status'] in ['failed','succeeded','dead','cancelled']:
  save(stage='initial_run_finished_without_fault',status=replay['run']['status']);raise RuntimeError('Parent ended before child fault could be injected')
 time.sleep(.4)
else:raise RuntimeError('No live target child model request before deadline')
while time.time()<deadline:
 replay=api('GET','/runs/'+rid+'/replay')
 if replay['run']['status'] in ['failed','dead','cancelled']:break
 time.sleep(1)
else:raise RuntimeError('Parent did not reach failure')
jobs=api('GET','/jobs?projectId='+project['id'])
job=next(j for j in jobs if j.get('resultRef')==rid)
context=api('GET','/jobs/'+job['id']+'/branch-retry-context')
selected=next(b for b in context['branches'] if b['sourceChildRunId']==target)
save(jobId=job['id'],stage='retry_context',selection={k:v for k,v in selected.items() if k!='artifactVersionPins'})
assert selected['eligible'],selected['reason']
good=[s['payload']['spawned_run_id'] for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('status')=='succeeded' and s['payload'].get('spawning_run_id')==rid]
assert len(good)==1,good
request={'requestId':str(uuid.uuid4()),'branchId':selected['branchId'],'sourceChildRunId':target,'expectedOutcomeId':selected['expectedOutcomeId'],'expectedLeaseVersion':context['expectedLeaseVersion']}
if os.environ.get('E2E_WAIT_FOR_BROWSER')=='1':
 save(stage='awaiting_browser_confirmation',successfulSiblingRunId=good[0])
 confirm_until=time.time()+180
 while time.time()<confirm_until:
  if api('GET','/jobs/'+job['id'])['status']!='failed':break
  time.sleep(.5)
 else:raise RuntimeError('Browser did not confirm branch retry')
else:
 api('POST','/jobs/'+job['id']+'/retry',{'branchRetry':request})
 save(stage='retry_submitted',successfulSiblingRunId=good[0],requestId=request['requestId'])
deadline=time.time()+600
while time.time()<deadline:
 replay=api('GET','/runs/'+rid+'/replay')
 status=replay['run']['status']
 if status in ['succeeded','failed','dead','cancelled']:
  time.sleep(1);replay=api('GET','/runs/'+rid+'/replay')
  if replay['run']['status']==status:break
 time.sleep(1)
else:raise RuntimeError('Retry did not finish')
retries=[s for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('retryAdmissionId')]
assert len(retries)==1,len(retries)
assert retries[0]['payload']['branchId']==selected['branchId']
assert retries[0]['payload']['retryOfChildRunId']==target
assert retries[0]['payload']['attempt']==2
assert len([s for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('spawned_run_id')==good[0]])==1
save(stage='finished',status=replay['run']['status'],retryChildRunId=retries[0]['payload']['spawned_run_id'],
 modelCalls=len([s for s in replay['steps'] if s['kind']=='model_call']),usageEvents=len([s for s in replay['steps'] if s['kind']=='usage']))
assert replay['run']['status']=='succeeded',report
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
