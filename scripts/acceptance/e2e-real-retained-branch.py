"""Real-provider saved-candidate recovery against an isolated local API/Worker.
Requires requests and E2E_ALLOW_CHILD_TERMINATION=1. Optional E2E_WAIT_FOR_BROWSER=1.
Never terminates a process unless it belongs to this test's admitted child.
"""
import json,os,signal,time,uuid
from pathlib import Path
from urllib.parse import urlsplit
import requests

ORIGIN=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(ORIGIN).hostname in {'127.0.0.1','localhost'}, 'Use an isolated local test API'
assert os.environ.get('E2E_ALLOW_CHILD_TERMINATION')=='1', 'Explicit child fault opt-in required'
BASE=ORIGIN+'/api/v1'
REPORT=Path(os.environ.get('E2E_REPORT','/tmp/real-retained-branch-report.json'))
state={'test':'real-provider saved-candidate branch recovery','mockModel':False}
def save(**changes):
    state.update(changes);REPORT.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
    response=requests.request(method,BASE+path,json=body,timeout=25)
    if not response.ok:raise RuntimeError(f'{method} {path} HTTP {response.status_code}: {response.text[:500]}')
    return response.json()

def run():
    project=api('POST','/projects',{'title':'真实模型已有候选恢复验收 '+str(int(time.time())),'format':'manju','market':'cn'})
    task='先读 deliver/logline 技能。为林舟重生回破产前三天、谈判阻止合伙人周明夺权的故事完成片名和卖点。先 artifact_create 创建唯一 logline 粗稿：titles=[{text:"重生破产前夜"}], logline="林舟重生回破产前三天，通过谈判阻止合伙人周明夺权。"，bodyMarkdown 写出这份粗稿，此时不填写 blurb_short。收到创建结果后，再在后续回合用 artifact_update(expectedVersion) 给同一 ID 的 bodyJson 补上 blurb_short="距离破产只剩三天，林舟先夺回公司控制权。" 并保留 titles 与 logline。已有该候选时禁止创建重复稿。最后对保存的同一产物执行 Schema 和 TitleClarityGate，完成 done_check。'
    parent=api('POST','/runs',{'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju',
        'task':'本次必须且只能委派一次 subagent_spawn，role=custom, agentId=topic.logline_title, mode=single，完整子任务如下：'+task+'。子任务失败则如实结束，不得自己重做或再次派单。父任务也需完成 FormatSelected、ChunkPolicy、done_check。'}})
    rid=parent['id'];save(projectId=project['id'],parentRunId=rid,stage='waiting_for_saved_candidate')
    until=time.time()+480;target=None
    while time.time()<until:
        replay=api('GET',f'/runs/{rid}/replay');steps=replay['steps']
        admission=next((s for s in steps if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('spawning_run_id')==rid),None)
        if admission:
            target=admission['payload']['spawned_run_id']
            write=next((s['payload']['artifactWrite'] for s in steps if s['kind']=='tool_result' and s['payload'].get('child_run_id')==target and s['payload'].get('name')=='artifact_create' and s['payload'].get('status')=='done' and s['payload'].get('artifactWrite')),None)
            advanced=any(s['kind']=='tool_call' and s['payload'].get('child_run_id')==target and s['payload'].get('name')=='artifact_update' for s in steps)
            if write and not advanced:
                start=next(s for s in steps if s['kind']=='run_start' and s['payload'].get('child_run_id')==target)
                pid=start['payload']['processId']
                assert b'nestedEntry.js' in Path(f'/proc/{pid}/cmdline').read_bytes()
                ppid=int(next(x.split()[1] for x in Path(f'/proc/{pid}/status').read_text().splitlines() if x.startswith('PPid:')))
                assert ('API_BASE='+ORIGIN).encode()+b'\0' in Path(f'/proc/{ppid}/environ').read_bytes()
                os.kill(pid,signal.SIGKILL)
                save(stage='child_stopped_after_saved_candidate',failedChildRunId=target,originalArtifact=write,terminatedTestProcessId=pid)
                break
        if replay['run']['status'] in ('failed','dead','cancelled','succeeded'):
            raise RuntimeError('Initial run ended before safe post-save fault boundary')
        time.sleep(.1)
    else:raise RuntimeError('No safe post-save boundary found')
    until=time.time()+120
    while time.time()<until:
        replay=api('GET',f'/runs/{rid}/replay')
        if replay['run']['status'] in ('failed','dead','cancelled'):break
        time.sleep(.5)
    else:raise RuntimeError('Parent did not fail after child fault')
    job=next(j for j in api('GET','/jobs') if j.get('resultRef')==rid)
    context=api('GET',f"/jobs/{job['id']}/branch-retry-context")
    branch=next(b for b in context['branches'] if b['sourceChildRunId']==target)
    assert not branch['eligible'] and branch['resumeEligible'],branch
    assert branch['retainedArtifactVersions']=={write['id']:write['version']},branch
    request={'requestId':str(uuid.uuid4()),'branchId':branch['branchId'],'sourceChildRunId':target,
        'expectedOutcomeId':branch['expectedOutcomeId'],'expectedLeaseVersion':context['expectedLeaseVersion'],
        'retainedArtifactVersions':branch['retainedArtifactVersions']}
    save(jobId=job['id'],stage='awaiting_browser_confirmation' if os.environ.get('E2E_WAIT_FOR_BROWSER')=='1' else 'submitting_recovery',selection=request)
    if os.environ.get('E2E_WAIT_FOR_BROWSER')=='1':
        until=time.time()+300
        while time.time()<until:
            if api('GET',f"/jobs/{job['id']}")['status'] not in ('failed','dead','cancelled'):break
            time.sleep(.5)
        else:raise RuntimeError('Browser did not submit saved-candidate recovery')
    else:api('POST',f"/jobs/{job['id']}/retry",{'branchRetry':request})
    until=time.time()+600
    while time.time()<until:
        replay=api('GET',f'/runs/{rid}/replay')
        if replay['run']['status'] in ('failed','dead','cancelled','succeeded'):break
        time.sleep(.5)
    else:raise RuntimeError('Recovered parent did not finish')
    retries=[s['payload'] for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted' and s['payload'].get('retryAdmissionId')]
    artifacts=api('GET',f"/projects/{project['id']}/artifacts")
    save(stage='finished',status=replay['run']['status'],retryAdmissions=retries,
         artifacts=[{k:a.get(k) for k in ('id','version','createdByRunId','status','bodyJson')} for a in artifacts])
    assert replay['run']['status']=='succeeded',state
    assert len(retries)==1 and retries[0]['attempt']==2 and retries[0]['retryOfChildRunId']==target,retries
    assert len(artifacts)==1 and artifacts[0]['id']==write['id'],artifacts
    assert artifacts[0]['createdByRunId']==target and artifacts[0]['version']>write['version'],artifacts
    assert artifacts[0]['bodyJson'].get('blurb_short')=='距离破产只剩三天，林舟先夺回公司控制权。',artifacts
    child=retries[0]['spawned_run_id']
    receipt=next(s['payload']['nestedTerminalResult'] for s in replay['steps'] if s['kind']=='receipt' and s['payload'].get('child_run_id')==child and s['payload'].get('nestedTerminalResult'))
    assert receipt['outputVersions']=={write['id']:artifacts[0]['version']},receipt
    parent_receipt=next(s['payload']['terminalResult'] for s in reversed(replay['steps']) if s['kind']=='receipt' and not s['payload'].get('child_run_id') and s['payload'].get('terminalResult'))
    assert parent_receipt['artifactIds']==[write['id']] and parent_receipt['outputVersions']==receipt['outputVersions'],parent_receipt
    assert not any(s['kind']=='tool_call' and s['payload'].get('child_run_id')==child and s['payload'].get('name')=='artifact_create' for s in replay['steps'])
    versions=api('GET',f"/projects/{project['id']}/artifacts/{write['id']}/versions")
    assert any(v.get('actor')=='agent:'+child and v['version']==artifacts[0]['version'] for v in versions),versions
    authorization=next(s for s in replay['steps'] if s['id']==retries[0]['retryAdmissionId'])
    actual_request=authorization['payload']['request']
    repeated=api('POST',f"/jobs/{job['id']}/retry",{'branchRetry':actual_request})
    assert repeated['status']=='succeeded'
    unchanged=api('GET',f'/runs/{rid}/replay')
    assert len([s for s in unchanged['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted'])==2
    save(stage='verified',retryChildRunId=child,outputVersions=receipt['outputVersions'],selection=actual_request,
         parentOutputVersions=parent_receipt['outputVersions'],idempotentRepeatStatus=repeated['status'])
    print(json.dumps(state,ensure_ascii=False,indent=2),flush=True)
try:run()
except Exception as error:
    save(error=str(error)[:2000]);raise
