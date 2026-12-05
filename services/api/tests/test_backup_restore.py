"""Real router/SQLite/filesystem restore regressions; no model/API replacement."""
from contextlib import contextmanager
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import stat
from uuid import uuid4

import pytest
from sqlmodel import SQLModel, Session, create_engine, select
from starlette.testclient import TestClient
from sqlalchemy import event

from app.main import app, api
from app.db import get_session
from app import models as m
from app.backups import operations as service
from app.backups.archive import build_backup, read_backup
from app.backups.export import export_backup, schema_fingerprint
from app.seed import DEMO_USER


@pytest.fixture
def libraries(tmp_path, monkeypatch):
    engines, roots = [], []
    for name in ('source', 'target'):
        engine = create_engine('sqlite:///' + str(tmp_path / (name + '.db')), connect_args={'check_same_thread': False})
        with engine.begin() as c:
            c.exec_driver_sql('PRAGMA journal_mode=WAL')
        SQLModel.metadata.create_all(engine)
        engines.append(engine)
        root = tmp_path / (name + '-uploads')
        root.mkdir()
        roots.append(root)
    raw = '原始资料\r\n中文😀'.encode()
    source_file = roots[0] / 'source.txt'
    source_file.write_bytes(raw)
    with Session(engines[0]) as s:
        project = m.Project(user_id=DEMO_USER, title='可迁移作品', format='male_long', stage='S0_SETUP',
                            progress={'logicAck': True, 'logicAckVersions': {'draft': 2}, 'pipelineQaApprovals': {'qa': {'runId': 'qa'}}})
        artifact = m.Artifact(id='draft', project_id=project.id, type='manuscript', title='第一章', version=2,
                              status='adopted', adopted_at=m.utcnow(), body_markdown='当前正文😀', body_json={'episodeNo': 1})
        conversation = m.Conversation(user_id=DEMO_USER, project_id=project.id)
        run = m.AgentRun(project_id=project.id, conversation_id=conversation.id, agent_id='writer', status='running',
                         approval_state='approved', receipt_id='old-receipt', gate_results=[{'ok': True}], lease_owner='old-worker', lease_version=3)
        doc = m.KnowledgeDoc(user_id=DEMO_USER, title='原件', doc_type='text', storage_uri=str(source_file), hash=hashlib.sha256(raw).hexdigest())
        store = m.MemoryStore(id='project.' + project.id, name='作品记忆', kind='project', scope_ref=project.id)
        memory = m.MemoryFile(path='/memories/projects/' + project.id + '/bible/story.md', user_id=DEMO_USER, project_id=project.id, store_id=store.id, content='作品事实😀')
        s.add_all([project, artifact, conversation, run, doc, store, memory])
        s.add(m.ArtifactVersion(artifact_id=artifact.id, version=1, title='初稿', status='draft', body_markdown='旧正文'))
        s.add(m.ArtifactVersion(artifact_id=artifact.id, version=2, title=artifact.title, status='adopted', body_markdown=artifact.body_markdown))
        s.add(m.MemoryVersion(path=memory.path, store_id=store.id, content='旧记忆'))
        s.add(m.ActivityLog(project_id=project.id, action='quality_feedback', summary='作者决定', detail={'decision': 'discard'}))
        s.add(m.Job(user_id=DEMO_USER, project_id=project.id, type='agent.run', status='queued', result_ref=run.id))
        s.add(m.AgentEvent(conversation_id=conversation.id, status='pending', source='confirm', payload={'approve': True}))
        s.add(m.Message(conversation_id=conversation.id, role='assistant', content='历史待确认', actions=[{'type': 'confirm_required', 'tool': 'run_agent', 'args': {'project_id': project.id}}]))
        s.add(m.ScheduledTask(id='routine', name='例程', cron_or_interval='1h', enabled=True))
        s.add(m.ThreadSubscription(thread_key='project:' + project.id, conversation_id=conversation.id, run_id=run.id, project_id=project.id))
        s.commit()
        identities = {'project': project.id, 'artifact': artifact.id, 'doc': doc.id, 'conversation': conversation.id, 'run': run.id, 'memory': memory.path}
    package = export_backup(engines[0], DEMO_USER, roots[0])
    monkeypatch.setattr(service, 'MANAGED_ROOT', roots[1])

    @contextmanager
    def client_for(index=1):
        def sessions():
            with Session(engines[index]) as session:
                yield session
        api.dependency_overrides[get_session] = sessions
        try:
            yield TestClient(app)
        finally:
            api.dependency_overrides.pop(get_session, None)

    try:
        yield engines, roots, package, identities, client_for
    finally:
        for engine in engines:
            engine.dispose()


def upload(client, package):
    response = client.post('/api/v1/backups/restores', files={'file': ('library.writing-backup.zip', package, 'application/zip')})
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, operation, **extra):
    return client.post('/api/v1/backups/' + operation['id'] + '/restore', json={
        'planHash': operation['preview']['planHash'], 'requestId': str(uuid4()), 'acknowledgeDependencies': True, **extra})


def test_preview_then_atomic_restore_preserves_author_history_and_original(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        assert operation['preview']['canRestore'] is True and operation['summary']['projects'] == 1
        with Session(engines[1]) as s:
            assert not s.exec(select(m.Project)).all() and not s.exec(select(m.Artifact)).all()
        response = confirm(client, operation)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['projectIds'] == [ids['project']]
        assert client.get('/api/v1/backups/' + operation['id']).json()['result'] == result
    with Session(engines[1]) as s:
        artifact = s.get(m.Artifact, ids['artifact'])
        assert artifact.body_markdown == '当前正文😀' and artifact.version == 2 and artifact.status == 'adopted'
        assert len(s.exec(select(m.ArtifactVersion)).all()) == 2
        assert s.exec(select(m.ActivityLog).where(m.ActivityLog.action == 'quality_feedback')).first().detail['decision'] == 'discard'
        doc = s.get(m.KnowledgeDoc, ids['doc'])
        assert Path(doc.storage_uri).read_bytes() == '原始资料\r\n中文😀'.encode()
        assert Path(doc.storage_uri).is_relative_to(roots[1])
        assert s.exec(select(m.MemoryVersion)).first().content == '旧记忆'
        assert s.get(m.MemoryFile, ids['memory']).content == '作品事实😀'


def test_restore_never_replays_inbox_routines_or_old_confirmation(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        assert confirm(client, upload(client, package)).status_code == 200
    with Session(engines[1]) as s:
        assert s.exec(select(m.Job)).first().status == 'cancelled'
        run = s.get(m.AgentRun, ids['run'])
        assert run.status == 'stopped' and run.lease_owner is None and run.lease_version > 3
        assert run.approval_state == 'none' and run.receipt_id is None
        assert run.exec_checkpoint['backupHistoricalState']['receiptId'] == 'old-receipt'
        assert s.exec(select(m.AgentEvent)).first().status == 'dropped'
        assert s.exec(select(m.ScheduledTask)).first().enabled is False
        assert s.exec(select(m.ThreadSubscription)).first().status == 'released'
        message = s.exec(select(m.Message)).first()
        assert message.content == '历史待确认' and all(a['type'] != 'confirm_required' for a in message.actions)
        progress = s.get(m.Project, ids['project']).progress
        assert progress['logicAck'] is False and progress['pipelineQaApprovals'] == {}
        assert progress['backupReviewHistory'][0]['logicAck'] is True
    with Session(engines[0]) as s:
        assert s.get(m.AgentRun, ids['run']).status == 'running'


def test_lost_response_same_request_recovers_exact_receipt(libraries):
    engines, roots, package, ids, clients = libraries
    request_id = str(uuid4())
    with clients() as client:
        operation = upload(client, package)
        first = confirm(client, operation, requestId=request_id)
        assert first.status_code == 200, first.text
    with clients() as client:
        again = confirm(client, operation, requestId=request_id)
        assert again.status_code == 200 and again.json() == first.json()
        assert client.get('/api/v1/backups/' + operation['id']).json()['result'] == first.json()
    with Session(engines[1]) as s:
        assert len(s.exec(select(m.Project)).all()) == 1 and len(s.exec(select(m.ArtifactVersion)).all()) == 2


def test_target_changed_after_preview_rolls_back_all_other_rows(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        with Session(engines[1]) as s:
            s.add(m.Artifact(id=ids['artifact'], project_id='another-project', type='manuscript', title='PRIVATE_EXISTING_TITLE'))
            s.commit()
        response = confirm(client, operation)
        assert response.status_code == 409, response.text
        assert 'PRIVATE_EXISTING_TITLE' not in response.text
    with Session(engines[1]) as s:
        assert not s.exec(select(m.Project)).all() and not s.exec(select(m.ArtifactVersion)).all()
    assert not list(roots[1].rglob('*.txt'))


def test_preexisting_conflict_is_previewed_without_exposing_foreign_content(libraries):
    engines, roots, package, ids, clients = libraries
    with Session(engines[1]) as s:
        s.add(m.Project(id=ids['project'], user_id='other-owner', title='PRIVATE_EXISTING_TITLE', format='male_long', stage='S0_SETUP'))
        s.commit()
    with clients() as client:
        operation = upload(client, package)
        assert operation['preview']['canRestore'] is False and operation['preview']['conflictCount'] >= 1
        assert 'PRIVATE_EXISTING_TITLE' not in json.dumps(operation)
        assert confirm(client, operation).status_code == 409


def test_restore_failure_removes_new_files_and_all_database_writes(libraries, monkeypatch):
    engines, roots, package, ids, clients = libraries
    actual = service._insert_rows

    def write_then_fail(*args, **kwargs):
        actual(*args, **kwargs)
        raise RuntimeError('controlled persistence fault')

    with clients() as client:
        operation = upload(client, package)
        monkeypatch.setattr(service, '_insert_rows', write_then_fail)
        with pytest.raises(RuntimeError, match='controlled persistence fault'):
            confirm(client, operation)
        assert client.get('/api/v1/backups/' + operation['id']).json()['status'] == 'ready'
    with Session(engines[1]) as s:
        assert not s.exec(select(m.Project)).all() and not s.exec(select(m.Artifact)).all()
    assert not [p for p in roots[1].rglob('*') if p.is_file()]


def test_invalid_package_and_unsafe_rows_never_create_business_data(libraries):
    engines, roots, package, ids, clients = libraries
    parsed = read_backup(package)
    parsed.records['tables']['project'][0]['unknown_control_field'] = True
    altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
    with clients() as client:
        for body in (b'not a backup', altered):
            response = client.post('/api/v1/backups/restores', files={'file': ('bad.zip', body)})
            assert response.status_code == 422, response.text
    with Session(engines[1]) as s:
        assert not s.exec(select(m.Project)).all()


def test_credential_table_injection_is_rejected(libraries):
    engines, roots, package, ids, clients = libraries
    parsed = read_backup(package)
    parsed.records['tables']['providerconfig'] = [{'api_key_enc': 'INJECTED_PRIVATE_KEY'}]
    altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
    with clients() as client:
        response = client.post('/api/v1/backups/restores', files={'file': ('bad.zip', altered)})
        assert response.status_code == 422 and 'INJECTED_PRIVATE_KEY' not in response.text


def test_symlink_at_target_installation_root_is_rejected(libraries, tmp_path):
    engines, roots, package, ids, clients = libraries
    outside = tmp_path / 'outside'
    outside.mkdir()
    (roots[1] / 'backup-restored').symlink_to(outside, target_is_directory=True)
    with clients() as client:
        response = client.post('/api/v1/backups/restores', files={'file': ('library.zip', package)})
        assert response.status_code == 422, response.text
    assert not list(outside.iterdir())


def test_expired_restore_keeps_metadata_but_rejects_confirmation(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        with Session(engines[1]) as s:
            row = s.get(m.BackupOperation, operation['id'])
            row.expires_at = m.utcnow() - timedelta(seconds=1)
            s.add(row)
            s.commit()
        assert confirm(client, operation).status_code == 410
        assert client.get('/api/v1/backups/' + operation['id']).status_code == 200


def test_operation_owner_is_required_and_wrong_uuid_cannot_be_reused(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        with Session(engines[1]) as s:
            row = s.get(m.BackupOperation, operation['id'])
            row.user_id = 'other-owner'
            s.add(row)
            s.commit()
        assert client.get('/api/v1/backups/' + operation['id']).status_code == 404
        assert confirm(client, operation).status_code == 404


def test_cache_quota_is_enforced_without_any_business_mutation(libraries, monkeypatch):
    engines, roots, package, ids, clients = libraries
    monkeypatch.setattr(service, 'MAX_CACHE_BYTES', 10)
    with clients() as client:
        response = client.post('/api/v1/backups/restores', files={'file': ('library.zip', package)})
        assert response.status_code == 413, response.text
    with Session(engines[1]) as s:
        assert not s.exec(select(m.Project)).all()


def test_export_record_download_and_last_generated_metadata_are_durable(libraries, monkeypatch):
    engines, roots, package, ids, clients = libraries
    monkeypatch.setattr(service, 'MANAGED_ROOT', roots[0])
    request_id = str(uuid4())
    with clients(0) as client:
        response = client.post('/api/v1/backups/exports', json={'requestId': request_id})
        assert response.status_code == 200, response.text
        operation = response.json()
        binary = client.get('/api/v1/backups/' + operation['id'] + '/download')
        assert binary.status_code == 200 and hashlib.sha256(binary.content).hexdigest() == operation['packageHash']
        repeated = client.post('/api/v1/backups/exports', json={'requestId': request_id})
        assert repeated.status_code == 200 and repeated.json()['id'] == operation['id']
    with clients(0) as client:
        status = client.get('/api/v1/backups/status').json()
        assert status['lastGeneratedAt'] and status['allocatedBytes'] > 0
        assert client.get('/api/v1/backups/' + operation['id']).json()['packageHash'] == operation['packageHash']


def test_refresh_preview_after_target_change_can_restore_without_overwrites(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        response = client.post('/api/v1/backups/' + operation['id'] + '/preview', json={'expectedRevision': operation['revision']})
        assert response.status_code == 200, response.text
        refreshed = response.json()
        assert refreshed['revision'] > operation['revision']
        assert confirm(client, operation).status_code == 409
        assert confirm(client, refreshed).status_code == 200


def test_archive_filename_never_controls_a_restored_disk_path(libraries):
    engines, roots, package, ids, clients = libraries
    parsed = read_backup(package)
    binding = next(b for b in parsed.records['files'] if b.get('kind') == 'knowledge_source')
    binding['suffix'] = '/../../private'
    altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
    with clients() as client:
        response = client.post('/api/v1/backups/restores', files={'file': ('../../private.zip', altered)})
        assert response.status_code == 422, response.text


def test_restore_rechecks_cached_package_hash_before_using_approved_preview(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        parsed = read_backup(package)
        parsed.records['tables']['project'][0]['title'] = '未经预览的改写'
        altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
        with Session(engines[1]) as s:
            row = s.get(m.BackupOperation, operation['id'])
            row.package_bytes = altered
            s.add(row)
            s.commit()
        response = confirm(client, operation)
        assert response.status_code == 422 and response.json()['detail']['code'] == 'backup_cache_corrupted'
    with Session(engines[1]) as s:
        assert not s.exec(select(m.Project)).all()


def test_expiration_is_rechecked_when_the_actual_write_claims_the_operation(libraries, monkeypatch):
    engines, roots, package, ids, clients = libraries
    actual = service.validate_package
    with clients() as client:
        operation = upload(client, package)

        def expire_after_validation(*args, **kwargs):
            data = actual(*args, **kwargs)
            with Session(engines[1]) as s:
                row = s.get(m.BackupOperation, operation['id'])
                row.expires_at = m.utcnow() - timedelta(seconds=1)
                s.add(row)
                s.commit()
            return data

        monkeypatch.setattr(service, 'validate_package', expire_after_validation)
        assert confirm(client, operation).status_code == 410
    with Session(engines[1]) as s:
        assert not s.exec(select(m.Project)).all()


def test_preview_queries_scale_with_tables_instead_of_every_history_row(libraries):
    engines, roots, package, ids, clients = libraries
    with Session(engines[0]) as s:
        for index in range(200):
            artifact = m.Artifact(project_id=ids['project'], type='manuscript', title=str(index))
            s.add(artifact)
            s.add(m.ArtifactVersion(artifact_id=artifact.id, version=1, title=str(index), status='draft'))
        s.commit()
    package = export_backup(engines[0], DEMO_USER, roots[0])
    queries = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        if statement.lower().lstrip().startswith('select'):
            queries.append(statement)

    event.listen(engines[1], 'before_cursor_execute', observe)
    try:
        with clients() as client:
            assert upload(client, package)['preview']['canRestore']
    finally:
        event.remove(engines[1], 'before_cursor_execute', observe)
    assert len(queries) < 100, 'Preview must not load every version with a separate query'


def test_foreign_project_collision_reads_only_identity_metadata(libraries):
    engines, roots, package, ids, clients = libraries
    with Session(engines[1]) as s:
        s.add(m.Project(id=ids['project'], user_id='other-owner', title='PRIVATE_DO_NOT_LOAD', format='male_long', stage='S0_SETUP'))
        s.commit()
    queries = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        if statement.lower().lstrip().startswith('select'):
            queries.append(statement)

    event.listen(engines[1], 'before_cursor_execute', observe)
    try:
        with clients() as client:
            assert not upload(client, package)['preview']['canRestore']
    finally:
        event.remove(engines[1], 'before_cursor_execute', observe)
    assert not any('project.title' in q.lower() for q in queries), 'A conflicting foreign root needs no private body read'


def test_missing_source_reference_cannot_attach_to_an_existing_foreign_entity(libraries):
    engines, roots, package, ids, clients = libraries
    parsed = read_backup(package)
    parsed.records['tables']['artifact'][0]['parent_id'] = 'foreign-parent'
    parsed.records['files'].append({'kind': 'missing_relation', 'status': 'unresolved', 'table': 'artifact', 'id': 'draft',
                                    'column': 'parent_id', 'targetTable': 'artifact', 'targetId': 'foreign-parent'})
    altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
    with Session(engines[1]) as s:
        s.add(m.Artifact(id='foreign-parent', project_id='foreign-project', type='manuscript', title='PRIVATE_PARENT'))
        s.commit()
    with clients() as client:
        operation = upload(client, altered)
        assert not operation['preview']['canRestore']
        assert 'PRIVATE_PARENT' not in json.dumps(operation)
        assert confirm(client, operation).status_code == 409


def test_unique_key_conflicts_are_visible_before_any_restore_write(libraries):
    engines, roots, package, ids, clients = libraries
    parsed = read_backup(package)
    rubric = m.EvalRubric(id='source-rubric', key='same-business-key', name='源规则', question='问题')
    parsed.records['tables']['evalrubric'].append(rubric.model_dump(mode='json'))
    altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
    with Session(engines[1]) as s:
        s.add(m.EvalRubric(id='target-rubric', key='same-business-key', name='现有规则', question='现有问题'))
        s.commit()
    with clients() as client:
        operation = upload(client, altered)
        assert not operation['preview']['canRestore']
        assert operation['preview']['conflictCount'] >= 1


def test_new_directory_entries_are_synced_before_database_commit(libraries, monkeypatch):
    engines, roots, package, ids, clients = libraries
    actual = service.os.fsync
    synced = []

    def observed_sync(fd):
        synced.append(stat.S_ISDIR(service.os.fstat(fd).st_mode))
        return actual(fd)

    with clients() as client:
        operation = upload(client, package)
        monkeypatch.setattr(service.os, 'fsync', observed_sync)
        assert confirm(client, operation).status_code == 200
    assert any(synced), 'File fsync alone does not persist the newly created directory entry'


def test_export_uses_reserved_cache_slot_once_and_discard_releases_capacity(libraries, monkeypatch):
    engines, roots, package, ids, clients = libraries
    monkeypatch.setattr(service, 'MAX_CACHED_OPERATIONS', 1)
    monkeypatch.setattr(service, 'MANAGED_ROOT', roots[0])
    request_id = str(uuid4())
    with clients(0) as client:
        first = client.post('/api/v1/backups/exports', json={'requestId': request_id})
        assert first.status_code == 200, first.text
        operation = first.json()
        assert operation['status'] == 'ready'
        repeated = client.post('/api/v1/backups/exports', json={'requestId': request_id})
        assert repeated.status_code == 200 and repeated.json()['id'] == operation['id']
        assert client.post('/api/v1/backups/exports', json={'requestId': str(uuid4())}).status_code == 413
        with Session(engines[0]) as session:
            assert len(session.exec(select(m.BackupOperation)).all()) == 1
        assert client.delete('/api/v1/backups/' + operation['id']).status_code == 200
        replacement = client.post('/api/v1/backups/exports', json={'requestId': str(uuid4())})
        assert replacement.status_code == 200 and replacement.json()['status'] == 'ready'


def test_duplicate_business_keys_inside_package_are_rejected_before_preview(libraries):
    engines, roots, package, ids, clients = libraries
    parsed = read_backup(package)
    for identity in ('first', 'second'):
        row = m.EvalRubric(id=identity, key='same-package-key', name='规则', question='问题')
        parsed.records['tables']['evalrubric'].append(row.model_dump(mode='json'))
    altered = build_backup(parsed.records, parsed.blobs, schema_fingerprint())
    with clients() as client:
        response = client.post('/api/v1/backups/restores', files={'file': ('library.zip', altered)})
        assert response.status_code == 422, response.text
        assert response.json()['detail']['code'] == 'backup_duplicate_unique_key'
    with Session(engines[1]) as session:
        assert not session.exec(select(m.BackupOperation)).all()
        assert not session.exec(select(m.Project)).all()


def test_fresh_instance_bootstrap_does_not_block_restore_or_overwrite_current_routines(libraries):
    engines, roots, package, ids, clients = libraries
    from app.bot_registry import seed_system_bots
    for engine in engines:
        with Session(engine) as session:
            seed_system_bots(session)
            session.commit()
    raw = export_backup(engines[0], DEMO_USER, roots[0])
    with Session(engines[1]) as session:
        stamp = session.get(m.MemoryFile, '/memories/bots/chief/profile.md').updated_at
        assert session.get(m.ScheduledTask, 'eggbot.daily_audit').enabled is True
    with clients() as client:
        operation = upload(client, raw)
        assert operation['preview']['canRestore'], operation['preview']['conflicts']
        assert operation['preview']['preservedMetadata'] >= 1
        assert operation['preview']['preservedConfiguration'] >= 3
        # The actual settings page reloads the system catalog before confirming.
        with Session(engines[1]) as session:
            seed_system_bots(session)
            session.commit()
        restored = confirm(client, operation)
        assert restored.status_code == 200, restored.text
        assert restored.json()['preservedMetadata'] >= 1
    with Session(engines[1]) as session:
        assert session.get(m.MemoryFile, '/memories/bots/chief/profile.md').updated_at == stamp
        assert session.get(m.ScheduledTask, 'eggbot.daily_audit').enabled is True
        assert session.get(m.ScheduledTask, 'routine').enabled is False


def test_bootstrap_memory_with_author_changes_still_blocks_overwrite(libraries):
    engines, roots, package, ids, clients = libraries
    from app.bot_registry import seed_system_bots
    for engine in engines:
        with Session(engine) as session:
            seed_system_bots(session)
            session.commit()
    raw = export_backup(engines[0], DEMO_USER, roots[0])
    with Session(engines[1]) as session:
        row = session.get(m.MemoryFile, '/memories/bots/chief/profile.md')
        row.content = '目标作者自行修改的私人设定'
        session.add(row)
        session.commit()
    with clients() as client:
        operation = upload(client, raw)
        assert not operation['preview']['canRestore']
        assert confirm(client, operation).status_code == 409
    with Session(engines[1]) as session:
        assert session.get(m.MemoryFile, '/memories/bots/chief/profile.md').content == '目标作者自行修改的私人设定'


def test_target_same_artifact_version_with_different_record_id_blocks_restore(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        assert confirm(client, upload(client, package)).status_code == 200
    with Session(engines[1]) as session:
        version = session.exec(select(m.ArtifactVersion).where(m.ArtifactVersion.artifact_id == ids['artifact'], m.ArtifactVersion.version == 1)).one()
        version.id = 'target-existing-edition'
        version.body_markdown = '目标历史原文，不可被混入另一份同版本正文'
        session.add(version)
        session.commit()
    with clients() as client:
        operation = upload(client, package)
        assert not operation['preview']['canRestore'], operation['preview']
        assert any(item['reason'] == 'artifact_version_conflict' for item in operation['preview']['conflicts'])
        assert confirm(client, operation).status_code == 409
    with Session(engines[1]) as session:
        versions = session.exec(select(m.ArtifactVersion).where(m.ArtifactVersion.artifact_id == ids['artifact'], m.ArtifactVersion.version == 1)).all()
        assert len(versions) == 1 and versions[0].body_markdown == '目标历史原文，不可被混入另一份同版本正文'


def test_history_logical_key_created_after_preview_invalidates_confirmation(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        assert confirm(client, upload(client, package)).status_code == 200
    with Session(engines[1]) as session:
        version = session.exec(select(m.ArtifactVersion).where(m.ArtifactVersion.artifact_id == ids['artifact'], m.ArtifactVersion.version == 1)).one()
        saved = version.model_dump()
        session.delete(version)
        session.commit()
    with clients() as client:
        operation = upload(client, package)
        assert operation['preview']['canRestore']
        with Session(engines[1]) as session:
            session.add(m.ArtifactVersion(**{**saved, 'id': 'late-existing-edition', 'body_markdown': '预览后新增的历史'}))
            session.commit()
        response = confirm(client, operation)
        assert response.status_code == 409, response.text
        assert response.json()['detail']['code'] == 'backup_target_changed'
    with Session(engines[1]) as session:
        versions = session.exec(select(m.ArtifactVersion).where(m.ArtifactVersion.artifact_id == ids['artifact'], m.ArtifactVersion.version == 1)).all()
        assert len(versions) == 1 and versions[0].body_markdown == '预览后新增的历史'


def test_knowledge_index_rebuild_is_explicit_without_replaying_ingest_jobs(libraries):
    engines, roots, package, ids, clients = libraries
    with clients() as client:
        operation = upload(client, package)
        assert operation['preview'].get('knowledgeIndexRebuildRequired') is True
        assert any(item['kind'] == 'derived_indexes' for item in operation['preview']['dependencies'])
        result = confirm(client, operation)
        assert result.status_code == 200, result.text
        assert result.json()['knowledgeIndexRebuildRequired'] is True
    with Session(engines[1]) as session:
        assert not session.exec(select(m.Job).where(m.Job.status.in_(('queued', 'running')))).all()
        assert Path(session.get(m.KnowledgeDoc, ids['doc']).storage_uri).read_bytes() == '原始资料\r\n中文😀'.encode()
