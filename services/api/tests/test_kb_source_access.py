from pathlib import Path
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel,Session,create_engine,select
from fastapi.testclient import TestClient
from app.main import app,api
from app.db import get_session
from app.models import KnowledgeDoc
from app.settings import get_settings
from app.routers import kb

@pytest.fixture
def source_workspace(tmp_path,monkeypatch):
 engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
 SQLModel.metadata.create_all(engine)
 with Session(engine) as session:
  previous=api.dependency_overrides.get(get_session)
  api.dependency_overrides[get_session]=lambda:session
  root=tmp_path/'uploads';root.mkdir();monkeypatch.setattr(kb,'UPLOAD_DIR',root)
  monkeypatch.setattr(kb,'delete_document_index',lambda *_:None)
  try:yield TestClient(app),session,root
  finally:
   if previous is None:api.dependency_overrides.pop(get_session,None)
   else:api.dependency_overrides[get_session]=previous
 engine.dispose()

@pytest.mark.parametrize('method,path',[('GET','/docs/foreign'),('GET','/docs/foreign/text'),('DELETE','/docs/foreign'),('POST','/docs/foreign/analyze'),('GET','/docs/foreign/reports')])
def test_foreign_source_is_not_read_modified_or_deleted(source_workspace,method,path):
 client,s,root=source_workspace
 s.add(KnowledgeDoc(id='foreign',title='private title',doc_type='notes',user_id='other',storage_uri='inline:private text'));s.commit()
 response=client.request(method,'/api/v1/kb'+path)
 assert response.status_code==404,response.text
 assert 'private' not in response.text and s.get(KnowledgeDoc,'foreign')

@pytest.mark.parametrize('kind',['file_uri','plain','outside','sibling_prefix','symlink_outside'])
def test_delete_removes_managed_file_uri_without_deleting_outside_sources(source_workspace,kind):
 client,s,root=source_workspace
 outside=root.parent/'outside.txt';outside.write_text('must stay')
 sibling=root.parent/'uploads-backup';sibling.mkdir();sibling_file=sibling/'secret.txt';sibling_file.write_text('stay')
 source=root/'original source.txt';source.write_text('owned')
 if kind=='file_uri':uri=source.as_uri()
 elif kind=='plain':uri=str(source)
 elif kind=='outside':uri=outside.as_uri()
 elif kind=='sibling_prefix':uri=str(sibling_file)
 else:
  link=root/'linked.txt';link.symlink_to(outside);uri=str(link)
 s.add(KnowledgeDoc(id='own',title='source',doc_type='notes',user_id=get_settings().demo_user_id,storage_uri=uri));s.commit()
 r=client.delete('/api/v1/kb/docs/own');assert r.status_code==200,r.text
 assert s.get(KnowledgeDoc,'own') is None
 assert outside.read_text()=='must stay' and sibling_file.read_text()=='stay'
 assert source.exists()==(kind not in {'file_uri','plain'})

def test_delete_never_follows_symlinked_ancestor_to_another_source(source_workspace):
 client,s,root=source_workspace
 actual=root/'actual';actual.mkdir();target=actual/'other-document.txt';target.write_text('other document must survive')
 link=root/'linked';link.symlink_to(actual,target_is_directory=True)
 s.add(KnowledgeDoc(id='link-source',title='linked import',doc_type='notes',user_id=get_settings().demo_user_id,storage_uri=str(link/'other-document.txt')));s.commit()
 assert client.delete('/api/v1/kb/docs/link-source').status_code==200
 assert target.read_text()=='other document must survive'
