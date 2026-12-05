"""Real MiniMax normalization, restart admission and stale-envelope acceptance."""
import json,os,sqlite3,subprocess,tempfile,time
from pathlib import Path
from dotenv import dotenv_values
import requests
root=Path(__file__).resolve().parents[2];base='http://127.0.0.1:8108/api/v1'
folder=Path(Path('/tmp/writing-real-dir').read_text()).resolve();assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('writing-real-')
db=folder/'real.db';report=Path(os.environ.get('E2E_REPORT','/tmp/kb-durable-real-minimax.json'))
state={'provider':'MiniMax','mockApi':False,'mockModel':False}
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 r=requests.request(method,base+path,timeout=30,**kwargs);r.raise_for_status();return r.json()
def read_job(identity):
 with sqlite3.connect(db) as c:
  c.row_factory=sqlite3.Row;r=dict(c.execute('select id,status,payload,attempts,error from job where id=?',(identity,)).fetchone());r['payload']=json.loads(r['payload']);return r

def usage(identity):
 with sqlite3.connect(db) as c:
  c.row_factory=sqlite3.Row;return [dict(r) for r in c.execute('select id,model,prompt_tokens,completion_tokens from usageevent where run_id=?',(identity,))]

env=dict(os.environ)
for k,v in dotenv_values(root/'.env').items():
 if v is not None:env[k]=v
env.update(DATABASE_URL='sqlite:///'+str(db),REDIS_URL='redis://127.0.0.1:6387/0',LLM_DEFAULT_PROVIDER='minimax',JOB_EVENTS_CHANNEL_PREFIX='p0-real:events:',JOB_CANCEL_PREFIX='p0-real:cancel:',PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'))
env['LLM_MODEL_CONTEXT_WINDOWS']='{"MiniMax-M3.1-Flash":65536}'
child="""import sys,asyncio
from pathlib import Path
from llm_gateway.client import _get_http_client
async def observed(request):
 if request.url.path.endswith('/chat/completions'):Path(sys.argv[2]).write_text('actual provider dispatch')
_get_http_client().event_hooks['request'].append(observed)
from main import process_one
asyncio.run(process_one(sys.argv[1],{}))
"""
def start(identity):
 work=Path(tempfile.mkdtemp(prefix='kb-durable-process-'));marker=work/'request';log=work/'worker.log'
 with log.open('w') as out:
  os.chmod(log,0o600)
  p=subprocess.Popen([str(root/'services/api/.venv/bin/python'),'-c',child,identity,str(marker)],env=env,stdout=out,stderr=out)
 return p,marker,log

def finish(p,log):
 try:p.wait(timeout=240)
 except subprocess.TimeoutExpired:raise TimeoutError('Tracked worker still active: '+str(p.pid))
 assert p.returncode==0,str(log)
try:
 doc=api('POST','/kb/docs',params={'title':'持久来源准入真实验收','doc_type':'notes'},data={'content':'第一章\n陈墨收到金额7319元的签收单，发现钥匙日期有误，决定先核实证人。\n'})
 identity=doc['id'];ingest=next(j for j in api('GET','/jobs') if j['type']=='kb.ingest' and j['payload'].get('docId')==identity)
 analysis_id=api('POST','/kb/docs/'+identity+'/analyze',json={'analysisScope':'sample'})['jobId']
 original=read_job(analysis_id)['payload']['sourceAdmission'];assert ingest['payload']['sourceAdmission']==original
 save(stage='ingest',docId=identity,ingestJobId=ingest['id'],analysisJobId=analysis_id,originalAdmission=original)
 p,marker,log=start(ingest['id']);save(activeProcessId=p.pid);finish(p,log)
 first=read_job(ingest['id']);first_usage=usage(ingest['id'])
 assert first['status']=='succeeded' and len(first_usage)==1
 checkpoint=first['payload']['sourceCheckpoint'];assert checkpoint['admissionId']==original['id'] and checkpoint['binding']!=original
 save(stage='normalization_committed',ingest=first,ingestUsage=first_usage)
 p,marker,log=start(ingest['id']);finish(p,log)
 assert not marker.exists() and read_job(ingest['id'])==first and usage(ingest['id'])==first_usage
 save(staleSucceededEnvelopeSkipped=True)
 p,marker,log=start(analysis_id);save(stage='analysis',activeProcessId=p.pid)
 deadline=time.monotonic()+120
 while not marker.exists():
  if p.poll() is not None:raise RuntimeError('Prequeued analysis rejected normalization or failed before dispatch: '+str(log))
  if time.monotonic()>deadline:raise TimeoutError('Analysis process still tracked '+str(p.pid))
  time.sleep(.02)
 api('POST','/jobs/'+analysis_id+'/cancel');finish(p,log)
 one=read_job(analysis_id);one_usage=usage(analysis_id)
 assert one['status']=='cancelled' and one['payload']['sourceAdmission']==original and len(one_usage)==1
 save(prequeuedAnalysisAcceptedNormalizedSource=True,analysisUsage=one_usage)
 api('POST','/jobs/'+analysis_id+'/retry')
 assert read_job(analysis_id)['status']=='queued'
 # Replace only this test source after a legitimate retry was admitted, before
 # a new worker starts. The new process must use the old persisted admission.
 with sqlite3.connect(db) as c:c.execute('UPDATE knowledgedoc SET storage_uri=?,hash=?,status=? WHERE id=?',('inline:replacement source','replacement-hash','ready',identity))
 p,marker,log=start(analysis_id);save(stage='restart_reject',activeProcessId=p.pid);finish(p,log)
 rejected=read_job(analysis_id)
 assert rejected['status']=='cancelled' and not marker.exists() and usage(analysis_id)==one_usage
 retry=requests.post(base+'/jobs/'+analysis_id+'/retry',timeout=30);assert retry.status_code==409,retry.text
 assert read_job(analysis_id)==rejected
 assert all(u['model']=='MiniMax-M3.1-Flash' for u in first_usage+one_usage)
 save(stage='verified',rejectedJob=rejected,changedRetryStatus=retry.status_code,restartedWorkerSkippedProvider=True,totalModelCalls=2,
      note='All explicit job executions use separate real processes. Only actual HTTP dispatch observation is instrumented; original model/API responses are preserved. Ingest optional object/vector fallbacks are not claimed as separate service validation.')
 print(json.dumps({'stage':state['stage'],'modelCalls':2,'ingestJobId':ingest['id'],'analysisJobId':analysis_id}))
except Exception as error:save(error=str(error)[:1600]);raise
