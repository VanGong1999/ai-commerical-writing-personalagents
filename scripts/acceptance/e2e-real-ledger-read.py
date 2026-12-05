"""Real-model choice of a read-only ledger tool; no model or API response mocks.
Requires requests and an isolated local API/Worker with actual provider credentials.
"""
import os,json,time,requests
from pathlib import Path
from urllib.parse import urlsplit
ORIGIN=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(ORIGIN).hostname in {'127.0.0.1','localhost'}, 'Use an isolated local API'
BASE=ORIGIN+'/api/v1'
REPORT=Path(os.environ.get('E2E_REPORT','/tmp/real-ledger-read-report.json'))
state={'test':'real-model read-only ledger capability selection','mockModel':False}
def save(**values):
 state.update(values);REPORT.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 response=requests.request(method,BASE+path,json=body,timeout=25)
 if not response.ok:raise RuntimeError(f'{method} {path} HTTP {response.status_code}: {response.text[:300]}')
 return response.json()
try:
 existing=os.environ.get('E2E_PARENT_RUN_ID')
 run=api('GET','/runs/'+existing) if existing else None
 p={'id':run['projectId']} if run else api('POST','/projects',{'title':'真实模型只读台账验收','format':'manju','market':'cn'})
 path=f"/memories/projects/{p['id']}/foreshadow_ledger.json"
 content=json.dumps({'schemaVersion':'foreshadow-ledger/1','entries':[
  {'id':'F1','text':'签收单上缺失的签名','status':'open','plantEp':1,'dueEp':2},
  {'id':'F2','text':'仓库的备用钥匙','status':'open','plantEp':3,'dueEp':7}]},ensure_ascii=False)
 before=api('GET','/memory/file?'+requests.compat.urlencode({'path':path})) if existing else api('PUT','/memory/file',{'path':path,'projectId':p['id'],'content':content,'checkCas':True,'expectedHash':None})
 task='本次必须且只能调用一次 subagent_spawn，role=scout，mode=single。子任务原话：只读审计本项目已保存的伏笔台账，当前第5集。使用专门的只读台账查询能力报告开放项和逾期项，不使用更新台账工具，不写任何稿件或记忆；完成 FormatSelected 与 ChunkPolicy 门禁。父任务采用子任务结论并完成自己的门禁与 done_check。'
 prior_admissions=None
 if existing:
  history=api('GET','/runs/'+existing+'/replay')
  prior_admissions=len([s for s in history['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted'])
  job=next(j for j in api('GET','/jobs') if j.get('resultRef')==existing)
  api('POST','/jobs/'+job['id']+'/retry')
 else:run=api('POST','/runs',{'projectId':p['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(projectId=p['id'],parentRunId=run['id'],stage='running',memoryPath=path,beforeHash=before['hash'])
 until=time.time()+480
 while time.time()<until:
  replay=api('GET',f"/runs/{run['id']}/replay")
  if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
  time.sleep(.5)
 else:raise RuntimeError('Run did not finish')
 calls=[s['payload'] for s in replay['steps'] if s['kind']=='tool_call']
 reads=[s for s in replay['steps'] if s['kind']=='tool_result' and s['payload'].get('name')=='payoff_ledger_read' and s['payload'].get('child_run_id')]
 after=api('GET','/memory/file?'+requests.compat.urlencode({'path':path}))
 artifacts=api('GET',f"/projects/{p['id']}/artifacts")
 save(stage='finished',status=replay['run']['status'],calls=[{'name':c['name'],'args':c.get('args'),'childRunId':c.get('child_run_id')} for c in calls],
  afterHash=after['hash'],memoryUnchanged=after==before,artifactCount=len(artifacts),readResults=[json.loads(s['payload']['result']) for s in reads])
 assert replay['run']['status']=='succeeded',state
 assert reads,'Model did not select the dedicated read capability'
 assert state['memoryUnchanged'] and not artifacts
 assert not any(c['name'] in ('payoff_ledger','memory_write','artifact_create','fs_write','fs_edit','checklist_open','exchange_chain_step') for c in calls)
 admissions=len([s for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted'])
 assert admissions==(prior_admissions if existing else 1),admissions
 save(admittedChildren=admissions,resumedExistingRun=bool(existing))
 save(stage='verified')
 print(json.dumps({k:v for k,v in state.items() if k!='calls'},ensure_ascii=False,indent=2))
except Exception as error:
 save(error=str(error)[:1500]);raise
