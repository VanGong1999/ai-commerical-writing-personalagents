"""Run only explicit isolated KB jobs against real MiniMax and revoke in flight."""
import json,os,sqlite3,subprocess,tempfile,time
from pathlib import Path
import requests
root=Path(__file__).resolve().parents[2];base='http://127.0.0.1:8108/api/v1'
folder=Path(Path('/tmp/writing-real-dir').read_text()).resolve()
assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('writing-real-')
database=folder/'real.db';report=Path(os.environ.get('E2E_REPORT','/tmp/kb-write-fence-real-minimax.json'))
state={'mockModel':False,'mockApi':False,'provider':'MiniMax','cases':[]}
def save():report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 r=requests.request(method,base+path,timeout=30,**kwargs);r.raise_for_status();return r.json()
# Instrument only request dispatch; preserve the actual HTTPX client, provider
# request and response. No fake completion or fake API is used.
child=r'''
import os,sys,asyncio
from pathlib import Path
from dotenv import dotenv_values
root=Path(sys.argv[1]);folder=Path(sys.argv[2]);marker=Path(sys.argv[3]);job_id=sys.argv[4]
for k,v in dotenv_values(root/'.env').items():
 if v is not None:os.environ[k]=v
os.environ.update(DATABASE_URL='sqlite:///'+str(folder/'real.db'),REDIS_URL='redis://127.0.0.1:6387/0',LLM_DEFAULT_PROVIDER='minimax',JOB_EVENTS_CHANNEL_PREFIX='p0-real:events:',JOB_CANCEL_PREFIX='p0-real:cancel:')
os.environ['LLM_MODEL_CONTEXT_WINDOWS']='{"MiniMax-M3.1-Flash":65536}'
sys.path[:0]=[str(root/'services/api'),str(root/'services/job-worker'),str(root/'packages/llm-gateway')]
from llm_gateway.client import _get_http_client
async def sent(request):
 if request.url.path.endswith('/chat/completions'):
  marker.write_text('real HTTPX request dispatch')
_get_http_client().event_hooks['request'].append(sent)
from main import process_one
asyncio.run(process_one(job_id,{}))
'''
try:
 modes=os.environ.get('E2E_MODES','delete,cancel,owner,job_owner').split(',')
 assert modes and all(mode in {'delete','cancel','owner','job_owner'} for mode in modes)
 for mode in modes:
  doc=api('POST','/kb/docs',params={'title':'并发撤销真实验收 '+mode,'doc_type':'notes'},data={'content':'第一章\n陈墨收到一份签收单，金额7319元。黎明前他发现钥匙与签收单的日期不符，决定先核实证人。\n'})
  identity=doc['id']
  with sqlite3.connect(database) as conn:original_owner=conn.execute('SELECT user_id FROM knowledgedoc WHERE id=?',(identity,)).fetchone()[0]
  job_id=api('POST','/kb/docs/'+identity+'/analyze',json={'analysisScope':'sample'})['jobId']
  work=Path(tempfile.mkdtemp(prefix='kb-fence-inflight-'));marker=work/'dispatch';log=work/'worker.log'
  with log.open('w') as output:
   process=subprocess.Popen([str(root/'services/api/.venv/bin/python'),'-c',child,str(root),str(folder),str(marker),job_id],stdout=output,stderr=output)
   case={'mode':mode,'originalOwner':original_owner,'docId':identity,'jobId':job_id,'processId':process.pid};state['cases'].append(case);save()
   until=time.monotonic()+120
   while not marker.exists():
    if process.poll() is not None:raise RuntimeError('Explicit worker exited before actual provider dispatch: '+str(log))
    if time.monotonic()>until:raise TimeoutError('No actual HTTP request dispatch marker; worker still tracked at '+str(process.pid))
    time.sleep(.02)
   case['providerDispatchObserved']=True
   if mode=='delete':case['revocation']=api('DELETE','/kb/docs/'+identity)
   elif mode=='cancel':
    r=requests.post(base+'/jobs/'+job_id+'/cancel',timeout=20);r.raise_for_status();case['revocationStatus']=r.json()['status']
   else:
    with sqlite3.connect(database) as conn:
     conn.execute("UPDATE knowledgedoc SET user_id=?,status=? WHERE id=?",('other-test-owner','parsing' if mode=='job_owner' else 'ready',identity))
     if mode=='job_owner':conn.execute('UPDATE job SET user_id=? WHERE id=?',('other-test-owner',job_id))
    case['revocation']='actual owner change of this isolated test source'
   save()
   try:process.wait(timeout=240)
   except subprocess.TimeoutExpired:raise TimeoutError('Actual provider worker still running at '+str(process.pid))
  assert process.returncode==0, str(log)
  with sqlite3.connect(database) as conn:
   conn.row_factory=sqlite3.Row
   job=dict(conn.execute('SELECT id,status,error FROM job WHERE id=?',(job_id,)).fetchone())
   usage=[dict(r) for r in conn.execute('SELECT id,user_id,model,prompt_tokens,completion_tokens,agent_id FROM usageevent WHERE run_id=?',(job_id,))]
   source=conn.execute('SELECT user_id,status,storage_uri FROM knowledgedoc WHERE id=?',(identity,)).fetchone()
   counts={table:conn.execute('SELECT count(*) FROM '+table+' WHERE '+column+'=?',(identity,)).fetchone()[0] for table,column in [('analysisreport','doc_id'),('graphsnapshot','doc_id'),('tropeclip','source_doc_id'),('storyfingerprint','doc_id')]}
  case.update(job=job,usageEvidence=usage,source=None if source is None else dict(source),derivedCounts=counts)
  save()
  assert job['status']=='cancelled' and all(v==0 for v in counts.values())
  assert len(usage)==1 and usage[0]['model']=='MiniMax-M3.1-Flash' and usage[0]['prompt_tokens']>0
  if mode=='delete':assert source is None
  elif mode in ('owner','job_owner'):
   assert source['user_id']=='other-test-owner' and source['status']==('parsing' if mode=='job_owner' else 'ready')
   assert usage[0]['user_id']==original_owner
  else:assert source['status']=='ready'
 state['stage']='verified';state['totalModelCalls']=sum(len(c['usageEvidence']) for c in state['cases']);save()
 print(json.dumps({'stage':state['stage'],'modelCalls':state['totalModelCalls'],'cases':[c['mode'] for c in state['cases']]}))
except Exception as error:state['error']=str(error)[:1600];save();raise
