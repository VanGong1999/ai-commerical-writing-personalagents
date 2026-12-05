"""Durable consultation requests; answers belong to their own inbox turn."""
from ...models import Conversation
from ...agent_inbox import submit_event
from ...context_refs import current_turn_refs


def enqueue_consultation(session,conv,actor,target,question,detail):
    dm=Conversation(source=conv.source,user_id=conv.user_id,project_id=conv.project_id,
        title=f'咨询：{actor.name} → {target.name}',kind='dm',bot_id=target.id)
    session.add(dm);session.flush()
    knowledge=bool((target.execution or {}).get('enabled'))
    event=submit_event(session,conversation_id=dm.id,source='bot_delegate',target_bot_id=target.id,
        admitted_knowledge_ids=[target.id] if knowledge else [],
        payload={'message':f'[咨询自 {actor.name}] {question}','from_bot_id':actor.id,
            'from_conversation_id':conv.id,'reply_to_conversation_id':conv.id,
            **({'contextRefs':current_turn_refs(conv.id)} if knowledge else {})})
    detail.update(target_bot_id=target.id,consultation_conversation_id=dm.id,
        consultation_event_id=event.id,consultationStatus='pending')
    return f'已提交给「{target.name}」，等待回答或审批。[查看咨询会话](/agent?c={dm.id})',detail
