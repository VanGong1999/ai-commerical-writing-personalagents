"""Actual ZIP/JSON bytes; deterministic backup protocol, no model/API substitute."""
from io import BytesIO
import hashlib
import json
import stat
import zipfile

import pytest

from app.backups import archive

SCHEMA = 'a' * 64
BODY = '第一章 原稿😀\r\n作者的原文。'.encode()
DIGEST = hashlib.sha256(BODY).hexdigest()
RECORDS = {'tables': {'project': [{'id': 'project', 'title': '保留原文😀'}],
                      'artifactversion': [{'artifact_id': 'draft', 'version': 3}]},
           'files': [{'table': 'knowledgedoc', 'id': 'source', 'blobHash': DIGEST}]}


def bundle():
    return archive.build_backup(RECORDS, {DIGEST: BODY}, SCHEMA)


def members(raw):
    with zipfile.ZipFile(BytesIO(raw)) as source:
        return {name: source.read(name) for name in source.namelist()}


def repack(values):
    out = BytesIO()
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as target:
        for name, body in values.items():
            target.writestr(name, body)
    return out.getvalue()


def test_round_trip_retains_records_original_binary_and_identity():
    raw = bundle()
    parsed = archive.read_backup(raw, expected_schema=SCHEMA)
    assert parsed.records == RECORDS and parsed.blobs == {DIGEST: BODY}
    assert parsed.content_hash == hashlib.sha256(raw).hexdigest()
    assert parsed.manifest['formatVersion'] == 1
    assert parsed.manifest['schemaFingerprint'] == SCHEMA
    assert set(members(raw)) == {'manifest.json', 'records.json', 'blobs/' + DIGEST}


@pytest.mark.parametrize('which', ['records.json', 'blobs/' + DIGEST])
def test_changed_member_bytes_never_reach_restore(which):
    values = members(bundle())
    values[which] += b'changed'
    with pytest.raises(archive.BackupArchiveError, match='member_integrity'):
        archive.read_backup(repack(values))


@pytest.mark.parametrize('name', ['../outside', '/absolute', 'blobs/../outside', 'blobs\\escape', 'extra.json'])
def test_unknown_or_escaping_archive_names_are_rejected(name):
    values = members(bundle())
    values[name] = b'not extracted'
    with pytest.raises(archive.BackupArchiveError, match='invalid_member'):
        archive.read_backup(repack(values))


def test_duplicate_member_names_are_not_last_write_wins():
    out = BytesIO()
    with zipfile.ZipFile(out, 'w') as target:
        for name, value in members(bundle()).items():
            target.writestr(name, value)
        with pytest.warns(UserWarning):
            target.writestr('records.json', b'{}')
    with pytest.raises(archive.BackupArchiveError, match='duplicate_member'):
        archive.read_backup(out.getvalue())


def test_symlink_members_cannot_be_restored_as_files():
    values = members(bundle())
    out = BytesIO()
    with zipfile.ZipFile(out, 'w') as target:
        for name, value in values.items():
            info = zipfile.ZipInfo(name)
            if name.startswith('blobs/'):
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            target.writestr(info, value)
    with pytest.raises(archive.BackupArchiveError, match='invalid_member'):
        archive.read_backup(out.getvalue())


@pytest.mark.parametrize('field,value,code', [('formatVersion', 2, 'unsupported_format'),
                                            ('schemaFingerprint', 'b' * 64, 'schema_mismatch')])
def test_future_format_and_other_schema_are_explicit(field, value, code):
    values = members(bundle())
    manifest = json.loads(values['manifest.json'])
    manifest[field] = value
    values['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(archive.BackupArchiveError, match=code):
        archive.read_backup(repack(values), expected_schema=SCHEMA)


def test_duplicate_json_keys_are_not_silently_overwritten():
    values = members(bundle())
    values['manifest.json'] = values['manifest.json'].replace(b'{', b'{"formatVersion": 7,', 1)
    with pytest.raises(archive.BackupArchiveError, match='invalid_json'):
        archive.read_backup(repack(values))


def test_missing_manifest_member_and_false_lengths_are_rejected():
    values = members(bundle())
    del values['blobs/' + DIGEST]
    with pytest.raises(archive.BackupArchiveError, match='member_set'):
        archive.read_backup(repack(values))
    values = members(bundle())
    manifest = json.loads(values['manifest.json'])
    manifest['members']['records.json']['bytes'] += 1
    values['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(archive.BackupArchiveError, match='member_integrity'):
        archive.read_backup(repack(values))


def test_blob_names_prove_actual_content_not_only_manifest_hash():
    values = members(bundle())
    other = 'b' * 64
    values['blobs/' + other] = values.pop('blobs/' + DIGEST)
    manifest = json.loads(values['manifest.json'])
    manifest['members']['blobs/' + other] = manifest['members'].pop('blobs/' + DIGEST)
    values['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(archive.BackupArchiveError, match='blob_identity'):
        archive.read_backup(repack(values))


def test_archive_and_expanded_limits_measure_actual_zip_payload(monkeypatch):
    raw = bundle()
    monkeypatch.setattr(archive, 'MAX_ARCHIVE_BYTES', len(raw) - 1)
    with pytest.raises(archive.BackupArchiveError, match='archive_limit'):
        archive.read_backup(raw)
    monkeypatch.setattr(archive, 'MAX_ARCHIVE_BYTES', len(raw) + 1)
    monkeypatch.setattr(archive, 'MAX_EXPANDED_BYTES', 10)
    with pytest.raises(archive.BackupArchiveError, match='expanded_limit'):
        archive.read_backup(raw)


@pytest.mark.parametrize('records', [{'tables': {}, 'files': [], 'unknown': True},
                                   {'tables': {'project': 'not rows'}, 'files': []},
                                   {'tables': {'../table': []}, 'files': []},
                                   {'tables': {'project': [3]}, 'files': []},
                                   {'tables': {}, 'files': ['not a binding']}])
def test_records_have_a_strict_container_contract(records):
    with pytest.raises(archive.BackupArchiveError, match='invalid_records'):
        archive.build_backup(records, {}, SCHEMA)


def test_nonfinite_numbers_and_wrong_blob_hash_are_not_exported():
    with pytest.raises(archive.BackupArchiveError, match='invalid_json'):
        archive.build_backup({'tables': {'project': [{'cost': float('nan')}]}, 'files': []}, {}, SCHEMA)
    with pytest.raises(archive.BackupArchiveError, match='blob_identity'):
        archive.build_backup(RECORDS, {'b' * 64: BODY}, SCHEMA)


def test_invalid_zip_never_includes_raw_input_in_diagnostic():
    with pytest.raises(archive.BackupArchiveError) as failure:
        archive.read_backup(b'PRIVATE_DOCUMENT_NOT_A_ZIP')
    assert str(failure.value) == 'invalid_archive'


def test_excessive_member_count_is_rejected_before_member_reads(monkeypatch):
    raw = bundle()
    monkeypatch.setattr(archive, 'MAX_MEMBERS', 2)
    with pytest.raises(archive.BackupArchiveError, match='member_limit'):
        archive.read_backup(raw)


def test_false_directory_count_cannot_bypass_early_member_limit(monkeypatch):
    raw = bytearray(bundle())
    raw[-14:-12] = (1).to_bytes(2, 'little')
    raw[-12:-10] = (1).to_bytes(2, 'little')
    monkeypatch.setattr(archive, 'MAX_MEMBERS', 2)
    original = zipfile.ZipFile
    allocations = []

    def observed_zipfile(*args, **kwargs):
        allocations.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(zipfile, 'ZipFile', observed_zipfile)
    with pytest.raises(archive.BackupArchiveError, match='member_limit'):
        archive.read_backup(bytes(raw))
    assert not allocations, 'Reject the real directory count before allocating ZipInfo for every member'


@pytest.mark.parametrize('bad_value', [b'1e9999', b'"\\ud800"'])
def test_nonfinite_exponents_and_unpaired_surrogates_are_not_restored(bad_value):
    values = members(bundle())
    values['records.json'] = b'{"tables":{"project":[{"value":' + bad_value + b'}]},"files":[]}'
    manifest = json.loads(values['manifest.json'])
    manifest['members']['records.json'] = {'bytes': len(values['records.json']),
                                         'sha256': hashlib.sha256(values['records.json']).hexdigest()}
    values['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(archive.BackupArchiveError, match='invalid_json'):
        archive.read_backup(repack(values))


def test_deep_json_is_rejected_before_serialization():
    nested = []
    for _ in range(102):
        nested = [nested]
    with pytest.raises(archive.BackupArchiveError, match='invalid_json'):
        archive.build_backup({'tables': {'project': [{'nested': nested}]}, 'files': []}, {}, SCHEMA)


def test_json_node_budget_bounds_large_flat_record_sets(monkeypatch):
    monkeypatch.setattr(archive, 'MAX_JSON_NODES', 10, raising=False)
    with pytest.raises(archive.BackupArchiveError, match='invalid_json'):
        archive.build_backup({'tables': {'project': [{'id': i} for i in range(20)]}, 'files': []}, {}, SCHEMA)


def test_encrypted_zip_flags_are_rejected_before_any_decryption():
    raw = bytearray(bundle())
    position = 0
    while True:
        position = raw.find(b'PK\x01\x02', position)
        if position < 0:
            break
        raw[position + 8:position + 10] = (1).to_bytes(2, 'little')
        position += 4
    with pytest.raises(archive.BackupArchiveError, match='invalid_member'):
        archive.read_backup(bytes(raw))


@pytest.mark.parametrize('field,value,code', [('formatVersion', True, 'unsupported_format'),
                                            ('createdAt', '2026-12-05', 'invalid_manifest'),
                                            ('extra', 'not supported', 'invalid_manifest')])
def test_manifest_types_are_strict(field, value, code):
    values = members(bundle())
    manifest = json.loads(values['manifest.json'])
    manifest[field] = value
    values['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(archive.BackupArchiveError, match=code):
        archive.read_backup(repack(values))
