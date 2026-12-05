"""Personal VFS discovery uses read authority; bounded candidates never imply full reads."""
import fnmatch
import hashlib
import json
import re
import time
from pathlib import PurePosixPath
from types import SimpleNamespace

import regex
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select

from . import vfs
from .models import Artifact,KnowledgeDoc,MemoryFile,Project,AgentRun,AgentEvent,ThreadSubscription,Conversation
from .personal_read_pages import BUDGET,admit_vfs,vfs_source_metadata,encoded,integer

CURSOR={'type':'object','additionalProperties':False,'required':['index','scopeHash'],
        'properties':{'index':{'type':'integer','minimum':0},'scopeHash':{'type':'string','pattern':'^[a-f0-9]{64}$'},
                      'matchIndex':{'type':'integer','minimum':0},'charOffset':{'type':'integer','minimum':0},'contentHash':{'type':'string','pattern':'^[a-f0-9]{64}$'}}}
COMMON={'path':{'type':'string'},'limit':{'type':'integer','minimum':1,'maximum':30},'cursor':CURSOR}
DISCOVERY_PROPERTIES={
    'ls':dict(COMMON),
    'find':{**COMMON,'glob':{'type':'string','maxLength':256}},
    'grep':{**COMMON,'pattern':{'type':'string','minLength':1,'maxLength':256},'glob':{'type':'string','maxLength':256}},
}
MAX_CANDIDATES=2000


class DiscoveryError(ValueError):
    pass


def digest(value):return hashlib.sha256(encoded(value).encode()).hexdigest()


def _clean(path):
    if not isinstance(path,str) or len(path)>2048 or '\\' in path or any(p in {'.','..'} for p in path.split('/')):
        raise DiscoveryError('discovery_scope_denied')
    return vfs._norm(path)


def _owned(session,conv):
    return bool(conv.project_id and session.exec(select(Project.id).where(Project.id==conv.project_id,
        Project.user_id==conv.user_id,Project.deleted_at.is_(None))).first())


def _memory_entries(session,path,conv,eligible):
    # No content column: private/large memory bodies are never loaded for discovery.
    columns=[MemoryFile.path,MemoryFile.user_id,MemoryFile.project_id,MemoryFile.store_id,MemoryFile.memory_kind,MemoryFile.updated_at]
    rows=session.exec(select(*columns).where(MemoryFile.user_id==conv.user_id,
        (MemoryFile.path==path)|MemoryFile.path.startswith(path.rstrip('/')+'/')))
    result={};owned=_owned(session,conv)
    for row in rows:
        item=SimpleNamespace(**dict(zip(['path','user_id','project_id','store_id','memory_kind','updated_at'],row)))
        if not eligible(item,conv,allow_user_truth=True):continue
        if item.project_id and (not owned or item.project_id!=conv.project_id):continue
        if item.path.startswith('/memories/projects/') and (not owned or item.path.split('/')[3]!=conv.project_id):continue
        remainder=item.path[len(path):].lstrip('/')
        child=path.rstrip('/')+'/'+remainder.split('/',1)[0] if remainder else path
        directory='/' in remainder
        result[child]={'name':PurePosixPath(child).name,'path':child,'type':'dir' if directory else 'file'}
        if not directory:result[child]['updatedAt']=str(item.updated_at)
    return sorted(result.values(),key=lambda e:e['path'])


def _directory_allowed(session,path,conv,eligible):
    if path in {'/','/projects','/memories','/memories/projects','/memories/user','/kb','/files','/workspace','/runs','/threads','/inbox'}:return True
    if path.startswith('/memories/'):
        probe=SimpleNamespace(path=path.rstrip('/')+'/__discovery_probe__',user_id=conv.user_id,project_id=None,store_id=None,memory_kind=None)
        return eligible(probe,conv,allow_user_truth=True) and (not path.startswith('/memories/projects/') or _owned(session,conv))
    if path.startswith('/projects/'):
        return path.split('/')[2]==conv.project_id and _owned(session,conv)
    return path.startswith(('/files/','/workspace/'))


def _admit(session,path,conv,eligible):
    try:return admit_vfs(session,path,conv,eligible)
    except ValueError as exc:raise DiscoveryError('discovery_scope_denied') from exc


class DiscoveryResult(dict):
    guards=None


def _physical_stamp(session,path):
    from . import directory_mounts
    if path.startswith('/files/'):
        return directory_mounts.discovery_metadata(session,path)['sourceStamp']
    if path=='/workspace' or path.startswith('/workspace/'):
        info=vfs._workspace_resolve(path).stat()
        return digest([info.st_dev,info.st_ino,info.st_mtime_ns,info.st_ctime_ns,info.st_size])
    return None


def _visible_entries(session,path,conv,eligible):
    from . import directory_mounts
    path=_clean(path)
    source=vfs_source_metadata(session,path,conv,eligible)
    if source is not None:return [source]
    if not _directory_allowed(session,path,conv,eligible):raise DiscoveryError('discovery_scope_denied')
    if path.startswith('/memories'):
        entries=_memory_entries(session,path,conv,eligible)
        if not entries and path not in {'/memories','/memories/projects','/memories/user'} and not (path==f'/memories/projects/{conv.project_id}' and _owned(session,conv)):
            raise DiscoveryError('discovery_scope_denied')
    elif path=='/':
        entries=[{'name':name,'path':'/'+name,'type':'dir'} for name in ['memories','projects','kb','files','workspace','runs','threads','inbox']]
    elif path=='/projects':
        entries=[{'name':conv.project_id,'path':f'/projects/{conv.project_id}','type':'dir'}] if _owned(session,conv) else []
    elif path==f'/projects/{conv.project_id}' and _owned(session,conv):
        entries=[{'name':'artifacts','path':path+'/artifacts','type':'dir'},
                 {'name':'memories','path':f'/memories/projects/{conv.project_id}','type':'dir'}]
    elif re.fullmatch(r'/projects/[^/]+/artifacts',path):
        types=session.exec(select(Artifact.type).where(Artifact.project_id==conv.project_id,Artifact.deleted_at.is_(None)).distinct())
        entries=[{'name':kind,'path':path+'/'+kind,'type':'dir'} for kind in types]
    elif re.fullmatch(r'/projects/[^/]+/artifacts/[^/]+',path):
        rows=session.exec(select(Artifact.id,Artifact.title,Artifact.version).where(Artifact.project_id==conv.project_id,
            Artifact.type==path.rsplit('/',1)[1],Artifact.deleted_at.is_(None)))
        entries=[{'name':title,'path':path+'/'+identity+'.md','type':'file','version':version} for identity,title,version in rows]
        if not entries:raise DiscoveryError('discovery_source_error')
    elif path=='/kb':
        entries=[{'name':title,'path':'/kb/'+identity+'.md','type':'file'} for identity,title in session.exec(
            select(KnowledgeDoc.id,KnowledgeDoc.title).where(KnowledgeDoc.user_id==conv.user_id))]
    elif path=='/runs':
        projects=select(Project.id).where(Project.user_id==conv.user_id,Project.deleted_at.is_(None))
        conversations=select(Conversation.id).where(Conversation.user_id==conv.user_id)
        ids=session.exec(select(AgentRun.id).where(AgentRun.project_id.in_(projects)|AgentRun.conversation_id.in_(conversations)))
        entries=[{'name':identity,'path':'/runs/'+identity,'type':'file'} for identity in ids]
    elif path=='/inbox':
        ids=session.exec(select(AgentEvent.id).join(Conversation,Conversation.id==AgentEvent.conversation_id).where(Conversation.user_id==conv.user_id))
        entries=[{'name':identity,'path':'/inbox/'+identity,'type':'file'} for identity in ids]
    elif path=='/threads':
        owners={}
        for key,user in session.exec(select(ThreadSubscription.thread_key,Conversation.user_id).outerjoin(Conversation,Conversation.id==ThreadSubscription.conversation_id)):
            owners.setdefault(key,set()).add(user)
        entries=[{'name':key,'path':'/threads/'+key,'type':'file'} for key,users in owners.items() if users=={conv.user_id}]
    elif path=='/files' or path.startswith('/files/'):
        try:entries=directory_mounts.discovery_ls(session,path)
        except (directory_mounts.MountError,OSError) as exc:raise DiscoveryError('discovery_source_error') from exc
    elif path=='/workspace' or path.startswith('/workspace/'):
        target=vfs._workspace_resolve(path)
        if not target.is_dir():raise DiscoveryError('discovery_source_error')
        entries=vfs.ls(session,path)
    else:raise DiscoveryError('discovery_scope_denied')
    visible=[]
    for entry in entries:
        child=_clean(entry['path'])
        if entry['type']=='dir':
            if not _directory_allowed(session,child,conv,eligible):raise DiscoveryError('discovery_scope_denied')
            physical=_physical_stamp(session,child)
            if physical:entry={**entry,'sourceStamp':physical}
        else:
            metadata=vfs_source_metadata(session,child,conv,eligible)
            if metadata is None:raise DiscoveryError('discovery_scope_denied')
            if entry.get('sourceStamp') and entry['sourceStamp']!=metadata['sourceStamp']:raise DiscoveryError('discovery_source_changed')
            entry={**entry,**metadata}
        visible.append(entry)
    return sorted(visible,key=lambda e:e['path'])


def _files(session,path,conv,eligible):
    pending=[path];found={};seen=set()
    while pending:
        current=pending.pop()
        if current in seen:continue
        seen.add(current)
        if len(seen)>MAX_CANDIDATES or current.count('/')>64:raise DiscoveryError('discovery_scope_too_large')
        for entry in _visible_entries(session,current,conv,eligible):
            if entry['type']=='dir':pending.append(entry['path'])
            else:found[entry['path']]=entry
            if len(found)>MAX_CANDIDATES:raise DiscoveryError('discovery_scope_too_large')
    return [found[key] for key in sorted(found)]


def _guard_result(result,entries):
    result=DiscoveryResult(result)
    result.guards={row['path']:row.get('sourceStamp') for row in entries}
    return result


def _cursor(args,scope):
    cursor=args.get('cursor') or {}
    if not isinstance(cursor,dict) or set(cursor)-{'index','scopeHash','charOffset','contentHash','matchIndex'}:raise DiscoveryError('invalid_discovery_cursor')
    index=integer(cursor,'index',0,0)
    offset=integer(cursor,'charOffset',0,0)
    if cursor and cursor.get('scopeHash')!=scope:raise DiscoveryError('discovery_scope_changed')
    if offset and not isinstance(cursor.get('contentHash'),str):raise DiscoveryError('invalid_discovery_cursor')
    return index,offset,cursor.get('contentHash')


def _result(name,path,conv,scope,rows,key,next_cursor=None,**extra):
    result={'tool':name,'ok':True,'path':path,'projectId':conv.project_id,'scopeHash':scope,
        'coverage':'candidate_metadata_only',key:rows,'nextCursor':next_cursor,'complete':next_cursor is None,
        'scanScope':'current_authorized_candidate_pass',**extra}
    if len(encoded(result).encode())>BUDGET:raise DiscoveryError('discovery_metadata_too_large')
    return result


def _page(name,path,conv,args,entries,key):
    scope=digest([name,path,args.get('glob'),entries]);index,offset,version=_cursor(args,scope)
    if offset or version is not None or (args.get('cursor') or {}).get('matchIndex') or index>len(entries):raise DiscoveryError('invalid_discovery_cursor')
    count=integer(args,'limit',20,1,30);chosen=[]
    for row in entries[index:index+count]:
        end=index+len(chosen)+1;next_cursor={'index':end,'scopeHash':scope} if end<len(entries) else None
        try:_result(name,path,conv,scope,[*chosen,row],key,next_cursor)
        except DiscoveryError:
            if not chosen:raise
            break
        chosen.append(row)
    end=index+len(chosen)
    return _result(name,path,conv,scope,chosen,key,{'index':end,'scopeHash':scope} if end<len(entries) else None)


def _grep(session,path,conv,args,eligible,entries):
    pattern=args.get('pattern')
    if not isinstance(pattern,str) or not 1<=len(pattern)<=256:raise DiscoveryError('bad_regex')
    try:rx=regex.compile(pattern,regex.MULTILINE|regex.VERSION0)
    except (regex.error,ValueError) as exc:raise DiscoveryError('bad_regex') from exc
    scope=digest(['grep',path,pattern,args.get('glob'),entries]);index,offset,expected=_cursor(args,scope)
    if index>len(entries) or (index==len(entries) and offset):raise DiscoveryError('invalid_discovery_cursor')
    skip=integer(args.get('cursor') or {},'matchIndex',0,0)
    if offset or (skip and expected is None):raise DiscoveryError('invalid_discovery_cursor')
    count=integer(args,'limit',10,1,30);hits=[];scanned=0;deadline=time.monotonic()+5
    for position in range(index,len(entries)):
        file=entries[position]['path'];_admit(session,file,conv,eligible)
        data=vfs.read(session,file,expected_hash=expected if position==index else None)
        body=data['raw'];version=data['contentHash'];begin=0
        if begin>len(body):raise DiscoveryError('invalid_discovery_cursor')
        scanned+=1
        remaining=deadline-time.monotonic()
        if remaining<=0:raise DiscoveryError('search_timeout')
        try:
            for ordinal,match in enumerate(rx.finditer(body,timeout=min(.2,remaining),concurrent=True)):
                if position==index and ordinal<skip:continue
                a,b=match.span();line_start=body.rfind('\n',0,a)+1;snippet_start=max(line_start,a-80)
                snippet_end=body.find('\n',a)
                if snippet_end<0:snippet_end=len(body)
                snippet=body[snippet_start:min(snippet_end,snippet_start+200)]
                hit={'path':file,'line':body.count('\n',0,a)+1,'text':snippet,'snippetOnly':True,
                    'snippetCharOffset':snippet_start,'charOffset':a,'endCharOffset':b,'offsetUnit':'unicode_codepoint','contentHash':version,
                    'readHint':{'path':file,'char_offset':a,'max_chars':1000,'expected_hash':version}}
                cursor={'index':position,'matchIndex':ordinal,'contentHash':version,'scopeHash':scope}
                try:_result('grep',path,conv,scope,[*hits,hit],'hits',cursor,searchedFiles=scanned)
                except DiscoveryError:
                    if not hits:raise
                    return _result('grep',path,conv,scope,hits,'hits',cursor,searchedFiles=scanned)
                hits.append(hit)
                if len(hits)>=count:
                    cursor={'index':position,'matchIndex':ordinal+1,'contentHash':version,'scopeHash':scope}
                    return _result('grep',path,conv,scope,hits,'hits',cursor,searchedFiles=scanned)
        except TimeoutError as exc:raise DiscoveryError('search_timeout') from exc
        _admit(session,file,conv,eligible)
    return _result('grep',path,conv,scope,hits,'hits',searchedFiles=scanned)


def _discover(session,conv,name,args,eligible):
    try:
        if set(args)-set(DISCOVERY_PROPERTIES[name]):raise DiscoveryError('invalid_discovery_parameter')
        path=_clean(args.get('path') or '/')
        if name=='ls':
            entries=_visible_entries(session,path,conv,eligible)
            return _guard_result(_page(name,path,conv,args,entries,'entries'),entries)
        entries=_files(session,path,conv,eligible)
        glob=args.get('glob') or ('**/*' if name=='find' else None)
        if glob is not None:
            if not isinstance(glob,str) or len(glob)>256:raise DiscoveryError('invalid_discovery_glob')
            entries=[e for e in entries if fnmatch.fnmatch(e['path'],glob) or fnmatch.fnmatch(PurePosixPath(e['path']).name,glob.replace('**/',''))]
        if name=='find':return _guard_result(_page(name,path,conv,args,[e['path'] for e in entries],'paths'),entries)
        return _guard_result(_grep(session,path,conv,args,eligible,entries),entries)
    except DiscoveryError as exc:code=str(exc)
    except vfs.VfsError as exc:code='discovery_source_changed' if exc.code=='conflict' else 'discovery_source_error'
    except (OSError,SQLAlchemyError,UnicodeError,vfs.directory_mounts.MountError):code='discovery_source_error'
    except ValueError:code='invalid_discovery_parameter'
    return {'tool':name,'ok':False,'error':code,'complete':False,
        'hint':'搜索未成功完成，不能据此判断无命中。核对当前项目/共享权限；版本变化时重新定位；范围过大请缩小path。'}


def discover(session,conv,name,args,eligible):
    result=_discover(session,conv,name,args,eligible)
    if not result.get('ok'):return result
    try:
        paths=(result.get('paths') or [])+[row['path'] for row in result.get('hits',[])]+[
            row['path'] for row in result.get('entries',[]) if row['type']=='file']
        for path in paths:
            metadata=vfs_source_metadata(session,path,conv,eligible)
            if metadata is None or metadata.get('sourceStamp')!=(result.guards or {}).get(path):raise DiscoveryError('discovery_scope_denied')
        for row in result.get('entries',[]):
            if row['type']=='dir':
                if not _directory_allowed(session,row['path'],conv,eligible):raise DiscoveryError('discovery_scope_denied')
                if row.get('sourceStamp') and _physical_stamp(session,row['path'])!=row['sourceStamp']:raise DiscoveryError('discovery_scope_denied')
    except (ValueError,OSError,SQLAlchemyError,vfs.directory_mounts.MountError):
        return {'tool':name,'ok':False,'error':'discovery_scope_denied','complete':False,
                'hint':'来源访问状态已变化，搜索结果未交付，请核对当前授权。'}
    return result


def discovery_candidates(data,name):
    """Validate candidate receipts without treating snippets as original read bodies."""
    if (not isinstance(data,dict) or data.get('tool')!=name or name not in DISCOVERY_PROPERTIES
            or data.get('ok') is not True or data.get('coverage')!='candidate_metadata_only'
            or not isinstance(data.get('path'),str) or not isinstance(data.get('scopeHash'),str)
            or not re.fullmatch('[a-f0-9]{64}',data['scopeHash']) or type(data.get('complete')) is not bool
            or data.get('error') or data.get('errors')):return None
    rows=data.get({'grep':'hits','ls':'entries','find':'paths'}[name])
    if not isinstance(rows,list):return None
    found=[]
    for row in rows:
        if name=='find':
            if not isinstance(row,str) or not row:return None
            found.append([name,row]);continue
        if not isinstance(row,dict) or not isinstance(row.get('path'),str) or not row['path']:return None
        if name=='ls':
            if row.get('type') not in {'file','dir'}:return None
            found.append([name,row['path'],row['type'],row.get('version'),row.get('updatedAt')]);continue
        a,b=row.get('charOffset'),row.get('endCharOffset')
        version=row.get('contentHash');hint=row.get('readHint')
        if (type(a) is not int or type(b) is not int or not 0<=a<=b or row.get('offsetUnit')!='unicode_codepoint'
                or not isinstance(version,str) or not re.fullmatch('[a-f0-9]{64}',version)
                or not isinstance(hint,dict) or hint.get('path')!=row['path'] or hint.get('char_offset')!=a
                or hint.get('expected_hash')!=version):return None
        found.append([name,row['path'],version,a,b])
    return found


def bounded_discovery_receipt(text,name):
    try:return len(text.encode())<=BUDGET and discovery_candidates(json.loads(text),name) is not None
    except (ValueError,TypeError,RecursionError,UnicodeError):return False
