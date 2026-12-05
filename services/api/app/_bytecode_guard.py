"""Keep API imports from reusing timestamp-valid but stale bytecode caches."""
from __future__ import annotations
import atexit
import os
from pathlib import Path
import shutil
import sys
import tempfile

_module_code=sys._getframe().f_code
_prefix=None
_owner=None
_verified=False


def _matches_source(code,path):
    return code==compile(Path(path).read_bytes(),code.co_filename,'exec',dont_inherit=True,optimize=sys.flags.optimize)


def _cleanup(path,owner):
    if os.getpid()==owner:shutil.rmtree(path,ignore_errors=True)


def _isolate():
    global _prefix,_owner
    _owner=os.getpid()
    _prefix=tempfile.mkdtemp(prefix='writing-api-source-imports-')
    sys.pycache_prefix=_prefix
    sys.dont_write_bytecode=True
    atexit.register(_cleanup,_prefix,_owner)


def initialize_imports():
    global _verified
    caller=sys._getframe(1).f_code
    if not _matches_source(_module_code,__file__) or not _matches_source(caller,Path(__file__).with_name('__init__.py')):
        raise RuntimeError('API import bootstrap bytecode is stale; clear old bytecode and restart')
    _verified=True
    _isolate()


def import_policy():
    if not _verified:raise RuntimeError('API source import isolation was not initialized')
    if _owner!=os.getpid():_isolate()
    if sys.pycache_prefix!=_prefix or not sys.dont_write_bytecode or not Path(_prefix).is_dir() or any(Path(_prefix).rglob('*.pyc')):
        raise RuntimeError('API source import policy changed; restart API')
    return {'mode':'source-isolated-v1'}
