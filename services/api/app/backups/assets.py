"""Descriptor-relative installation and rollback of original source bytes."""
import hashlib,os,stat
from ..directory_mounts import _directory,MountError
from .errors import fail
SUFFIXES = {'','.txt','.md','.text','.csv','.log','.docx','.pdf'}

def _asset_parts(identity, blob_hash, suffix):
    if suffix not in SUFFIXES:
        fail('backup_unsafe_source')
    return ('backup-restored', hashlib.sha256(identity.encode()).hexdigest(), blob_hash + suffix)

def _asset_state(root, parts, body):
    try:
        with _directory(str(root.absolute()), list(parts[:-1])) as parent:
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    except FileNotFoundError:
        return {'exists': False}
    except MountError as exc:
        if isinstance(exc.__cause__, FileNotFoundError):
            return {'exists': False}
        fail('backup_unsafe_target')
    except OSError:
        fail('backup_unsafe_target')
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            fail('backup_unsafe_target')
        actual = hashlib.sha256()
        if before.st_size == len(body):
            while chunk := stream.read(1024 * 1024):
                actual.update(chunk)
        after = os.fstat(stream.fileno())
        signature = [after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns]
        if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            fail('backup_target_changed', 409)
        return {'exists': True, 'same': before.st_size == len(body) and actual.digest() == hashlib.sha256(body).digest(), 'signature': signature}

def _ensure_parent(root, parts, created_dirs):
    with _directory(str(root.absolute()), []) as root:
        parent = os.dup(root)
    try:
        for index, part in enumerate(parts[:-1]):
            try:
                os.mkdir(part, 0o700, dir_fd=parent)
                os.fsync(parent)
                created_dirs.append(parts[:index + 1])
            except FileExistsError:
                pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        return parent
    except Exception:
        os.close(parent)
        raise

def _install_assets(root, assets, installed, created_dirs):
    for parts, body, blob in assets:
        state = _asset_state(root, parts, body)
        if state.get('exists'):
            if not state['same']:
                fail('backup_target_changed', 409)
            continue
        parent = _ensure_parent(root, parts, created_dirs)
        try:
            fd = os.open(parts[-1], os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=parent)
            try:
                installed.append((parts, os.fstat(fd).st_ino))
                view = memoryview(body)
                while view:
                    written = os.write(fd, view[:1024 * 1024])
                    if written <= 0:
                        raise OSError('backup file write failed')
                    view = view[written:]
                os.fsync(fd)
                os.fsync(parent)
            finally:
                os.close(fd)
        finally:
            os.close(parent)

def _cleanup(root, installed, created_dirs):
    for parts, inode in reversed(installed):
        try:
            with _directory(str(root.absolute()), list(parts[:-1])) as parent:
                if os.stat(parts[-1], dir_fd=parent, follow_symlinks=False).st_ino == inode:
                    os.unlink(parts[-1], dir_fd=parent)
        except (OSError, MountError):
            pass
    for parts in reversed(created_dirs):
        try:
            with _directory(str(root.absolute()), list(parts[:-1])) as parent:
                os.rmdir(parts[-1], dir_fd=parent)
        except (OSError, MountError):
            pass
