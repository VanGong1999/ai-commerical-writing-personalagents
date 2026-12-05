"""Shared memory tool reads retain project/private boundaries and exact pages."""
import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.models import Project, MemoryFile, Conversation
from app.memory_service import memory_hash
from app.routers.personal_agent import _execute_supervisor_tool


@pytest.fixture
def memory_session():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project = Project(id='current', user_id='u', title='Current', format='manju', stage='S0_SETUP')
        other = Project(id='other', user_id='u', title='Other', format='manju', stage='S0_SETUP')
        session.add(project); session.add(other); session.commit()
        yield session, Conversation(user_id='u', project_id='current')


def read(session, conv, **args):
    return asyncio.run(_execute_supervisor_tool('read_memory', args, session, conv))


def test_shared_listing_excludes_private_sources_and_reports_coverage(memory_session):
    session, conv = memory_session
    for i in range(12):
        session.add(MemoryFile(path=f'/memories/projects/current/bible/{i}.md', user_id='u',
                               project_id='current', content=f'SHARED_{i}', source_run_id='source'))
    forbidden = ['procedural/another-agent/lessons.md', 'reflections/notes.md', 'journal/raw.md',
                 'private/secret.md', 'fleet/f/m/notes.md']
    for suffix in forbidden:
        session.add(MemoryFile(path='/memories/projects/current/' + suffix, user_id='u', content='SECRET'))
    session.add(MemoryFile(path='/memories/projects/current/misfiled.md', user_id='u',
                           store_id='agent.another.lessons', content='SECRET'))
    session.add(MemoryFile(path='/memories/projects/current/foreign-owner.md', user_id='foreign', content='SECRET'))
    session.commit()
    text, detail = read(session, conv)
    assert 'SECRET' not in text
    assert detail['totalFileCount'] == 12
    assert detail['returnedFileCount'] <= 10 and detail['hasMore'] is True
    assert detail['coverage'] == 'shared_project_metadata_only'
    assert detail['files'] and all('preview' in row and 'content' not in row for row in detail['files'])
    assert all(row['source_run_id'] == 'source' and row['hash'] for row in detail['files'])
    assert json.loads(text) == detail and len(text) <= 6000
    for suffix in forbidden:
        _, denied = read(session, conv, path='/memories/projects/current/' + suffix)
        assert denied['error'] == 'memory_scope_denied'


def test_exact_path_paging_preserves_content_hash_and_provenance(memory_session):
    session, conv = memory_session
    content = '锁定姓名为李青。\n' + '完整事实' * 1000
    path = '/memories/projects/current/bible/decisions.md'
    session.add(MemoryFile(path=path, user_id='u', project_id='current', content=content,
                           actor='agent:author', source_run_id='run-source', source_conversation_id='conv-source'))
    session.commit()
    pieces = []
    offset = 0
    while True:
        text, detail = read(session, conv, path=path, offset=offset, limit=1000)
        assert detail['path'] == path and detail['hash'] == memory_hash(content)
        assert detail['source_run_id'] == 'run-source' and detail['actor'] == 'agent:author'
        assert detail['offset'] == offset and detail['coverage'] == 'exact_character_page'
        assert len(text) <= 6000 and detail['totalChars'] == len(content)
        pieces.append(detail['content'])
        offset = detail['nextOffset']
        if offset is None:
            break
    assert ''.join(pieces) == content
    _, invalid = read(session, conv, path=path, limit=4001)
    assert invalid['error'] == 'invalid_memory_page'


def test_foreign_project_overrides_and_unbound_fallback_are_denied(memory_session):
    session, conv = memory_session
    session.add(MemoryFile(path='/memories/projects/other/decisions.md', user_id='u', content='OTHER_SECRET'))
    session.commit()
    for args in [{'project_id': 'other'}, {'path': '/memories/projects/other/decisions.md'}]:
        text, detail = read(session, conv, **args)
        assert detail['error'] == 'memory_scope_denied' and 'OTHER_SECRET' not in text
    conv.project_id = None
    assert read(session, conv, project_id='other')[1]['error'] == 'memory_scope_denied'


def test_generic_read_is_a_bounded_exact_unicode_page(memory_session):
    session, conv = memory_session
    path='/memories/projects/current/bible/large.md'
    body='中😀文。'*30000
    session.add(MemoryFile(path=path,user_id='u',project_id='current',content=body));session.commit()
    text, detail=asyncio.run(_execute_supervisor_tool('read',{'path':path},session,conv))
    assert len(text.encode())<=6000
    page=json.loads(text)
    assert page['content']==body[:page['endCharOffset']]
    assert page['nextCharOffset']==page['endCharOffset'] and page['nextCharOffset']<len(body)
    assert page['contentHash']==memory_hash(body)


def test_shared_memory_read_budgets_utf8_and_rejects_changed_version(memory_session):
    session,conv=memory_session;path='/memories/projects/current/bible/chinese.md'
    body='中😀文。'*4000
    session.add(MemoryFile(path=path,user_id='u',project_id='current',content=body));session.commit()
    text,detail=read(session,conv,path=path,limit=4000)
    assert len(text.encode())<=6000 and detail['nextOffset']<4000
    assert detail['content']==body[:detail['nextOffset']]
    _,changed=read(session,conv,path=path,expected_hash='f'*64)
    assert changed['error']=='memory_version_changed'


@pytest.mark.parametrize('path',['/memories/projects/other/secret.md','/memories/projects/current/private/secret.md'])
def test_generic_read_cannot_bypass_shared_memory_scope(memory_session,path):
    session,conv=memory_session
    session.add(MemoryFile(path=path,user_id='u',content='PRIVATE_SCOPE_SENTINEL'));session.commit()
    text,detail=asyncio.run(_execute_supervisor_tool('read',{'path':path},session,conv))
    assert 'PRIVATE_SCOPE_SENTINEL' not in text
    assert detail['error']=='memory_scope_denied'


def test_bounded_generic_page_stays_valid_json_in_next_model_round(memory_session):
    from app.routers.personal_agent import _truncate_tool_bodies
    session,conv=memory_session;path='/memories/projects/current/bible/read-receipt.md'
    session.add(MemoryFile(path=path,user_id='u',project_id='current',content='中文原文'*3000));session.commit()
    text,detail=asyncio.run(_execute_supervisor_tool('read',{'path':path},session,conv))
    history=[{'role':'assistant','tool_calls':[{'id':'read-page','function':{'name':'read'}}]},
             {'role':'tool','tool_call_id':'read-page','content':text}]
    assert len(text)>1200
    assert _truncate_tool_bodies(history)[1]['content']==text


def test_generic_read_rejects_legacy_memory_under_recycled_project(memory_session):
    from app.models import utcnow
    session,conv=memory_session;path='/memories/projects/current/bible/legacy.md'
    session.add(MemoryFile(path=path,user_id='u',content='RECYCLED_PRIVATE_SOURCE'))
    project=session.get(Project,'current');project.deleted_at=utcnow();session.add(project);session.commit()
    text,detail=asyncio.run(_execute_supervisor_tool('read',{'path':path},session,conv))
    assert 'RECYCLED_PRIVATE_SOURCE' not in text
    assert detail['error']=='memory_scope_denied'


def test_shared_listing_fits_complete_utf8_envelope_before_adding_items(memory_session):
    session,conv=memory_session
    for i in range(10):
        session.add(MemoryFile(path=f'/memories/projects/current/bible/{i}'+ '中'*60+'.md',
                               user_id='u',project_id='current',content='中'*120))
    session.commit()
    text,detail=read(session,conv)
    assert detail.get('files') and detail['returnedFileCount']<10
    assert detail['hasMore'] is True and len(text.encode())<=6000


def test_generic_read_io_failure_is_a_bounded_tool_error(memory_session,tmp_path,monkeypatch):
    from app import vfs
    session,conv=memory_session
    monkeypatch.setattr(vfs,'WORKSPACE_ROOT',tmp_path)
    path='/workspace/'+'x'*7000
    text,detail=asyncio.run(_execute_supervisor_tool('read',{'path':path},session,conv))
    assert detail['error']=='read_io_error'
    assert len(text.encode())<=6000 and path not in text


def test_memory_query_invalid_type_through_tool_wrapper_is_recoverable(memory_session):
    session,conv=memory_session;path='/memories/projects/current/bible/query.md'
    session.add(MemoryFile(path=path,user_id='u',project_id='current',content='正文'));session.commit()
    text,detail=asyncio.run(_execute_supervisor_tool('tool_invoke',{'name':'read_memory','args':{'path':path,'query':['bad']}},session,conv))
    assert detail['error']=='invalid_memory_page'
