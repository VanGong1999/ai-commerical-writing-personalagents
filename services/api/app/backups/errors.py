"""Safe diagnostics and canonical operation fingerprints."""
from datetime import timezone
import hashlib,json
from .export import _json

class BackupError(ValueError):
    def __init__(self, code, status=422):
        super().__init__(code)
        self.status = status

def fail(code, status=422):
    raise BackupError(code, status)

def _canonical(value):
    if isinstance(value, bytes):
        return {'binarySha256': hashlib.sha256(value).hexdigest(), 'bytes': len(value)}
    if isinstance(value, dict):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    return _json(value)

def digest(value):
    return hashlib.sha256(json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def iso(value):
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).isoformat() if value else None
