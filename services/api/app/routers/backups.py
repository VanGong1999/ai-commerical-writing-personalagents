"""Local author backup download, preview and explicit restoration."""
from uuid import UUID
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import ConfigDict, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import defer
from sqlmodel import Session

from ..db import get_session
from ..models import BackupOperation
from ..schemas import APIModel
from ..settings import get_settings
from ..backups.archive import MAX_ARCHIVE_BYTES
from ..backups import operations as service

router = APIRouter(prefix='/backups', tags=['backups'])


class StrictInput(APIModel):
    model_config = ConfigDict(alias_generator=APIModel.model_config['alias_generator'], populate_by_name=True, extra='forbid')


class ExportIn(StrictInput):
    request_id: UUID


class PreviewIn(StrictInput):
    expected_revision: int = Field(ge=1, strict=True)


class RestoreIn(StrictInput):
    request_id: UUID
    plan_hash: str = Field(pattern='^[a-f0-9]{64}$')
    acknowledge_dependencies: StrictBool = False


def execute(session, call):
    try:
        return call()
    except service.BackupError as exc:
        session.rollback()
        raise HTTPException(exc.status, detail={'code': str(exc), 'message': str(exc)}) from None


@router.get('/status')
def backup_status(session: Session = Depends(get_session)):
    return execute(session, lambda: service.status(session, get_settings().demo_user_id))


@router.get('')
def list_operations(session: Session = Depends(get_session)):
    rows = session.execute(select(BackupOperation).options(defer(BackupOperation.package_bytes)).where(
        BackupOperation.user_id == get_settings().demo_user_id).order_by(BackupOperation.created_at.desc()).limit(20)).scalars()
    return [service.out(row) for row in rows]


@router.post('/exports')
def export(body: ExportIn, session: Session = Depends(get_session)):
    return execute(session, lambda: service.create_export(session, get_settings().demo_user_id, str(body.request_id)))


@router.post('/restores')
async def upload(file: UploadFile = File(...), session: Session = Depends(get_session)):
    try:
        raw = await file.read(MAX_ARCHIVE_BYTES + 1)
        if len(raw) > MAX_ARCHIVE_BYTES:
            raise HTTPException(413, detail={'code': 'archive_limit', 'message': 'archive_limit'})
        return execute(session, lambda: service.create_restore(session, get_settings().demo_user_id, raw))
    finally:
        await file.close()


@router.get('/{identity}')
def operation(identity: str, session: Session = Depends(get_session)):
    return execute(session, lambda: service.out(service.owned(session, identity, get_settings().demo_user_id)))


@router.get('/{identity}/download')
def download(identity: str, session: Session = Depends(get_session)):
    raw, name = execute(session, lambda: service.download(session, get_settings().demo_user_id, identity))
    return Response(raw, media_type='application/zip', headers={
        'Content-Disposition': f'attachment; filename="{name}"', 'Cache-Control': 'no-store'})


@router.post('/{identity}/preview')
def preview(identity: str, body: PreviewIn, session: Session = Depends(get_session)):
    return execute(session, lambda: service.refresh_preview(session, get_settings().demo_user_id, identity, body.expected_revision))


@router.post('/{identity}/restore')
def restore(identity: str, body: RestoreIn, session: Session = Depends(get_session)):
    return execute(session, lambda: service.confirm_restore(session, get_settings().demo_user_id, identity,
                   body.model_dump(by_alias=True, mode='json')))


@router.delete('/{identity}')
def discard(identity: str, session: Session = Depends(get_session)):
    return execute(session, lambda: service.discard(session, get_settings().demo_user_id, identity))
