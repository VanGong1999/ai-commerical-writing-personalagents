"""Offline lifecycle regressions; real provider acceptance is recorded separately."""
import asyncio
import importlib
from datetime import timedelta

import pytest
from sqlmodel import Session
from app.models import Job, KnowledgeDoc, utcnow
from test_kb_ingest_integrity import pipeline, doc_job


@pytest.fixture
def worker(pipeline, monkeypatch):
    _, session = pipeline
    module = importlib.import_module('main')
    monkeypatch.setattr(module, 'engine', session.get_bind())
    monkeypatch.setattr(module, 'publish_job_event', lambda *_: None)
    monkeypatch.setattr(module, 'is_cancelled', lambda _: False)
    return module, session


def test_new_worker_recovery_cannot_fail_another_live_execution(worker):
    module, session = worker
    doc, job = doc_job(session, 'inline:source')
    assert module._claim_kb_job(session, job.id)
    module.recover_orphaned_jobs(session)
    session.refresh(job)
    assert job.status == 'running'


def test_legacy_running_without_proof_is_not_presumed_dead(worker):
    module, session = worker
    job = Job(type='kb.analyze', user_id='test', status='running', started_at=utcnow()-timedelta(days=1))
    session.add(job); session.commit()
    module.recover_orphaned_jobs(session)
    session.refresh(job)
    assert job.status == 'running'


def test_stale_maintenance_envelope_does_not_restart_terminal_job(worker):
    module, session = worker
    job = Job(type='maintenance.noop', user_id='test')
    session.add(job); session.commit(); identity=job.id
    asyncio.run(module.process_one(identity, {}))
    asyncio.run(module.process_one(identity, {}))
    session.refresh(job)
    assert job.status == 'succeeded' and job.attempts == 1


def test_expired_execution_cannot_renew_or_finish(worker):
    from app.job_worker_lease import claim, renew, finish, recover_expired
    module, session = worker
    job = Job(type='maintenance.noop', user_id='test')
    session.add(job); session.commit()
    now = utcnow(); scope = claim(session, job.id, now=now, ttl_s=5)
    assert not renew(session.get_bind(), scope, now=now+timedelta(seconds=6))
    assert recover_expired(session.get_bind(), now=now+timedelta(seconds=6)) == [job.id]
    assert not finish(session, scope, 'succeeded')
    session.refresh(job); assert job.status == 'failed'


def test_renewal_wins_against_expired_snapshot_recovery(worker):
    from sqlalchemy import event
    from app.job_worker_lease import claim, renew, recover_expired
    module, session = worker
    job = Job(type='maintenance.noop', user_id='test')
    session.add(job); session.commit(); now=utcnow()
    scope=claim(session,job.id,now=now,ttl_s=5)
    bind=session.get_bind(); raced=[]
    def before_update(conn,cursor,statement,parameters,context,executemany):
        if statement.startswith('UPDATE job SET') and not raced:
            raced.append(True)
            assert renew(bind,scope,now=now+timedelta(seconds=4),ttl_s=30)
    event.listen(bind,'before_cursor_execute',before_update)
    try: assert recover_expired(bind,now=now+timedelta(seconds=6)) == []
    finally:event.remove(bind,'before_cursor_execute',before_update)
    session.refresh(job); assert raced and job.status=='running'


def test_new_execution_with_reset_attempts_rejects_old_finish(worker):
    from sqlalchemy import update
    from app.job_worker_lease import claim, finish
    module,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    old=claim(session,job.id)
    session.execute(update(Job).where(Job.id==job.id).values(status='queued',attempts=0));session.commit()
    new=claim(session,job.id)
    assert old.attempt==new.attempt and old.execution_id!=new.execution_id
    assert not finish(session,old,'succeeded')
    session.refresh(job);assert job.status=='running'


def test_session_write_guard_rejects_expired_domain_write(worker):
    from sqlalchemy import update
    from app.models import JobWorkerLease, AppSetting
    from app.job_worker_lease import claim,guarded_session,WorkerLeaseLost
    module,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    scope=claim(session,job.id)
    with Session(session.get_bind()) as other:
        other.execute(update(JobWorkerLease).where(JobWorkerLease.job_id==job.id).values(lease_until=utcnow()-timedelta(seconds=1)));other.commit()
    with guarded_session(session,scope),pytest.raises(WorkerLeaseLost):
        session.add(AppSetting(key='late-write',value_json={}));session.commit()
    session.rollback();assert session.get(AppSetting,'late-write') is None


def test_reaper_restores_only_valid_same_owner_source(worker):
    from app.kb_admission import source_pin
    from app.job_worker_lease import claim,recover_expired
    module,session=worker
    doc,job=doc_job(session,'inline:original');job.type='kb.analyze';doc.status='analyzing'
    job.payload={**job.payload,'sourceAdmission':source_pin(doc)};session.add(doc);session.add(job);session.commit()
    now=utcnow();claim(session,job.id,now=now,ttl_s=5)
    recover_expired(session.get_bind(),now=now+timedelta(seconds=6))
    session.refresh(doc);assert doc.status=='ready'


def test_expired_kb_status_cleanup_cannot_write_before_reaper(worker):
    from sqlalchemy import update
    from app.models import JobWorkerLease
    from app.job_worker_lease import claim
    module,session=worker
    doc,job=doc_job(session,'inline:original');doc.status='analyzing';session.add(doc);session.commit()
    scope=claim(session,job.id)
    with Session(session.get_bind()) as other:
        other.execute(update(JobWorkerLease).where(JobWorkerLease.job_id==job.id).values(lease_until=utcnow()-timedelta(seconds=1)));other.commit()
    handler=importlib.import_module('worker_handlers')
    handler._kb_status(session,doc.id,doc.user_id,(doc.storage_uri,doc.hash),'ready',job_id=job.id,attempt=scope.attempt,execution_id=scope.execution_id)
    session.refresh(doc);assert doc.status=='analyzing'


def test_failure_attempt_limit_is_not_exhausted_one_attempt_early(worker,monkeypatch):
    module,session=worker
    job=Job(type='crawler.run',user_id='test',max_attempts=2);session.add(job);session.commit()
    async def fail(*_):raise ValueError('fault injection')
    monkeypatch.setattr(module,'handle_crawler_run',fail)
    asyncio.run(module.process_one(job.id,{}))
    session.refresh(job);assert job.status=='failed' and job.attempts==1


def test_queued_database_fallback_selects_only_due_python_work(worker):
    module,session=worker
    future=Job(type='maintenance.noop',user_id='test',scheduled_at=utcnow()+timedelta(days=1))
    agent=Job(type='agent.run',user_id='test',priority=99)
    due=Job(type='maintenance.noop',user_id='test')
    session.add_all([future,agent,due]);session.commit()
    assert module.next_queued_worker_job(session)['jobId']==due.id


def test_claim_rejects_early_scheduled_envelope(worker):
    from app.job_worker_lease import claim
    module,session=worker
    job=Job(type='maintenance.noop',user_id='test',scheduled_at=utcnow()+timedelta(days=1))
    session.add(job);session.commit()
    assert claim(session,job.id) is None
    session.refresh(job);assert job.status=='queued'


def test_cancel_api_cannot_stop_another_owner_or_rewrite_success(worker):
    from app.db import get_session
    from fastapi import FastAPI
    from app.routers import jobs
    app=FastAPI();app.include_router(jobs.router,prefix="/api/v1")
    from app.settings import get_settings
    from starlette.testclient import TestClient
    _,session=worker
    foreign=Job(type='maintenance.noop',user_id='other',status='running')
    done=Job(type='maintenance.noop',user_id=jobs._demo_user(),status='succeeded')
    session.add_all([foreign,done]);session.commit()
    app.dependency_overrides[get_session]=lambda:session
    try:
        client=TestClient(app)
        assert client.post(f'/api/v1/jobs/{foreign.id}/cancel').status_code==404
        assert client.post(f'/api/v1/jobs/{done.id}/cancel').status_code==409
    finally:app.dependency_overrides.pop(get_session,None)
    session.refresh(foreign);session.refresh(done)
    assert foreign.status=='running' and done.status=='succeeded'


def test_heartbeat_survives_synchronous_handler_wait(worker):
    import time
    from app.models import JobWorkerLease
    from app.job_worker_lease import claim, LeaseKeeper, guard
    _,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    scope=claim(session,job.id,ttl_s=1)
    with LeaseKeeper(session.get_bind(),scope,ttl_s=1):
        time.sleep(1.6)  # deliberately block the caller, beyond the initial TTL
        with Session(session.get_bind()) as current:
            guard(current.connection(),scope)
            lease=current.get(JobWorkerLease,job.id)
            assert lease.heartbeat_at.replace(tzinfo=None)>job.started_at.replace(tzinfo=None)


def test_expired_ingest_recovers_real_parsing_document_state(worker):
    from app.kb_admission import source_pin
    from app.job_worker_lease import claim,recover_expired
    _,session=worker
    doc,job=doc_job(session,'inline:original');doc.status='parsing'
    job.payload={**job.payload,'sourceAdmission':source_pin(doc)};session.add_all([doc,job]);session.commit()
    now=utcnow();claim(session,job.id,now=now,ttl_s=5)
    recover_expired(session.get_bind(),now=now+timedelta(seconds=6))
    session.refresh(doc);assert doc.status=='failed'


@pytest.mark.parametrize('operation',['renew','guard','finish'])
def test_lock_wait_cannot_revive_expired_execution(worker,operation):
    import threading,time
    from app.job_worker_lease import claim,renew,guard,finish,WorkerLeaseLost
    _,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    bind=session.get_bind();scope=claim(session,job.id,ttl_s=1)
    outcomes=[]
    with bind.connect() as blocker:
        blocker.exec_driver_sql('BEGIN IMMEDIATE')
        def delayed():
            with Session(bind) as contender:
                try:
                    if operation=='renew':outcomes.append(renew(bind,scope,ttl_s=10))
                    elif operation=='finish':outcomes.append(finish(contender,scope,'succeeded'))
                    else:guard(contender.connection(),scope,write=True);outcomes.append(True)
                except WorkerLeaseLost:outcomes.append(False)
        thread=threading.Thread(target=delayed);thread.start()
        time.sleep(1.4);blocker.rollback()
        thread.join(timeout=10)
    assert not thread.is_alive() and outcomes==[False]


def test_failed_finish_cas_rolls_back_domain_flush(worker):
    from sqlalchemy import event,update
    from app.models import JobWorkerLease,AppSetting
    from app.job_worker_lease import claim,finish,guarded_session
    _,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    scope=claim(session,job.id)
    def expire_after_flush(active,*_):
        active.connection().execute(update(JobWorkerLease).where(JobWorkerLease.job_id==scope.job_id)
            .values(lease_until=utcnow()-timedelta(seconds=1)))
    event.listen(session,'after_flush',expire_after_flush)
    try:
        with guarded_session(session,scope):
            session.add(AppSetting(key='rolled-back-domain',value_json={}))
            assert not finish(session,scope,'succeeded')
    finally:event.remove(session,'after_flush',expire_after_flush)
    with Session(session.get_bind()) as current:assert current.get(AppSetting,'rolled-back-domain') is None


def test_old_status_callback_cannot_finish_new_python_execution(worker):
    from fastapi import FastAPI
    from app.db import get_session
    from app.routers import jobs
    from app.job_worker_lease import claim
    from starlette.testclient import TestClient
    _,session=worker
    job=Job(type='maintenance.noop',user_id=jobs._demo_user());session.add(job);session.commit()
    claim(session,job.id)
    app=FastAPI();app.include_router(jobs.router,prefix='/api/v1');app.dependency_overrides[get_session]=lambda:session
    response=TestClient(app).patch('/api/v1/jobs/'+job.id+'/status',json={'status':'succeeded'})
    assert response.status_code==409
    session.refresh(job);assert job.status=='running'


def test_one_dispatch_failure_does_not_stop_worker_loop(worker,monkeypatch):
    module,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    real=module.process_one;calls=[]
    async def interrupted(identity,envelope):
        calls.append(identity)
        if len(calls)==1:raise OSError('transient dispatch fault')
        await real(identity,envelope)
        raise asyncio.CancelledError()
    monkeypatch.setattr(module,'init_db',lambda:None)
    monkeypatch.setattr(module,'claim_job',lambda **_:None)
    monkeypatch.setattr(module,'process_one',interrupted)
    with pytest.raises(asyncio.CancelledError):asyncio.run(module.main_loop())
    session.refresh(job);assert len(calls)==2 and job.status=='succeeded'


def test_reaper_handles_sqlite_millisecond_timestamp_roundtrip(worker):
    from app.job_worker_lease import claim,recover_expired
    _,session=worker
    job=Job(type='maintenance.noop',user_id='test');session.add(job);session.commit()
    claim(session,job.id)
    # Production SQLite strftime stores milliseconds; ORM binds datetimes with
    # six decimal places. Liveness cannot depend on textual timestamp equality.
    session.connection().exec_driver_sql("UPDATE jobworkerlease SET lease_until=strftime('%Y-%m-%d %H:%M:%f','now','-1 second') WHERE job_id=?",(job.id,));session.commit()
    assert recover_expired(session.get_bind())==[job.id]


def test_execution_identity_does_not_adopt_transferred_job_owner(worker):
    from sqlalchemy import update
    from app.job_worker_lease import claim,renew,guard,finish,WorkerLeaseLost
    _,session=worker
    job=Job(type='maintenance.noop',user_id='original');session.add(job);session.commit()
    scope=claim(session,job.id)
    session.execute(update(Job).where(Job.id==job.id).values(user_id='new-owner'));session.commit()
    assert not renew(session.get_bind(),scope)
    with pytest.raises(WorkerLeaseLost):guard(session.connection(),scope,write=True)
    session.rollback();assert not finish(session,scope,'succeeded')
    session.refresh(job);assert job.status=='running' and job.user_id=='new-owner'


def test_kb_status_cannot_follow_transferred_job_owner(worker):
    from sqlalchemy import update
    from app.job_worker_lease import claim
    _,session=worker
    doc,job=doc_job(session,'inline:original');doc.status='analyzing';session.add(doc);session.commit()
    scope=claim(session,job.id)
    session.execute(update(Job).where(Job.id==job.id).values(user_id='new-owner'));session.commit()
    importlib.import_module('worker_handlers')._kb_status(session,doc.id,doc.user_id,(doc.storage_uri,doc.hash),'ready',
        job_id=job.id,attempt=scope.attempt,execution_id=scope.execution_id)
    session.refresh(doc);assert doc.status=='analyzing'
