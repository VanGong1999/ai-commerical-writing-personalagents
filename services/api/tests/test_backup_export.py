"""Owned logical backup export against real SQLite/files; no model is required."""
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import Column, MetaData, String, Table, event, text
from sqlmodel import SQLModel, Session, create_engine

from app import models as m
from app.backups import export as backup
from app.backups.archive import read_backup
from app.seed import DEMO_USER

OTHER = '11111111-2222-4333-8444-555555555555'


@pytest.fixture
def library(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'source.db'))
    with engine.begin() as connection:
        connection.exec_driver_sql('PRAGMA journal_mode=WAL')
    SQLModel.metadata.create_all(engine)
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    try:
        yield engine, uploads
    finally:
        engine.dispose()


def export(library):
    engine, root = library
    return read_backup(backup.export_backup(engine, DEMO_USER, root), expected_schema=backup.schema_fingerprint())


def add_project(engine, owner=DEMO_USER, title='完整作品'):
    with Session(engine) as s:
        p = m.Project(user_id=owner, title=title, format='male_long', stage='S0_SETUP')
        s.add(p)
        s.commit()
        return p.id


def test_history_adoption_feedback_and_recycled_artifacts_are_preserved(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        a = m.Artifact(project_id=pid, type='manuscript', title='正文', version=2, status='adopted',
                       adopted_at=m.utcnow(), body_markdown='当前正文😀')
        s.add(a)
        s.add(m.ArtifactVersion(artifact_id=a.id, version=1, title='初稿', status='draft', body_markdown='原始正文'))
        s.add(m.ArtifactVersion(artifact_id=a.id, version=2, title=a.title, status=a.status, body_markdown=a.body_markdown))
        s.add(m.Artifact(project_id=pid, type='manuscript', title='回收稿', deleted_at=m.utcnow()))
        s.add(m.ActivityLog(project_id=pid, action='quality_feedback', summary='作者否决', detail={'decision': 'discard'}))
        s.add(m.ArtifactFeedback(project_id=pid, artifact_id=a.id, artifact_version=1, polarity='bad', note='作者理由'))
        s.add(m.ProjectSnapshot(project_id=pid, name='里程碑', stage='S0_SETUP', status='active'))
        s.commit()
    data = export(library).records['tables']
    assert len(data['artifact']) == len(data['artifactversion']) == 2
    assert next(row for row in data['artifact'] if row['status'] == 'adopted')['adopted_at']
    assert any(row['deleted_at'] for row in data['artifact'])
    assert data['activitylog'][0]['detail']['decision'] == 'discard'
    assert data['artifactfeedback'][0]['note'] == '作者理由'
    assert data['projectsnapshot'][0]['name'] == '里程碑'


def test_private_other_owner_graph_is_not_included(library):
    engine, _ = library
    own, other = add_project(engine), add_project(engine, OTHER, 'FOREIGN_PRIVATE_MARKER')
    with Session(engine) as s:
        for pid in (own, other):
            a = m.Artifact(project_id=pid, type='manuscript', title='稿件', body_markdown=pid)
            s.add(a)
            s.add(m.ArtifactVersion(artifact_id=a.id, version=1, title='原版', status='draft', body_markdown=pid))
        s.add(m.Conversation(user_id=OTHER, project_id=other, title='FOREIGN_PRIVATE_MARKER'))
        s.add(m.KnowledgeDoc(user_id=OTHER, title='FOREIGN_PRIVATE_MARKER', doc_type='text', storage_uri='inline:FOREIGN_PRIVATE_MARKER'))
        s.add(m.MemoryFile(path='/memories/private/other', user_id=OTHER, content='FOREIGN_PRIVATE_MARKER'))
        s.commit()
    parsed = export(library)
    assert 'FOREIGN_PRIVATE_MARKER' not in json.dumps(parsed.records, ensure_ascii=False)
    assert {row['id'] for row in parsed.records['tables']['project']} == {own}
    assert len(parsed.records['tables']['artifactversion']) == 1


def test_all_current_models_and_columns_require_explicit_backup_policy():
    backup.validate_policy(SQLModel.metadata)
    metadata = MetaData()
    for table in SQLModel.metadata.sorted_tables:
        table.to_metadata(metadata)
    Table('future_business_data', metadata, Column('id', String, primary_key=True))
    with pytest.raises(backup.BackupExportError, match='unclassified_schema'):
        backup.validate_policy(metadata)
    metadata.remove(metadata.tables['future_business_data'])
    metadata.tables['project'].append_column(Column('future_secret', String))
    with pytest.raises(backup.BackupExportError, match='unclassified_schema'):
        backup.validate_policy(metadata)


def test_provider_keys_settings_credentials_and_private_delivery_are_not_exported(library):
    engine, _ = library
    with Session(engine) as s:
        s.add(m.ProviderConfig(name='private provider', base_url='https://private.invalid', api_key_enc='PRIVATE_CREDENTIAL', api_key_masked='PRIVATE_CREDENTIAL'))
        s.add(m.AppSetting(key='feishu.credentials', value_json={'secret': 'PRIVATE_CREDENTIAL'}))
        s.add(m.AppSetting(key='usage_budget_monthly', value_json={'value': 25, 'api_key': 'PRIVATE_CREDENTIAL'}))
        s.add(m.AppSetting(key='fs.directory_mounts', value_json={'mounts': [{'name': 'files', 'root': '/private/machine/path'}]}))
        conv = m.Conversation(user_id=DEMO_USER, title='会话', external_chat_id='PRIVATE_DELIVERY')
        s.add(conv)
        s.add(m.Message(conversation_id=conv.id, content='作者正文不能按关键词删改：secret', reply_delivery={'chatId': 'PRIVATE_DELIVERY'}))
        s.add(m.FeishuDeliveryBind(conversation_id=conv.id, chat_id='PRIVATE_DELIVERY'))
        s.commit()
    parsed = export(library)
    output = json.dumps(parsed.records, ensure_ascii=False)
    assert 'PRIVATE_CREDENTIAL' not in output and 'PRIVATE_DELIVERY' not in output and '/private/machine/path' not in output
    assert parsed.records['tables']['appsetting'][0]['value_json'] == {'value': 25}
    assert parsed.records['tables']['message'][0]['content'].endswith('secret')
    assert any(binding['kind'] == 'directory_mount' and binding['status'] == 'rebind' for binding in parsed.records['files'])


def test_managed_original_bytes_and_import_binary_use_content_addressed_blobs(library):
    engine, root = library
    raw = '原文件\r\n中文😀'.encode('utf-16')
    digest = hashlib.sha256(raw).hexdigest()
    source = root / 'source.txt'
    source.write_bytes(raw)
    with Session(engine) as s:
        doc = m.KnowledgeDoc(user_id=DEMO_USER, title='原件', doc_type='text', storage_uri=str(source), hash=digest)
        s.add(doc)
        s.add(m.ManuscriptImport(user_id=DEMO_USER, filename='原件.txt', encoding='utf-16', split_mode='whole',
                                source_hash=digest, text_hash=hashlib.sha256('原文'.encode()).hexdigest(), raw_source=raw, source_text='原文', sections_json=[]))
        s.commit()
    parsed = export(library)
    assert parsed.blobs == {digest: raw}
    assert parsed.records['tables']['knowledgedoc'][0]['storage_uri'] == 'backup:blob:' + digest
    assert parsed.records['tables']['manuscriptimport'][0]['raw_source'] is None
    bindings = [b for b in parsed.records['files'] if b.get('blobHash') == digest]
    assert {b['table'] for b in bindings} == {'knowledgedoc', 'manuscriptimport'}
    assert source.read_bytes() == raw


def test_wrong_registered_source_hash_cannot_be_backed_up_as_valid(library):
    engine, root = library
    source = root / 'changed.txt'
    source.write_bytes(b'changed')
    with Session(engine) as s:
        s.add(m.KnowledgeDoc(user_id=DEMO_USER, title='改版源', doc_type='text', storage_uri=str(source), hash='a' * 64))
        s.commit()
    with pytest.raises(backup.BackupExportError, match='source_changed'):
        export(library)


def test_external_and_missing_sources_are_declared_without_reading_them(library, tmp_path):
    engine, _ = library
    external = tmp_path / 'private.txt'
    external.write_text('DO_NOT_COPY_EXTERNAL')
    with Session(engine) as s:
        for uri in (str(external), 'https://private.invalid?token=DO_NOT_COPY_EXTERNAL'):
            s.add(m.KnowledgeDoc(user_id=DEMO_USER, title='外部来源', doc_type='text', storage_uri=uri))
        s.commit()
    parsed = export(library)
    assert not parsed.blobs
    assert 'DO_NOT_COPY_EXTERNAL' not in json.dumps(parsed.records, ensure_ascii=False)
    assert len([b for b in parsed.records['files'] if b['kind'] == 'knowledge_source' and b['status'] == 'rebind']) == 2


def test_managed_symlinks_are_not_followed(library, tmp_path):
    engine, root = library
    external = tmp_path / 'external.txt'
    external.write_bytes(b'PRIVATE_OUTSIDE')
    link = root / 'linked.txt'
    link.symlink_to(external)
    with Session(engine) as s:
        s.add(m.KnowledgeDoc(user_id=DEMO_USER, title='链接', doc_type='text', storage_uri=str(link)))
        s.commit()
    with pytest.raises(backup.BackupExportError, match='unsafe_source'):
        export(library)


def test_owned_memory_history_and_ontology_do_not_lose_old_versions(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        store = m.MemoryStore(id='project.' + pid, name='作品记忆', kind='project', scope_ref=pid)
        memory = m.MemoryFile(path='/memories/projects/' + pid + '/bible/source.md', user_id=DEMO_USER, project_id=pid, store_id=store.id, content='现稿')
        obj = m.OntoObject(rid='ri.test', type_api_name='Manuscript', project_id=pid, user_id=DEMO_USER, version=2)
        s.add_all([store, memory, obj])
        s.add(m.MemoryVersion(path=memory.path, store_id=store.id, content='旧记忆'))
        s.add(m.OntoObjectVersion(rid=obj.rid, version=1, properties={'title': '旧对象'}))
        s.commit()
    data = export(library).records['tables']
    assert data['memoryversion'][0]['content'] == '旧记忆'
    assert data['ontoobjectversion'][0]['properties']['title'] == '旧对象'
    assert data['memoryfile'][0]['store_id'] == data['memorystore'][0]['id']


def test_sqlite_export_is_one_consistent_read_snapshot(library):
    engine, _ = library
    pid = add_project(engine, title='旧标题')
    with Session(engine) as s:
        a = m.Artifact(project_id=pid, type='manuscript', title='稿', body_markdown='旧正文')
        s.add(a)
        s.commit()
        aid = a.id
    changed = []

    def after_projects(connection, cursor, statement, parameters, context, executemany):
        if statement.lower().lstrip().startswith('select') and 'from project ' in statement.lower().replace('\n', ' ') and not changed:
            changed.append(True)
            with engine.begin() as writer:
                writer.execute(text('update project set title=:title where id=:id'), {'title': '新标题', 'id': pid})
                writer.execute(text('update artifact set body_markdown=:body where id=:id'), {'body': '新正文', 'id': aid})

    event.listen(engine, 'after_cursor_execute', after_projects)
    try:
        data = export(library).records['tables']
    finally:
        event.remove(engine, 'after_cursor_execute', after_projects)
    assert changed, 'The real concurrent writer must run during export'
    assert data['project'][0]['title'] == '旧标题' and data['artifact'][0]['body_markdown'] == '旧正文'
    with Session(engine) as s:
        assert s.get(m.Project, pid).title == '新标题' and s.get(m.Artifact, aid).body_markdown == '新正文'


def test_unknown_persisted_business_table_is_not_silently_omitted(library):
    engine, _ = library
    with engine.begin() as c:
        c.execute(text('create table future_author_decisions (id text primary key, decision text)'))
    with pytest.raises(backup.BackupExportError, match='source_schema_mismatch'):
        export(library)


def test_missing_managed_file_is_visible_as_a_rebind_dependency(library):
    engine, root = library
    with Session(engine) as s:
        s.add(m.KnowledgeDoc(user_id=DEMO_USER, title='遗失原件', doc_type='text', storage_uri=str(root / 'missing.txt')))
        s.commit()
    parsed = export(library)
    missing = [b for b in parsed.records['files'] if b['kind'] == 'knowledge_source']
    assert len(missing) == 1 and missing[0]['status'] == 'rebind' and missing[0]['reason'] == 'managed_source_missing'
    assert not parsed.blobs


def test_source_rebinding_during_export_is_rejected_at_delivery(library):
    engine, root = library
    original = root / 'old.txt'
    original.write_text('旧原件')
    replacement = root / 'new.txt'
    replacement.write_text('新原件')
    with Session(engine) as s:
        doc = m.KnowledgeDoc(user_id=DEMO_USER, title='原件', doc_type='text', storage_uri=str(original))
        s.add(doc)
        s.commit()
        identity = doc.id
    changed = []

    def change_binding(connection, cursor, statement, parameters, context, executemany):
        if 'from appsetting ' in statement.lower().replace('\n', ' ') and not changed:
            changed.append(True)
            with engine.begin() as writer:
                writer.execute(text('update knowledgedoc set storage_uri=:uri where id=:id'), {'uri': str(replacement), 'id': identity})

    event.listen(engine, 'after_cursor_execute', change_binding)
    try:
        with pytest.raises(backup.BackupExportError, match='source_changed'):
            export(library)
    finally:
        event.remove(engine, 'after_cursor_execute', change_binding)
    assert changed


def test_changed_file_after_packaging_cannot_pass_final_source_fence(library, monkeypatch):
    engine, root = library
    original = root / 'source.txt'
    original.write_text('旧原件')
    with Session(engine) as s:
        s.add(m.KnowledgeDoc(user_id=DEMO_USER, title='原件', doc_type='text', storage_uri=str(original)))
        s.commit()
    actual_builder = backup.build_backup

    def package_then_change(*args, **kwargs):
        raw = actual_builder(*args, **kwargs)
        original.write_text('等长改')
        return raw

    monkeypatch.setattr(backup, 'build_backup', package_then_change)
    with pytest.raises(backup.BackupExportError, match='source_changed'):
        export(library)


def test_live_ownership_revocation_during_export_prevents_delivery(library):
    engine, _ = library
    pid = add_project(engine)
    changed = []

    def revoke(connection, cursor, statement, parameters, context, executemany):
        if 'from appsetting ' in statement.lower().replace('\n', ' ') and not changed:
            changed.append(True)
            with engine.begin() as writer:
                writer.execute(text('update project set user_id=:owner where id=:id'), {'owner': OTHER, 'id': pid})

    event.listen(engine, 'after_cursor_execute', revoke)
    try:
        with pytest.raises(backup.BackupExportError, match='source_scope_changed'):
            export(library)
    finally:
        event.remove(engine, 'after_cursor_execute', revoke)
    assert changed


def test_project_binding_cannot_traverse_into_foreign_owned_knowledge(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        doc = m.KnowledgeDoc(user_id=OTHER, title='PRIVATE_FOREIGN_DOC', doc_type='text', storage_uri='inline:private')
        s.add(doc)
        s.add(m.KbBinding(project_id=pid, doc_id=doc.id, target_type='project_meta', target_id=pid))
        s.commit()
    with pytest.raises(backup.BackupExportError, match='reference_scope'):
        export(library)


def test_missing_historical_reference_is_explicit_not_fabricated(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        s.add(m.Artifact(project_id=pid, type='manuscript', title='保留历史关系', parent_id='purged-historical-parent'))
        s.commit()
    parsed = export(library)
    missing = [b for b in parsed.records['files'] if b['kind'] == 'missing_relation']
    assert any(b['targetId'] == 'purged-historical-parent' and b['status'] == 'unresolved' for b in missing)
    assert parsed.records['tables']['artifact'][0]['parent_id'] == 'purged-historical-parent'


def test_corrupted_original_import_bytes_do_not_get_a_new_trusted_hash(library):
    engine, _ = library
    with Session(engine) as s:
        s.add(m.ManuscriptImport(user_id=DEMO_USER, filename='source.txt', encoding='utf-8', split_mode='whole',
                                source_hash=hashlib.sha256(b'original').hexdigest(), text_hash=hashlib.sha256(b'original').hexdigest(),
                                raw_source=b'changed', source_text='original', sections_json=[]))
        s.commit()
    with pytest.raises(backup.BackupExportError, match='source_changed'):
        export(library)


def test_memory_history_of_a_removed_file_is_still_in_the_owned_store(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        store = m.MemoryStore(id='project.' + pid, name='历史记忆', kind='project', scope_ref=pid)
        s.add(store)
        s.add(m.MemoryVersion(path='/memories/projects/' + pid + '/removed.md', store_id=store.id, content='删除前的记忆'))
        s.commit()
    parsed = export(library)
    assert parsed.records['tables']['memoryversion'][0]['content'] == '删除前的记忆'


def test_large_history_selection_does_not_depend_on_sqlite_variable_limit(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        for i in range(600):
            a = m.Artifact(project_id=pid, type='manuscript', title=str(i))
            s.add(a)
            s.add(m.ArtifactVersion(artifact_id=a.id, version=1, title=str(i), status='draft'))
        s.commit()
    engine.dispose()

    def limit_variables(dbapi, connection_record):
        dbapi.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 256)

    event.listen(engine, 'connect', limit_variables)
    try:
        parsed = export(library)
    finally:
        event.remove(engine, 'connect', limit_variables)
    assert len(parsed.records['tables']['artifactversion']) == 600


def test_seeded_library_exports_without_following_external_demo_storage(library):
    from app.seed import seed_if_empty, ensure_reference_data
    engine, _ = library
    with Session(engine) as s:
        seed_if_empty(s)
        ensure_reference_data(s)
    parsed = export(library)
    assert parsed.records['tables']['project'] and parsed.records['tables']['artifact']
    assert any(b['kind'] == 'knowledge_source' and b['status'] == 'rebind' for b in parsed.records['files'])


def test_execution_lease_and_inbox_tokens_are_not_portable_authority(library):
    engine, _ = library
    pid = add_project(engine)
    with Session(engine) as s:
        conversation = m.Conversation(user_id=DEMO_USER, project_id=pid)
        run = m.AgentRun(project_id=pid, conversation_id=conversation.id, agent_id='writer', status='running', lease_owner='PRIVATE_LEASE_TOKEN', lease_until=m.utcnow(), heartbeat_at=m.utcnow())
        s.add_all([conversation, run])
        s.add(m.Job(user_id=DEMO_USER, project_id=pid, type='agent.run', status='running', result_ref=run.id))
        s.add(m.InboxLease(conversation_id=conversation.id, token='PRIVATE_LEASE_TOKEN', expires_at=m.utcnow()))
        s.add(m.AgentEvent(conversation_id=conversation.id, owner_token='PRIVATE_LEASE_TOKEN', status='processing'))
        s.commit()
        rid = run.id
    parsed = export(library)
    assert 'PRIVATE_LEASE_TOKEN' not in json.dumps(parsed.records)
    assert parsed.records['tables']['agentrun'][0]['lease_owner'] is None
    assert parsed.records['tables']['agentrun'][0]['status'] == 'running', 'Export retains history; restore must make execution inert'
    with Session(engine) as s:
        assert s.get(m.AgentRun, rid).lease_owner == 'PRIVATE_LEASE_TOKEN', 'Backup cannot cancel the live source run'


def test_missing_source_table_returns_a_controlled_schema_error(library):
    engine, _ = library
    with engine.begin() as c:
        c.execute(text('drop table providerconfig'))
    with pytest.raises(backup.BackupExportError, match='source_schema_mismatch'):
        export(library)


def test_invalid_legacy_json_returns_a_controlled_error_without_raw_data(library):
    engine, _ = library
    with Session(engine) as s:
        s.add(m.AppSetting(key='usage_budget_monthly', value_json={'value': float('nan')}))
        s.commit()
    with pytest.raises(backup.BackupExportError, match='invalid_source_data'):
        export(library)


@pytest.mark.parametrize('table,column', [('bot', 'owner_user_id'), ('job', 'user_id')])
def test_all_private_root_ownership_is_rechecked_before_delivery(library, table, column):
    engine, _ = library
    with Session(engine) as s:
        root = m.Bot(name='私有同事', owner_user_id=DEMO_USER) if table == 'bot' else m.Job(user_id=DEMO_USER, type='example')
        s.add(root)
        s.commit()
        identity = root.id
    changed = []

    def revoke(connection, cursor, statement, parameters, context, executemany):
        if 'from appsetting ' in statement.lower().replace('\n', ' ') and not changed:
            changed.append(True)
            with engine.begin() as writer:
                writer.execute(text('update ' + table + ' set ' + column + '=:owner where id=:id'), {'owner': OTHER, 'id': identity})

    event.listen(engine, 'after_cursor_execute', revoke)
    try:
        with pytest.raises(backup.BackupExportError, match='source_scope_changed'):
            export(library)
    finally:
        event.remove(engine, 'after_cursor_execute', revoke)
    assert changed
