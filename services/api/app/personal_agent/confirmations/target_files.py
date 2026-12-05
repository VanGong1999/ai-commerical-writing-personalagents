"""Bind mutable files without putting source text into approval metadata."""
from types import SimpleNamespace
from ... import models as m
from ... import vfs,directory_mounts
from ...memory_service import resolve_store_id
from ..context import _shared_memory_eligible
from ..memory import project_memory_path
from .target_records import record,stale

MEMORY_FIELDS=('path','user_id','project_id','hash','frozen','store_id','memory_kind')


def file_targets(session,conv,name,args,*,actor=None,validate_versions=True):
    if name=='learn_correction':
        from ...bot_runtime import _correction_path
        from ...agent_colleagues import bot_id_aliases
        if actor is None:stale()
        result=[]
        for identity in bot_id_aliases(actor.id):
            path=_correction_path(identity,conv)
            row=record(session,m.MemoryFile,path,MEMORY_FIELDS)
            if row and (row['user_id']!=conv.user_id or row['project_id'] not in (None,conv.project_id) or row['frozen']):stale()
            result.append(['bot_correction',path,row])
        return result
    if name=='write_memory':
        path=project_memory_path(args.get('project_id') or conv.project_id,args.get('name'))
    elif name in {'write','edit'}:
        path=vfs._norm(args.get('path')or'')
    else:return []
    if any(part in {'.','..'} for part in path.split('/')) or '\\' in path or '\x00' in path:stale()
    if path.startswith('/files/'):
        expected=args.get('expected_hash')
        if expected is None or expected=='*':stale()
        try:
            mount=next((entry for entry in directory_mounts.list_mounts(session) if entry['name']==path.split('/')[2]),None)
            if not mount or mount['readOnly']:stale()
            try:metadata=directory_mounts.discovery_metadata(session,path)
            except directory_mounts.MountError as exc:
                if exc.code!='not_found' or name!='write' or expected!='':raise
                metadata=directory_mounts.discovery_metadata(session,path.rsplit('/',1)[0])
                return [['mounted_new_file',path,metadata]]
            if not metadata.get('textCandidate'):stale()
            return [['mounted_file',path,metadata,expected]]
        except (directory_mounts.MountError,OSError):stale()
    if not path.startswith('/memories/'):stale()
    row=record(session,m.MemoryFile,path,MEMORY_FIELDS)
    parts=path.split('/')
    pid=parts[3] if len(parts)>3 and parts[2]=='projects' else None
    candidate=row or {'path':path,'user_id':conv.user_id,'project_id':pid,'store_id':resolve_store_id(path,project_id=pid),'memory_kind':'other'}
    if not _shared_memory_eligible(SimpleNamespace(**candidate),conv,allow_user_truth=True):stale()
    if row and row['frozen']:stale()
    expected=args.get('expected_hash')
    if expected=='*' or (validate_versions and expected is not None and expected!=(row['hash'] if row else '')):stale()
    if name=='edit' and row is None:stale()
    if row:session.get(m.MemoryFile,path,populate_existing=True)
    return [['memory',path,row]]
