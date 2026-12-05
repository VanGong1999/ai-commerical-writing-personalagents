"""Real API routes and SQLite transactions; deterministic import needs no model."""
import json
from uuid import uuid4
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel,Session,create_engine,select
from starlette.testclient import TestClient
from app.main import app,api
from app.db import get_session
from app.models import Project,Artifact,ArtifactVersion,Job,UsageEvent,OntoObject
from app.seed import DEMO_USER


@pytest.fixture
def imported():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    def sessions():
        with Session(engine) as session:yield session
    api.dependency_overrides[get_session]=sessions
    try:yield TestClient(app),engine
    finally:api.dependency_overrides.pop(get_session,None);engine.dispose()


def upload(client,text='第一章 门\r\n第一份原文😀。\r\n第二章 路\r\n第二份原文。'):
    response=client.post('/api/v1/manuscript-imports',files={'file':('作品.txt',text.encode(),'text/plain')})
    assert response.status_code==200,response.text
    return response.json()


def preview(client,draft,**extra):
    data={'format':'male_long','title':'导入作品','expectedRevision':draft['revision'],**extra}
    response=client.post('/api/v1/manuscript-imports/'+draft['id']+'/preview',json=data)
    assert response.status_code==200,response.text
    return response.json()


def commit(client,draft,plan,**extra):
    return client.post('/api/v1/manuscript-imports/'+draft['id']+'/commit',json={
        'planHash':plan['planHash'],'requestId':str(uuid4()),'decisions':[],**extra})


def test_upload_preview_commit_new_project_is_durable_atomic_and_idempotent(imported):
    client,engine=imported;draft=upload(client)
    with Session(engine) as s:
        assert not s.exec(select(Project)).all() and not s.exec(select(Artifact)).all()
    plan=preview(client,draft);response=commit(client,draft,plan);assert response.status_code==200,response.text
    result=response.json();assert result['created']==2 and result['replaced']==0
    again=commit(client,draft,plan);assert again.status_code==200 and again.json()==result
    restored=client.get('/api/v1/manuscript-imports/'+draft['id']).json();assert restored['result']==result
    with Session(engine) as s:
        rows=s.exec(select(Artifact).where(Artifact.project_id==result['projectId'])).all()
        assert len(rows)==2 and all(r.status=='draft' and r.type=='manuscript' for r in rows)
        assert all(s.exec(select(ArtifactVersion).where(ArtifactVersion.artifact_id==r.id)).first() for r in rows)
        assert len(s.exec(select(OntoObject)).all())==2
        assert not s.exec(select(Job)).all() and not s.exec(select(UsageEvent)).all()
        assert ''.join(r.body_markdown for r in sorted(rows,key=lambda r:r.body_json['episodeNo']))=='第一章 门\r\n第一份原文😀。\r\n第二章 路\r\n第二份原文。'


@pytest.mark.parametrize('format',['manju','duanju','short_novel','male_long','female_long','ip_adapt'])
def test_all_formats_create_editable_native_body_type(imported,format):
    client,engine=imported;draft=upload(client);plan=preview(client,draft,format=format)
    response=commit(client,draft,plan);assert response.status_code==200,response.text
    with Session(engine) as s:
        rows=s.exec(select(Artifact).where(Artifact.project_id==response.json()['projectId'])).all()
        assert len(rows)==2 and all(r.type==('scene' if format=='duanju' else 'manuscript') for r in rows)
        if format=='duanju':assert all(r.body_json['script_body']==r.body_markdown for r in rows)


def test_conflict_requires_explicit_versioned_choice_and_preserves_old_version(imported):
    client,engine=imported
    with Session(engine) as s:
        project=Project(user_id=DEMO_USER,title='原项目',format='male_long',stage='S0_SETUP',progress={'logicAck':True})
        artifact=Artifact(project_id=project.id,type='manuscript',title='旧第一章',body_markdown='旧稿',body_json={'episodeNo':1},version=3,status='adopted')
        s.add_all([project,artifact]);s.commit();pid=project.id;aid=artifact.id
    draft=upload(client);plan=preview(client,draft,projectId=pid)
    first=plan['sections'][0];assert first['defaultAction']=='skip' and first['targets'][0]['version']==3
    response=commit(client,draft,plan,decisions=[{'sectionId':first['sectionId'],'action':'replace','targetId':aid}])
    assert response.status_code==200,response.text
    with Session(engine) as s:
        row=s.get(Artifact,aid);assert row.version==4 and row.status=='draft' and '第一份原文' in row.body_markdown
        old=s.exec(select(ArtifactVersion).where(ArtifactVersion.artifact_id==aid,ArtifactVersion.version==3)).first()
        assert old and old.body_markdown=='旧稿'
        assert s.get(Project,pid).progress['logicAck'] is False


def test_stale_conflict_rolls_back_every_chapter(imported):
    client,engine=imported
    with Session(engine) as s:
        project=Project(user_id=DEMO_USER,title='现有',format='male_long',stage='S0_SETUP')
        artifact=Artifact(project_id=project.id,type='manuscript',title='旧章',body_markdown='old',body_json={'episodeNo':2})
        s.add_all([project,artifact]);s.commit();pid=project.id;aid=artifact.id
    draft=upload(client);plan=preview(client,draft,projectId=pid);second=plan['sections'][1]
    with Session(engine) as s:row=s.get(Artifact,aid);row.version=2;row.body_markdown='author edit';s.add(row);s.commit()
    response=commit(client,draft,plan,decisions=[{'sectionId':second['sectionId'],'action':'replace','targetId':aid}])
    assert response.status_code==409
    with Session(engine) as s:assert len(s.exec(select(Artifact).where(Artifact.project_id==pid)).all())==1


def test_duplicate_upload_same_project_does_not_duplicate_chapters(imported):
    client,engine=imported;draft=upload(client);plan=preview(client,draft);first=commit(client,draft,plan).json()
    second=upload(client);plan2=preview(client,second,projectId=first['projectId'])
    assert all(r['defaultAction']=='skip' for r in plan2['sections'])
    result=commit(client,second,plan2);assert result.status_code==200 and result.json()['created']==0
    with Session(engine) as s:assert len(s.exec(select(Artifact)).all())==2


def test_bulk_replace_invalidates_descendants_without_reloading_project_bodies(imported):
    from sqlalchemy import event
    client,engine=imported
    with Session(engine) as s:
        project=Project(user_id=DEMO_USER,title='批量修订',format='male_long',stage='S0_SETUP',progress={'logicAck':True})
        roots=[Artifact(project_id=project.id,type='manuscript',title='旧章',body_markdown='old',body_json={'episodeNo':i}) for i in [1,2]]
        child=Artifact(project_id=project.id,type='qc_report',title='旧报告',parent_id=roots[0].id,body_markdown='old report')
        project.progress={'logicAck':True,'logicAckVersions':{roots[0].id:1,child.id:1}}
        s.add_all([project,*roots,child]);s.commit();pid=project.id;child_id=child.id
    draft=upload(client);plan=preview(client,draft,projectId=pid)
    statements=[]
    def observe(conn,cursor,statement,parameters,context,executemany):statements.append(statement.lower())
    event.listen(engine,'before_cursor_execute',observe)
    try:
        response=commit(client,draft,plan,decisions=[{'sectionId':r['sectionId'],'action':'replace','targetId':r['targets'][0]['id']} for r in plan['sections']])
    finally:event.remove(engine,'before_cursor_execute',observe)
    assert response.status_code==200,response.text
    assert not any('artifact.body_markdown' in q and 'where artifact.project_id' in q and 'artifact.id in' not in q for q in statements)
    with Session(engine) as s:
        progress=s.get(Project,pid).progress
        assert progress['logicAck'] is False and child_id in progress['artifactReviewRequired']


def test_mirror_failure_rolls_back_source_receipt_and_all_artifacts(imported,monkeypatch):
    from app.ontology import runtime
    client,engine=imported;draft=upload(client);plan=preview(client,draft)
    def fail(*args,**kwargs):raise RuntimeError('injected local transaction failure')
    monkeypatch.setattr(runtime,'sync_artifact_to_object',fail)
    with pytest.raises(RuntimeError):commit(client,draft,plan)
    with Session(engine) as s:
        assert not s.exec(select(Project)).all() and not s.exec(select(Artifact)).all() and not s.exec(select(ArtifactVersion)).all()
    restored=client.get('/api/v1/manuscript-imports/'+draft['id']).json()
    assert restored['status']=='pending' and restored['result'] is None


def test_simultaneous_identical_upload_previews_reuse_committed_source(imported):
    client,engine=imported
    with Session(engine) as s:
        project=Project(user_id=DEMO_USER,title='并发',format='male_long',stage='S0_SETUP');s.add(project);s.commit();pid=project.id
    first=upload(client);second=upload(client)
    plan1=preview(client,first,projectId=pid);plan2=preview(client,second,projectId=pid)
    assert commit(client,first,plan1).status_code==200
    response=commit(client,second,plan2);assert response.status_code==200,response.text
    assert response.json()['created']==0 and response.json()['skipped']==2
    with Session(engine) as s:assert len(s.exec(select(Artifact)).all())==2


def test_owned_source_and_project_boundaries_and_expiration(imported):
    from datetime import timedelta
    from app.models import ManuscriptImport,utcnow
    client,engine=imported;draft=upload(client)
    with Session(engine) as s:
        project=Project(user_id='foreign',title='not mine',format='male_long',stage='S0_SETUP');s.add(project);s.commit();pid=project.id
    response=client.post('/api/v1/manuscript-imports/'+draft['id']+'/preview',json={'expectedRevision':0,'format':'male_long','title':'test','projectId':pid})
    assert response.status_code==404
    with Session(engine) as s:row=s.get(ManuscriptImport,draft['id']);row.expires_at=utcnow()-timedelta(seconds=1);s.add(row);s.commit()
    assert client.get('/api/v1/manuscript-imports/'+draft['id']).status_code==200
    assert client.post('/api/v1/manuscript-imports/'+draft['id']+'/preview',json={'expectedRevision':0,'format':'male_long','title':'test'}).status_code==410
    with Session(engine) as s:row=s.get(ManuscriptImport,draft['id']);row.user_id='foreign';s.add(row);s.commit()
    assert client.get('/api/v1/manuscript-imports/'+draft['id']).status_code==404
    assert client.get('/api/v1/manuscript-imports/'+draft['id']+'/source').status_code==404


def test_section_preview_and_original_download_preserve_unicode_and_newlines(imported):
    client,engine=imported;text='第一章😀\r\n'+('原稿😀。\r\n'*1500)
    draft=upload(client,text);section=draft['sections'][0];pieces=[];offset=0
    for _ in range(100):
        response=client.get(f"/api/v1/manuscript-imports/{draft['id']}/sections/{section['sectionId']}?offset={offset}&limit=4000")
        assert response.status_code==200 and len(response.content)<=8192
        page=response.json();pieces.append(page['content']);offset=page['nextOffset']
        if offset is None:break
    assert ''.join(pieces)==text
    assert client.get('/api/v1/manuscript-imports/'+draft['id']+'/source').content==text.encode()


def test_changed_plan_or_reused_request_cannot_create_another_project(imported):
    client,engine=imported;first=upload(client);plan=preview(client,first)
    request_id=str(uuid4());response=commit(client,first,plan,requestId=request_id);assert response.status_code==200
    second=upload(client);second_plan=preview(client,second)
    assert commit(client,second,second_plan,requestId=request_id).status_code==409
    assert commit(client,first,plan,decisions=[{'sectionId':plan['sections'][0]['sectionId'],'action':'copy'}]).status_code==409
    with Session(engine) as s:assert len(s.exec(select(Project)).all())==1


def test_project_trash_after_preview_prevents_any_import(imported):
    from app.models import utcnow
    client,engine=imported
    with Session(engine) as s:
        project=Project(user_id=DEMO_USER,title='current',format='male_long',stage='S0_SETUP');s.add(project);s.commit();pid=project.id
    draft=upload(client);plan=preview(client,draft,projectId=pid)
    with Session(engine) as s:row=s.get(Project,pid);row.deleted_at=utcnow();s.add(row);s.commit()
    assert commit(client,draft,plan).status_code==404
    with Session(engine) as s:assert not s.exec(select(Artifact)).all()


def test_project_purge_removes_original_import_source(imported):
    client,engine=imported;draft=upload(client);plan=preview(client,draft);result=commit(client,draft,plan).json();pid=result['projectId']
    assert client.delete('/api/v1/projects/'+pid).status_code==200
    assert client.delete('/api/v1/projects/'+pid+'/purge').status_code==200
    assert client.get('/api/v1/manuscript-imports/'+draft['id']).status_code==404
    assert client.get('/api/v1/manuscript-imports/'+draft['id']+'/source').status_code==404


def test_renumbered_reupload_is_not_silently_duplicated(imported):
    client,engine=imported;draft=upload(client,'第一章 门\n完整原文。')
    section=draft['sections'][0]
    plan=preview(client,draft,mappings=[{'sectionId':section['sectionId'],'number':30,'title':section['title'],'enabled':True}])
    first=commit(client,draft,plan).json()
    repeated=upload(client,'第一章 门\n完整原文。');plan2=preview(client,repeated,projectId=first['projectId'])
    assert plan2['sections'][0]['defaultAction']=='skip'
    second=commit(client,repeated,plan2);assert second.status_code==200 and second.json()['created']==0
    with Session(engine) as s:assert len(s.exec(select(Artifact)).all())==1


def test_imported_scene_editor_keeps_current_text_views_consistent(imported):
    client,engine=imported;draft=upload(client,'第一场 门\n原文。');plan=preview(client,draft,format='duanju');result=commit(client,draft,plan).json()
    target=result['rows'][0];pid=result['projectId']
    patch=client.patch(f"/api/v1/projects/{pid}/artifacts/{target['artifactId']}",json={'expectedVersion':1,'viaOntologyAction':True,
        'bodyJson':{'episodeNo':1,'scene_header':'1 门','script_body':'编辑后的正文'}})
    assert patch.status_code==200,patch.text
    assert patch.json()['bodyMarkdown']=='编辑后的正文'
    with Session(engine) as s:
        obj=s.exec(select(OntoObject).where(OntoObject.backing_artifact_id==target['artifactId'])).first()
        assert obj.properties['bodyMarkdown']==obj.properties['script_body']=='编辑后的正文'


def test_explicit_source_delete_preserves_artifacts_and_receipt_but_clears_original(imported):
    from app.models import ManuscriptImport
    client,engine=imported;draft=upload(client,'第一章 门\nORIGINAL_PRIVATE_TEXT');plan=preview(client,draft);result=commit(client,draft,plan).json()
    response=client.delete('/api/v1/manuscript-imports/'+draft['id']+'/source');assert response.status_code==200,response.text
    assert client.get('/api/v1/manuscript-imports/'+draft['id']+'/source').status_code==410
    assert client.get('/api/v1/manuscript-imports/'+draft['id']).json()['result']==result
    with Session(engine) as s:
        row=s.get(ManuscriptImport,draft['id']);assert row.raw_source==b'' and row.source_text==''
        assert 'ORIGINAL_PRIVATE_TEXT' not in json.dumps([row.sections_json,row.preview_json])
        assert s.exec(select(Artifact)).first().body_markdown.endswith('ORIGINAL_PRIVATE_TEXT')


def test_discard_read_before_commit_cannot_delete_the_committed_receipt(imported,monkeypatch):
    from app import manuscript_imports as service
    client,engine=imported;draft=upload(client);plan=preview(client,draft);actual=service.owned;interleaved=False
    def interleave(session,identity,**kwargs):
        nonlocal interleaved
        row=actual(session,identity,**kwargs)
        if identity==draft['id'] and not interleaved:
            interleaved=True
            response=commit(client,draft,plan);assert response.status_code==200
        return row
    monkeypatch.setattr(service,'owned',interleave)
    response=client.delete('/api/v1/manuscript-imports/'+draft['id'])
    assert response.status_code==409
    restored=client.get('/api/v1/manuscript-imports/'+draft['id'])
    assert restored.status_code==200 and restored.json()['result']['created']==2


def test_uuid_unique_race_is_a_conflict_not_an_internal_error(imported):
    from sqlalchemy import event
    client,engine=imported;first=upload(client);second=upload(client);plan1=preview(client,first);plan2=preview(client,second)
    request_id=str(uuid4());interleaved=False
    def interleave(conn,cursor,statement,parameters,context,executemany):
        nonlocal interleaved
        if not interleaved and statement.lower().startswith('update manuscriptimport') and request_id in parameters:
            interleaved=True
            response=commit(client,first,plan1,requestId=request_id);assert response.status_code==200
    event.listen(engine,'before_cursor_execute',interleave)
    try:response=commit(client,second,plan2,requestId=request_id)
    finally:event.remove(engine,'before_cursor_execute',interleave)
    assert interleaved and response.status_code==409
    assert response.json()['detail']['code']=='import_request_id_reused'
    with Session(engine) as s:assert len(s.exec(select(Project)).all())==1


def test_recent_import_records_include_completed_receipts_but_not_expired_drafts(imported):
    from app.models import ManuscriptImport,utcnow
    from datetime import timedelta
    client,engine=imported;first=upload(client);plan=preview(client,first);commit(client,first,plan)
    expired=upload(client)
    with Session(engine) as s:row=s.get(ManuscriptImport,expired['id']);row.expires_at=utcnow()-timedelta(seconds=1);s.add(row);s.commit()
    records=client.get('/api/v1/manuscript-imports').json()
    assert any(row['id']==first['id'] and row['status']=='committed' for row in records)
    assert all(row['id']!=expired['id'] for row in records)
