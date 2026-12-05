"""Persistent source bindings for SQLite full-text index admission."""
import hashlib
import json
from pathlib import Path

from app.source_paths import FileSnapshot, resolve_source_path, _signature

DDL = '''CREATE TABLE IF NOT EXISTS kb_index_bindings (
    doc_id TEXT PRIMARY KEY, owner TEXT NOT NULL, uri_hash TEXT NOT NULL,
    source_hash TEXT, file_json TEXT)'''


def bind_index(connection, identity, *, source_document=None, file_snapshot=None):
    if source_document is not None:
        if source_document.id != identity:
            raise ValueError('Index source identity mismatch')
        owner, uri, version = source_document.user_id, source_document.storage_uri, source_document.hash
    else:
        row = connection.exec_driver_sql(
            'SELECT user_id, storage_uri, hash FROM knowledgedoc WHERE id=?', (identity,)).first()
        if row is None:
            raise ValueError('Cannot index a missing source')
        owner, uri, version = row
    observed = None
    if uri and not uri.startswith('inline:'):
        if file_snapshot is not None:
            file_snapshot.check()
            if resolve_source_path(uri) != file_snapshot.path:
                raise ValueError('Index file snapshot does not match source')
            observed = {'requested':uri, 'path':str(file_snapshot.path), 'signature':list(file_snapshot.signature)}
        else:
            path = resolve_source_path(uri)
            observed = {'requested':uri, 'path':str(path), 'signature':list(_signature(path.stat()))}
    connection.exec_driver_sql(DDL)
    connection.exec_driver_sql('INSERT OR REPLACE INTO kb_index_bindings VALUES (?,?,?,?,?)',
        (identity, owner, hashlib.sha256((uri or '').encode()).hexdigest(), version,
         json.dumps(observed) if observed else None))


def validity_checker():
    # Per-query cache: a long book has many FTS rows, but one physical source.
    cache = {}

    def valid(owner, uri_hash, version, file_json, live_owner, live_uri, live_version):
        key = (owner, uri_hash, version, file_json, live_owner, live_uri, live_version)
        if key in cache:
            return cache[key]
        result = False
        try:
            result = (owner is not None and owner == live_owner and version == live_version
                      and uri_hash == hashlib.sha256((live_uri or '').encode()).hexdigest())
            if result and file_json:
                observed = json.loads(file_json)
                FileSnapshot(observed['requested'], Path(observed['path']), tuple(observed['signature'])).check()
            elif result and live_uri and not live_uri.startswith('inline:'):
                result = False
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            result = False
        cache[key] = result
        return result
    return valid
