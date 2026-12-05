"""Versioned identity of this API process and its actual shared gate process.

This is a deployment/validation precondition, never a replacement for RBAC or leases.
"""
from __future__ import annotations
import hashlib
import json
import sys
from pathlib import Path
import pydantic
import pydantic_core
import sqlmodel
from .gate_bridge import call_gate
from ._bytecode_guard import import_policy

ROOT=Path(__file__).resolve().parents[3]


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()


class AcceptanceEnvironmentError(RuntimeError):
    def __init__(self,message,code='API_ACCEPTANCE_UNAVAILABLE'):
        super().__init__(message)
        self.code=code


def _sources():
    files={}
    for name in ('__init__.py','_bytecode_guard.py','main.py','gates.py','schemas.py','acceptance_environment.py','acceptance_middleware.py','routers/jobs.py'):
        path=ROOT/'services/api/app'/name
        files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    for path in (ROOT/'services/api/app').rglob('*.py'):
        files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    for name in ('services/api/pyproject.toml','services/api/uv.lock',
                 'packages/agent-runtime/tool-policies.json','packages/ontology/ontology-registry.json',
                 'packages/agent-runtime/agent-catalog.json'):
        files[name]=(ROOT/name).read_bytes()
    for label,module in [('pydantic',pydantic),('pydantic_core',pydantic_core),('sqlmodel',sqlmodel)]:
        directory=Path(module.__file__).resolve().parent
        for path in directory.rglob('*'):
            if path.is_file() and path.suffix in ('.py','.so','.pyd'):
                files['runtime/'+label+'/'+path.relative_to(directory).as_posix()]=path.read_bytes()
    return files


def _runtime():
    return {'python':sys.version,'optimization':sys.flags.optimize,'importPolicy':import_policy(),'pydantic':pydantic.__version__,
            'pydanticCore':pydantic_core.__version__,'sqlmodel':sqlmodel.__version__}


class AcceptanceEnvironment:
    def __init__(self,*,read_sources=_sources,runtime=_runtime,gate=lambda:call_gate('__acceptance__')):
        self._read_sources=read_sources;self._runtime=runtime;self._gate=gate
        self._loaded_sources=self._source_hash()
        self._loaded_runtime=runtime()
        self._runtime_hash=canonical_hash(self._loaded_runtime)

    def _source_hash(self):
        try:
            files=self._read_sources()
            return canonical_hash({path:hashlib.sha256(data).hexdigest() for path,data in files.items()})
        except Exception as error:
            raise AcceptanceEnvironmentError('API validation sources unavailable; restart after checking deployment') from error

    def snapshot(self):
        try:
            if self._source_hash()!=self._loaded_sources or canonical_hash(self._runtime())!=self._runtime_hash:
                raise AcceptanceEnvironmentError('API validation sources changed; restart API before continuing','ACCEPTANCE_RUNTIME_CHANGED')
            gate=self._gate()
            if (not isinstance(gate,dict) or gate.get('version')!=1 or
                not all(isinstance(gate.get(key),str) and gate[key] for key in ('sourceHash','sharedHash')) or
                not isinstance(gate.get('runtime'),dict)):
                raise AcceptanceEnvironmentError('Gate process provided no valid acceptance identity')
            body={'version':1,'python':{'sourceHash':self._loaded_sources,'runtime':self._loaded_runtime},'gate':gate}
            return {**body,'hash':canonical_hash(body)}
        except AcceptanceEnvironmentError:
            raise
        except Exception as error:
            raise AcceptanceEnvironmentError('API/Gate acceptance environment unavailable') from error


# Capture at module load, after main has imported its router implementations.
try:
    _environment=AcceptanceEnvironment()
    _startup_error=None
except Exception as error:
    _environment=None
    _startup_error=error


def acceptance_environment():
    if _environment is None:
        raise AcceptanceEnvironmentError('API acceptance environment did not initialize; check deployment and restart') from _startup_error
    return _environment.snapshot()
