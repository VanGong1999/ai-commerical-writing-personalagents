"""Bounded, versioned backup transport; never extracts paths or executes SQL.

Integrity is not authenticity. Ownership, table policy, references, credentials,
and current authorization are validated by the export/restore service, not ZIP.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import hashlib
import json
import math
import re
import stat
import struct
import zipfile

FORMAT = 'writing-workbench-backup'
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_EXPANDED_BYTES = 256 * 1024 * 1024
MAX_RECORD_BYTES = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_MEMBERS = 10000
MAX_JSON_NODES = 1000000
_HASH = re.compile(r'[a-f0-9]{64}\Z')
_TABLE = re.compile(r'[a-z][a-z0-9_]{0,63}\Z')
_MANIFEST_KEYS = {'format', 'formatVersion', 'createdAt', 'schemaFingerprint', 'members'}


class BackupArchiveError(ValueError):
    """Stable public diagnostic; never includes raw records, paths or input."""


@dataclass(frozen=True)
class BackupArchive:
    manifest: dict
    records: dict
    blobs: dict[str, bytes]
    content_hash: str


def _fail(code):
    raise BackupArchiveError(code)


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _fingerprint(value):
    if not isinstance(value, str) or not _HASH.fullmatch(value):
        _fail('invalid_schema')


def _depth(value):
    pending = [(iter((value,)), 0)]
    count = 0
    while pending:
        children, depth = pending[-1]
        try:
            node = next(children)
        except StopIteration:
            pending.pop()
            continue
        count += 1
        if depth > 100 or count > MAX_JSON_NODES:
            _fail('invalid_json')
        if isinstance(node, dict):
            for key in node:
                if not isinstance(key, str):
                    _fail('invalid_json')
                try:
                    key.encode('utf-8')
                except UnicodeError:
                    _fail('invalid_json')
            pending.append((iter(node.values()), depth + 1))
        elif isinstance(node, list):
            pending.append((iter(node), depth + 1))
        elif isinstance(node, str):
            try:
                node.encode('utf-8')
            except UnicodeError:
                _fail('invalid_json')
        elif isinstance(node, float) and not math.isfinite(node):
            _fail('invalid_json')


def _json_bytes(value):
    _depth(value)
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (TypeError, ValueError, UnicodeError, RecursionError):
        _fail('invalid_json')


def _load_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail('invalid_json')
            result[key] = value
        return result

    def reject_constant(value):
        _fail('invalid_json')

    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=reject_constant)
        _depth(value)
        return value
    except (UnicodeError, ValueError, RecursionError):
        _fail('invalid_json')


def _records(value):
    if (not isinstance(value, dict) or set(value) != {'tables', 'files'}
            or not isinstance(value['tables'], dict) or not isinstance(value['files'], list)):
        _fail('invalid_records')
    for table, rows in value['tables'].items():
        if (not isinstance(table, str) or not _TABLE.fullmatch(table)
                or not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows)):
            _fail('invalid_records')
    if any(not isinstance(binding, dict) for binding in value['files']):
        _fail('invalid_records')


def _member_name(name):
    return name == 'records.json' or (name.startswith('blobs/') and bool(_HASH.fullmatch(name[6:])))


def build_backup(records, blobs, schema_fingerprint):
    """Serialize already-authorized logical data; every original blob is hashed."""
    _fingerprint(schema_fingerprint)
    _records(records)
    payload = _json_bytes(records)
    if len(payload) > MAX_RECORD_BYTES:
        _fail('records_limit')
    members = {'records.json': payload}
    if not isinstance(blobs, dict):
        _fail('blob_identity')
    for digest, body in blobs.items():
        if not isinstance(digest, str) or not _HASH.fullmatch(digest) or not isinstance(body, bytes) or _hash(body) != digest:
            _fail('blob_identity')
        members['blobs/' + digest] = body
    if len(members) + 1 > MAX_MEMBERS:
        _fail('member_limit')
    manifest = {'format': FORMAT, 'formatVersion': 1, 'createdAt': datetime.now(timezone.utc).isoformat(),
                'schemaFingerprint': schema_fingerprint,
                'members': {name: {'bytes': len(body), 'sha256': _hash(body)} for name, body in sorted(members.items())}}
    encoded_manifest = _json_bytes(manifest)
    if len(encoded_manifest) > MAX_MANIFEST_BYTES:
        _fail('manifest_limit')
    if sum(map(len, members.values())) + len(encoded_manifest) > MAX_EXPANDED_BYTES:
        _fail('expanded_limit')
    output = BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, allowZip64=False) as target:
        target.writestr('manifest.json', encoded_manifest)
        for name, body in sorted(members.items()):
            target.writestr(name, body)
    raw = output.getvalue()
    if len(raw) > MAX_ARCHIVE_BYTES:
        _fail('archive_limit')
    return raw


def _zip_preflight(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_ARCHIVE_BYTES:
        _fail('archive_limit')
    # This format has no ZIP comments, split volumes, ZIP64 or executable
    # prefix. Check directory count BEFORE ZipFile allocates all ZipInfo rows.
    if len(raw) < 22 or raw[:4] != b'PK\x03\x04' or raw[-22:-18] != b'PK\x05\x06':
        _fail('invalid_archive')
    _, disk, start_disk, disk_count, total_count, size, offset, comment = struct.unpack('<4s4H2LH', raw[-22:])
    if disk or start_disk or disk_count != total_count or comment or offset + size != len(raw) - 22:
        _fail('invalid_archive')
    if total_count > MAX_MEMBERS:
        _fail('member_limit')
    position, count = offset, 0
    end = offset + size
    while position < end:
        if position + 46 > end or raw[position:position + 4] != b'PK\x01\x02':
            _fail('invalid_archive')
        lengths = struct.unpack('<3H', raw[position + 28:position + 34])
        position += 46 + sum(lengths)
        count += 1
        if count > MAX_MEMBERS:
            _fail('member_limit')
    if position != end or count != total_count:
        _fail('invalid_archive')


def _read_member(source, name, limit):
    # Chunking also bounds decompressor output if untrusted ZIP sizes lie.
    parts, used = [], 0
    with source.open(name) as stream:
        while True:
            chunk = stream.read(min(1024 * 1024, limit - used + 1))
            if not chunk:
                break
            used += len(chunk)
            if used > limit:
                _fail('member_integrity')
            parts.append(chunk)
    return b''.join(parts)


def _manifest(value, names, expected_schema):
    if not isinstance(value, dict) or set(value) != _MANIFEST_KEYS:
        _fail('invalid_manifest')
    if value['format'] != FORMAT or type(value['formatVersion']) is not int or value['formatVersion'] != 1:
        _fail('unsupported_format')
    _fingerprint(value['schemaFingerprint'])
    if expected_schema is not None and value['schemaFingerprint'] != expected_schema:
        _fail('schema_mismatch')
    try:
        date = value['createdAt']
        if not isinstance(date, str) or len(date) > 64 or datetime.fromisoformat(date).tzinfo is None:
            _fail('invalid_manifest')
    except ValueError:
        _fail('invalid_manifest')
    entries = value['members']
    if not isinstance(entries, dict) or set(entries) != names - {'manifest.json'}:
        _fail('member_set')
    for name, proof in entries.items():
        if (not isinstance(proof, dict) or set(proof) != {'bytes', 'sha256'}
                or type(proof['bytes']) is not int or not 0 <= proof['bytes'] <= MAX_EXPANDED_BYTES
                or not isinstance(proof['sha256'], str) or not _HASH.fullmatch(proof['sha256'])):
            _fail('invalid_manifest')


def read_backup(raw, *, expected_schema=None):
    """Verify every member before exposing any data to preview or restore."""
    _zip_preflight(raw)
    if expected_schema is not None:
        _fingerprint(expected_schema)
    try:
        with zipfile.ZipFile(BytesIO(raw)) as source:
            entries = source.infolist()
            if len(entries) > MAX_MEMBERS:
                _fail('member_limit')
            names = [entry.filename for entry in entries]
            if len(set(names)) != len(names):
                _fail('duplicate_member')
            if any(name != 'manifest.json' and not _member_name(name) for name in names):
                _fail('invalid_member')
            for entry in entries:
                kind = stat.S_IFMT(entry.external_attr >> 16)
                if (entry.flag_bits & 1 or kind not in (0, stat.S_IFREG)
                        or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    _fail('invalid_member')
            if sum(entry.file_size for entry in entries) > MAX_EXPANDED_BYTES:
                _fail('expanded_limit')
            if not {'manifest.json', 'records.json'} <= set(names):
                _fail('member_set')
            if source.getinfo('manifest.json').file_size > MAX_MANIFEST_BYTES:
                _fail('manifest_limit')
            if source.getinfo('records.json').file_size > MAX_RECORD_BYTES:
                _fail('records_limit')
            manifest = _load_json(_read_member(source, 'manifest.json', MAX_MANIFEST_BYTES))
            _manifest(manifest, set(names), expected_schema)
            bodies = {}
            for name, proof in manifest['members'].items():
                if source.getinfo(name).file_size != proof['bytes']:
                    _fail('member_integrity')
                body = _read_member(source, name, proof['bytes'])
                if len(body) != proof['bytes'] or _hash(body) != proof['sha256']:
                    _fail('member_integrity')
                if name.startswith('blobs/') and _hash(body) != name[6:]:
                    _fail('blob_identity')
                bodies[name] = body
            records = _load_json(bodies.pop('records.json'))
            _records(records)
            return BackupArchive(manifest, records, {name[6:]: body for name, body in bodies.items()}, _hash(raw))
    except BackupArchiveError:
        raise
    except (zipfile.BadZipFile, EOFError, OSError, RuntimeError, ValueError, NotImplementedError):
        _fail('invalid_archive')
