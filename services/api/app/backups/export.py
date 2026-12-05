"""Owned logical snapshot export. No jobs, model calls or source mutations."""
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import stat
from urllib.parse import unquote, urlsplit

from sqlalchemy import and_, false, func, inspect, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import SQLModel

from .archive import BackupArchiveError, MAX_EXPANDED_BYTES, MAX_RECORD_BYTES, build_backup
from .policy import (BackupExportError, COLUMNS, EXCLUDED, SHARED, OWNED, REBUILDABLE_TABLES, REFERENCES,
                            schema_fingerprint, validate_policy)
from ..directory_mounts import _directory, MountError
from ..knowledge_colleague import bot_owner_ids


def fail(code):
    raise BackupExportError(code)


def _json(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    return value


def _in_values(column, values):
    if not values:
        return false()
    # SQLite JSON support is already required by the product. A single bound
    # JSON array avoids the variable ceiling for large manuscript histories.
    ids = func.json_each(json.dumps(sorted(values), ensure_ascii=False)).table_valued('value')
    return column.in_(select(ids.c.value))


def _signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class _MissingSource(Exception):
    pass


def _local_components(uri, root):
    if uri.startswith('file://'):
        parsed = urlsplit(uri)
        if parsed.netloc not in ('', 'localhost') or parsed.query or parsed.fragment:
            return None
        uri = unquote(parsed.path)
    elif '://' in uri:
        return None
    candidate = Path(uri)
    if not candidate.is_absolute() or '..' in candidate.parts:
        return None
    try:
        parts = candidate.relative_to(root).parts
        return parts if parts else None
    except ValueError:
        return None


def _open_file(root, parts):
    try:
        with _directory(str(root), list(parts[:-1])) as parent:
            return os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    except FileNotFoundError:
        raise _MissingSource() from None
    except MountError as exc:
        if isinstance(exc.__cause__, FileNotFoundError):
            raise _MissingSource() from None
        fail('unsafe_source')
    except OSError:
        fail('unsafe_source')


def _read_file(root, parts, remaining):
    fd = _open_file(root, parts)
    with os.fdopen(fd, 'rb') as source:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode):
            fail('unsafe_source')
        if before.st_size > remaining:
            fail('backup_size_limit')
        raw = source.read(remaining + 1)
        after = os.fstat(source.fileno())
    if len(raw) > remaining:
        fail('backup_size_limit')
    if _signature(before) != _signature(after):
        fail('source_changed')
    return raw, _signature(after)


def _check_file(root, parts, signature):
    try:
        fd = _open_file(root, parts)
    except _MissingSource:
        fail('source_changed')
    try:
        if _signature(os.fstat(fd)) != signature:
            fail('source_changed')
    finally:
        os.close(fd)


def _settings_value(key, value, owner):
    """Known settings only. Arbitrary AppSetting JSON can contain credentials."""
    if not isinstance(value, dict):
        return None
    if key == 'usage_budget_monthly':
        number = value.get('value')
        return {'value': number} if number is None or type(number) in (int, float) else None
    if key == 'feature_toggles':
        return {'value': {k: v for k, v in value.get('value', {}).items() if isinstance(v, bool)}} if isinstance(value.get('value'), dict) else None
    if key == 'personalization:' + owner:
        preferences = value.get('preferences', [])
        return {'enabled': value.get('enabled', True) is True,
                'resetAt': value.get('resetAt') if isinstance(value.get('resetAt'), str) else None,
                'preferences': [{'text': p['text'], 'format': p.get('format', '*')}
                                for p in preferences if isinstance(p, dict) and isinstance(p.get('text'), str)]} if isinstance(preferences, list) else None
    if key == 'llm_traffic':
        names = {'worker_concurrency_cap', 'adaptive_enabled', 'failover_enabled',
                 'fleet_default_concurrency', 'pa_defer_when_busy', 'success_streak_to_recover'}
        return {k: v for k, v in value.items() if k in names and type(v) in (int, bool)}
    if key == 'eval.config':
        from ..eval import DEFAULT_EVAL_CONFIG
        return {k: v for k, v in value.items() if k in DEFAULT_EVAL_CONFIG and (v is None or type(v) in (str, int, float, bool))}
    return None


class Snapshot:
    def __init__(self, connection, owner, source_root):
        self.connection, self.owner, self.root = connection, owner, Path(source_root).absolute()
        self.tables = SQLModel.metadata.tables
        self.rows = {name: [] for name in COLUMNS if name not in EXCLUDED}
        self.files, self.blobs, self.fences = [], {}, []
        self.record_bytes = self.blob_bytes = 0
        self.selected = set()
        self.source_bindings = {}

    def ids(self, table, key='id'):
        return {row[key] for row in self.rows[table]}

    def clause(self, table, column, values):
        return _in_values(self.tables[table].c[column], values)

    def child(self, table, column, parent, key='id', *, nullable=False):
        predicate = self.clause(table, column, self.ids(parent, key))
        return or_(predicate, self.tables[table].c[column].is_(None)) if nullable else predicate

    def blob(self, body):
        digest = hashlib.sha256(body).hexdigest()
        if digest not in self.blobs:
            self.blob_bytes += len(body)
            if self.blob_bytes > MAX_EXPANDED_BYTES:
                fail('backup_size_limit')
            self.blobs[digest] = body
        return digest

    def take(self, name, predicate=None):
        if name in self.selected:
            fail('backup_policy_error')
        self.selected.add(name)
        table = self.tables[name]
        query = select(table).order_by(*table.primary_key.columns)
        if predicate is not None:
            query = query.where(predicate)
        for source in self.connection.execute(query).mappings():
            row = dict(source)
            if name == 'appsetting':
                if row['key'] == 'fs.directory_mounts':
                    mounts = (row['value_json'] or {}).get('mounts', [])
                    self.files.extend({'kind': 'directory_mount', 'status': 'rebind', 'name': m.get('name', '')}
                                      for m in mounts if isinstance(m, dict))
                safe = _settings_value(row['key'], row['value_json'], self.owner)
                if safe is None:
                    continue
                row['value_json'] = safe
            elif name == 'conversation':
                row.update(external_chat_id=None, external_open_id=None)
            elif name == 'message':
                row['reply_delivery'] = None
            elif name == 'agentevent':
                row.update(reply_delivery=None, owner_token=None, claimed_at=None)
            elif name == 'agentrun':
                row.update(lease_owner=None, lease_until=None, heartbeat_at=None, operator_resumed_at_s=None)
            elif name == 'crawlersource':
                row['cookie'] = None
            elif name == 'manuscriptimport':
                if (not row['source_deleted'] and
                        (hashlib.sha256(row['raw_source']).hexdigest() != row['source_hash']
                         or hashlib.sha256(row['source_text'].encode('utf-8')).hexdigest() != row['text_hash'])):
                    fail('source_changed')
                digest = self.blob(row['raw_source'])
                self.files.append({'kind': 'database_binary', 'status': 'included', 'table': name,
                                   'id': row['id'], 'column': 'raw_source', 'blobHash': digest})
                row['raw_source'] = None
            row = _json(row)
            self.record_bytes += len(json.dumps(row, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode())
            if self.record_bytes > MAX_RECORD_BYTES:
                fail('backup_size_limit')
            self.rows[name].append(row)

    def collect(self):
        t = self.tables
        # Roots with explicit ownership. Historical/recycled data is included.
        for name in ('project', 'kbfolder', 'knowledgedoc', 'conversation', 'job',
                     'asynctaskgroup', 'usageevent', 'memoryfile', 'inspiration', 'swapplan', 'manuscriptimport'):
            self.take(name, t[name].c.user_id == self.owner)
        aliases = bot_owner_ids(self.owner)
        self.take('bot', or_(t['bot'].c.owner_user_id.in_(aliases), t['bot'].c.is_system.is_(True)))
        self.take('botteam', t['botteam'].c.owner_user_id.in_(aliases))
        pids = self.ids('project')
        conversations = self.ids('conversation') | {'project:' + identity for identity in pids}
        for name in ('artifact', 'projectsnapshot', 'projectstageevent', 'analyticssnapshot',
                     'ontolink', 'ontoscenario', 'ontoactionrun', 'kbbinding'):
            self.take(name, self.clause(name, 'project_id', pids))
        self.take('ontoobject', and_(self.clause('ontoobject', 'project_id', pids),
                                    t['ontoobject'].c.user_id.in_((self.owner, ''))))
        owned_job_runs = {row['result_ref'] for row in self.rows['job'] if row['type'] == 'agent.run' and row['result_ref']}
        self.take('agentrun', or_(self.clause('agentrun', 'project_id', pids),
                                 self.clause('agentrun', 'conversation_id', conversations),
                                 self.clause('agentrun', 'id', owned_job_runs)))
        runs = self.ids('agentrun')
        for name in ('message', 'agentevent', 'runstepcounter'):
            self.take(name, self.clause(name, 'conversation_id', conversations))
        self.take('runstep', or_(self.clause('runstep', 'conversation_id', conversations), self.clause('runstep', 'run_id', runs)))
        self.take('rundigest', self.child('rundigest', 'run_id', 'agentrun'))
        self.take('threadsubscription', or_(self.clause('threadsubscription', 'conversation_id', conversations),
                                          self.clause('threadsubscription', 'project_id', pids)))
        for name, column, parent, key in (
            ('artifactversion', 'artifact_id', 'artifact', 'id'),
            ('artifactfeedback', 'artifact_id', 'artifact', 'id'),
            ('ontoobjectversion', 'rid', 'ontoobject', 'rid'),
            ('analysisreport', 'doc_id', 'knowledgedoc', 'id'),
            ('graphsnapshot', 'doc_id', 'knowledgedoc', 'id'),
            ('storyfingerprint', 'doc_id', 'knowledgedoc', 'id'),
            ('kbjobsource', 'job_id', 'job', 'id'),
        ):
            self.take(name, self.child(name, column, parent, key))
        self.take('tropeclip', self.child('tropeclip', 'source_doc_id', 'knowledgedoc', nullable=True))
        self.take('botskill', and_(self.child('botskill', 'bot_id', 'bot', nullable=True),
                                   or_(t['botskill'].c.source_conversation_id.is_(None),
                                       self.clause('botskill', 'source_conversation_id', conversations))))
        store_ids = {row['store_id'] for row in self.rows['memoryfile'] if row['store_id']}
        scopes = pids | conversations | self.ids('bot') | {self.owner}
        self.take('memorystore', or_(self.clause('memorystore', 'id', store_ids),
                                     self.clause('memorystore', 'scope_ref', scopes),
                                     and_(t['memorystore'].c.kind == 'org', t['memorystore'].c.shared.is_(True))))
        self.take('memoryversion', or_(self.child('memoryversion', 'path', 'memoryfile', 'path'),
                                       self.child('memoryversion', 'store_id', 'memorystore')))
        self.take('memorymount', and_(self.child('memorymount', 'store_id', 'memorystore'),
                                      or_(self.clause('memorymount', 'conversation_id', conversations),
                                          self.clause('memorymount', 'run_id', runs),
                                          and_(t['memorymount'].c.conversation_id.is_(None), t['memorymount'].c.run_id.is_(None)))))
        self.take('dreamjob', or_(self.child('dreamjob', 'store_id', 'memorystore'), self.clause('dreamjob', 'project_id', pids)))
        self.take('dreamchange', self.child('dreamchange', 'dream_job_id', 'dreamjob'))
        self.take('scheduledtask', or_(self.child('scheduledtask', 'bot_id', 'bot'),
                                       t['scheduledtask'].c.owner_scope == 'system',
                                       self.clause('scheduledtask', 'owner_scope', {self.owner, *('project:' + pid for pid in pids)})))
        self.take('activitylog', or_(self.clause('activitylog', 'project_id', pids),
                                     self.clause('activitylog', 'conversation_id', conversations),
                                     and_(t['activitylog'].c.project_id.is_(None), t['activitylog'].c.conversation_id.is_(None))))
        self.take('taskproposal', or_(t['taskproposal'].c.project_id.is_(None), self.clause('taskproposal', 'project_id', pids)))
        self.take('preferencepair', or_(self.clause('preferencepair', 'project_id', pids), self.child('preferencepair', 'artifact_id', 'artifact'),
                                        and_(t['preferencepair'].c.project_id.is_(None), t['preferencepair'].c.artifact_id.is_(None))))
        self.take('evalcasecandidate', or_(self.clause('evalcasecandidate', 'project_id', pids),
                                          self.child('evalcasecandidate', 'artifact_id', 'artifact'),
                                          self.clause('evalcasecandidate', 'agent_run_id', runs)))
        for name in sorted(SHARED):
            self.take(name)
        self.take('evalrun', or_(t['evalrun'].c.job_id.is_(None), self.child('evalrun', 'job_id', 'job')))
        self.take('evaltrial', and_(self.child('evaltrial', 'eval_run_id', 'evalrun'),
                                    self.child('evaltrial', 'artifact_id', 'artifact', nullable=True),
                                    self.child('evaltrial', 'agent_run_id', 'agentrun', nullable=True)))
        self.take('evaljudgment', or_(self.child('evaljudgment', 'trial_id', 'evaltrial'),
                                      self.child('evaljudgment', 'artifact_id', 'artifact'),
                                      self.child('evaljudgment', 'artifact_version_id', 'artifactversion')))
        self.take('appsetting')
        if self.selected != set(self.rows):
            fail('unclassified_schema')
        # A private root referencing another owner's project is corrupt; do not
        # silently omit its own data or traverse into the other owner's graph.
        for name, rows in self.rows.items():
            for row in rows:
                if row.get('project_id') is not None and row['project_id'] not in pids:
                    fail('reference_scope')
        self.validate_relations()
        self.files.append({'kind': 'credentials', 'status': 'reconfigure',
                           'excludedTables': sorted(EXCLUDED)})
        self.collect_sources()

    def validate_relations(self):
        for name, references in REFERENCES.items():
            for column, (target, primary) in references.items():
                included = self.ids(target, primary)
                missing = {row[column] for row in self.rows[name] if row[column] and row[column] not in included}
                if not missing:
                    continue
                table = self.tables[target]
                # Existing records outside the authorized graph cannot be
                # silently copied. Absent historical records remain absent.
                if self.connection.execute(select(table.c[primary]).where(_in_values(table.c[primary], missing)).limit(1)).first():
                    fail('reference_scope')
                for row in self.rows[name]:
                    if row[column] in missing:
                        self.files.append({'kind': 'missing_relation', 'status': 'unresolved',
                                           'table': name, 'id': row.get('id', row.get('rid', row.get('path'))),
                                           'column': column, 'targetTable': target, 'targetId': row[column]})

    def collect_sources(self):
        for row in self.rows['knowledgedoc']:
            uri = row['storage_uri'] or ''
            self.source_bindings[row['id']] = (row['storage_uri'], row['hash'])
            if uri.startswith('inline:'):
                raw = uri[7:].encode('utf-8')
                if row['hash'] and hashlib.sha256(raw).hexdigest() != row['hash']:
                    fail('source_changed')
                continue
            parts = _local_components(uri, self.root) if uri else None
            binding = {'kind': 'knowledge_source', 'table': 'knowledgedoc', 'id': row['id'], 'column': 'storage_uri'}
            if parts is None:
                row['storage_uri'] = None
                self.files.append({**binding, 'status': 'rebind', 'reason': 'external_or_missing_source'})
                continue
            try:
                raw, signature = _read_file(self.root, parts, MAX_EXPANDED_BYTES - self.blob_bytes)
            except _MissingSource:
                row['storage_uri'] = None
                self.files.append({**binding, 'status': 'rebind', 'reason': 'managed_source_missing'})
                continue
            digest = self.blob(raw)
            if row['hash'] is not None and row['hash'] != digest:
                fail('source_changed')
            row['storage_uri'] = 'backup:blob:' + digest
            suffix = Path(parts[-1]).suffix.lower()
            if suffix not in {'.txt', '.md', '.text', '.csv', '.log', '.docx', '.pdf', ''}:
                fail('unsupported_source')
            self.files.append({**binding, 'status': 'included', 'blobHash': digest, 'suffix': suffix})
            self.fences.append((parts, signature))


def _actual_schema(connection):
    inspector = inspect(connection)
    names = set(inspector.get_table_names())
    if set(COLUMNS) - names or names - set(COLUMNS) - REBUILDABLE_TABLES:
        fail('source_schema_mismatch')
    for name, columns in COLUMNS.items():
        if set(c['name'] for c in inspector.get_columns(name)) != set(columns.split(',')):
            fail('source_schema_mismatch')


def export_backup(engine, owner, source_root):
    try:
        return _export_backup(engine, owner, source_root)
    except BackupExportError:
        raise
    except BackupArchiveError as exc:
        raise BackupExportError(str(exc)) from None
    except (ValueError, TypeError, SQLAlchemyError):
        fail('invalid_source_data')


def _export_backup(engine, owner, source_root):
    validate_policy()
    if engine.dialect.name != 'sqlite':
        fail('unsupported_database')
    with engine.connect() as connection:
        # sqlite3 legacy mode does not start a read transaction for SELECT.
        # Explicit BEGIN keeps every table in the same WAL snapshot.
        connection.exec_driver_sql('BEGIN')
        try:
            _actual_schema(connection)
            snapshot = Snapshot(connection, owner, source_root)
            snapshot.collect()
        finally:
            connection.rollback()
    raw = build_backup({'tables': snapshot.rows, 'files': snapshot.files}, snapshot.blobs, schema_fingerprint())
    for parts, signature in snapshot.fences:
        _check_file(snapshot.root, parts, signature)
    # A consistent old content snapshot is valid; revoked ownership is not.
    with engine.connect() as live:
        live.exec_driver_sql('BEGIN')
        for name in sorted(OWNED):
            table = SQLModel.metadata.tables[name]
            primary = 'path' if name == 'memoryfile' else 'id'
            identities = snapshot.ids(name, primary)
            if identities:
                if name in ('bot', 'botteam'):
                    permitted = table.c.owner_user_id.in_(bot_owner_ids(owner))
                    if name == 'bot':
                        permitted = or_(permitted, table.c.is_system.is_(True))
                else:
                    permitted = table.c.user_id == owner
                rows = live.execute(select(table.c[primary]).where(_in_values(table.c[primary], identities), permitted))
                if {row[0] for row in rows} != identities:
                    fail('source_scope_changed')
        if snapshot.source_bindings:
            docs = SQLModel.metadata.tables['knowledgedoc']
            current = live.execute(select(docs.c.id, docs.c.storage_uri, docs.c.hash)
                                   .where(_in_values(docs.c.id, snapshot.source_bindings)))
            if {row[0]: (row[1], row[2]) for row in current} != snapshot.source_bindings:
                fail('source_changed')
    return raw
