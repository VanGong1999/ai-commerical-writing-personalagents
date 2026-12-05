"""Bounded, versioned source pages for personal-agent tool results."""
import json
from pathlib import PurePosixPath
from sqlmodel import select
from .models import KnowledgeDoc, Project, MemoryFile, AgentRun, Conversation, AgentEvent, ThreadSubscription
from .memory_read_pages import memory_text_page, _fit_text
from . import vfs

BUDGET = 6000

def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))

def bounded_vfs_receipt(text):
    if len(text.encode('utf-8')) > BUDGET:
        return False
    try:
        value = json.loads(text)
        if not isinstance(value, dict) or value.get('tool') != 'read' or value.get('contentFormat') != 'raw':
            return False
        from .personal_read_reuse import valid_packet
        return valid_packet(value)
    except (ValueError, TypeError):
        return False

def integer(args, key, default, minimum, maximum=None):
    value = args.get(key, default)
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        raise ValueError('invalid_read_page')
    return value

def memory_page(row, args, metadata):
    offset = integer(args, 'offset', 0, 0)
    count = integer(args, 'limit', 2000, 1, 4000)
    query = args.get('query')
    if query is not None and (not isinstance(query, str) or len(query) > 500):
        raise ValueError('invalid_read_page')
    page = memory_text_page(row, char_offset=offset, max_chars=count, max_bytes=BUDGET,
                            query=query, expected_hash=args.get('expected_hash'))
    body = page['content']; begin = page['charOffset']
    fields = {key: value for key, value in page.items() if key in {
        'contentHash', 'offsetUnit', 'totalChars', 'matched', 'query', 'matchCharOffset',
        'nextSearchCharOffset', 'searchedStartCharOffset', 'searchedEndCharOffset'}}
    def build(stop):
        end = begin + stop
        return {**metadata, **fields, 'tool':'read_memory', 'content':body[:stop], 'offset':begin,
                'charOffset':begin, 'endCharOffset':end, 'limit':count,
                'nextOffset':end if end < page['totalChars'] and page.get('matched') is not False else None,
                'coverage':'exact_character_page', 'complete':begin == 0 and end == page['totalChars']}
    return _fit_text(body, 0, len(body), build, BUDGET)

def memory_listing(rows, args, metadata):
    start = integer(args, 'file_offset', 0, 0)
    files = []
    def build(items):
        end = start + len(items)
        return {'tool':'read_memory','files':items,'totalFileCount':len(rows),'returnedFileCount':len(items),
                'fileOffset':start,'nextFileOffset':end if end < len(rows) else None,
                'hasMore':end < len(rows),'coverage':'shared_project_metadata_only',
                'hint':'预览不是完整事实；按nextFileOffset继续列路径，按path与offset/limit读取原文。'}
    for row in rows[start:start+10]:
        item = {**metadata(row), 'preview':(row.content or '')[:120], 'totalChars':len(row.content or ''), 'previewOnly':True}
        if len(encoded(build([*files,item])).encode('utf-8')) > BUDGET:
            break
        files.append(item)
    if not files and start < len(rows):
        raise ValueError('memory_metadata_exceeds_budget')
    return build(files)

def _owned_project(session, identity, conv):
    row = session.get(Project, identity, populate_existing=True)
    return row is not None and row.user_id == conv.user_id and row.deleted_at is None

def vfs_source_metadata(session,path,conv,eligible):
    """Read admission projected to metadata, shared with discovery's final fence."""
    import hashlib,re,stat
    from types import SimpleNamespace
    from . import directory_mounts
    def stamp(value):return hashlib.sha256(encoded(value).encode()).hexdigest()
    def owner(project):return session.exec(select(Project.id).where(Project.id==project,Project.user_id==conv.user_id,Project.deleted_at.is_(None))).first()
    def conversation_owner(cid):return session.exec(select(Conversation.user_id).where(Conversation.id==cid)).first()
    result={'path':path,'name':PurePosixPath(path).name,'type':'file'}
    if path.startswith('/memories/'):
        keys=['path','user_id','project_id','store_id','memory_kind','updated_at']
        row=session.exec(select(*(getattr(MemoryFile,k) for k in keys)).where(MemoryFile.path==path)).first()
        if row is None:return None
        metadata=SimpleNamespace(**dict(zip(keys,row)))
        if not eligible(metadata,conv,allow_user_truth=True):return None
        if metadata.project_id and not owner(metadata.project_id):return None
        if path.startswith('/memories/projects/') and not owner(path.split('/')[3]):return None
        result.update(updatedAt=str(metadata.updated_at),sourceStamp=stamp([str(x) for x in row]))
    elif path.startswith('/projects/'):
        from .models import Artifact
        match=re.fullmatch(r'/projects/([^/]+)/artifacts/([^/]+)/(.+)\.md',path)
        if not match or match[1]!=conv.project_id or not owner(match[1]):return None
        rows=session.exec(select(Artifact.id,Artifact.title,Artifact.version).where(Artifact.project_id==match[1],Artifact.type==match[2],Artifact.deleted_at.is_(None))).all()
        exact=[r for r in rows if r[0]==match[3]]
        matches=exact or [r for r in rows if (re.sub(r'[^\w\u4e00-\u9fff\-]+','_',r[1])[:40] or r[0][:8])==match[3]]
        if len(matches)>1:raise vfs.VfsError('产物标题不唯一，请使用artifactId.md',code='ambiguous')
        if not matches:return None
        identity,title,version=matches[0];result.update(name=title,version=version,sourceStamp=stamp([identity,version]))
    elif path.startswith('/kb/'):
        row=session.exec(select(KnowledgeDoc.id,KnowledgeDoc.title,KnowledgeDoc.updated_at).where(KnowledgeDoc.id==PurePosixPath(path).stem,KnowledgeDoc.user_id==conv.user_id)).first()
        if row is None:return None
        result.update(name=row[1],updatedAt=str(row[2]),sourceStamp=stamp([str(x) for x in row]))
    elif path.startswith('/runs/'):
        row=session.exec(select(AgentRun.id,AgentRun.project_id,AgentRun.conversation_id,AgentRun.agent_id,AgentRun.status,AgentRun.lease_version).where(AgentRun.id==path.split('/')[2])).first()
        if row is None or not ((row[1] and owner(row[1])) or (row[2] and conversation_owner(row[2])==conv.user_id)):return None
        result['sourceStamp']=stamp([str(x) for x in row])
    elif path.startswith('/inbox/'):
        row=session.exec(select(AgentEvent.id,AgentEvent.conversation_id,AgentEvent.status,AgentEvent.created_at).where(AgentEvent.id==path.split('/')[2])).first()
        if row is None or conversation_owner(row[1])!=conv.user_id:return None
        result['sourceStamp']=stamp([str(x) for x in row])
    elif path.startswith('/threads/'):
        rows=session.exec(select(ThreadSubscription.id,ThreadSubscription.conversation_id,ThreadSubscription.status,ThreadSubscription.updated_at).where(ThreadSubscription.thread_key==path[len('/threads/'):]).order_by(ThreadSubscription.id)).all()
        if not rows or any(conversation_owner(row[1])!=conv.user_id for row in rows):return None
        result['sourceStamp']=stamp([[str(x) for x in row] for row in rows])
    elif path.startswith('/files/'):
        try:
            result=directory_mounts.discovery_metadata(session,path)
            if result['type']!='file':return None
        except (directory_mounts.MountError,OSError):return None
    elif path.startswith('/workspace/'):
        target=vfs._workspace_resolve(path)
        try:info=target.stat()
        except FileNotFoundError:return None
        if not stat.S_ISREG(info.st_mode):return None
        result['sourceStamp']=stamp([info.st_dev,info.st_ino,info.st_mtime_ns,info.st_ctime_ns,info.st_size])
    else:return None
    return result


def admit_vfs(session, path, conv, eligible):
    path=vfs._norm(path)
    if any(part in {'.','..'} for part in path.split('/')) or '\\' in path:
        raise ValueError('read_scope_denied')
    if vfs_source_metadata(session,path,conv,eligible) is None:
        raise ValueError('memory_scope_denied' if path.startswith('/memories/') else 'read_scope_denied')
    return path


def vfs_page(session, path, args):
    count = integer(args, 'max_chars', 2000, 1, 4000)
    line = integer(args, 'offset', 1, 1)
    start = integer(args, 'char_offset', 0, 0) if args.get('char_offset') is not None else None
    line_limit = integer(args, 'limit', 2000, 1, 4000) if args.get('limit') is not None else None
    page = vfs.read(session, path, offset=line, limit=line_limit, char_offset=start, max_chars=count,
                    expected_hash=args.get('expected_hash'))
    body = page['raw']; begin = page['charOffset']
    metadata = {key:value for key,value in page.items() if key not in {'content','raw','endCharOffset','nextCharOffset','truncated'}}
    def build(stop):
        end = begin + stop
        return {**metadata, 'tool':'read', 'content':body[:stop], 'contentFormat':'raw',
                'endCharOffset':end, 'nextCharOffset':end if end < page['totalChars'] else None,
                'truncated':end < page['totalChars']}
    return _fit_text(body, 0, len(body), build, BUDGET)
