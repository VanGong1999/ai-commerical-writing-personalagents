"""Real MiniMax: same-path overwrite with restored mtime, reject and recover."""
import hashlib,json,os,sqlite3,subprocess,tempfile,time
from pathlib import Path
from dotenv import dotenv_values
import requests
root=Path(__file__).resolve().parents[2];base='http://127.0.0.1:8108/api/v1'
folder=Path(Path('/tmp/writing-real-dir').read_text()).resolve();assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('writing-real-')
db=folder/'real.db';report=Path(os.environ.get('E2E_REPORT','/tmp/kb-source-bytes-real-minimax.json'))
state={'provider':'MiniMax','mockApi':False,'mockModel':False,'processes':[]}
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kw):
 r=requests.request(method,base+path,timeout=30,**kw);r.raise_for_status();return r.json()
def inspect(identity):
 with sqlite3.connect(db) as c:
  c.row_factory=sqlite3.Row
  job=dict(c.execute('select id,status,error from job where id=?',(identity,)).fetchone())
  uses=[dict(r) for r in c.execute('select id,model,prompt_tokens,completion_tokens from usageevent where run_id=?',(identity,))]
  return job,uses

env=dict(os.environ)
for k,v in dotenv_values(root/'.env').items():
 if v is not None:env[k]=v
env.update(DATABASE_URL='sqlite:///'+str(db),REDIS_URL='redis://127.0.0.1:6387/0',LLM_DEFAULT_PROVIDER='minimax',JOB_EVENTS_CHANNEL_PREFIX='p0-real:events:',JOB_CANCEL_PREFIX='p0-real:cancel:',PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'))
env['LLM_MODEL_CONTEXT_WINDOWS']='{"MiniMax-M3.1-Flash":65536}'
child="""import sys,asyncio,json
from pathlib import Path
source=Path(sys.argv[2]);marker=Path(sys.argv[3]);counter=Path(sys.argv[4]);opened=[];original=Path.open
def observe(self,*a,**kw):
 if self==source:opened.append(1)
 return original(self,*a,**kw)
Path.open=observe
from llm_gateway.client import _get_http_client
async def dispatched(request):
 if request.url.path.endswith('/chat/completions'):marker.write_text('actual provider request')
_get_http_client().event_hooks['request'].append(dispatched)
from main import process_one
try:asyncio.run(process_one(sys.argv[1],{}))
finally:counter.write_text(json.dumps({'sourceOpens':len(opened)}))
"""
def start(job_id,source):
 work=Path(tempfile.mkdtemp(prefix='kb-source-bytes-'));marker=work/'dispatch';counter=work/'counter.json';log=work/'worker.log'
 with log.open('w') as out:
  os.chmod(log,0o600)
  p=subprocess.Popen([str(root/'services/api/.venv/bin/python'),'-c',child,job_id,str(source),str(marker),str(counter)],env=env,stdout=out,stderr=out)
 record={'pid':p.pid};state['processes'].append(record);save()
 return p,marker,counter,log,record

def wait_dispatch(p,marker,log):
 deadline=time.monotonic()+120
 while not marker.exists():
  if p.poll() is not None:raise RuntimeError('Worker ended before expected dispatch: '+str(log))
  if time.monotonic()>deadline:raise TimeoutError('Worker still tracked '+str(p.pid))
  time.sleep(.02)

def finish(p,counter,log,record):
 try:p.wait(timeout=240)
 except subprocess.TimeoutExpired:raise TimeoutError('Worker still tracked '+str(p.pid))
 assert p.returncode==0,str(log)
 record.update(json.loads(counter.read_text()));assert record['sourceOpens']==1
 save()
source=None;original=None;changed=None
try:
 text='第一章\n'+'A'*60000+'\n陈墨核对金额7319元的签收单，决定先寻找证人。\n'
 doc=api('POST','/kb/docs',params={'title':'物理字节变更真实验收','doc_type':'notes'},data={'content':text})
 source=Path(doc['storageUri']);assert source.name==doc['id']+'.txt' and source.parent==(root/'services/api/data/uploads')
 original=source.read_bytes();changed=original.replace(b'A',b'B',1);assert len(original)==len(changed)
 original_stat=source.stat();job_id=api('POST','/kb/docs/'+doc['id']+'/analyze',json={'analysisScope':'sample'})['jobId']
 save(stage='running',docId=doc['id'],jobId=job_id,sourceBytes=len(original),registeredHash=doc['hash'])
 p,marker,counter,log,record=start(job_id,source);wait_dispatch(p,marker,log)
 assert p.poll() is None
 source.write_bytes(changed);os.utime(source,ns=(original_stat.st_atime_ns,original_stat.st_mtime_ns))
 assert source.stat().st_size==original_stat.st_size and source.stat().st_mtime_ns==original_stat.st_mtime_ns
 save(sameSizeAndMtimeRestored=True)
 finish(p,counter,log,record);first,one=inspect(job_id)
 assert first['status']=='cancelled' and len(one)==1
 with sqlite3.connect(db) as c:
  assert c.execute('select count(*) from analysisreport where doc_id=?',(doc['id'],)).fetchone()[0]==0
  assert c.execute('select status from knowledgedoc where id=?',(doc['id'],)).fetchone()[0]=='failed'
 save(stage='modified_rejected',firstJob=first,firstUsage=one)
 api('POST','/jobs/'+job_id+'/retry');p,marker,counter,log,record=start(job_id,source);finish(p,counter,log,record)
 second,still_one=inspect(job_id)
 assert second['status']=='cancelled' and still_one==one and not marker.exists()
 save(changedBytesRejectedBeforeDispatch=True)
 assert hashlib.sha256(source.read_bytes()).digest()==hashlib.sha256(changed).digest()
 source.write_bytes(original)
 api('POST','/jobs/'+job_id+'/retry');p,marker,counter,log,record=start(job_id,source);wait_dispatch(p,marker,log)
 api('POST','/jobs/'+job_id+'/cancel');finish(p,counter,log,record)
 final,two=inspect(job_id)
 assert final['status']=='cancelled' and len(two)==2 and all(u['model']=='MiniMax-M3.1-Flash' for u in two)
 assert hashlib.sha256(source.read_bytes()).hexdigest()==doc['hash']
 with sqlite3.connect(db) as c:assert c.execute('select count(*) from analysisreport where doc_id=?',(doc['id'],)).fetchone()[0]==0
 save(stage='verified',finalJob=final,usageEvidence=two,totalModelCalls=2,originalBytesRestored=True,restoredBytesAcceptedByFreshWorker=True,
      note='Only isolated owned source modified/restored. Actual requests/responses preserved; dispatch observation and source-open counts only. Same-size overwrite restores mtime; ctime/file identity guards detect it. Fresh workers read the source once each; changed raw SHA prevents inference.')
 print(json.dumps({'stage':state['stage'],'modelCalls':2,'jobId':job_id,'sourceOpens':[x['sourceOpens'] for x in state['processes']]}))
except Exception as error:save(error=str(error)[:1500]);raise
finally:
 if source is not None and original is not None and changed is not None and source.exists():
  current=source.read_bytes()
  if current==changed:source.write_bytes(original);save(cleanupRestoredOriginal=True)
  elif current!=original:save(cleanupSkippedUnexpectedConcurrentBytes=True)
