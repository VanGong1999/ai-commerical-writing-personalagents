"""Write barriers shared by tools, workers, and API entrypoints."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import update
from sqlmodel import Session, select

from .models import Artifact, Project


def guard_project_write(session: Session, project_id: str | None, *, allow_missing: bool = False, lock: bool = True) -> None:
    if not project_id:
        return
    # Acquire the same row lock as trash, including SQLite's writer lock. A
    # cached ORM object is insufficient: it may predate another request's trash.
    with session.no_autoflush:
        if not lock:
            row = session.exec(select(Project.id, Project.deleted_at).where(Project.id == project_id)).first()
            if row and row[1] is None:
                return
            exists = row[0] if row else None
        else:
            claimed = session.execute(update(Project).where(
                Project.id == project_id, Project.deleted_at.is_(None),
            ).values(deleted_at=Project.deleted_at).execution_options(synchronize_session=False))
            if claimed.rowcount == 1:
                return
            exists = session.exec(select(Project.id).where(Project.id == project_id)).first()
    if exists is not None:
        raise HTTPException(409, detail={'code': 'project_trashed', 'message': '项目已移至回收站，请先恢复'})
    if not allow_missing:
        raise HTTPException(404, detail='project not found')


def guard_artifact_write(session: Session, artifact: Artifact, *, lock: bool = True) -> None:
    guard_project_write(session, artifact.project_id, lock=lock)
    with session.no_autoflush:
        if not lock:
            row = session.exec(select(Artifact.deleted_at).where(Artifact.id == artifact.id)).first()
            if row is None:
                return
            raise HTTPException(409, detail={'code': 'artifact_trashed', 'message': '产物已移至回收站，请先恢复'})
        claimed = session.execute(update(Artifact).where(
            Artifact.id == artifact.id, Artifact.deleted_at.is_(None),
        ).values(deleted_at=Artifact.deleted_at).execution_options(synchronize_session=False))
    if claimed.rowcount != 1:
        raise HTTPException(409, detail={'code': 'artifact_trashed', 'message': '产物已移至回收站，请先恢复'})
