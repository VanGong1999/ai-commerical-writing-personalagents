"""Bounded target metadata checks; business collisions never overwrite data."""
import json
from sqlalchemy import and_,func,select,tuple_
from sqlmodel import SQLModel
from ..knowledge_colleague import canonical_bot_owner
from .policy import CONFIG,SHARED,REFERENCES,row_key,_unique_fields
from .export import _in_values
from .errors import digest
from .assets import _asset_state
CONFIGURATIONS = SHARED | CONFIG | {'bot','botteam','scheduledtask'}

def _keys_clause(table, keys, *, columns=None):
    primary = [table.c[name] for name in columns] if columns else list(table.primary_key.columns)
    if len(primary) == 1:
        return _in_values(primary[0], {key[0] for key in keys})
    items = func.json_each(json.dumps(sorted(keys))).table_valued('value')
    return tuple_(*primary).in_(select(*(func.json_extract(items.c.value, '$[' + str(i) + ']') for i in range(len(primary)))))

def _scope_references(name):
    references = dict(REFERENCES.get(name, {}))
    for column, target, primary in (
        ('project_id', 'project', 'id'), ('conversation_id', 'conversation', 'id'),
        ('bot_id', 'bot', 'id'), ('target_bot_id', 'bot', 'id'), ('team_id', 'botteam', 'id')):
        if column in SQLModel.metadata.tables[name].c:
            references[column] = (target, primary)
    return references

def _target_metadata(session, rows):
    metadata, unsafe = {}, set()
    for name, values in rows.items():
        table = SQLModel.metadata.tables[name]
        keys = {row_key(name, row) for row in values}
        if not keys:
            metadata[name] = {}
            continue
        fields = set(table.primary_key.columns.keys()) | set(_scope_references(name))
        fields |= {'user_id', 'owner_user_id', 'is_system'} & set(table.c.keys())
        current = session.execute(select(*(table.c[key] for key in sorted(fields))).where(_keys_clause(table, keys))).mappings()
        metadata[name] = {row_key(name, row): dict(row) for row in current}
        for row in values:
            key = row_key(name, row)
            actual = metadata[name].get(key)
            if not actual:
                continue
            for field in fields - set(table.primary_key.columns.keys()) - {'is_system'}:
                left, right = actual[field], row[field]
                if field == 'owner_user_id':
                    if name == 'bot' and actual.get('is_system'):
                        continue
                    left, right = canonical_bot_owner(left), canonical_bot_owner(right)
                if left != right:
                    unsafe.add((name, key))
    while unsafe:
        before = len(unsafe)
        for name, values in metadata.items():
            for key, row in values.items():
                for column, (target, primary) in _scope_references(name).items():
                    if row.get(column) is not None and (target, (row[column],)) in unsafe:
                        unsafe.add((name, key))
        if len(unsafe) == before:
            break
    return metadata, unsafe

def _history_fence(session, rows, stamps, conflicts):
    # IDs are not the only identity: references resolve an artifact/version pair.
    expected = {(row['artifact_id'], row['version']): row['id'] for row in rows['artifactversion']}
    if not expected:
        return
    table = SQLModel.metadata.tables['artifactversion']
    query = select(table.c.id, table.c.artifact_id, table.c.version).where(
        _keys_clause(table, set(expected), columns=('artifact_id', 'version')))
    current = sorted(tuple(row) for row in session.execute(query))
    stamps.append(['artifact_version_keys', current])
    for identity, artifact_id, version in current:
        if identity != expected[(artifact_id, version)]:
            conflicts.append({'table': 'artifactversion', 'id': expected[(artifact_id, version)],
                              'reason': 'artifact_version_conflict'})

def _target_plan(session, data, root):
    parsed, rows, assets, dependencies, summary = data
    stamps, conflicts, inserts, preserved, preserved_metadata = [], [], {}, 0, 0
    metadata, unsafe = _target_metadata(session, rows)
    for name, values in rows.items():
        table = SQLModel.metadata.tables[name]
        inserts[name] = []
        allowed = {key for key in metadata[name] if (name, key) not in unsafe}
        columns = [column for column in table.columns if not (name == 'crawlersource' and column.name == 'cookie')]
        current = session.execute(select(*columns).where(_keys_clause(table, allowed))).mappings() if allowed else []
        actuals = {row_key(name, row): dict(row) for row in current}
        for row in values:
            key = row_key(name, row)
            if (name, key) in unsafe:
                stamps.append([name, key, digest(metadata[name][key])])
                conflicts.append({'table': name, 'id': str(key[0])[:160], 'reason': 'existing_identity_differs'})
                continue
            actual = actuals.get(key)
            if actual is None:
                inserts[name].append(row)
                stamps.append([name, key, None])
                continue
            if name == 'crawlersource':
                actual['cookie'] = None
            stamps.append([name, key, digest(actual)])
            if digest(actual) != digest(row):
                if name in CONFIGURATIONS:
                    preserved += 1
                elif name in {'memoryfile','memorystore'} and digest({k:v for k,v in actual.items() if k not in {'created_at','updated_at'}}) == digest({k:v for k,v in row.items() if k not in {'created_at','updated_at'}}):
                    preserved_metadata += 1
                else:
                    conflicts.append({'table': name, 'id': str(key[0])[:160], 'reason': 'existing_identity_differs'})
        for field in sorted(_unique_fields(table)):
            values_to_add = {row[field] for row in inserts[name] if row[field] is not None}
            if not values_to_add:
                continue
            hits = session.execute(select(*table.primary_key.columns, table.c[field]).where(_in_values(table.c[field], values_to_add))).mappings()
            matches = [dict(hit) for hit in hits]
            stamps.append(['unique', name, field, matches])
            if matches:
                conflicts.append({'table': name, 'reason': 'unique_key_conflict', 'count': len(matches)})
    for dependency in dependencies:
        if dependency['kind'] != 'missing_relation':
            continue
        name = dependency['targetTable']
        column = REFERENCES[dependency['table']][dependency['column']][1]
        table = SQLModel.metadata.tables[name]
        exists = session.execute(select(table.c[column]).where(table.c[column] == dependency['targetId']).limit(1)).first() is not None
        stamps.append(['missing_reference', name, dependency['targetId'], exists])
        if exists:
            conflicts.append({'table': name, 'reason': 'historical_reference_now_exists'})
    _history_fence(session, rows, stamps, conflicts)
    asset_states = []
    for parts, body, blob in assets:
        state = _asset_state(root, parts, body)
        asset_states.append([parts, state])
        if state.get('exists') and not state.get('same'):
            conflicts.append({'table': 'managed_source', 'id': parts[1], 'reason': 'file_differs'})
    return {'targetHash': digest([stamps, asset_states]), 'conflictCount': len(conflicts),
            'knowledgeIndexRebuildRequired': summary['knowledgeIndexRebuildRequired'],
            'conflicts': conflicts[:50], 'canRestore': not conflicts, 'insertCount': sum(map(len, inserts.values())),
            'preservedConfiguration': preserved, 'preservedMetadata': preserved_metadata, 'dependencyCount': len(dependencies), 'dependencies': dependencies[:50]}, inserts

def _preview(session, row, data, root):
    preview, _ = _target_plan(session, data, root)
    row.revision += 1
    preview['planHash'] = digest({'operation': row.id, 'revision': row.revision,
                                  'package': row.package_hash, 'target': preview['targetHash']})
    row.plan_hash, row.preview_json = preview['planHash'], preview
    row.summary_json = data[4]
    return preview
