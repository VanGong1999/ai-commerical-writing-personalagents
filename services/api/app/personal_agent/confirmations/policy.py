"""Explicit, revocable user choice for unattended approval; no environment opt-in."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,StrictInt,ValidationError
from ...models import AppSetting,new_id,utcnow

KEY_PREFIX='personal_agent.approval.'


class ApprovalPolicyIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    mode:Literal['manual','veto','timeout']='manual'
    timeoutMinutes:StrictInt=Field(default=10,ge=1,le=1440)


def read_policy(session,owner):
    row=session.get(AppSetting,KEY_PREFIX+owner,populate_existing=True)
    value=row.value_json if row and isinstance(row.value_json,dict) else {}
    try:
        policy=ApprovalPolicyIn.model_validate({key:value[key] for key in ('mode','timeoutMinutes') if key in value})
    except (ValidationError,TypeError):
        policy=ApprovalPolicyIn()
    grant=value.get('grantId')
    if not isinstance(grant,str) or not grant:policy=ApprovalPolicyIn()
    return {**policy.model_dump(),'grantId':grant if isinstance(grant,str) else None}


def save_policy(session,owner,policy:ApprovalPolicyIn):
    current=read_policy(session,owner)
    if current['grantId'] and all(current[key]==value for key,value in policy.model_dump().items()):return current
    row=session.get(AppSetting,KEY_PREFIX+owner) or AppSetting(key=KEY_PREFIX+owner)
    row.value_json={**policy.model_dump(),'grantId':new_id()}
    row.updated_at=utcnow();session.add(row);session.commit()
    return read_policy(session,owner)
