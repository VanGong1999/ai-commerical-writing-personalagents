import hashlib,json
import pytest
from sqlmodel import SQLModel,Session,create_engine
from app.models import MemoryFile
from app.memory_read_pages import memory_text_page,ledger_page


def row(content,path='/memories/projects/p/bible/world.md'):
    return MemoryFile(path=path,user_id='u',project_id='p',content=content,hash=hashlib.sha256(content.encode()).hexdigest())

def encoded(page):return len(json.dumps(page,ensure_ascii=False,separators=(',',':')).encode())


def test_long_single_line_and_unicode_pages_roundtrip_inside_total_json_budget():
    content=('中文🙂\r\n'*5000)+'尾部定位'
    source=row(content);parts=[];offset=0
    while True:
        page=memory_text_page(source,char_offset=offset,max_bytes=2048,expected_hash=source.hash)
        assert encoded(page)<=2048
        assert page['offsetUnit']=='unicode_codepoint' and page['charOffset']==offset
        parts.append(page['content'])
        if page['nextCharOffset'] is None:break
        assert page['nextCharOffset']>offset
        offset=page['nextCharOffset']
    assert ''.join(parts)==content
    long=memory_text_page(row('汉'*100000),max_bytes=2048)
    assert encoded(long)<=2048 and long['truncated'] and long['nextCharOffset']>0


def test_legacy_line_offset_retains_the_unread_tail_and_provenance():
    source=row('甲'*30000+'\r\nsecond\nthird');source.is_hypothesis=True;source.source_run_id='origin'
    first=memory_text_page(source,offset=0,limit=1,max_bytes=2048)
    assert first['truncated'] and first['nextCharOffset']<30000
    assert first['isHypothesis'] and first['sourceRunId']=='origin'
    second=memory_text_page(source,char_offset=first['nextCharOffset'],max_bytes=2048,expected_hash=first['contentHash'])
    assert second['charOffset']==first['endCharOffset']
    with pytest.raises(ValueError,match='version_changed'):
        memory_text_page(row(source.content+'changed'),char_offset=second['nextCharOffset'],expected_hash=first['contentHash'])


def test_ledger_search_finds_late_entry_without_returning_the_complete_array():
    entries=[{'id':f'F{i}','text':'背景说明'*30,'status':'open','plantEp':1,'dueEp':2} for i in range(20000)]
    entries[-1]['text']='审查锚点R77：陈墨签收7319元。'+'补充内容'*2000
    source=row(json.dumps({'entries':entries},ensure_ascii=False),'/memories/projects/p/foreshadow_ledger.json')
    page=ledger_page(source,query='审查锚点R77',current_ep=5,max_bytes=2048)
    assert encoded(page)<=2048 and page['totalEntries']==20000 and page['matchedEntries']==1
    assert page['openEntries']==20000 and page['overdueCount']==20000
    assert len(page['entries'])==1 and page['entries'][0]['id']=='F19999'
    assert page['entries'][0]['entryIndex']==19999 and page['entries'][0]['textTruncated']
    assert '7319' in page['entries'][0]['text']
    with pytest.raises(ValueError,match='version_changed'):
        ledger_page(row(json.dumps({'entries':entries[:-1]})),entry_offset=1,expected_hash=source.hash)


def test_ledger_overdue_is_unknown_without_current_episode_and_malformed_data_is_not_empty():
    source=row(json.dumps({'entries':[{'id':'F1','text':'伏笔','status':'open','dueEp':2}]}))
    page=ledger_page(source)
    assert page['healthy'] is None and page['overdueCount'] is None
    with pytest.raises(ValueError,match='invalid_ledger'):
        ledger_page(row('{broken'))


def test_http_pages_enforce_worker_scope_hash_and_keep_legacy_ui(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app,api
    from app.db import get_session
    engine=create_engine(f"sqlite:///{tmp_path/'pages.db'}",connect_args={'check_same_thread':False})
    SQLModel.metadata.create_all(engine)
    source=row('汉'*30000+'尾部锚点7319')
    with Session(engine) as session:
        session.add(source);session.commit();session.refresh(source)
        version=source.hash
    def session_dep():
        with Session(engine) as session:yield session
    api.dependency_overrides[get_session]=session_dep
    try:
        with TestClient(app) as client:
            args={'path':source.path,'project_id':'p','agent_id':'owner','query':'尾部锚点','max_bytes':2048}
            response=client.get('/api/v1/memory/page',params=args)
            assert response.status_code==200,response.text
            data=response.json()
            assert '7319' in data['content'] and data['matchCharOffset']==30000
            assert len(response.content)<=2048
            assert client.get('/api/v1/memory/page',params={**args,'project_id':'other'}).status_code==403
            assert client.get('/api/v1/memory/page',params={**args,'expected_hash':'stale'}).status_code==409
            assert client.get('/api/v1/memory/file',params={'path':source.path}).json()['content']==source.content
            private='/memories/projects/p/procedural/someone/private.md'
            assert client.get('/api/v1/memory/page',params={**args,'path':private}).status_code==403
            with Session(engine) as session:
                after=session.get(MemoryFile,source.path)
                assert after.hash==version and after.access_count==0
    finally:
        api.dependency_overrides.pop(get_session,None);engine.dispose()


def test_no_match_query_cannot_bypass_total_response_budget():
    source=row('no match')
    with pytest.raises(ValueError,match='metadata_exceeds_budget'):
        memory_text_page(source,query='🙂'*256,max_bytes=1024)


def test_ledger_entry_and_text_cursors_roundtrip_duplicates_and_unicode():
    entries=[{'id':'duplicate','text':('汉🙂\r\n'*300)+str(i),'status':'open','dueEp':2} for i in range(8)]
    source=row(json.dumps({'entries':entries},ensure_ascii=False))
    position=0;indices=[]
    while True:
        page=ledger_page(source,entry_offset=position,limit=3,current_ep=5,max_bytes=2048,expected_hash=source.hash)
        assert encoded(page)<=2048
        indices.extend(e['entryIndex'] for e in page['entries'])
        if page['nextEntryOffset'] is None:break
        assert page['nextEntryOffset']>position
        position=page['nextEntryOffset']
    assert indices==list(range(8))
    parts=[];cursor=0
    while True:
        page=ledger_page(source,entry_index=7,text_offset=cursor,max_bytes=2048,expected_hash=source.hash)
        entry=page['entries'][0];parts.append(entry['text'])
        if entry['nextTextCharOffset'] is None:break
        assert entry['nextTextCharOffset']>cursor
        cursor=entry['nextTextCharOffset']
    assert ''.join(parts)==entries[7]['text']


def test_legacy_missing_hash_is_readable_but_not_a_verified_write_version():
    source=row('legacy');source.hash=None
    page=memory_text_page(source)
    assert page['hash'] is None and not page['writeHashVerified']
    assert page['contentHash']==hashlib.sha256(b'legacy').hexdigest()


def test_conflict_preview_is_bounded_versioned_and_never_claims_a_prefix_is_complete():
    from app.memory_service import MemoryConflictError
    source=row('汉🙂'*30000+'尾部签收7319')
    detail=MemoryConflictError(source.path,source).as_detail()
    assert encoded({'detail':detail})<=8192
    assert detail['current_content_truncated'] is True
    assert detail['current_total_chars']==len(source.content)
    assert detail['current_content_hash']==source.hash
    assert detail['current_next_char_offset']==len(detail['current_content'])
    assert detail['current_offset_unit']=='unicode_codepoint'
    small=MemoryConflictError(source.path,row('完整小文件')).as_detail()
    assert small['current_content']=='完整小文件' and small['current_content_truncated'] is False


def test_vfs_conflict_does_not_double_serialize_preview():
    from app.memory_service import MemoryConflictError
    from app.routers.fs import _http
    from app.vfs import VfsError
    detail=MemoryConflictError('/memories/projects/p/a.md',row('\\'*100000)).as_detail()
    error=VfsError(json.dumps(detail),code='conflict')
    response=_http(error)
    assert encoded({'detail':response.detail})<=8192
    assert isinstance(response.detail,dict) and response.detail['error']=='memory_conflict'
