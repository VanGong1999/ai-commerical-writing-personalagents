"""Author-only deterministic manuscript import; no agent or background job dispatch."""
from typing import Literal
from uuid import UUID
from urllib.parse import quote
from fastapi import APIRouter,Depends,File,Form,HTTPException,UploadFile,Query
from fastapi.responses import Response
from pydantic import ConfigDict,Field,StrictBool
from sqlalchemy import func
from sqlmodel import Session,select
from ..db import get_session
from ..models import ManuscriptImport,utcnow
from ..schemas import APIModel
from ..seed import DEMO_USER
from ..manuscript_import_parse import MAX_BYTES,ImportParseError
from .. import manuscript_imports as service

router=APIRouter(prefix='/manuscript-imports',tags=['manuscript-imports'])


class StrictModel(APIModel):
    model_config=ConfigDict(alias_generator=APIModel.model_config['alias_generator'],populate_by_name=True,extra='forbid')


class Mapping(StrictModel):
    section_id:str=Field(min_length=32,max_length=32)
    number:int=Field(ge=1,le=1000000,strict=True)
    title:str=Field(min_length=1,max_length=200)
    enabled:StrictBool=True


class PreviewIn(StrictModel):
    expected_revision:int=Field(ge=0,strict=True)
    project_id:str|None=Field(default=None,max_length=100)
    format:Literal['manju','duanju','short_novel','male_long','female_long','ip_adapt']
    title:str=Field(min_length=1,max_length=200)
    mappings:list[Mapping]=Field(default_factory=list,max_length=2000)


class Decision(StrictModel):
    section_id:str=Field(min_length=32,max_length=32)
    action:Literal['create','replace','copy','skip']
    target_id:str|None=Field(default=None,max_length=100)


class CommitIn(StrictModel):
    plan_hash:str=Field(pattern='^[a-f0-9]{64}$')
    request_id:UUID
    decisions:list[Decision]=Field(default_factory=list,max_length=2000)


@router.post('')
async def upload(file:UploadFile=File(...),encoding:str=Form('auto'),split_mode:str=Form('auto'),session:Session=Depends(get_session)):
    raw=await file.read(MAX_BYTES+1)
    try:return service.create_draft(session,file.filename,raw,encoding,split_mode)
    except ImportParseError as exc:session.rollback();raise HTTPException(422,detail={'code':str(exc),'message':str(exc)}) from exc
    finally:await file.close()


@router.get('')
def list_drafts(session:Session=Depends(get_session)):
    rows=session.exec(select(ManuscriptImport.id,ManuscriptImport.filename,ManuscriptImport.status,ManuscriptImport.created_at).where(
        ManuscriptImport.user_id==DEMO_USER,
        (ManuscriptImport.status=='committed')|((ManuscriptImport.status=='pending')&(ManuscriptImport.expires_at>utcnow()))).order_by(ManuscriptImport.created_at.desc()).limit(20))
    return [{'id':r[0],'filename':r[1],'status':r[2],'createdAt':service.iso_timestamp(r[3])} for r in rows]


@router.get('/{identity}')
def get_draft(identity:str,session:Session=Depends(get_session)):
    return service.draft_out(service.owned(session,identity,expired=True))


@router.post('/{identity}/preview')
def preview(identity:str,body:PreviewIn,session:Session=Depends(get_session)):
    try:return service.preview(session,service.owned(session,identity),body.model_dump(by_alias=True,exclude_none=True))
    except Exception:session.rollback();raise


@router.post('/{identity}/commit')
def commit(identity:str,body:CommitIn,session:Session=Depends(get_session)):
    try:return service.commit(session,service.owned(session,identity),body.model_dump(by_alias=True,mode='json',exclude_none=True))
    except Exception:session.rollback();raise


@router.get('/{identity}/sections/{section_id}')
def section_page(identity:str,section_id:str,offset:int=Query(0,ge=0),limit:int=Query(2000,ge=1,le=4000),session:Session=Depends(get_session)):
    from ..memory_read_pages import _fit_text
    row=service.owned(session,identity,expired=True)
    if row.source_deleted:service.fail('import_source_deleted',410)
    section=next((s for s in row.sections_json if s['sectionId']==section_id),None)
    if section is None:service.fail('import_section_not_found',404)
    length=section['end']-section['start']
    if offset>length:service.fail('import_section_offset_invalid',422)
    count=min(limit,length-offset)
    text=session.exec(select(func.substr(ManuscriptImport.source_text,section['start']+offset+1,count)).where(ManuscriptImport.id==identity)).one()
    def build(stop):
        end=offset+stop
        return {'sectionId':section_id,'content':text[:stop],'offset':offset,'endOffset':end,'totalChars':length,
            'offsetUnit':'unicode_codepoint','contentHash':section['bodyHash'],'nextOffset':end if end<length else None}
    return _fit_text(text,0,len(text),build,8192)


@router.get('/{identity}/source')
def download_source(identity:str,session:Session=Depends(get_session)):
    row=service.owned(session,identity,expired=True)
    if row.source_deleted:service.fail('import_source_deleted',410)
    return Response(row.raw_source,media_type='application/octet-stream',headers={
        'Content-Disposition':"attachment; filename*=UTF-8''"+quote(row.filename,safe='')})


@router.delete('/{identity}')
def discard(identity:str,session:Session=Depends(get_session)):
    row=service.owned(session,identity,expired=True)
    if row.status!='pending':service.fail('import_already_committed')
    return service.discard_pending(session,row)


@router.delete('/{identity}/source')
def delete_source(identity:str,session:Session=Depends(get_session)):
    return service.delete_source(session,service.owned(session,identity,expired=True))
