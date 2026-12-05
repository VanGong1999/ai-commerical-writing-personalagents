import hashlib
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel,Session,create_engine,select
from app.main import app, api
from app.db import get_session
from app.models import KnowledgeDoc,Job
from app.routers import kb

@pytest.fixture
def uploads(monkeypatch,tmp_path):
 engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
 SQLModel.metadata.create_all(engine)
 def session():
  with Session(engine) as s:yield s
 api.dependency_overrides[get_session]=session
 monkeypatch.setattr(kb,'UPLOAD_DIR',tmp_path)
 monkeypatch.setattr(kb,'enqueue_job',lambda *a:None);monkeypatch.setattr(kb,'publish_job_event',lambda *a:None)
 yield TestClient(app),engine,tmp_path
 api.dependency_overrides.pop(get_session,None);engine.dispose()

@pytest.mark.parametrize('encoding',['multipart','urlencoded'])
def test_large_pasted_source_is_lossless_bounded_metadata_and_waits_for_ingest(uploads,encoding):
 client,engine,folder=uploads;text=('中文😀\r\n'*100000)+'末尾唯一标记'
 payload={'files':{'content':(None,text)}} if encoding=='multipart' else {'data':{'content':text}}
 r=client.post('/api/v1/kb/docs?title=长篇粘贴&doc_type=notes',**payload)
 assert r.status_code==200,r.text[:200]
 d=r.json();assert len(r.content)<4096 and d['status']=='parsing'
 assert d['wordCount']==len(text) and d['hash']==hashlib.sha256(text.encode()).hexdigest()
 with Session(engine) as s:
  doc=s.get(KnowledgeDoc,d['id']);assert Path(doc.storage_uri).read_bytes()==text.encode()
  assert len(s.exec(select(Job)).all())==1
 assert client.get('/api/v1/kb/docs/'+d['id']+'/text').json()['text']==text

@pytest.mark.parametrize('kind',['text','file'])
def test_decoded_limit_is_exact_and_overlimit_does_not_save_or_queue(uploads,monkeypatch,kind):
 client,engine,folder=uploads;monkeypatch.setattr(kb,'MAX_UPLOAD_BYTES',512)
 good='中'*170+'ab';assert len(good.encode())==512
 body={'data':{'content':good}} if kind=='text' else {'files':{'file':('draft.txt',good.encode())}}
 assert client.post('/api/v1/kb/docs?title=边界',**body).status_code==200
 with Session(engine) as s:before=len(s.exec(select(Job)).all())
 files=set(folder.iterdir());bad=good+'x'
 body={'data':{'content':bad}} if kind=='text' else {'files':{'file':('draft.txt',bad.encode())}}
 r=client.post('/api/v1/kb/docs?title=超限',**body);assert r.status_code==413,r.text
 assert set(folder.iterdir())==files
 with Session(engine) as s:assert len(s.exec(select(Job)).all())==before

@pytest.mark.parametrize('body',[{}, {'data':{'content':' \r\n'}}, {'files':{'file':('empty.txt',b'')}},
 {'files':[('content',(None,'one')),('content',(None,'two'))]},
 {'files':{'file':('a.txt',b'file'),'content':(None,'text')}}])
def test_empty_or_ambiguous_source_creates_nothing(uploads,body):
 client,engine,folder=uploads;r=client.post('/api/v1/kb/docs?title=无效',**body)
 assert r.status_code==422,r.text
 assert not list(folder.iterdir())
 with Session(engine) as s:assert not s.exec(select(KnowledgeDoc)).all() and not s.exec(select(Job)).all()

def test_invalid_doc_type_does_not_leave_a_file(uploads):
 client,engine,folder=uploads;r=client.post('/api/v1/kb/docs?title=无效&doc_type=bad',files={'file':('a.txt',b'content')})
 assert r.status_code==400 and not list(folder.iterdir())

def test_commit_failure_removes_only_its_new_source(uploads,monkeypatch):
 client,engine,folder=uploads
 existing=folder/'existing.txt';existing.write_bytes(b'keep')
 def fail(self):raise RuntimeError('database commit unavailable')
 monkeypatch.setattr(Session,'commit',fail)
 with pytest.raises(RuntimeError,match='database commit unavailable'):
  client.post('/api/v1/kb/docs?title=rollback',data={'content':'new source'})
 assert list(folder.iterdir())==[existing] and existing.read_bytes()==b'keep'
 with Session(engine) as s:
  assert not s.exec(select(KnowledgeDoc)).all() and not s.exec(select(Job)).all()

def test_queue_hint_failure_keeps_saved_source_and_durable_job(uploads,monkeypatch):
 client,engine,folder=uploads
 def fail(*args):raise ConnectionError('queue unavailable')
 monkeypatch.setattr(kb,'enqueue_job',fail)
 r=client.post('/api/v1/kb/docs?title=durable',data={'content':'must survive'})
 assert r.status_code==200,r.text
 with Session(engine) as s:
  doc=s.get(KnowledgeDoc,r.json()['id'])
  assert Path(doc.storage_uri).read_bytes()==b'must survive'
  assert s.exec(select(Job)).one().status=='queued'

def test_chunked_upload_without_content_length_is_bounded(uploads,monkeypatch):
 client,engine,folder=uploads;monkeypatch.setattr(kb,'MAX_UPLOAD_BYTES',512)
 def body():
  for _ in range(70):yield b'x'*1024
 r=client.post('/api/v1/kb/docs?title=chunked',content=body(),headers={'Content-Type':'application/x-www-form-urlencoded'})
 assert r.status_code==413,r.text
 assert not list(folder.iterdir())

def test_unsupported_extension_does_not_write(uploads):
 client,engine,folder=uploads
 r=client.post('/api/v1/kb/docs?title=legacy',files={'file':('legacy.doc',b'old binary')})
 assert r.status_code==422 and not list(folder.iterdir())
