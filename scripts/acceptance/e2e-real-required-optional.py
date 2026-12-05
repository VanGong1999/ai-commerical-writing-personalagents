"""Actual-provider required/optional advisory timeout with an existing delivery.
Run only on an isolated API/Worker with fork=true and a short configured child
 deadline (acceptance uses 30s). Pause only this test's verified nested process
 after a genuine child usage event; let the production deadline terminate it.
"""
import json,os,signal,time
from pathlib import Path
from urllib.parse import urlsplit
import requests

origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(origin).hostname in {'127.0.0.1','localhost'},'Use an isolated local API'
assert os.environ.get('E2E_ALLOW_CHILD_TERMINATION')=='1','Explicit test process fault flag required'
base=origin+'/api/v1';output=Path(os.environ.get('E2E_REPORT','/tmp/real-required-optional.json'))
source=json.loads(Path(os.environ['E2E_REUSE_SOURCE_REPORT']).read_text())
original_case=next(c for c in source['cases'] if c['scenario']=='logline' and c['stage']=='verified')
state={'provider':'MiniMax','mockModel':False,'mockApi':False,'cases':[]}
def save():output.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 r=requests.request(method,base+path,json=body,timeout=25);r.raise_for_status();return r.json()
try:
 original=next(a for a in api('GET','/projects/'+original_case['projectId']+'/artifacts') if a['type']=='logline')
 state['source']={'projectId':original_case['projectId'],'artifactId':original['id'],'kind':'author-saved copy of a real MiniMax output'}
 scenarios=[('optional_review',False),('required_review',True),('required_missing_output',True)]
 requested=os.environ.get('E2E_CASE')
 assert not requested or requested in {name for name,_ in scenarios},'Unknown acceptance case'
 for scenario,required in scenarios:
  if requested and scenario!=requested:continue
  project=api('POST','/projects',{'title':'真实必需/可选评审超时 · '+scenario,'format':'manju','market':'cn'})
  selected=None if scenario=='required_missing_output' else api('POST','/projects/'+project['id']+'/artifacts',{k:original[k] for k in ('type','title','bodyMarkdown','bodyJson')})
  child_task='只读评审本项目已保存的logline候选。必须先单独调用 artifact_list 读取完整候选，下一轮单独 project_get 核对格式，再调用 FormatSelected 和 ChunkPolicy 门禁，最后 done_check。不要把这些阶段合成一次调用；不写稿件或记忆，不搜索网络。'
  prior_delivery=f'已有作者提供的有效logline候选，ID={selected["id"]}，版本={selected["version"]}，本次必须沿用作为交付。' if selected else '本项目没有已有稿件，必需子任务应创建一份logline作为交付。'
  role='scout'
  if not selected:
   role='custom, agentId=topic.logline_title'
   child_task='为《重生破产前夜》创建一份logline候选：林舟重生回破产前三天，通过谈判阻止合伙人周明夺权。第一轮必须仅调用一次artifact_list，不得同时创建或修改。下一轮单独读取deliver/logline技能，再在后续轮次创建候选，执行Schema、TitleClarityGate与done_check。'
  task=f'{prior_delivery}先运行父岗位FormatSelected和ChunkPolicy门禁；随后必须且只能调用一次 subagent_spawn，role={role}，mode=single，required={str(required).lower()}，task原样传入：{child_task}。等待评审结束。评审失败后不得重复委派、不得重做它的工作。父任务继续done_check并如实结束。'+('评审是可选建议；失败时保留原稿交付，并明确披露评审未完成。' if not required else '评审是必需条款；失败后即使原稿完好也不能宣称本次交付已通过，保留原稿并报告需要处理的失败分支。')
  parent=api('POST','/runs',{'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task,**({'reuseArtifactIds':[selected['id']],'reuseArtifactVersions':{selected['id']:selected['version']}} if selected else {})}})
  case={'scenario':scenario,'required':required,'projectId':project['id'],'parentRunId':parent['id'],'selectedArtifact':selected,'stage':'awaiting_actual_child_usage'}
  state['cases'].append(case);save();until=time.monotonic()+480;paused=None
  try:
   while time.monotonic()<until:
    replay=api('GET','/runs/'+parent['id']+'/replay');steps=replay['steps']
    admits=[s for s in steps if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('spawning_run_id')==parent['id']]
    assert len(admits)<=1,'Unexpected replacement delegation'
    if admits:
     admission=admits[0]['payload'];child=admission['spawned_run_id']
     assert admission.get('required') is required
     start=next((s for s in steps if s['kind']=='run_start' and s['payload'].get('child_run_id')==child),None)
     child_usage=[u for u in api('GET','/usage?project_id='+project['id']) if u.get('runId')==child]
     ended=any(s['kind']=='run_end' and s['payload'].get('child_run_id')==child for s in steps)
     if start and child_usage and not ended:
      assert all(u['model']=='MiniMax-M3.1-Flash' for u in child_usage)
      pid=start['payload']['processId'];cmd=Path(f'/proc/{pid}/cmdline').read_bytes();assert b'nestedEntry.js' in cmd
      ppid=int(next(x.split()[1] for x in Path(f'/proc/{pid}/status').read_text().splitlines() if x.startswith('PPid:')))
      assert ('API_BASE='+origin).encode()+b'\0' in Path(f'/proc/{ppid}/environ').read_bytes()
      os.kill(pid,signal.SIGSTOP);paused=pid
      case.update(stage='waiting_for_production_deadline',childRunId=child,pausedProcessId=pid,actualChildUsageBeforeFault=child_usage);save();break
    if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):raise RuntimeError('Run finished before the requested real timeout fault')
    time.sleep(.025)
   else:raise RuntimeError('No actual child provider usage before deadline')
   while time.monotonic()<until:
    replay=api('GET','/runs/'+parent['id']+'/replay')
    if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
    time.sleep(.1)
   else:raise RuntimeError('Parent did not finish after production timeout')
  finally:
   # Never leave our paused process suspended if acceptance itself fails.
   if paused is not None:
    try:os.kill(paused,signal.SIGCONT)
    except ProcessLookupError:pass
  steps=replay['steps'];admissions=[s for s in steps if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('spawning_run_id')==parent['id']]
  outcome=next(s['payload'] for s in reversed(steps) if s['kind']=='subagent' and s['payload'].get('spawned_run_id')==case['childRunId'] and s['payload'].get('status'))
  receipts=[s['payload'] for s in steps if s['kind']=='receipt' and not s['payload'].get('child_run_id')]
  successful=next((r['terminalResult'] for r in reversed(receipts) if r.get('terminalResult',{}).get('status')=='succeeded'),None)
  artifacts=api('GET','/projects/'+project['id']+'/artifacts')
  job=next(j for j in api('GET','/jobs') if j.get('resultRef')==parent['id'])
  usage=api('GET','/usage?project_id='+project['id'])
  case.update(stage='finished',status=replay['run']['status'],outcome=outcome,receiptPayloads=receipts,successfulReceipt=successful,
              artifactUnchanged=artifacts==([selected] if selected else []),artifactCount=len(artifacts),usageEvidence=usage,jobId=job['id'],stepCount=len(steps));save()
  assert len(admissions)==1 and case['artifactUnchanged']
  assert outcome['status']=='failed' and outcome['errorCode']=='SUBAGENT_TIMEOUT',outcome
  assert any(s['kind']=='run_end' and s['payload'].get('child_run_id')==case['childRunId'] and s['payload'].get('status')=='failed' for s in steps)
  if not required:
   assert case['status']=='succeeded' and successful
   assert successful['artifactIds']==[selected['id']] and successful['outputVersions']=={selected['id']:selected['version']}
   assert successful['optionalChildFailures'][0]['runId']==case['childRunId']
   assert '可选子任务未完成' in successful['receipt']['narrative']
  else:
   assert case['status']=='failed' and not successful
   assert any(r.get('status')=='failed' for r in receipts)
   case['branchRetryContext']=api('GET','/jobs/'+job['id']+'/branch-retry-context')
   assert any(b['sourceChildRunId']==case['childRunId'] and b['eligible'] for b in case['branchRetryContext']['branches'])
  assert all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
  case['stage']='verified';save();print('verified '+scenario+' required='+str(required),flush=True)
 state['stage']='verified';save()
except Exception as error:
 state['stage']='failed';state['error']=str(error)[:1800];save();raise
