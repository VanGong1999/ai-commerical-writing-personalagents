"""Live KB access checks shared by direct reads and frozen references."""
from pathlib import Path
from urllib.parse import unquote, urlsplit
from fastapi import HTTPException
from .models import KnowledgeDoc
from .settings import get_settings


def require_document(session, identity, owner=None):
    owner = get_settings().demo_user_id if owner is None else owner
    doc = session.get(KnowledgeDoc, identity, populate_existing=True)
    if doc is None or doc.user_id != owner:
        raise HTTPException(404, '文档不存在或无权访问')
    return doc


def managed_source_path(uri: str, root: Path) -> Path | None:
    """Unlink only managed source paths, never a file:// URI or prefix sibling."""
    if uri.startswith('file://'):
        parts = urlsplit(uri)
        if parts.netloc not in ('', 'localhost') or parts.query or parts.fragment:
            return None
        candidate = Path(unquote(parts.path))
    elif not uri or uri.startswith('inline:') or '://' in uri:
        return None
    else:
        candidate = Path(uri)
    try:
        if not candidate.resolve().is_relative_to(root.resolve()):
            return None
    except (OSError, RuntimeError, ValueError):
        return None
    # An ancestor link follows its target even when unlink keeps the final
    # component lexical. Reject those links inside the managed root as well.
    for parent in candidate.absolute().parents:
        if parent == root.absolute():
            break
        if parent.is_symlink():
            return None
    # Keep the original path for unlink: following a symlink could erase a
    # different source, including another document inside the managed root.
    return candidate
