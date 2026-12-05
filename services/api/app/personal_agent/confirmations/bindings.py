"""An approval targets one persisted provider-result slot, not a global call ID."""
from fastapi import HTTPException
from ...models import Message
from ...agent_colleagues import agent_id_from_bot_id


def pending_slot(row,conversation_id,actor_id,call_id,tool,*,raw_name=None):
    if not row or row.conversation_id!=conversation_id or row.role!='tool' or row.bot_id!=agent_id_from_bot_id(actor_id):return None
    matches=[(index,item) for index,item in enumerate(row.actions or []) if item.get('tool_call_id')==call_id]
    if len(matches)!=1:return None
    index,item=matches[0]
    current_name=item.get('name') or item.get('tool')
    if item.get('type')!='confirm_pending' or current_name not in {tool,'invoke_tool','tool_invoke'}:return None
    if raw_name is not None and current_name!=raw_name:return None
    return index


def provider_binding(session,conv,action,actor_id,*,tool,verifying=False):
    call_id=action.get('tool_call_id');identity=action.get('toolMessageId')
    if call_id is None and identity is None:return {'providerCallId':None,'toolMessageId':None,'providerToolName':None}
    def deny():
        raise HTTPException(409 if verifying else 422,detail={'code':'confirmation_tool_source_changed',
            'message':'审批对应的原始工具消息缺失或已变化，请核对后重新发起。'})
    if not isinstance(call_id,str) or not call_id or not isinstance(identity,str) or not identity:deny()
    row=session.get(Message,identity,populate_existing=True)
    index=pending_slot(row,conv.id,actor_id,call_id,tool)
    if index is None:deny()
    item=row.actions[index]
    return {'providerCallId':call_id,'toolMessageId':identity,'providerToolName':item.get('name') or item.get('tool')}
