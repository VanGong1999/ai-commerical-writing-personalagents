"""Owned persistent package cache, preview, confirmation and durable receipts."""
from datetime import timezone
import hashlib,os,stat
from pathlib import Path
from sqlalchemy import func,insert,select,update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer
from sqlmodel import SQLModel
from ..models import BackupOperation,utcnow
from .archive import MAX_ARCHIVE_BYTES
from .policy import BackupExportError,schema_fingerprint
from .export import export_backup
from .validation import validate_package
from .planning import _target_plan,_preview
from .assets import _asset_state,_install_assets,_cleanup
from .errors import BackupError,fail,digest,iso
MANAGED_ROOT = Path(__file__).resolve().parents[2]/'data'/'uploads'
MAX_CACHE_BYTES = 128*1024*1024
MAX_CACHED_OPERATIONS = 20

def out(row):
    return {'id': row.id, 'kind': row.kind, 'status': row.status, 'packageHash': row.package_hash,
            'packageSize': row.package_size, 'summary': row.summary_json, 'preview': row.preview_json,
            'result': row.result_json, 'revision': row.revision, 'errorCode': row.error_code,
            'createdAt': iso(row.created_at), 'expiresAt': iso(row.expires_at), 'completedAt': iso(row.completed_at)}

def owned(session, identity, owner, *, require_package=False):
    row = session.execute(select(BackupOperation).options(defer(BackupOperation.package_bytes)).where(
        BackupOperation.id == identity, BackupOperation.user_id == owner).execution_options(populate_existing=True)).scalar_one_or_none()
    if row is None:
        fail('backup_not_found', 404)
    if require_package and (row.expires_at.replace(tzinfo=None) <= utcnow().replace(tzinfo=None)
                            or row.status in {'expired', 'discarded', 'failed'}):
        fail('backup_expired', 410)
    return row

def _cached_package(row):
    raw = row.package_bytes
    if hashlib.sha256(raw).hexdigest() != row.package_hash:
        fail('backup_cache_corrupted')
    return raw

def _write_lock(session):
    if session.get_bind().dialect.name != 'sqlite':
        fail('unsupported_database', 501)
    if session.new or session.dirty or session.deleted:
        fail('backup_dirty_session', 409)
    connection = session.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql('BEGIN IMMEDIATE')

def _quota(session, owner, size, *, replacing_id=None):
    now = utcnow()
    session.execute(update(BackupOperation).where(BackupOperation.user_id == owner,
        BackupOperation.expires_at <= now, BackupOperation.status.in_(['ready', 'preparing'])).values(
            status='expired', package_bytes=b''))
    used, count = session.execute(select(func.coalesce(func.sum(func.length(BackupOperation.package_bytes)), 0),
                                        func.count()).where(BackupOperation.user_id == owner,
            BackupOperation.status.in_(['ready', 'preparing']),
            BackupOperation.id != replacing_id if replacing_id else True)).one()
    if used + size > MAX_CACHE_BYTES or count >= MAX_CACHED_OPERATIONS:
        fail('backup_cache_limit', 413)

def create_restore(session, owner, raw):
    data = validate_package(raw, owner, MANAGED_ROOT)
    _write_lock(session)
    try:
        _quota(session, owner, len(raw))
        row = BackupOperation(user_id=owner, kind='restore', status='ready', package_bytes=raw,
                              package_size=len(raw), package_hash=data[0].content_hash, schema_fingerprint=schema_fingerprint())
        _preview(session, row, data, MANAGED_ROOT)
        session.add(row)
        session.commit()
        return out(row)
    except Exception:
        session.rollback()
        raise

def refresh_preview(session, owner, identity, expected_revision):
    row = owned(session, identity, owner, require_package=True)
    if row.kind != 'restore' or row.status != 'ready' or row.revision != expected_revision:
        fail('backup_preview_changed', 409)
    data = validate_package(_cached_package(row), owner, MANAGED_ROOT)
    _write_lock(session)
    session.refresh(row)
    if row.status != 'ready' or row.revision != expected_revision:
        fail('backup_preview_changed', 409)
    _preview(session, row, data, MANAGED_ROOT)
    session.add(row)
    session.commit()
    return out(row)

def _insert_rows(session, rows):
    for table in SQLModel.metadata.sorted_tables:
        if rows.get(table.name):
            session.execute(insert(table), rows[table.name])

def confirm_restore(session, owner, identity, request):
    row = owned(session, identity, owner)
    request_hash = digest(request)
    if row.status == 'committed':
        if row.request_id != request['requestId'] or row.request_hash != request_hash:
            fail('backup_already_committed', 409)
        return row.result_json
    owned(session, identity, owner, require_package=True)
    if row.kind != 'restore' or row.status != 'ready' or row.plan_hash != request['planHash']:
        fail('backup_preview_changed', 409)
    if not request.get('acknowledgeDependencies'):
        fail('backup_acknowledgment_required')
    data = validate_package(_cached_package(row), owner, MANAGED_ROOT)
    installed, created_dirs = [], []
    _write_lock(session)
    try:
        changed = session.execute(update(BackupOperation).where(BackupOperation.id == identity,
            BackupOperation.user_id == owner, BackupOperation.status == 'ready', BackupOperation.plan_hash == request['planHash'],
            BackupOperation.package_hash == data[0].content_hash, BackupOperation.expires_at > utcnow()).values(
                status='committing', request_id=request['requestId'], request_hash=request_hash).execution_options(synchronize_session=False))
        if changed.rowcount != 1:
            owned(session, identity, owner, require_package=True)
            fail('backup_preview_changed', 409)
        session.refresh(row)
        preview, insertions = _target_plan(session, data, MANAGED_ROOT)
        if preview['targetHash'] != row.preview_json['targetHash'] or not preview['canRestore']:
            fail('backup_target_changed', 409)
        _install_assets(MANAGED_ROOT, data[2], installed, created_dirs)
        _insert_rows(session, insertions)
        for parts, body, blob in data[2]:
            if not _asset_state(MANAGED_ROOT, parts, body).get('same'):
                fail('backup_target_changed', 409)
        result = {'operationId': row.id, 'packageHash': row.package_hash,
                  'projectIds': [item['id'] for item in data[1]['project']],
                  'restoredRows': preview['insertCount'], 'preservedConfiguration': preview['preservedConfiguration'],
                  'preservedMetadata': preview['preservedMetadata'],
                  'dependencyCount': preview['dependencyCount'], 'knowledgeIndexRebuildRequired': preview['knowledgeIndexRebuildRequired'], 'executionStopped': True,
                  'message': '已恢复作品与历史。新增的旧任务、例程和确认已停用；当前已有例程等配置保留目标值。原采纳保留为作者历史，当前签阅需重新核验。'}
        row.status, row.result_json, row.package_bytes, row.completed_at = 'committed', result, b'', utcnow()
        session.add(row)
        session.commit()
        return result
    except IntegrityError:
        _cleanup(MANAGED_ROOT, installed, created_dirs)
        session.rollback()
        fail('backup_identity_conflict', 409)
    except Exception:
        _cleanup(MANAGED_ROOT, installed, created_dirs)
        session.rollback()
        raise

def create_export(session, owner, request_id):
    existing = session.execute(select(BackupOperation.id).where(BackupOperation.request_id == request_id)).scalar_one_or_none()
    if existing:
        row = owned(session, existing, owner)
        if row.kind != 'export':
            fail('backup_request_reused', 409)
        return out(row)
    _write_lock(session)
    _quota(session, owner, 0)
    row = BackupOperation(user_id=owner, kind='export', request_id=request_id)
    session.add(row)
    try:
        session.commit()
        identity = row.id
        raw = export_backup(session.get_bind(), owner, MANAGED_ROOT)
        data = validate_package(raw, owner, MANAGED_ROOT)
        _write_lock(session)
        _quota(session, owner, len(raw), replacing_id=identity)
        row = owned(session, identity, owner)
        if row.status != 'preparing':
            fail('backup_operation_changed', 409)
        row.status, row.package_bytes, row.package_size = 'ready', raw, len(raw)
        row.package_hash, row.schema_fingerprint, row.summary_json = data[0].content_hash, schema_fingerprint(), data[4]
        row.completed_at = utcnow()
        session.add(row)
        session.commit()
        return out(row)
    except (BackupExportError, BackupError) as exc:
        session.rollback()
        if row.id:
            session.execute(update(BackupOperation).where(BackupOperation.id == row.id, BackupOperation.status == 'preparing')
                            .values(status='failed', error_code=str(exc), package_bytes=b''))
            session.commit()
        if isinstance(exc, BackupError):
            raise
        fail(str(exc))
    except IntegrityError:
        session.rollback()
        fail('backup_request_reused', 409)

def download(session, owner, identity):
    row = owned(session, identity, owner, require_package=True)
    if row.kind != 'export' or row.status != 'ready':
        fail('backup_not_downloadable', 409)
    raw = row.package_bytes
    if hashlib.sha256(raw).hexdigest() != row.package_hash:
        fail('backup_cache_corrupted')
    return raw, 'writing-backup-' + row.created_at.strftime('%Y%m%d') + '-' + row.package_hash[:8] + '.zip'

def status(session, owner):
    engine = session.get_bind()
    database = engine.url.database
    allocated = 0
    if database and database != ':memory:':
        for name in (database, database + '-wal', database + '-shm'):
            try:
                allocated += Path(name).stat().st_size
            except FileNotFoundError:
                pass
    for parent, dirs, files in os.walk(MANAGED_ROOT, followlinks=False):
        dirs[:] = [name for name in dirs if not Path(parent, name).is_symlink()]
        for name in files:
            info = Path(parent, name).lstat()
            if stat.S_ISREG(info.st_mode):
                allocated += info.st_size
    last = session.execute(select(BackupOperation.completed_at).where(BackupOperation.user_id == owner,
        BackupOperation.kind == 'export', BackupOperation.status.in_(['ready', 'expired', 'discarded']))
        .order_by(BackupOperation.created_at.desc()).limit(1)).scalar_one_or_none()
    return {'dataLocation': str(Path(database).absolute().parent) if database and database != ':memory:' else '内存数据库',
            'allocatedBytes': allocated, 'lastGeneratedAt': iso(last), 'maxPackageBytes': MAX_ARCHIVE_BYTES,
            'note': '最近生成时间表示服务端已生成备份；请自行确认下载文件已保存。模型与渠道凭据不在备份中。'}

def discard(session, owner, identity):
    row = owned(session, identity, owner)
    if row.status == 'committed':
        return {'status': 'committed', 'receiptPreserved': True}
    _write_lock(session)
    changed = session.execute(update(BackupOperation).where(BackupOperation.id == identity,
        BackupOperation.user_id == owner, BackupOperation.status.in_(['ready', 'preparing', 'failed', 'expired']))
        .values(status='discarded', package_bytes=b''))
    session.commit()
    return {'status': 'discarded', 'changed': changed.rowcount > 0}
