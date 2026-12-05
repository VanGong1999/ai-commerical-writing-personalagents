"""Real MiniMax delegation matrix against an isolated local API; no response mocks.
Start the API separately, stop its Worker, then provide a private NUL-delimited
Worker environment file. This runner starts and stops only its own Workers.
"""
import os,json,time,subprocess,sys,argparse,shutil,tempfile
from real_acceptance_processes import owned_process, clean_environment, validate_usage
from urllib.parse import urlsplit
from pathlib import Path
import requests,psutil
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--worker-env',required=True,type=Path)
parser.add_argument('--node',default=shutil.which('node'))
parser.add_argument('--api-base',default='http://127.0.0.1:8108')
parser.add_argument('--report',required=True,type=Path)
args=parser.parse_args()
ROOT=Path(__file__).resolve().parents[2]
NODE=args.node
BASE=args.api_base.rstrip('/')
assert urlsplit(BASE).hostname in {'127.0.0.1','localhost'},'Use an isolated local API'
assert NODE and int(subprocess.check_output([NODE,'-p','process.versions.node.split(".")[0]'],text=True))>=22,'Node22+ required'
assert args.worker_env.stat().st_mode & 0o077 == 0,'Worker environment must be private (chmod600)'
OUT=args.report.resolve()
OUT.parent.mkdir(parents=True,exist_ok=True)
def api(path):
 r=requests.get(BASE+'/api/v1'+path,timeout=20);r.raise_for_status();return r.json()
def active():return [j for j in api('/jobs') if j['type'].startswith('agent.') and j['status'] in ('queued','running')]
def workers():
 result=[]
 for p in psutil.process_iter(['pid','cmdline','cwd']):
  try:
   if p.info['cwd']==str(ROOT/'services/agent-worker') and any(x.endswith('src/index.js') for x in p.info['cmdline'] or []) and p.environ().get('API_BASE')==BASE:result.append(p)
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 return result
assert not active(),'Isolated API has active jobs; do not stop worker'
assert not workers(),'Stop the isolated API Worker before running the matrix'
worker_env={}
for entry in args.worker_env.read_text().split(chr(0)):
 if '=' in entry:
  k,v=entry.split('=',1);worker_env[k]=v
env=clean_environment(os.environ,worker_env)
ARTIFACTS=Path(tempfile.mkdtemp(prefix='xzm-dual-mode-'))
env.update(API_BASE=BASE,AGENT_OTEL_ENABLED='false',E2E_API_BASE=BASE)
env['PATH']=str(Path(NODE).parent)+':'+env['PATH']
state={'provider':'MiniMax','mockModel':False,'mockApi':False,'apiBase':BASE,'cases':[],'artifactsDirectory':str(ARTIFACTS)}
def save():OUT.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def run(command,extra,stem,worker):
 cenv=env|extra
 with open(ARTIFACTS/(stem+'.log'),'w') as log:
  with owned_process(command,cwd=ROOT,env=cenv,stdout=log,stderr=subprocess.STDOUT) as p:
   seen={};deadline=time.monotonic()+700
   while p.poll() is None:
    assert worker.poll() is None,'Worker exited during acceptance'
    for child in psutil.Process(worker.pid).children(recursive=True):
     try:
      if any(x.endswith('nestedEntry.js') for x in child.cmdline()):seen[child.pid]={'pid':child.pid,'ppid':child.ppid(),'entry':'nestedEntry.js'}
     except psutil.NoSuchProcess:pass
    if time.monotonic()>deadline:raise RuntimeError('Acceptance script timeout')
    time.sleep(.05)
   assert p.returncode==0,f"{stem} exited {p.returncode}; inspect artifacts directory {ARTIFACTS}"
 return list(seen.values())
try:
 for mode in ('inline','fork'):
  assert not active()
  wenv=env|{'AGENT_SUBAGENT_FORK':str(mode=='fork').lower()}
  with open(ARTIFACTS/('dual-mode-'+mode+'-worker.log'),'w') as log:
   with owned_process([NODE,'--experimental-strip-types','src/index.js'],cwd=ROOT/'services/agent-worker',env=wenv,stdout=log,stderr=subprocess.STDOUT) as worker:
    for scenario in ('ledger','logline'):
     stem='dual-mode-'+mode+'-'+scenario;report=str(ARTIFACTS/(stem+'.json'))
     case={'mode':mode,'scenario':scenario,'workerPid':worker.pid,'stage':'running'};state['cases'].append(case);save()
     if scenario=='ledger':
      command=[sys.executable,'scripts/acceptance/e2e-real-ledger-read.py'];extra={'E2E_REPORT':report}
     else:
      command=[NODE,'--experimental-strip-types','scripts/acceptance/e2e-minimax-subagents.mjs'];extra={'E2E_SUBAGENT_REPORT':report}
     observed=run(command,extra,stem,worker)
     case.update(json.load(open(report)),observedNestedProcesses=observed)
     assert bool(observed)==(mode=='fork'),'Observed execution mode differs from configured mode'
     replay=api('/runs/'+case['parentRunId']+'/replay')
     receipts=[s['payload'].get('terminalResult') or s['payload'].get('nestedTerminalResult') for s in replay['steps'] if s['kind']=='receipt']
     receipts=[r for r in receipts if r]
     assert len(receipts)==2 and all(r['status']=='succeeded' and r['receipt']['apiAcceptance']['hash']==api('/acceptance/environment')['hash'] for r in receipts),'Missing valid actual parent/child receipts'
     case['receiptEvidence']=[{'runId':r['runId'],'receiptId':r['receiptId'],'status':r['status'],'artifactIds':r['artifactIds'],'outputVersions':r['outputVersions'],'apiAcceptanceHash':r['receipt']['apiAcceptance']['hash']} for r in receipts]
     usage=api('/usage?project_id='+case['projectId'])
     validate_usage(usage,{r['runId'] for r in receipts})
     case['usageEvidence']=usage
     if scenario=='ledger':
      replayPath=str(ARTIFACTS/(stem+'-replay.json'))
      run([NODE,'--experimental-strip-types','scripts/acceptance/e2e-real-acceptance-replay.mjs'],{'E2E_SOURCE_REPORT':report,'E2E_REPLAY_REPORT':replayPath,'E2E_VERIFY_CHILDREN':'1'},stem+'-replay',worker)
      case['cachedReplay']=json.load(open(replayPath))
      assert api('/usage?project_id='+case['projectId'])==usage,'Cached replay added model usage'
      case['usageUnchangedAfterReplay']=True
     case['stage']='verified';save();print(mode,scenario,'verified',flush=True)
 state['stage']='verified';save()
except BaseException as error:
 state['stage']='failed';state['error']=str(error)
 try:state['activeJobsAfterFailure']=[{'jobId':j['id'],'runId':j.get('resultRef'),'status':j['status']} for j in active()]
 except Exception:state['activeJobsObservationUnavailable']=True
 save();raise
