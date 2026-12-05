"""Known-schema validation of untrusted backup data before preview or writes."""
from copy import deepcopy
from datetime import datetime
import hashlib
from pydantic import ValidationError
from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator
from sqlmodel import SQLModel
from .. import models
from ..knowledge_colleague import bot_owner_ids
from .archive import BackupArchiveError,read_backup
from .policy import COLUMNS,EXCLUDED,OWNED,REFERENCES,schema_fingerprint,row_key,_unique_fields
from .export import _settings_value
from .assets import _asset_parts
from .inert import _inert
from .errors import BackupError,fail
MODELS = {cls.__tablename__:cls for cls in vars(models).values() if isinstance(cls,type) and issubclass(cls,SQLModel) and getattr(cls,'__table__',None) is not None}

def _model_rows(parsed, owner):
    tables = parsed.records['tables']
    if set(tables) != set(COLUMNS) - EXCLUDED:
        fail('backup_unsafe_table')
    identities = {row.get('user_id') for name in OWNED - {'bot', 'botteam'} for row in tables[name]}
    identities |= {row['key'].removeprefix('personalization:') for row in tables['appsetting'] if str(row.get('key', '')).startswith('personalization:')}
    if any(not isinstance(identity, str) or not identity for identity in identities) or len(identities) > 1:
        fail('backup_owner_scope')
    source_owner = next(iter(identities), owner)
    rows = deepcopy(tables)
    for name, values in rows.items():
        for row in values:
            if set(row) != set(COLUMNS[name].split(',')):
                fail('backup_invalid_data')
            if name in OWNED - {'bot', 'botteam'}:
                row['user_id'] = owner
            if name in ('bot', 'botteam'):
                if row['owner_user_id'] not in bot_owner_ids(source_owner) and not (name == 'bot' and row['is_system'] is True):
                    fail('backup_owner_scope')
                row['owner_user_id'] = owner
            if name == 'ontoobject':
                if row['user_id'] not in ('', source_owner):
                    fail('backup_owner_scope')
                row['user_id'] = owner
            if name == 'memorystore' and row['scope_ref'] == source_owner:
                row['scope_ref'] = owner
            if name == 'appsetting':
                safe = _settings_value(row['key'], row['value_json'], source_owner)
                if safe is None or safe != row['value_json']:
                    fail('backup_unsafe_configuration')
                if row['key'] == 'personalization:' + source_owner:
                    row['key'] = 'personalization:' + owner
                if row['key'] == 'eval.config':
                    row['value_json'].update(auto_revise_enabled=False, preference_export_authorized=False)
            _inert(name, row, parsed.content_hash)
    return rows

def validate_package(raw, owner, managed_root):
    try:
        parsed = read_backup(raw, expected_schema=schema_fingerprint())
    except BackupArchiveError as exc:
        fail(str(exc))
    try:
        rows = _model_rows(parsed, owner)
        by_id = {name: {str(row.get('id', row.get('rid', row.get('path', row.get('key'))))): row for row in values}
                 for name, values in rows.items()}
        used, bound, assets, dependencies, missing = set(), set(), [], [], set()
        if rows['knowledgedoc']:
            dependencies.append({'kind': 'derived_indexes', 'status': 'rebuild'})
        for binding in parsed.records['files']:
            kind, status = binding.get('kind'), binding.get('status')
            if kind in {'knowledge_source', 'database_binary'}:
                name, column, identity = binding.get('table'), binding.get('column'), binding.get('id')
                if (name, column) not in {('knowledgedoc', 'storage_uri'), ('manuscriptimport', 'raw_source')}:
                    fail('backup_unsafe_source')
                row = by_id[name].get(identity)
                if row is None or (name, column, identity) in bound:
                    fail('backup_invalid_binding')
                bound.add((name, column, identity))
                if status == 'included':
                    blob = binding.get('blobHash')
                    if blob not in parsed.blobs:
                        fail('backup_invalid_binding')
                    used.add(blob)
                    if name == 'knowledgedoc':
                        if row[column] != 'backup:blob:' + blob:
                            fail('backup_invalid_binding')
                        parts = _asset_parts(identity, blob, binding.get('suffix'))
                        row[column] = str(managed_root.joinpath(*parts))
                        assets.append((parts, parsed.blobs[blob], blob))
                    else:
                        if row[column] is not None:
                            fail('backup_invalid_binding')
                        row[column] = parsed.blobs[blob]
                        if not row['source_deleted'] and (hashlib.sha256(row[column]).hexdigest() != row['source_hash']
                            or hashlib.sha256(row['source_text'].encode()).hexdigest() != row['text_hash']):
                            fail('source_changed')
                elif status == 'rebind' and name == 'knowledgedoc' and row[column] is None:
                    dependencies.append({key: binding[key] for key in ('kind', 'status', 'id', 'reason') if key in binding})
                else:
                    fail('backup_invalid_binding')
            elif kind == 'missing_relation' and status == 'unresolved':
                reference = REFERENCES.get(binding.get('table'), {}).get(binding.get('column'))
                if reference is None or reference[0] != binding.get('targetTable'):
                    fail('backup_invalid_binding')
                missing.add((binding['table'], binding['id'], binding['column'], binding['targetId']))
                dependencies.append(binding)
            elif kind == 'directory_mount' and status == 'rebind':
                dependencies.append({'kind': kind, 'status': status, 'name': str(binding.get('name', ''))[:48]})
            elif kind == 'credentials' and status == 'reconfigure':
                dependencies.append({'kind': kind, 'status': status})
            else:
                fail('backup_invalid_binding')
        if used != set(parsed.blobs):
            fail('backup_invalid_binding')
        project_ids = {row['id'] for row in rows['project']}
        for name, values in rows.items():
            seen = set()
            table = SQLModel.metadata.tables[name]
            for index, row in enumerate(values):
                for column in table.columns:
                    value = row[column.name]
                    kind = column.type
                    while isinstance(kind, TypeDecorator):
                        kind = kind.impl
                    if isinstance(kind, DateTime) and value is not None:
                        row[column.name] = datetime.fromisoformat(value)
                validated = MODELS[name].model_validate(row, strict=True).model_dump()
                key = row_key(name, validated)
                if key in seen or any(not isinstance(part, str) or not 0 < len(part) <= 2048 or any(ord(c) < 32 for c in part) for part in key):
                    fail('backup_duplicate_identity')
                seen.add(key)
                if validated.get('project_id') is not None and validated['project_id'] not in project_ids:
                    fail('backup_owner_scope')
                if name == 'project' and validated['format'] not in {'manju', 'duanju', 'short_novel', 'male_long', 'female_long', 'ip_adapt'}:
                    fail('backup_invalid_data')
                if 'version' in validated and validated['version'] < 1:
                    fail('backup_invalid_data')
                values[index] = validated
                if name == 'knowledgedoc' and validated['storage_uri'] is not None:
                    if not validated['storage_uri'].startswith('inline:') and ('knowledgedoc', 'storage_uri', validated['id']) not in bound:
                        fail('backup_unsafe_source')
        for row in rows['manuscriptimport']:
            if ('manuscriptimport', 'raw_source', row['id']) not in bound:
                fail('backup_invalid_binding')
        for name, references in REFERENCES.items():
            for column, (target, primary) in references.items():
                included = {row[primary] for row in rows[target]}
                for row in rows[name]:
                    value = row[column]
                    if value and value not in included and (name, str(row.get('id', row.get('rid', row.get('path')))), column, value) not in missing:
                        fail('backup_missing_reference')
        for name, values in rows.items():
            for field in _unique_fields(SQLModel.metadata.tables[name]):
                keys = [row[field] for row in values if row[field] is not None]
                if len(set(keys)) != len(keys):
                    fail('backup_duplicate_unique_key')
        versions = [(row['artifact_id'], row['version']) for row in rows['artifactversion']]
        if len(set(versions)) != len(versions):
            fail('backup_duplicate_version')
        summary = {'projects': len(rows['project']), 'artifacts': len(rows['artifact']), 'versions': len(rows['artifactversion']),
                   'memories': len(rows['memoryfile']), 'documents': len(rows['knowledgedoc']),
                   'knowledgeIndexRebuildRequired': bool(rows['knowledgedoc']),
                   'dependencyCount': len(dependencies), 'sourceCreatedAt': parsed.manifest['createdAt'],
                   'projectTitles': [row['title'][:240] for row in rows['project'][:20]],
                   'scope': '完整作者工作区；现有配置差异将保留目标值，业务内容冲突不会覆盖。'}
        return parsed, rows, assets, dependencies, summary
    except BackupError:
        raise
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError):
        fail('backup_invalid_data')
