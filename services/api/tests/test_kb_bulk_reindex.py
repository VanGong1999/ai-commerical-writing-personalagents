import asyncio,importlib,json
import pytest
from sqlmodel import Session,select
from app.models import KnowledgeDoc,Job
from test_kb_ingest_integrity import pipeline,doc_job


@pytest.fixture(autouse=True)
def index_environment(pipeline,monkeypatch):
 from app import db
 module,s=pipeline
 monkeypatch.setattr(db,'engine',s.get_bind())
 monkeypatch.setattr(importlib.import_module('kb_reindex'),'publish_job_event',lambda *a:None)


def make_bulk(session):
 job=Job(type='kb.reindex_all',user_id='test');session.add(job);session.commit();return job


def test_bulk_never_reads_or_indexes_another_owner(pipeline,monkeypatch):
 module,s=pipeline;own,_=doc_job(s,'inline:owned source')
 foreign=KnowledgeDoc(title='foreign private',doc_type='notes',user_id='other',storage_uri='inline:secret');s.add(foreign);s.commit()
 job=make_bulk(s);handler=importlib.import_module('worker_handlers');retrieval=importlib.import_module('kb_retrieval');seen=[]
 read=module._extract_text_from_storage
 def observe(doc):
  assert doc.user_id=='test','bulk tried to read foreign source';return read(doc)
 monkeypatch.setattr(module,'_extract_text_from_storage',observe)
 real=retrieval.index_document
 def indexed(identity,*a,**kw):seen.append(identity);return real(identity,*a,**kw)
 monkeypatch.setattr(retrieval,'index_document',indexed)
 asyncio.run(handler.handle_kb_reindex_all(s,job))
 assert seen==[own.id]
 assert json.loads(job.result_ref)['total']==1


def test_partial_index_failures_make_parent_fail_with_summary(pipeline,monkeypatch):
 module,s=pipeline;doc,_=doc_job(s,'inline:owned')
 job=make_bulk(s);handler=importlib.import_module('worker_handlers');retrieval=importlib.import_module('kb_retrieval')
 def fail(*a,**kw):raise OSError('index unavailable')
 monkeypatch.setattr(retrieval,'index_document',fail)
 with pytest.raises(RuntimeError):asyncio.run(handler.handle_kb_reindex_all(s,job))
 assert json.loads(job.result_ref)['failed']==1


def test_bulk_retry_rebuilds_when_source_binding_is_missing(pipeline):
 module,s=pipeline;doc,_=doc_job(s,'inline:valid source binding rebuild')
 job=make_bulk(s);handler=importlib.import_module('worker_handlers')
 asyncio.run(handler.handle_kb_reindex_all(s,job))
 with s.get_bind().begin() as conn:
  conn.exec_driver_sql('DELETE FROM kb_index_bindings WHERE doc_id=?',(doc.id,))
 asyncio.run(handler.handle_kb_reindex_all(s,job))
 assert json.loads(job.result_ref)['cached']==0
 with s.get_bind().connect() as conn:
  assert conn.exec_driver_sql('SELECT 1 FROM kb_index_bindings WHERE doc_id=?',(doc.id,)).first()


def test_db_cancel_after_first_source_stops_remaining_work(pipeline,monkeypatch):
 module,s=pipeline;first,_=doc_job(s,'inline:first');second,_=doc_job(s,'inline:second')
 job=make_bulk(s);identity=job.id;handler=importlib.import_module('worker_handlers');retrieval=importlib.import_module('kb_retrieval');seen=[]
 real=retrieval.index_document
 def cancel(docid,*a,**kw):
  result=real(docid,*a,**kw)
  seen.append(docid)
  with Session(s.get_bind()) as other:
   work=other.get(Job,identity);work.status='cancelled';other.add(work);other.commit()
  return result
 monkeypatch.setattr(retrieval,'index_document',cancel)
 with pytest.raises(handler.JobCancelledError):asyncio.run(handler.handle_kb_reindex_all(s,job))
 assert len(seen)==1


def test_retry_reuses_valid_receipt_and_keeps_original_source_set(pipeline,monkeypatch):
 module,s=pipeline
 from app.kb_bulk import snapshot_sources
 from app.models import KbJobSource
 good,_=doc_job(s,'inline:good');bad,_=doc_job(s,'inline:bad')
 job=make_bulk(s);snapshot_sources(s,job);s.commit();handler=importlib.import_module('worker_handlers');retrieval=importlib.import_module('kb_retrieval');real=retrieval.index_document
 def fail_one(identity,*a,**kw):
  if identity==bad.id:raise OSError('bad index')
  return real(identity,*a,**kw)
 monkeypatch.setattr(retrieval,'index_document',fail_one)
 with pytest.raises(RuntimeError):asyncio.run(handler.handle_kb_reindex_all(s,job))
 new,_=doc_job(s,'inline:new source after snapshot')
 calls=[]
 def retry(identity,*a,**kw):calls.append(identity);return real(identity,*a,**kw)
 monkeypatch.setattr(retrieval,'index_document',retry)
 asyncio.run(handler.handle_kb_reindex_all(s,job))
 assert calls==[bad.id]
 summary=json.loads(job.result_ref);assert summary['total']==2 and summary['cached']==1 and summary['reindexed']==2
 assert s.get(KbJobSource,(job.id,new.id)) is None


def test_physical_change_before_index_receipt_rolls_back_index_and_receipt(pipeline,tmp_path,monkeypatch):
 import hashlib
 module,s=pipeline;path=tmp_path/'source.txt';path.write_text('new admitted text')
 doc,_=doc_job(s,str(path));doc.hash=hashlib.sha256(path.read_bytes()).hexdigest();s.commit()
 job=make_bulk(s);handler=importlib.import_module('worker_handlers');retrieval=importlib.import_module('kb_retrieval');real=retrieval.index_document
 real(doc.id,doc.title,'keep old index')
 def late(identity,*a,**kw):
  callback=kw['on_indexed']
  def changed(conn):path.write_text('changed source!!');callback(conn)
  return real(identity,*a,**{**kw,'on_indexed':changed})
 monkeypatch.setattr(retrieval,'index_document',late)
 with pytest.raises(RuntimeError):asyncio.run(handler.handle_kb_reindex_all(s,job))
 from app.models import KbJobSource
 s.expire_all();row=s.get(KbJobSource,(job.id,doc.id));assert row.outcome=='revoked' and row.receipt is None
 with s.get_bind().connect() as conn:assert 'keep old index' in ''.join(conn.exec_driver_sql('SELECT raw FROM kb_fts WHERE doc_id=?',(doc.id,)).scalars())


def test_old_attempt_cannot_finalize_or_write_after_new_claim(pipeline,monkeypatch):
 module,s=pipeline;doc,job=doc_job(s,'inline:original')
 from app.kb_work_scope import SourceFence,KbSourceRevoked
 scope=SourceFence.capture(s,doc,job);identity=job.id
 worker=importlib.import_module('main');monkeypatch.setattr(worker,'publish_job_event',lambda *a:None)
 with Session(s.get_bind()) as other:
  newer=other.get(Job,identity);newer.attempts=1;newer.status='running';other.add(newer);other.commit()
 with pytest.raises(KbSourceRevoked):scope.guard()
 s.rollback();worker.mark_job(s,s.get(Job,identity),'succeeded',expected_attempt=0)
 with Session(s.get_bind()) as other:assert other.get(Job,identity).status=='running'


def test_db_cancel_is_not_overwritten_by_success_finalizer(pipeline,monkeypatch):
 module,s=pipeline;doc,job=doc_job(s,'inline:cancel')
 worker=importlib.import_module('main');monkeypatch.setattr(worker,'publish_job_event',lambda *a:None)
 identity=job.id;job.status='running';s.commit()
 with Session(s.get_bind()) as other:
  canceled=other.get(Job,identity);canceled.status='cancelled';other.add(canceled);other.commit()
 worker.mark_job(s,job,'succeeded',expected_attempt=0)
 assert job.status=='cancelled'


def test_reset_attempt_count_does_not_restore_old_worker_authority(pipeline,monkeypatch):
 module,s=pipeline;doc,job=doc_job(s,'inline:aba')
 job.status='running';job.attempts=1;job.payload={**job.payload,'kbExecutionId':'old-execution'};s.commit();identity=job.id
 from app.kb_work_scope import SourceFence,KbSourceRevoked
 scope=SourceFence.capture(s,doc,job)
 with Session(s.get_bind()) as other:
  new=other.get(Job,identity);new.status='running';new.attempts=1;new.payload={**new.payload,'kbExecutionId':'new-execution'};other.add(new);other.commit()
 with pytest.raises(KbSourceRevoked):scope.guard()
 worker=importlib.import_module('main');monkeypatch.setattr(worker,'publish_job_event',lambda *a:None)
 s.rollback();worker.mark_job(s,s.get(Job,identity),'succeeded',expected_attempt=1,expected_execution='old-execution')
 with Session(s.get_bind()) as other:assert other.get(Job,identity).status=='running'


def test_missing_source_records_never_turn_into_empty_success(pipeline):
 module,s=pipeline;doc,_=doc_job(s,'inline:source')
 from app.kb_bulk import snapshot_sources
 from app.models import KbJobSource
 job=make_bulk(s);snapshot_sources(s,job);s.commit();s.delete(s.get(KbJobSource,(job.id,doc.id)));s.commit()
 handler=importlib.import_module('worker_handlers')
 with pytest.raises(handler.JobCancelledError):asyncio.run(handler.handle_kb_reindex_all(s,job))


from test_kb_upload_forms import uploads

def test_api_bulk_snapshot_and_source_view_are_owner_scoped(uploads):
 client,engine,folder=uploads
 own=client.post('/api/v1/kb/docs?title=owned',data={'content':'owned'}).json()
 with Session(engine) as s:
  s.add(KnowledgeDoc(id='foreign',title='private foreign title',doc_type='notes',user_id='other',storage_uri='inline:secret'));s.commit()
 response=client.post('/api/v1/kb/reindex');assert response.status_code==200,response.text
 identity=response.json()['jobId'];result=client.get('/api/v1/jobs/'+identity+'/kb-sources').json()
 assert result['total']==1 and result['sources'][0]['docId']==own['id'] and 'foreign' not in str(result)
 with Session(engine) as s:
  job=s.get(Job,identity);assert len(str(job.payload))<150;job.user_id='other';s.add(job);s.commit()
 assert client.get('/api/v1/jobs/'+identity+'/kb-sources').status_code==404


def test_legacy_snapshot_lost_execution_cannot_admit_new_sources(pipeline):
 module,s=pipeline;doc,_=doc_job(s,'inline:scope')
 job=make_bulk(s);job.status='running';job.attempts=1;job.payload={'kbExecutionId':'old'};s.commit();identity=job.id
 from app.kb_bulk import ensure_snapshot
 from app.kb_work_scope import KbSourceRevoked
 with Session(s.get_bind()) as other:
  newer=other.get(Job,identity);newer.payload={'kbExecutionId':'new'};other.add(newer);other.commit()
 with pytest.raises(KbSourceRevoked):ensure_snapshot(s,job)


def test_transferred_inline_source_is_filtered_in_sql_before_load(pipeline):
 module,s=pipeline;doc,_=doc_job(s,'inline:old-authorized')
 from app.kb_bulk import snapshot_sources
 job=make_bulk(s);snapshot_sources(s,job);s.commit();identity=doc.id
 with Session(s.get_bind()) as other:
  changed=other.get(KnowledgeDoc,identity);changed.user_id='other';changed.storage_uri='inline:new-private';other.add(changed);other.commit()
 from sqlalchemy import event
 statements=[]
 def capture(conn,cursor,statement,parameters,context,executemany):
  if 'FROM knowledgedoc' in statement:statements.append(statement)
 event.listen(s.get_bind(),'before_cursor_execute',capture)
 try:
  with pytest.raises(RuntimeError):asyncio.run(importlib.import_module('worker_handlers').handle_kb_reindex_all(s,job))
 finally:event.remove(s.get_bind(),'before_cursor_execute',capture)
 assert statements and all('knowledgedoc.user_id' in text.split('WHERE',1)[-1] for text in statements)


def test_retry_rebuilds_receipt_when_exact_segment_positions_are_missing(pipeline):
 module,s=pipeline
 doc,_=doc_job(s,'inline:定位来源正文')
 job=make_bulk(s);handler=importlib.import_module('worker_handlers')
 asyncio.run(handler.handle_kb_reindex_all(s,job))
 s.connection().exec_driver_sql('DELETE FROM kb_segment_positions WHERE doc_id=?',(doc.id,));s.commit()
 asyncio.run(handler.handle_kb_reindex_all(s,job))
 assert json.loads(job.result_ref)['cached']==0
 assert s.connection().exec_driver_sql('SELECT source_offset FROM kb_segment_positions WHERE doc_id=?',(doc.id,)).first() is not None


def test_expired_bulk_execution_cannot_update_checkpoint(pipeline):
 from datetime import timedelta
 from sqlalchemy import update
 from app.models import JobWorkerLease,utcnow
 from app.job_worker_lease import claim
 from app.kb_bulk import snapshot_sources
 import kb_reindex
 module,s=pipeline;doc,_=doc_job(s,'inline:source')
 job=make_bulk(s);snapshot_sources(s,job);job.result_ref='prior checkpoint';s.add(job);s.commit()
 scope=claim(s,job.id)
 s.execute(update(JobWorkerLease).where(JobWorkerLease.job_id==job.id).values(lease_until=utcnow()-timedelta(seconds=1)));s.commit()
 assert not kb_reindex.active(s,job.id,job.user_id,scope.attempt,scope.execution_id)
 kb_reindex._summary(s,job.id,job.user_id,scope.attempt,scope.execution_id,0)
 s.refresh(job);assert job.result_ref=='prior checkpoint'
