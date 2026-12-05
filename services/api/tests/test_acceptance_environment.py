import hashlib,json
import pytest
from app.acceptance_environment import AcceptanceEnvironment,AcceptanceEnvironmentError


def test_api_identity_binds_loaded_python_and_live_gate_process_not_directory():
    files={'app/gates.py':b'v1'}
    gate={'version':1,'sharedHash':'shared','sourceHash':'entry','runtime':{'node':'22'}}
    env=AcceptanceEnvironment(read_sources=lambda:files.copy(),runtime=lambda:{'python':'3.12'},gate=lambda:gate)
    first=env.snapshot()
    assert first['hash']==env.snapshot()['hash']
    newer=AcceptanceEnvironment(read_sources=lambda:{'app/gates.py':b'v2'},runtime=lambda:{'python':'3.12'},gate=lambda:gate)
    assert newer.snapshot()['hash']!=first['hash']
    gate['sourceHash']='entry-v2'
    assert env.snapshot()['hash']!=first['hash']
    body={k:v for k,v in env.snapshot().items() if k!='hash'}
    assert hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==env.snapshot()['hash']


def test_python_source_changes_require_restart_not_false_new_identity():
    files={'app/gates.py':b'v1'}
    env=AcceptanceEnvironment(read_sources=lambda:files.copy(),runtime=lambda:{},gate=lambda:{'version':1,'sharedHash':'shared','sourceHash':'entry','runtime':{}})
    env.snapshot();files['app/gates.py']=b'v2'
    with pytest.raises(AcceptanceEnvironmentError,match='restart'):
        env.snapshot()


def test_missing_python_or_gate_provenance_never_returns_valid_identity():
    env=AcceptanceEnvironment(read_sources=lambda:{'x':b'a'},runtime=lambda:{},gate=lambda:{})
    with pytest.raises(AcceptanceEnvironmentError):env.snapshot()


def test_http_precondition_blocks_mutation_before_handler_but_preserves_normal_ui(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app import acceptance_middleware
    app=FastAPI();writes=[]
    app.add_middleware(acceptance_middleware.AcceptanceVersionMiddleware)
    monkeypatch.setattr(acceptance_middleware,'acceptance_environment',lambda:{'hash':'a'*64})
    @app.post('/write')
    def write():writes.append(1);return {'ok':True}
    client=TestClient(app)
    assert client.post('/write',headers={'X-XZM-Acceptance-Hash':'b'*64}).status_code==409
    assert writes==[]
    assert client.post('/write',headers={'X-XZM-Acceptance-Hash':'a'*64}).status_code==200
    assert client.post('/write').status_code==200
    assert writes==[1,1]


def test_actual_endpoint_has_gate_identity_and_stale_header_cannot_create_project():
    from fastapi.testclient import TestClient
    from app.main import app
    client=TestClient(app)
    response=client.get('/api/v1/acceptance/environment')
    assert response.status_code==200,response.text
    proof=response.json();assert len(proof['hash'])==64 and proof['gate']['runtime']['node']
    denied=client.post('/api/v1/projects',headers={'X-XZM-Acceptance-Hash':'0'*64},json={'title':'must not create','format':'manju'})
    assert denied.status_code==409 and denied.json()['detail']['code']=='API_ACCEPTANCE_CHANGED'


def test_missing_api_implementation_cannot_be_attested_from_configuration_only(tmp_path,monkeypatch):
    from app import acceptance_environment as module
    for name in ('services/api/pyproject.toml','services/api/uv.lock','packages/agent-runtime/tool-policies.json',
                 'packages/ontology/ontology-registry.json','packages/agent-runtime/agent-catalog.json'):
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('{}')
    monkeypatch.setattr(module,'ROOT',tmp_path)
    with pytest.raises(AcceptanceEnvironmentError):
        AcceptanceEnvironment(read_sources=module._sources,runtime=lambda:{},gate=lambda:{'version':1,'sharedHash':'x','sourceHash':'y','runtime':{}})


def test_api_bootstrap_ignores_equal_mtime_stale_python_bytecode(tmp_path):
    import os,subprocess,sys
    from pathlib import Path
    package=tmp_path/'app';package.mkdir()
    guard=Path(__file__).resolve().parents[1]/'app'/'_bytecode_guard.py'
    (package/'_bytecode_guard.py').write_bytes(guard.read_bytes())
    (package/'__init__.py').write_text('from ._bytecode_guard import initialize_imports\ninitialize_imports()\n')
    script='''import sys,os,py_compile,importlib,json
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root))
for path in [root/'plain.py',root/'app'/'rule.py']:
 path.write_text('def value(): return 1\\n');stamp=path.stat()
 py_compile.compile(str(path),doraise=True)
 path.write_text('def value(): return 2\\n');os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
import plain
from app import rule
from app._bytecode_guard import import_policy
print(json.dumps({'plain':plain.value(),'guarded':rule.value(),'policy':import_policy()}))
'''
    env={**os.environ};env.pop('PYTHONPYCACHEPREFIX',None)
    result=subprocess.run([sys.executable,'-c',script,str(tmp_path)],env=env,capture_output=True,text=True,check=True)
    value=json.loads(result.stdout)
    assert value['plain']==1 and value['guarded']==2
    assert value['policy']['mode']=='source-isolated-v1'
