"""Shared trusted methodology root for API and worker deployments."""
from pathlib import Path
from .settings import get_settings


def methodology_root():
    repo=Path(__file__).resolve().parents[3]
    configured=str(getattr(get_settings(),'knowledge_root','') or '').strip()
    path=Path(configured).expanduser() if configured else repo/'knowledge'
    return (path if path.is_absolute() else repo/path).resolve()
