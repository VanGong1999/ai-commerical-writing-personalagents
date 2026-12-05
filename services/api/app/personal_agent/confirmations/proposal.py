"""Preserve provider call identity when pausing a Bot's model batch."""
from ...personal_agent_output import IncompleteAgentOutput
from ...trust_policy import veto_window_applies


def save_bot_confirmation(session,conv,bot,calls,index,name,args,text,reason):
    from ...routers.personal_agent import _append_message
    tcid=calls[index].get('id')
    if not tcid:raise IncompleteAgentOutput('待审批工具缺少调用 ID，本轮未执行工具。')
    veto=veto_window_applies(reason,bot.trust_level)
    selected_message=None
    for position,call in enumerate(calls):
        selected=position==index
        row=_append_message(session,conv.id,'tool','等待用户确认' if selected else '同轮其他调用已挂起',
            bot_id=bot.id,actions=[{'type':'confirm_pending' if selected else 'paused_for_confirm',
                'tool_call_id':call['id'],'name':(call.get('function')or{}).get('name'),
                'bot_id':bot.id}])
        if selected:selected_message=row
    action={'type':'confirm_required','tool':name,'args':args,'message':text,'bot_id':bot.id,
            'tool_call_id':tcid,'toolMessageId':selected_message.id,'paused_tool_call_ids':[call['id'] for pos,call in enumerate(calls) if pos!=index],
            'veto_window':veto,'veto_window_min':bot.veto_window_min if veto else None,'editable':True}
    return _append_message(session,conv.id,'assistant',text,actions=[action],bot_id=bot.id,final_reply=True)
