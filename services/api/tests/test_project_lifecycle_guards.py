"""Trashed resources cannot be changed by alternate worker/tool entrypoints."""
import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import Artifact, Job, Project, utcnow
from app.routers import jobs
from app.schemas import CreateJobIn


@pytest.fixture
def store():
    engine = create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project = Project(id='p', user_id='u', title='Project', format='manju', stage='S0_SETUP')
        artifact = Artifact(id='a', project_id='p', type='manuscript', title='Draft', body_markdown='Original')
        session.add_all([project, artifact])
        session.commit()
        yield session, project, artifact
    engine.dispose()


def test_create_job_rejects_trashed_project_before_queue_side_effects(store, monkeypatch):
    session, project, _ = store
    project.deleted_at = utcnow()
    session.add(project)
    session.commit()
    monkeypatch.setattr(jobs, 'enqueue_job', lambda *args: pytest.fail('trashed project reached queue'))
    with pytest.raises(HTTPException) as error:
        jobs.create_job(CreateJobIn(type='crawl.hotspots', project_id='p'), session)
    assert error.value.status_code == 409
    assert error.value.detail['code'] == 'project_trashed'
    assert list(session.exec(select(Job))) == []


@pytest.mark.parametrize('target', ['project', 'artifact'])
def test_ontology_action_cannot_update_trashed_content(store, target):
    from app.ontology.runtime import execute_action
    session, project, artifact = store
    from app.ontology.runtime import sync_artifact_to_object
    obj = sync_artifact_to_object(session, artifact=artifact, via_action=True)
    session.commit()
    rid = obj.rid
    row = project if target == 'project' else artifact
    row.deleted_at = utcnow()
    session.add(row)
    session.commit()
    with pytest.raises(HTTPException) as error:
        execute_action(session, action_api_name='AdoptObject', project_id='p',
                       parameters={'rid': rid})
    assert error.value.status_code == 409
    session.refresh(artifact)
    assert artifact.body_markdown == 'Original'
    assert artifact.status == 'draft'


def test_project_guard_reads_fresh_tombstone_even_if_session_cached_live_project(store):
    from sqlalchemy import update
    session, project, _ = store
    session.execute(update(Project).where(Project.id == project.id).values(deleted_at=utcnow())
                    .execution_options(synchronize_session=False))
    assert project.deleted_at is None
    from app.project_lifecycle import guard_project_write
    with pytest.raises(HTTPException) as error:
        guard_project_write(session, project.id)
    assert error.value.detail['code'] == 'project_trashed'


def test_live_ontology_adoption_remains_available(store):
    from app.ontology.runtime import execute_action, sync_artifact_to_object
    session, _, artifact = store
    obj = sync_artifact_to_object(session, artifact=artifact, via_action=True)
    session.commit()
    result = execute_action(session, action_api_name='AdoptObject', project_id='p', parameters={'rid': obj.rid})
    assert result['ok']
    session.refresh(artifact)
    assert artifact.status == 'adopted'


@pytest.mark.parametrize('kind', ['job', 'run'])
def test_legacy_worker_status_cannot_resurrect_trashed_project(store, kind):
    from app.models import AgentRun
    session, project, _ = store
    job = Job(type='agent.run', user_id='u', project_id=project.id, status='cancelled')
    run = AgentRun(agent_id='topic.market_brief', project_id=project.id, status='cancelled')
    project.deleted_at = utcnow()
    session.add_all([job, run, project])
    session.commit()
    callback, row = (jobs.patch_job_status, job) if kind == 'job' else (jobs.patch_run_status, run)
    with pytest.raises(HTTPException) as error:
        callback(row.id, {'status': 'running'}, session)
    assert error.value.detail['code'] == 'project_trashed'
    session.refresh(row)
    assert row.status == 'cancelled'


def test_existing_sqlite_rows_gain_nullable_trash_columns(tmp_path, monkeypatch):
    from app import db
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Project(id='old', user_id='u', title='Existing', format='manju', stage='S0'))
        session.commit()
    with engine.begin() as connection:
        connection.exec_driver_sql('ALTER TABLE project DROP COLUMN deleted_at')
        connection.exec_driver_sql('ALTER TABLE artifact DROP COLUMN deleted_at')
    monkeypatch.setattr(db, 'engine', engine)
    db._migrate_sqlite_columns()
    with Session(engine) as session:
        project = session.get(Project, 'old')
        assert project.title == 'Existing' and project.deleted_at is None
    db._migrate_sqlite_columns()  # Repeated startup remains safe.
    engine.dispose()


@pytest.mark.parametrize('target', ['project', 'artifact'])
@pytest.mark.parametrize('operation', ['translation', 'rollback'])
def test_translation_and_rollback_respect_trash_before_any_provider_or_version_change(store, monkeypatch, target, operation):
    import asyncio
    from app.models import ArtifactVersion
    from app.routers import assistant, export
    session, project, artifact = store
    snap = ArtifactVersion(artifact_id=artifact.id, version=1, status='draft', title='Old', body_markdown='Older text')
    row = project if target == 'project' else artifact
    row.deleted_at = utcnow()
    session.add_all([row, snap])
    session.commit()

    async def forbidden(*args, **kwargs):
        pytest.fail('trashed content reached translation provider')
    monkeypatch.setattr(export, 'chat_completion', forbidden)
    with pytest.raises(HTTPException) as error:
        if operation == 'translation':
            asyncio.run(export.translate_artifact('p', 'a', export.TranslateArtifactIn(), session))
        else:
            assistant.artifact_rollback('p', 'a', snap.id, {'expectedVersion': 1}, session)
    assert error.value.status_code == 409
    assert error.value.detail['code'] == f'{target}_trashed'
    session.refresh(artifact)
    assert artifact.version == 1 and artifact.body_markdown == 'Original'


@pytest.mark.parametrize('operation', ['delete', 'freeze'])
def test_direct_memory_mutations_preserve_trashed_project_files(store, operation):
    from app.models import MemoryFile
    from app.routers import misc
    session, project, _ = store
    memory = MemoryFile(path='/memories/projects/p/bible/world.md', project_id='p', user_id='u', content='World')
    project.deleted_at = utcnow()
    session.add_all([project, memory])
    session.commit()
    with pytest.raises(HTTPException) as error:
        if operation == 'delete':
            misc.delete_memory(memory.path, session, x_user_role='admin', expected_hash=None)
        else:
            misc.freeze_memory(memory.path, session)
    assert error.value.detail['code'] == 'project_trashed'
    session.refresh(memory)
    assert memory.content == 'World' and not memory.frozen


@pytest.mark.parametrize('kind', ['job', 'run'])
@pytest.mark.parametrize('status', ['running', 'queued', 'succeeded', 'failed'])
def test_legacy_callback_cannot_restart_cancelled_work_after_project_restore(store, kind, status):
    from app.models import AgentRun
    from app.routers.projects import delete_project, restore_project
    session, project, _ = store
    run = AgentRun(agent_id='topic.market_brief', project_id='p', status='running')
    job = Job(type='agent.run', project_id='p', user_id='u', result_ref=run.id, status='running')
    session.add_all([run, job])
    session.commit()
    # Keep this worker session's cached running rows across the operator change.
    assert run.status == job.status == 'running'
    with Session(session.get_bind()) as operator:
        delete_project('p', operator)
        restore_project('p', operator)
    callback, row = (jobs.patch_job_status, job) if kind == 'job' else (jobs.patch_run_status, run)
    with pytest.raises(HTTPException) as error:
        callback(row.id, {'status': status}, session)
    assert error.value.status_code == 409
    session.refresh(run)
    session.refresh(job)
    assert run.status == job.status == 'cancelled'


def test_explicit_retry_remains_available_after_project_restore(store, monkeypatch):
    from app.models import AgentRun
    from app.routers.projects import delete_project, restore_project
    session, project, _ = store
    run = AgentRun(agent_id='topic.market_brief', project_id='p', status='running')
    job = Job(type='agent.run', project_id='p', user_id='u', result_ref=run.id, status='running')
    session.add_all([run, job])
    session.commit()
    delete_project('p', session)
    restore_project('p', session)
    monkeypatch.setattr(jobs, 'enqueue_job', lambda *args: None)
    monkeypatch.setattr(jobs, 'publish_job_event', lambda *args: None)
    monkeypatch.setattr(jobs, 'clear_cancel', lambda *args: None)
    monkeypatch.setattr(jobs, 'clear_interrupt', lambda *args: None)
    jobs.retry_job(job.id, session)
    session.refresh(run)
    assert job.status == run.status == 'queued'
    assert run.control_signal is None


def test_fleet_pump_skips_trashed_project_without_rewriting_or_dispatching(store, monkeypatch):
    from app.routers import agents_catalog as fleet
    session, project, artifact = store
    project.deleted_at = utcnow()
    artifact.title = 'fleet-test'
    artifact.body_json = {'artifactId': artifact.id, 'projectId': project.id, 'mode': 'union',
                          'deferredIndexes': [0], 'reports': [{'index': 0, 'status': 'pending',
                                                             'jobId': 'missing', 'runId': 'missing'}]}
    session.add_all([project, artifact])
    session.commit()
    monkeypatch.setattr('app.llm_governor.slots_available', lambda **kwargs: True)
    monkeypatch.setattr(fleet, 'put_fleet_state', lambda *args: pytest.fail('trash state republished'))
    assert fleet.pump_deferred_fleets(session) == 0
    session.refresh(artifact)
    assert artifact.body_json['deferredIndexes'] == [0]
