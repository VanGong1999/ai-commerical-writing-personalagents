import asyncio,importlib
import pytest
from sqlmodel import Session,select
from test_kb_ingest_integrity import pipeline,doc_job
from app.models import KnowledgeDoc,Job,UsageEvent


def test_first_source_binding_survives_new_session_and_rejects_replacement(pipeline):
 module,session=pipeline
 from app.kb_work_scope import SourceFence,KbSourceRevoked
 doc,job=doc_job(session,'inline:original')
 SourceFence.capture(session,doc,job)
 identity,work=doc.id,job.id
 with Session(session.get_bind()) as other:
  changed=other.get(KnowledgeDoc,identity);changed.storage_uri='inline:replaced';other.add(changed);other.commit()
 with Session(session.get_bind()) as restarted:
  with pytest.raises(KbSourceRevoked):SourceFence.capture(restarted,restarted.get(KnowledgeDoc,identity),restarted.get(Job,work))


def test_source_binding_never_embeds_large_inline_text(pipeline):
 module,s=pipeline
 from app.kb_work_scope import SourceFence
 doc,job=doc_job(s,'inline:'+'private-body'*100000)
 SourceFence.capture(s,doc,job)
 with Session(s.get_bind()) as other:
  pin=other.get(Job,job.id).payload.get('sourceAdmission')
  assert pin and len(str(pin))<700 and 'private-body' not in str(pin)


@pytest.mark.parametrize('status',['succeeded','running','failed','dead','cancelled'])
def test_old_envelope_cannot_restart_kb_model_job(pipeline,monkeypatch,status):
 module,s=pipeline
 worker=importlib.import_module('main')
 doc,job=doc_job(s,'inline:do not run')
 job.status=status;s.commit();identity=job.id
 monkeypatch.setattr(worker,'engine',s.get_bind());monkeypatch.setattr(worker,'publish_job_event',lambda *a:None)
 calls=[]
 async def reached(*args):calls.append(1)
 monkeypatch.setattr(worker,'handle_kb_ingest',reached)
 asyncio.run(worker.process_one(identity,{}))
 with Session(s.get_bind()) as other:
  assert other.get(Job,identity).status==status
 assert not calls


def test_authorized_ingest_checkpoint_keeps_prequeued_analysis_valid(pipeline):
 module,s=pipeline
 from app.kb_admission import source_pin
 handlers=importlib.import_module('worker_handlers')
 doc,ingest=doc_job(s,'inline:原始上传正文')
 original=source_pin(doc)
 analyze=Job(type='kb.analyze',user_id='test',payload={'docId':doc.id,'sourceAdmission':original})
 s.add(analyze);s.commit();identity,analysis_id=doc.id,analyze.id
 asyncio.run(handlers.handle_kb_ingest(s,ingest))
 with Session(s.get_bind()) as restarted:
  current=restarted.get(KnowledgeDoc,identity)
  assert source_pin(current)!=original
  asyncio.run(handlers.handle_kb_analyze(restarted,restarted.get(Job,analysis_id)))
  assert restarted.get(Job,analysis_id).payload['sourceAdmission']==original
  from app.models import AnalysisReport
  assert restarted.exec(select(AnalysisReport)).first()


from test_kb_upload_forms import uploads

def test_api_pins_source_and_rejects_changed_retry_without_requeue(uploads):
 client,engine,folder=uploads
 doc=client.post('/api/v1/kb/docs?title=pinned',data={'content':'original'}).json()
 with Session(engine) as s:
  job=s.exec(select(Job).where(Job.type=='kb.ingest')).one()
  pin=job.payload['sourceAdmission'];identity=job.id
  source=s.get(KnowledgeDoc,doc['id']);source.storage_uri='inline:replacement';s.add(source)
  job.status='failed';s.add(job);s.commit()
 response=client.post('/api/v1/jobs/'+identity+'/retry')
 assert response.status_code==409,response.text
 with Session(engine) as s:
  job=s.get(Job,identity);assert job.status=='failed' and job.payload['sourceAdmission']==pin


def test_generic_job_creation_never_accepts_client_checkpoint(uploads,monkeypatch):
 client,engine,folder=uploads
 from app.routers import jobs
 monkeypatch.setattr(jobs,'enqueue_job',lambda *a:None);monkeypatch.setattr(jobs,'publish_job_event',lambda *a:None)
 doc=client.post('/api/v1/kb/docs?title=source',data={'content':'original'}).json()
 response=client.post('/api/v1/jobs',json={'type':'kb.analyze','payload':{'docId':doc['id'],'sourceAdmission':{'id':'forged'},'sourceCheckpoint':{'binding':{'id':'forged'}}}})
 assert response.status_code==200,response.text
 payload=response.json()['payload']
 assert payload['sourceAdmission']['id']!='forged' and 'sourceCheckpoint' not in payload


@pytest.mark.parametrize('invalid',[None,[],{},'',3])
def test_generic_kb_job_rejects_invalid_document_identity_before_lookup(uploads,invalid):
 client,engine,folder=uploads
 response=client.post('/api/v1/jobs',json={'type':'kb.analyze','payload':{'docId':invalid}})
 assert response.status_code==422,response.text
 with Session(engine) as session:assert not session.exec(select(Job)).all()
