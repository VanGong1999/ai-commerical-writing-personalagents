"""Local user's approval preference; never accepted through Agent tools."""
from fastapi import APIRouter,Depends
from sqlmodel import Session
from ..db import get_session
from ..seed import DEMO_USER
from ..personal_agent.confirmations.policy import ApprovalPolicyIn,read_policy,save_policy

router=APIRouter(prefix='/settings/approval-policy',tags=['settings'])


@router.get('')
def get_approval_policy(session:Session=Depends(get_session)):
    return read_policy(session,DEMO_USER)


@router.patch('')
def patch_approval_policy(body:ApprovalPolicyIn,session:Session=Depends(get_session)):
    return save_policy(session,DEMO_USER,body)
