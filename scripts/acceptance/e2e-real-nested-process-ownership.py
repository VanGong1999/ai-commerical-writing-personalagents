"""Actual API/Node/MiniMax delegation, cancellation, timeout and owner-loss proof.

The observer awaits a real provider result and then deliberately stalls its
caller. This injects an unresponsive dependency, not a substituted response or
evidence that the provider itself ignores cancellation. Private disposable data.
"""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import os
import signal
import socket
import subprocess
import tempfile
import time
import requests
from dotenv import dotenv_values
from real_acceptance_processes import (node_binary, owned_process, validate_usage,
    capture_process_identity, process_identity_alive, kill_process_identity)

ROOT=Path(__file__).resolve().parents[2]
FOLDER=Path(tempfile.mkdtemp(prefix='nested-ownership-real-'))
REPORT=Path(os.environ.get('NESTED_OWNERSHIP_REPORT','/tmp/nested-ownership-real.json'))
PORT=8144
ORIGIN=f'http://127.0.0.1:{PORT}'
BASE=ORIGIN+'/api/v1'
NODE=node_binary()
PYTHON=str(ROOT/'services/api/.venv/bin/python')
state={'mockApi':False,'mockModel':False,'cases':[], 'folder':str(FOLDER),'processes':[]}
selected=set(filter(None,os.environ.get('NESTED_OWNERSHIP_CASES','').split(',')))
allowed={f'{mode}-{case}' for mode in ('inline','fork') for case in ('success','cancel','timeout')}|{'fork-owner-sigkill'}
assert selected<=allowed,'Unknown acceptance case'
state['selectedCases']=sorted(selected or allowed)
children=[]
observed=set()
stack=ExitStack()


def save(**values):
    state.update(values)
    REPORT.write_text(json.dumps(state,ensure_ascii=False,indent=2))
    os.chmod(REPORT,0o600)


def api(method,path,**kwargs):
    response=requests.request(method,BASE+path,timeout=45,**kwargs)
    if not response.ok:raise RuntimeError(f'HTTP {response.status_code} {path}: {response.text[:300]}')
    return response.json()


def observe(note,owner):
    identities=[]
    for pid in [note['pid'],note.get('commandPid')]:
        if pid and pid!=owner.pid:
            identity=capture_process_identity(pid)
            observed.add(identity)
            identities.append(identity)
    return identities


def stopped(identities):
    done=True
    for identity in identities:
        if process_identity_alive(identity):done=False
        else:observed.discard(identity)
    return done


def wait_for(check,seconds,label):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        value=check()
        if value:return value
        time.sleep(.2)
    raise TimeoutError(label)


def start(name,args,env,cwd,owner=stack):
    with (FOLDER/(name+'.log')).open('w') as log:
        os.chmod(log.name,0o600)
        process=owner.enter_context(owned_process(args,cwd=cwd,env=env,stdout=log,stderr=log))
    children.append(process)
    state['processes'].append({'name':name,'pid':process.pid})
    save()
    return process


def worker(mode,case,owner,fault=False,timeout=False):
    environment=env.copy()
    environment.update(API_BASE=ORIGIN,AGENT_SUBAGENT_FORK=str(mode=='fork').lower(),
        AGENT_WORKER_CONCURRENCY='1',AGENT_LEASE_TTL_S='6',
        AGENT_SESSION_ROOT=str(FOLDER/(case+'-sessions')),
        AGENT_SUBAGENT_TIMEOUT_MS='30000' if timeout else '180000')
    if fault:
        held=FOLDER/case
        held.mkdir()
        environment.update(NODE_OPTIONS='--import='+(ROOT/'scripts/acceptance/nested-ownership-observer.mjs').as_uri(),
            OWNERSHIP_HELD_DIRECTORY=str(held),OWNERSHIP_START_COMMAND='1' if mode=='fork' else '0',
            OWNERSHIP_LATE_WRITE_MS='45000' if timeout else '15000')
    return start(case,[NODE,'--experimental-strip-types','src/index.js'],environment,ROOT/'services/agent-worker',owner)


TASK=('本次必须且只能调用一次 subagent_spawn，role=scout，mode=single。'
    '子任务原话：只读审计本项目已保存的伏笔台账，当前第5集。使用专门的只读台账查询能力报告开放项和逾期项，'
    '不使用更新台账工具，不写任何稿件或记忆；完成 FormatSelected 与 ChunkPolicy 门禁。'
    '父任务采用子任务结论并完成自己的门禁与 done_check。')


def create_run(label,task=TASK,agent='orch.writing'):
    project=api('POST','/projects',json={'title':label,'format':'manju','market':'cn'})
    path=f'/memories/projects/{project["id"]}/foreshadow_ledger.json'
    api('PUT','/memory/file',json={'path':path,'projectId':project['id'],'content':json.dumps({
        'schemaVersion':'foreshadow-ledger/1','entries':[{'id':'F1','text':'签收单缺失签名','status':'open','plantEp':1,'dueEp':2}]},ensure_ascii=False),
        'checkCas':True,'expectedHash':None})
    run=api('POST','/runs',json={'projectId':project['id'],'agentId':agent,'inputJson':{'format':'manju','task':task}})
    return run


def job(run):
    return next(row for row in api('GET','/jobs') if row.get('resultRef')==run['id'])


def terminal(run):
    replay=api('GET','/runs/'+run['id']+'/replay')
    return replay if replay['run']['status'] in {'succeeded','failed','dead','cancelled'} else None


def usage(run):return api('GET','/usage?project_id='+run['projectId'])


def probe(label):
    return create_run(label,'只读报告本项目开放的伏笔台账项，当前第5集。使用 payoff_ledger_read，不委派、不写稿或记忆；完成门禁和done_check。')


def verify_probe(run):
    replay=wait_for(lambda:terminal(run),300,'fresh task after fault')
    assert replay['run']['status']=='succeeded',replay['run']['status']
    assert usage(run),'Probe must actually call MiniMax'
    return {'status':'succeeded','actualUsageRecords':len(usage(run))}


env=dict(os.environ)
env.update({key:value for key,value in dotenv_values(ROOT/'.env').items() if value is not None})
assert env.get('MINIMAX_API_KEY'),'Actual MiniMax configuration required'
env.update(DATABASE_URL='sqlite:///'+str(FOLDER/'test.db'),SEED_ON_START='false',
    REDIS_URL='redis://127.0.0.1:6387/0',LLM_DEFAULT_PROVIDER='minimax',GATE_ENGINE_NODE=NODE,
    EMBEDDING_API_KEY='',EMBEDDING_BASE_URL='',AGENT_OTEL_ENABLED='false',
    FEISHU_APP_ID='',FEISHU_APP_SECRET='',FEISHU_DEFAULT_CHAT_ID='',
    PATH=str(Path(NODE).parent)+':'+env.get('PATH',''),
    PYTHONPATH=':'.join(str(ROOT/path) for path in ('services/api','services/job-worker','packages/llm-gateway')),
    JOB_QUEUE_KEY='nested-owner:jobs',JOB_AGENT_QUEUE_KEY='nested-owner:agents',
    JOB_EVENTS_CHANNEL_PREFIX='nested-owner:events:',JOB_CANCEL_PREFIX='nested-owner:cancel:',
    LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
for name in ['NODE_OPTIONS','OWNERSHIP_HELD_DIRECTORY','OWNERSHIP_START_COMMAND']:env.pop(name,None)
paths=[path for directory in ('services/api/app','services/agent-worker/src','packages/domain/src')
    for path in (ROOT/directory).rglob('*') if path.is_file() and path.suffix in {'.py','.js','.ts'}]
paths += [Path(__file__),ROOT/'scripts/acceptance/nested-ownership-observer.mjs',ROOT/'scripts/acceptance/real_acceptance_processes.py']
state['codeHashes']={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(set(paths))}
with socket.socket() as check:assert check.connect_ex(('127.0.0.1',PORT))!=0,'Acceptance port occupied'
save(stage='starting')
try:
    server=start('api',[PYTHON,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(PORT),'--no-access-log'],env,ROOT/'services/api')
    def ready():
        assert server.poll() is None,'Owned API exited'
        try:return requests.get(BASE+'/jobs',timeout=1).status_code==200
        except requests.RequestException:return False
    wait_for(ready,45,'API ready')
    for mode in ('inline','fork'):
        name=mode+'-success'
        if not selected or name in selected:
            case={'name':name};state['cases'].append(case);save(stage=name)
            with ExitStack() as owner:
                process=worker(mode,name,owner)
                run=create_run(name)
                replay=wait_for(lambda:terminal(run),480,'real parent and child success')
                assert replay['run']['status']=='succeeded',replay['run']['status']
                receipts=[row['payload'].get('terminalResult') or row['payload'].get('nestedTerminalResult')
                    for row in replay['steps'] if row['kind']=='receipt']
                receipts=[row for row in receipts if row]
                assert len(receipts)==2 and all(row['status']=='succeeded' for row in receipts)
                rows=usage(run);validate_usage(rows,{row['runId'] for row in receipts})
                assert not api('GET','/projects/'+run['projectId']+'/artifacts')
                case.update(passed=True,actualUsageRecords=len(rows),parentAndChildReceipts=True)
                save()
        for fault in ('cancel','timeout'):
            name=mode+'-'+fault
            if selected and name not in selected:continue
            case={'name':name};state['cases'].append(case);save(stage=name)
            with ExitStack() as owner:
                process=worker(mode,name,owner,fault=True,timeout=fault=='timeout')
                run=create_run(name)
                held=FOLDER/name
                wait_for(lambda:(held/'held.json').exists(),180,'actual nested MiniMax response retained')
                note=json.loads((held/'held.json').read_text())
                assert any(row.get('runId')==note['runId'] for row in usage(run))
                identities=observe(note,process)
                if fault=='cancel':api('POST','/tasks/runs/'+run['id']+'/cancel')
                if mode=='inline':
                    wait_for(lambda:(held/'abort-observed.json').exists(),60,'inline cancellation/deadline signal')
                    assert process.poll() is None
                    if fault=='timeout':assert not terminal(run),'Inline must not report a terminal result before acknowledgement'
                    following=probe(name+'-next')
                    time.sleep(1)
                    assert job(following)['status']=='queued','Unacknowledged inline work must retain its slot'
                    (held/'release').touch()
                    result=verify_probe(following)
                    case.update(waitedForInlineAcknowledgement=True,nextTask=result)
                else:
                    wait_for(lambda:stopped(identities),60,'nested worker and command reaped')
                    assert not (held/'late-write').exists()
                    case.update(ownedGroupStopped=True,noLateCommandWrite=True,nextTask=verify_probe(probe(name+'-next')))
                replay=wait_for(lambda:terminal(run),120,'faulted parent terminal')
                if fault=='cancel':assert replay['run']['status']=='cancelled'
                else:
                    failures=[row for row in replay['steps'] if 'SUBAGENT_TIMEOUT' in json.dumps(row['payload'])]
                    assert failures,'Typed timeout must reach persistent replay'
                assert not api('GET','/projects/'+run['projectId']+'/artifacts')
                case.update(passed=True,actualUsageRecords=len(usage(run)),actualResponseHash=note['actualResponseHash'])
                save()
    name='fork-owner-sigkill'
    if not selected or name in selected:
        case={'name':name};state['cases'].append(case);save(stage=name)
        with ExitStack() as owner:
            process=worker('fork',name,owner,fault=True)
            run=create_run(name);held=FOLDER/name
            wait_for(lambda:(held/'held.json').exists(),180,'actual nested response before owner death')
            note=json.loads((held/'held.json').read_text())
            identities=observe(note,process)
            assert any(row.get('runId')==note['runId'] for row in usage(run))
            os.kill(process.pid,signal.SIGKILL);process.wait(timeout=5)
            wait_for(lambda:stopped(identities),5,'orphan group killed on actual IPC disconnect')
            assert not (held/'late-write').exists()
            api('POST','/tasks/runs/'+run['id']+'/cancel')
            case.update(passed=True,ownerActuallySigkilled=True,orphanAndCommandStopped=True,noLateCommandWrite=True,actualUsageRecords=len(usage(run)))
            save()
        with ExitStack() as owner:
            worker('fork','after-owner-death',owner)
            case['newWorkerTask']=verify_probe(probe('after-owner-death'))
            save()
    rows=api('GET','/usage')
    assert rows and all(row['model'].startswith('MiniMax') for row in rows)
    assert all(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==value for path,value in state['codeHashes'].items())
    assert stopped(tuple(observed))
    save(stage='verified',actualUsageRecords=len(rows),models=sorted({row['model'] for row in rows}),sourceCodeHashesMatched=True,observedNestedProcessesStopped=True)
    print(json.dumps({'stage':state['stage'],'actualUsageRecords':len(rows),'cases':len(state['cases'])}))
except BaseException as error:
    save(error=type(error).__name__+': '+str(error))
    try:
        rows=api('GET','/usage')
        save(actualUsageRecords=len(rows),models=sorted({row['model'] for row in rows}))
    except Exception:pass
    raise
finally:
    stack.close()
    # Harness failure cleanup is distinct from a successful lifecycle assertion.
    for identity in tuple(observed):kill_process_identity(identity)
    deadline=time.monotonic()+5
    while not stopped(tuple(observed)) and time.monotonic()<deadline:time.sleep(.05)
    save(cleanedUp=all(child.poll() is not None for child in children) and not observed)
