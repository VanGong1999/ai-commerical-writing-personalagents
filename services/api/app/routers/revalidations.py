from fastapi import APIRouter,Depends
from sqlmodel import Session
from ..db import get_session
from ..settings import get_settings
from ..revalidations import RevalidationRequest,revalidation_context,submit_revalidation,revalidation_admission

router=APIRouter(tags=['revalidations'])
@router.get('/runs/{run_id}/revalidation-context')
def context(run_id:str,session:Session=Depends(get_session)):
    return revalidation_context(session,run_id,get_settings().demo_user_id)
@router.post('/runs/{run_id}/revalidations')
def submit(run_id:str,body:RevalidationRequest,session:Session=Depends(get_session)):
    return submit_revalidation(session,run_id,get_settings().demo_user_id,body)
@router.get('/runs/{run_id}/revalidation-admission')
def admission(run_id:str,job_id:str,session:Session=Depends(get_session)):
    return revalidation_admission(session,run_id,job_id,get_settings().demo_user_id)
