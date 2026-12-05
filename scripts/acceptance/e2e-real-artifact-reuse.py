"""Actual MiniMax checks an explicitly selected saved edition, without rewriting it."""
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit
import requests

origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(origin).hostname in {'127.0.0.1','localhost'},'Use an isolated local API'
base=origin+'/api/v1'
report=Path(os.environ.get('E2E_REPORT','/tmp/real-artifact-reuse.json'))
source=json.loads(Path(os.environ['E2E_REUSE_SOURCE_REPORT']).read_text())
case=next(c for c in source['cases'] if c['scenario']=='logline' and c['stage']=='verified')
state={'provider':'MiniMax','mockModel':False,'mockApi':False,'sourceModelProjectId':case['projectId']}
def save(**values):
    state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
    r=requests.request(method,base+path,json=body,timeout=25);r.raise_for_status();return r.json()
try:
    original=next(a for a in api('GET','/projects/'+case['projectId']+'/artifacts') if a['type']=='logline')
    project=api('POST','/projects',{'title':'真实旧稿版本锁定验收','format':'manju','market':'cn'})
    # An author-saved copy of an actual model output; no fabricated model response.
    selected=api('POST','/projects/'+project['id']+'/artifacts',
        {k:original[k] for k in ('type','title','bodyMarkdown','bodyJson')})
    input_json={'format':'manju','reuseArtifactIds':[selected['id']],
                'reuseArtifactVersions':{selected['id']:selected['version']},
                'task':'只验收明确选定的已保存 logline，不创作新候选，不更新任何产物或记忆。先用 artifact_list 读取所选原文，以指定 artifactId 运行 Schema 与 TitleClarityGate，完成 done_check。原稿已足够完整，不要补写；发现问题直接报告。'}
    stale=requests.post(base+'/runs',json={'projectId':project['id'],'agentId':'topic.logline_title',
        'inputJson':{**input_json,'reuseArtifactVersions':{selected['id']:99}}},timeout=25)
    assert stale.status_code==409,stale.text[:200]
    run=api('POST','/runs',{'projectId':project['id'],'agentId':'topic.logline_title','inputJson':input_json})
    save(stage='running',projectId=project['id'],parentRunId=run['id'],selectedArtifact=selected,
         sourceArtifactId=original['id'],staleSubmission={'status':stale.status_code,'body':stale.json()})
    until=time.monotonic()+480
    while time.monotonic()<until:
        replay=api('GET','/runs/'+run['id']+'/replay')
        if replay['run']['status'] in ('succeeded','failed','cancelled','dead'):break
        time.sleep(.5)
    else:raise RuntimeError('Real reuse run did not finish')
    saved=next((s['payload']['terminalResult'] for s in reversed(replay['steps']) if s['kind']=='receipt' and s['payload'].get('terminalResult')),None)
    artifacts=api('GET','/projects/'+project['id']+'/artifacts')
    usage=api('GET','/usage?project_id='+project['id'])
    save(stage='finished',status=replay['run']['status'],artifactUnchanged=artifacts==[selected],
         receipt=saved,usageEvidence=usage,stepCount=len(replay['steps']))
    assert replay['run']['status']=='succeeded'
    assert saved and saved['outputVersions']=={selected['id']:selected['version']}
    assert artifacts==[selected]
    assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
    save(stage='verified')
    print(json.dumps({'runId':run['id'],'status':state['status'],'usageEvents':len(usage),'artifactUnchanged':True},ensure_ascii=False))
except Exception as error:
    save(error=str(error)[:1500]);raise
