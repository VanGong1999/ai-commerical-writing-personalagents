"""Acceptance through actual provider + worker + durable subagent execution, no response mocks."""
import os,json,time,requests
from pathlib import Path
from urllib.parse import urlsplit
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(origin).hostname in {'127.0.0.1','localhost'}
base=origin+'/api/v1'
report=Path(os.environ.get('E2E_REPORT','/tmp/real-memory-pages.json'))
state={'test':'real provider bounded memory/ledger pages and repeat reference','mockModel':False}
def save(**fields):
 state.update(fields);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 response=requests.request(method,base+path,json=body,timeout=25)
 if not response.ok:raise RuntimeError(f'{method} {path}: HTTP {response.status_code}: {response.text[:200]}')
 return response.json()
def memory(path):return api('GET','/memory/file?'+requests.compat.urlencode({'path':path}))
try:
 project=api('POST','/projects',{'title':'真实模型大记忆与台账定位验收','format':'manju','market':'cn'})
 memory_path=f"/memories/projects/{project['id']}/bible/long-evidence.md"
 ledger_path=f"/memories/projects/{project['id']}/foreshadow_ledger.json"
 content='无关背景文字。'*20000+'\r\n审查锚点R77：签收人为陈墨，金额7319元。\r\n'+'后续背景。'*1000
 entries=[{'id':f'F{i}','text':'日常线索背景。'*10,'plantEp':1,'dueEp':9,'status':'open'} for i in range(2000)]
 entries[-1].update(text='审查锚点R77：签收人为陈墨，金额7319元。'+'补充说明。'*3000,dueEp=2)
 before={}
 for path,text in [(memory_path,content),(ledger_path,json.dumps({'entries':entries},ensure_ascii=False))]:
  api('PUT','/memory/file',{'path':path,'projectId':project['id'],'content':text,'checkCas':True,'expectedHash':None})
  before[path]=memory(path)
 child=f'只读核查。1）memory_get 读取 {memory_path}，query="审查锚点R77"，不要从头读取。必须再调用一次完全相同参数的 memory_get，第二次不传 reread，验证重复页引用。2）payoff_ledger_read，query="审查锚点R77"，currentEp=5；同参数再调用一次，第二次不传 reread。不得读取完整台账或更新。汇报签收人、金额，记忆命中 charOffset/contentHash、台账 entryIndex/id/contentHash、总条数与逾期总数。完成 FormatSelected 和 ChunkPolicy 门禁。'
 task='本次必须且只能调用一次 subagent_spawn，role=scout，mode=single，task 原样传下列子任务。父任务等候并采用子任务证据，不亲自核查文件，不创建稿件，不写记忆。然后完成自身门禁及 done_check。子任务：'+child
 run=api('POST','/runs',{'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='running',projectId=project['id'],parentRunId=run['id'],memoryPath=memory_path,ledgerPath=ledger_path,sourceMemoryChars=len(content),totalLedgerEntries=len(entries))
 until=time.time()+600
 while time.time()<until:
  replay=api('GET','/runs/'+run['id']+'/replay')
  if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
  time.sleep(.5)
 else:raise RuntimeError('timeout')
 calls=[s['payload'] for s in replay['steps'] if s['kind']=='tool_call']
 read_results=[{'name':s['payload']['name'],'childRunId':s['payload'].get('child_run_id'),'result':json.loads(s['payload']['result'])} for s in replay['steps'] if s['kind']=='tool_result' and s['payload'].get('name') in ('memory_get','bible_read','payoff_ledger_read')]
 unchanged=all(memory(path)==before[path] for path in before)
 admissions=[s['payload'] for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted']
 save(stage='finished',status=replay['run']['status'],calls=calls,readResults=read_results,memoryUnchanged=unchanged,admittedChildren=len(admissions))
 assert replay['run']['status']=='succeeded',replay['run']['status']
 assert unchanged and len(admissions)==1
 for names in (('memory_get','bible_read'),('payoff_ledger_read',)):
  name='/'.join(names)
  results=[r['result'] for r in read_results if r['name'] in names]
  assert any(r.get('repeated') and r.get('previousToolCallId') and 'content' not in r and 'entries' not in r for r in results),(name,'missing repeat reference')
  assert all(len(json.dumps(r,ensure_ascii=False,separators=(',',':')).encode())<=8192 for r in results)
 assert any('7319' in r['result'].get('content','') and r['result']['charOffset']>100000 for r in read_results)
 assert any(r['name']=='payoff_ledger_read' and any(e.get('entryIndex')==1999 and '7319' in e['text'] for e in r['result'].get('entries',[])) and r['result'].get('overdueCount')==1 for r in read_results)
 assert not api('GET',f"/projects/{project['id']}/artifacts")
 assert not any(c['name'] in ('payoff_ledger','memory_write','bible_write','fs_write','fs_edit','artifact_create') for c in calls)
 save(stage='verified')
 print(json.dumps({k:v for k,v in state.items() if k not in ('calls','readResults')},ensure_ascii=False),flush=True)
except Exception as error:
 save(error=str(error));raise
