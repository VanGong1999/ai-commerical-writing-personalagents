"""Actual SQLite discovery paths; offline protocol tests, not provider acceptance."""
import asyncio,json
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel,Session,create_engine
from app.models import Project,Conversation,MemoryFile
from app.routers.personal_agent import _execute_supervisor_tool


@pytest.fixture
def scoped():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Project(id=p,user_id=u,title=p,format='manju',stage='S0_SETUP') for p,u in [('current','u'),('other','u'),('foreign','other')]])
        conv=Conversation(user_id='u',project_id='current');session.add(conv)
        rows=[('/memories/projects/current/bible/visible.md','u','current',None,'共享目标😀。'),
            ('/memories/projects/current/private/hidden.md','u','current',None,'SECRET_PRIVATE'),
            ('/memories/projects/current/procedural/bot/hidden.md','u','current',None,'SECRET_AGENT'),
            ('/memories/projects/current/bible/wrong-store.md','u','current','agent.private','SECRET_STORE'),
            ('/memories/projects/other/bible/other.md','u','other',None,'SECRET_OTHER'),
            ('/memories/projects/foreign/bible/foreign.md','other','foreign',None,'SECRET_FOREIGN'),
            ('/memories/projects/current/bible/wrong-owner.md','other','current',None,'SECRET_OWNER')]
        for path,user,project,store,content in rows:session.add(MemoryFile(path=path,user_id=user,project_id=project,store_id=store,content=content))
        session.commit();yield session,conv


def execute(scoped,name,**args):return asyncio.run(_execute_supervisor_tool(name,args,*scoped))


@pytest.mark.parametrize('tool,args',[('ls',{'path':'/memories'}),('find',{'path':'/memories'}),('grep',{'path':'/memories','pattern':'SECRET'})])
def test_discovery_cannot_bypass_shared_read_scope(scoped,tool,args):
    text,detail=execute(scoped,tool,**args)
    serialized=json.dumps(detail,ensure_ascii=False)
    assert 'SECRET' not in text and 'SECRET' not in serialized
    for denied in ['hidden.md','wrong-store.md','other.md','foreign.md','wrong-owner.md']:
        assert denied not in serialized and denied not in text
    assert json.loads(text)==detail
    assert detail['tool']==tool and detail['ok'] is True


@pytest.mark.parametrize('tool',['ls','find','grep'])
def test_direct_private_directory_is_denied_not_empty(scoped,tool):
    text,detail=execute(scoped,tool,path='/memories/projects/current/private',**({'pattern':'SECRET'} if tool=='grep' else {}))
    assert detail.get('error')=='discovery_scope_denied'
    assert detail['ok'] is False
    assert 'SECRET_PRIVATE' not in text


def test_grep_returns_consumable_versioned_original_location(scoped):
    text,detail=execute(scoped,'grep',path='/memories/projects/current/bible',pattern='目标😀')
    assert json.loads(text)==detail and len(text.encode())<=6000
    hit=detail['hits'][0]
    assert hit['charOffset']==2 and hit['endCharOffset']==5 and hit['offsetUnit']=='unicode_codepoint'
    _,page=execute(scoped,'read',**hit['readHint'])
    assert page['contentHash']==hit['contentHash'] and '目标😀' in page['content']
    assert detail['coverage']=='candidate_metadata_only'


def test_bad_regex_is_failure_not_empty_success(scoped):
    text,detail=execute(scoped,'grep',path='/memories',pattern='[')
    assert detail.get('error')=='bad_regex' and detail['ok'] is False
    assert json.loads(text)==detail


def test_listing_pages_are_bounded_and_reject_changed_listing(scoped):
    session,conv=scoped
    for i in range(40):session.add(MemoryFile(path=f'/memories/projects/current/bible/{i:03d}.md',user_id='u',project_id='current',content='item'))
    session.commit();cursor=None;seen=[]
    for _ in range(10):
        text,row=execute(scoped,'ls',path='/memories/projects/current/bible',limit=7,**({'cursor':cursor} if cursor else {}))
        assert len(text.encode())<=6000 and row['ok'] is True
        seen.extend(e['path'] for e in row['entries']);cursor=row['nextCursor']
        if cursor is None:break
    assert len(seen)==41 and len(set(seen))==41
    _,first=execute(scoped,'ls',path='/memories/projects/current/bible',limit=1)
    session.add(MemoryFile(path='/memories/projects/current/bible/new.md',user_id='u',project_id='current',content='new'));session.commit()
    _,changed=execute(scoped,'ls',path='/memories/projects/current/bible',cursor=first['nextCursor'])
    assert changed['error']=='discovery_scope_changed'


def test_long_file_grep_continues_exact_codepoint_positions_and_locks_version(scoped):
    session,conv=scoped
    path='/memories/projects/current/bible/visible.md'
    body=('没有目标\r\n'*20000)+'唯一针😀。\r\n'+('重复针😀。\r\n'*10)
    memory=session.get(MemoryFile,path);memory.content=body;session.add(memory);session.commit()
    _,first=execute(scoped,'grep',path=path,pattern='针😀',limit=1)
    hit=first['hits'][0];assert hit['charOffset']==body.index('针😀')
    assert hit['contentHash'] and first['nextCursor']
    _,second=execute(scoped,'grep',path=path,pattern='针😀',limit=1,cursor=first['nextCursor'])
    assert second['hits'][0]['charOffset']==body.index('针😀',hit['endCharOffset'])
    memory.content=body+'改版';session.add(memory);session.commit()
    _,changed=execute(scoped,'grep',path=path,pattern='针😀',limit=1,cursor=first['nextCursor'])
    assert changed.get('error') in {'discovery_source_changed','discovery_scope_changed'}


def test_exact_missing_source_is_an_error_not_empty(scoped):
    _,result=execute(scoped,'grep',path='/memories/projects/current/bible/missing.md',pattern='needle')
    assert result['ok'] is False and result['error']=='discovery_scope_denied'


def test_actual_source_exception_never_becomes_empty_result(scoped,monkeypatch):
    from app import vfs
    actual=vfs.read
    def fail(session,path,**kwargs):
        if path.endswith('/visible.md'):raise OSError('PRIVATE_OS_DETAIL')
        return actual(session,path,**kwargs)
    monkeypatch.setattr(vfs,'read',fail)
    text,result=execute(scoped,'grep',path='/memories',pattern='needle')
    assert result['ok'] is False and result['error']=='discovery_source_error'
    assert 'PRIVATE_OS_DETAIL' not in text


def test_expensive_regex_has_real_matching_timeout(scoped):
    session,conv=scoped
    row=session.get(MemoryFile,'/memories/projects/current/bible/visible.md');row.content='a'*100000+'!';session.add(row);session.commit()
    import time
    begin=time.monotonic();_,result=execute(scoped,'grep',path=row.path,pattern='(a+)+$')
    assert result.get('error')=='search_timeout'
    assert time.monotonic()-begin<2


def test_discovery_diagnostic_counts_candidates_and_preserves_receipts(scoped):
    from app.personal_read_progress import diagnose_read_result,prepare_read_progress,ReadProgressMessage
    from app.routers.personal_agent import _truncate_tool_bodies
    history=[];observed=[]
    for i in range(4):
        args={'path':'/memories','pattern':'目标😀'}
        history.append({'role':'assistant','tool_calls':[{'id':str(i),'function':{'name':'grep','arguments':json.dumps(args)}}]})
        text,detail=execute(scoped,'grep',**args)
        observed.append(diagnose_read_result('grep',args,text,history,call_id=str(i)))
        history.append({'role':'tool','tool_call_id':str(i),'content':text})
    assert observed[0]['newCandidates']==1
    assert observed[-1]['noNewStreak']==3 and observed[-1]['newUnits']==0 and observed[-1]['hint']
    assert any(isinstance(m,ReadProgressMessage) for m in prepare_read_progress(_truncate_tool_bodies(history,limit=200)))
    # Source failures must not keep a stale empty/repeat hint active.
    history.extend([{'role':'assistant','tool_calls':[{'id':'failed','function':{'name':'grep','arguments':'{}'}}]},
        {'role':'tool','tool_call_id':'failed','content':json.dumps({'tool':'grep','ok':False,'error':'discovery_source_error'})}])
    assert not any(isinstance(m,ReadProgressMessage) for m in prepare_read_progress(history))


@pytest.mark.parametrize('pattern,expected',[('(?=a)|a',[(0,0),(0,1)]),('(?r).',[(1,2),(0,1)])])
def test_regex_cursor_preserves_match_sequence(scoped,pattern,expected):
    session,conv=scoped;path='/memories/projects/current/bible/visible.md'
    row=session.get(MemoryFile,path);row.content='ab';session.add(row);session.commit()
    cursor=None;found=[]
    for _ in range(6):
        _,result=execute(scoped,'grep',path=path,pattern=pattern,limit=1,**({'cursor':cursor} if cursor else {}))
        assert result['ok'] is True
        found.extend((r['charOffset'],r['endCharOffset']) for r in result['hits']);cursor=result['nextCursor']
        if cursor is None:break
    assert found==expected


def test_inaccessible_memory_and_missing_memory_are_indistinguishable(scoped):
    _,hidden=execute(scoped,'ls',path='/memories/projects/current/bible/wrong-owner.md')
    _,missing=execute(scoped,'ls',path='/memories/projects/current/bible/not-there.md')
    assert hidden==missing


@pytest.mark.parametrize('kind,count',[('runs',45),('threads',45),('inbox',55)])
def test_history_root_does_not_apply_ui_recent_limits(scoped,kind,count):
    from app.models import AgentRun,ThreadSubscription,AgentEvent
    session,conv=scoped
    for i in range(count):
        if kind=='runs':row=AgentRun(project_id=conv.project_id,conversation_id=conv.id,agent_id='fixture')
        elif kind=='threads':row=ThreadSubscription(thread_key='fixture:'+str(i),conversation_id=conv.id)
        else:row=AgentEvent(conversation_id=conv.id,payload={'fixture':i})
        session.add(row)
    session.commit();found=[];cursor=None
    for _ in range(10):
        _,result=execute(scoped,'find',path='/'+kind,limit=10,**({'cursor':cursor} if cursor else {}))
        assert result['ok'] is True
        found.extend(result['paths']);cursor=result['nextCursor']
        if cursor is None:break
    assert len(found)==count and len(set(found))==count


def test_metadata_discovery_never_selects_memory_body(scoped):
    from sqlalchemy import event
    session,conv=scoped;statements=[]
    def query(conn,cursor,statement,parameters,context,executemany):statements.append(statement)
    event.listen(session.get_bind(),'before_cursor_execute',query)
    try:_,result=execute(scoped,'ls',path='/memories/projects/current/bible')
    finally:event.remove(session.get_bind(),'before_cursor_execute',query)
    assert result['ok'] is True
    assert not any('memoryfile.content' in s.lower() for s in statements)


@pytest.mark.parametrize('tool',['ls','find','grep'])
def test_missing_extensionless_memory_is_not_empty(scoped,tool):
    _,result=execute(scoped,tool,path='/memories/projects/current/bible/missing',**({'pattern':'needle'} if tool=='grep' else {}))
    assert result['ok'] is False


def test_readable_mount_file_is_searchable_without_full_body_listing(scoped,tmp_path,monkeypatch):
    from app import directory_mounts
    session,conv=scoped;root=tmp_path/'source';root.mkdir();(root/'chapter.md').write_text('needle 😀')
    directory_mounts.put_mount(session,'fixture',str(root))
    original=directory_mounts._read_at
    def forbidden(*args):pytest.fail('metadata listing must not read full files')
    monkeypatch.setattr(directory_mounts,'_read_at',forbidden)
    _,listing=execute(scoped,'ls',path='/files/fixture');assert listing['ok'] is True
    monkeypatch.setattr(directory_mounts,'_read_at',original)
    _,result=execute(scoped,'grep',path='/files/fixture/chapter.md',pattern='needle')
    assert result['ok'] is True and result['hits'][0]['charOffset']==0


@pytest.mark.parametrize('action',['delete','replace'])
def test_mount_change_during_search_discards_old_snippets(scoped,tmp_path,monkeypatch,action):
    from app import directory_mounts,vfs
    session,conv=scoped;root=tmp_path/'source';root.mkdir();(root/'chapter.md').write_text('OLD_FIXTURE_TEXT needle')
    replacement=tmp_path/'new';replacement.mkdir();(replacement/'chapter.md').write_text('NEW_FIXTURE_TEXT needle')
    directory_mounts.put_mount(session,'fixture',str(root))
    actual=vfs.read;changed=False
    def mutate(session,path,**kwargs):
        nonlocal changed
        data=actual(session,path,**kwargs)
        if path=='/files/fixture/chapter.md' and not changed:
            changed=True
            if action=='delete':directory_mounts.delete_mount(session,'fixture')
            else:directory_mounts.put_mount(session,'fixture',str(replacement))
        return data
    monkeypatch.setattr(vfs,'read',mutate)
    text,result=execute(scoped,'grep',path='/files/fixture',pattern='needle')
    assert result['ok'] is False and 'OLD_FIXTURE_TEXT' not in text


def test_revoked_selected_candidate_is_error_not_silent_filter(scoped,monkeypatch):
    from app import personal_vfs_discovery as discovery
    session,conv=scoped;original=discovery._memory_entries;changed=False
    def mutate(session,path,conv,eligible):
        nonlocal changed
        entries=original(session,path,conv,eligible)
        if path=='/memories/projects/current/bible' and not changed:
            changed=True;row=session.get(MemoryFile,path+'/visible.md');row.user_id='revoked';session.add(row);session.commit()
        return entries
    monkeypatch.setattr(discovery,'_memory_entries',mutate)
    _,result=execute(scoped,'find',path='/memories/projects/current/bible')
    assert result['ok'] is False


def test_selected_project_source_revocation_cannot_be_filtered_as_empty(scoped,monkeypatch):
    from app import personal_vfs_discovery as discovery
    from app.models import Artifact
    session,conv=scoped;artifact=Artifact(project_id=conv.project_id,type='other',title='fixture',body_markdown='needle')
    session.add(artifact);session.commit();actual=discovery.vfs_source_metadata;changed=False
    def revoke(session,path,conv,eligible):
        nonlocal changed
        if path.endswith('/'+artifact.id+'.md') and not changed:
            changed=True;project=session.get(Project,conv.project_id);project.user_id='revoked';session.add(project);session.commit()
        return actual(session,path,conv,eligible)
    monkeypatch.setattr(discovery,'vfs_source_metadata',revoke)
    _,result=execute(scoped,'find',path=f'/projects/{conv.project_id}/artifacts/other')
    assert result['ok'] is False


def test_kb_direct_discovery_projects_metadata_without_loading_whole_library(scoped):
    from sqlalchemy import event
    from app.models import KnowledgeDoc
    session,conv=scoped;row=KnowledgeDoc(user_id=conv.user_id,title='fixture',source='paste',doc_type='reference')
    session.add(row);session.commit();path='/kb/'+row.id+'.md';statements=[]
    def query(conn,cursor,statement,parameters,context,executemany):statements.append(statement)
    event.listen(session.get_bind(),'before_cursor_execute',query)
    try:_,result=execute(scoped,'find',path=path)
    finally:event.remove(session.get_bind(),'before_cursor_execute',query)
    assert result['ok'] is True
    assert not any('knowledgedoc.analysis_report_ids' in s.lower() for s in statements)


def test_default_search_allows_an_empty_current_project_memory_root(scoped,tmp_path,monkeypatch):
    from sqlalchemy import delete
    from app import vfs
    session,conv=scoped;session.execute(delete(MemoryFile));session.commit()
    monkeypatch.setattr(vfs,'WORKSPACE_ROOT',tmp_path/'workspace')
    _,result=execute(scoped,'find',path='/')
    assert result['ok'] is True and result['paths']==[] and result['complete'] is True
