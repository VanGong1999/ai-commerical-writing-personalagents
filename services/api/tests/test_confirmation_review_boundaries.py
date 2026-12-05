"""Final review regressions against actual SQLite, services and control routes."""
import asyncio
from copy import deepcopy
import pytest
from fastapi import HTTPException
from sqlmodel import select
from app import models as m
from app.agent_inbox import conversation_owner
from app.personal_agent.confirmations.contracts import prepare_confirmation,verify_confirmation
from app.personal_agent.confirmations.dispatch import dispatch_tool
from app.personal_agent.confirmations.execution import execute_confirmation
from test_confirmation_resource_targets import resources,pending


def invoke(resources,name,args):
    session,conv,bot,*_=resources
    async def run():
        async with conversation_owner(session,conv.id):
            return await dispatch_tool(session,conv,name,args,bot_id=bot.id)
    return asyncio.run(run())


def test_slash_stop_cannot_control_an_agent_outside_actor_scope(resources):
    from app.routers.personal_agent import chat_conversation
    from app.schemas import ChatConversationIn
    session,conv,bot,rows,_=resources
    bot.trust_level=2;bot.tool_allowlist=['stop_agent'];bot.allowed_agent_ids=['writer.chapter']
    session.add(bot);session.commit()
    with pytest.raises(HTTPException):
        asyncio.run(chat_conversation(conv.id,ChatConversationIn(message='/stop '+rows['run'].id),session))
    session.refresh(rows['run']);assert rows['run'].status=='queued'


@pytest.mark.parametrize('tool,group',[('agent_inspect',False),('check_async_task',False),('check_async_task',True)])
def test_readonly_inspection_cannot_read_an_out_of_scope_agent(resources,tool,group):
    session,_,bot,rows,_=resources
    bot.trust_level=0;bot.tool_allowlist=[tool];bot.allowed_agent_ids=['writer.chapter']
    session.add(bot);session.commit()
    with pytest.raises(HTTPException):invoke(resources,tool,{'task_group_id':rows['group'].id} if group else {'run_id':rows['run'].id})


def test_instance_listing_filters_owner_and_agent_before_exposing_results(resources):
    session,conv,bot,rows,_=resources
    bot.trust_level=0;bot.tool_allowlist=['agent_ps'];bot.allowed_agent_ids=['writer.chapter']
    own=m.AgentRun(project_id=conv.project_id,conversation_id=conv.id,agent_id='writer.chapter')
    foreign=m.Project(user_id='other-owner',title='私密项目',format='male_long',stage='S0_SETUP')
    secret=m.AgentRun(project_id=foreign.id,agent_id='writer.chapter')
    session.add_all([bot,own,foreign,secret]);session.commit()
    _,detail=invoke(resources,'agent_ps',{})
    assert {r['runId'] for r in detail['instances']}=={own.id}


@pytest.mark.parametrize('trust,allow',[(2,['read_memory']),(1,['run_agent','steer_agent'])])
@pytest.mark.parametrize('active',[True,False])
def test_old_subscription_never_bypasses_current_dispatch_policy(resources,trust,allow,active):
    from app.thread_router import upsert_subscription,project_thread_key,route_user_message
    session,conv,bot,rows,_=resources
    bot.trust_level=trust;bot.tool_allowlist=allow
    run=rows['run'];run.status='running' if active else 'succeeded'
    session.add_all([bot,run]);session.commit()
    sub=upsert_subscription(session,thread_key=project_thread_key(conv.project_id),conversation_id=conv.id,
        run_id=run.id,agent_id=run.agent_id,project_id=conv.project_id)
    if not active:sub.status='completed';session.add(sub);session.commit()
    route=route_user_message(session,conversation_id=conv.id,project_id=conv.project_id,message='继续改这一版',force_continue=not active)
    assert route['action']=='wake_chief'
    assert list(session.exec(select(m.AgentEvent).where(m.AgentEvent.source=='steer')))==[]


def test_readonly_knowledge_role_cannot_prepare_executable_self_dispatch(resources):
    session,conv,bot,_,_=resources
    doc=m.KnowledgeDoc(user_id=conv.user_id,title='授权资料',doc_type='text',storage_uri='inline:正文')
    session.add(doc)
    bot.trust_level=0;bot.tool_allowlist=['kb_search','kb_read','artifact_create','gate_run','done_check']
    bot.execution={'enabled':True,'projectId':conv.project_id,'formats':['male_long'],'documentIds':[doc.id]}
    session.add(bot);session.commit()
    with pytest.raises(HTTPException):
        prepare_confirmation(session,conv,{'type':'confirm_required','tool':'run_agent','args':{
            'agent_id':bot.id,'project_id':conv.project_id,'instruction':'核查资料'},'knowledgeDispatch':True,
            'knowledgeSources':[],'editable':False},bot_id=bot.id)


@pytest.mark.parametrize('edit',[{'key':'another'},{'op':'clear'}])
def test_scratchpad_edit_must_not_switch_key_or_operation(resources,edit):
    session,conv,*_=resources
    card=pending(resources,'scratchpad',{'op':'set','key':'note','value':'建议'})
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card,edited_args=edit)


def test_pending_scratchpad_clear_does_not_erase_later_author_notes(resources):
    session,conv,*_=resources
    card=pending(resources,'scratchpad',{'op':'clear'})
    conv.scratchpad={'later':'作者新增'};session.add(conv);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_revoked_timer_does_not_consume_a_manual_decision(resources):
    from app.personal_agent.confirmations.policy import save_policy,ApprovalPolicyIn
    session,conv,bot,*_=resources
    save_policy(session,conv.user_id,ApprovalPolicyIn(mode='timeout',timeoutMinutes=1))
    card=pending(resources,'routine_create',{'name':'授权竞争','cron':'1h','prompt':'核对'})
    save_policy(session,conv.user_id,ApprovalPolicyIn(mode='manual'))
    async def automatic():
        async with conversation_owner(session,conv.id):
            return await execute_confirmation(session,conv,card,approve=True,automatic=True)
    with pytest.raises(HTTPException):asyncio.run(automatic())
    session.refresh(card);assert card.actions[0]['type']=='confirm_required'
    async def manual():
        async with conversation_owner(session,conv.id):
            return await execute_confirmation(session,conv,card,approve=True)
    assert asyncio.run(manual())['status']=='completed'


def test_consultation_persists_request_without_inline_model_or_fake_answer(resources):
    session,conv,_,rows,_=resources
    _,detail=invoke(resources,'ask_bot',{'bot_id':rows['bot'].id,'question':'请核对资料'})
    assert detail.get('consultationStatus')=='pending'
    assert not detail.get('answer')
    event=session.get(m.AgentEvent,detail['consultation_event_id'])
    assert event.status=='pending' and event.conversation_id==detail['consultation_conversation_id']
    assert event.payload['reply_to_conversation_id']==conv.id


def test_agent_status_and_group_lists_also_obey_agent_scope(resources):
    session,_,bot,rows,_=resources
    bot.trust_level=0;bot.tool_allowlist=['agent_status','list_async_tasks'];bot.allowed_agent_ids=['writer.chapter']
    session.add(bot);session.commit()
    with pytest.raises(HTTPException):invoke(resources,'agent_status',{'run_id':rows['run'].id})
    _,detail=invoke(resources,'list_async_tasks',{'scope':'global'})
    assert detail['groups']==[]


def test_scratchpad_value_edit_has_an_actual_completed_receipt(resources):
    session,conv,*_=resources
    card=pending(resources,'scratchpad',{'op':'set','key':'note','value':'建议'})
    async def run():
        async with conversation_owner(session,conv.id):
            return await execute_confirmation(session,conv,card,approve=True,edited_args={'value':'作者明确批准的新值'})
    result=asyncio.run(run())
    assert result['status']=='completed'
    session.refresh(conv);assert conv.scratchpad['note']=='作者明确批准的新值'


def test_control_rechecks_actual_revocation_after_durable_receipt_claim(resources):
    from sqlalchemy import event
    from sqlmodel import Session
    from app.routers.personal_agent import chat_conversation
    from app.schemas import ChatConversationIn
    session,conv,bot,rows,_=resources
    bot.trust_level=2;bot.tool_allowlist=['stop_agent'];session.add(bot);session.commit()
    revoked=[]
    def revoke_after_claim(committed):
        if revoked:return
        with Session(session.get_bind()) as other:
            claim=other.exec(select(m.AgentEvent).where(m.AgentEvent.conversation_id==conv.id,m.AgentEvent.status=='control_processing')).first()
            if claim:
                current=other.get(m.Bot,bot.id);current.status='paused';other.add(current);other.commit();revoked.append(True)
    event.listen(session,'after_commit',revoke_after_claim)
    with pytest.raises(HTTPException):asyncio.run(chat_conversation(conv.id,ChatConversationIn(message='/stop '+rows['run'].id),session))
    assert revoked
    session.refresh(rows['run']);assert rows['run'].status=='queued'
    claim=session.exec(select(m.AgentEvent).where(m.AgentEvent.conversation_id==conv.id)).first()
    assert claim.status=='failed'


def test_proposal_only_subscription_gets_a_durable_card_without_model_calls(resources):
    from app.thread_router import upsert_subscription,project_thread_key,route_user_message
    from app.agent_inbox import submit_event
    from app.chief_runner import run_conversation_turns
    session,conv,bot,rows,_=resources
    bot.trust_level=1;bot.tool_allowlist=['run_agent'];run=rows['run'];run.status='succeeded'
    session.add_all([bot,run]);session.commit()
    sub=upsert_subscription(session,thread_key=project_thread_key(conv.project_id),conversation_id=conv.id,
        run_id=run.id,agent_id=run.agent_id,project_id=conv.project_id)
    sub.status='completed';session.add(sub);session.commit()
    route=route_user_message(session,conversation_id=conv.id,project_id=conv.project_id,message='继续核对',force_continue=True)
    request=route['requestedDispatch'];assert request['tool']=='run_agent'
    submit_event(session,conversation_id=conv.id,source='web',payload={'message':'继续核对','requestedDispatch':request})
    result=asyncio.run(run_conversation_turns(session,conv.id))
    assert result['events']==1
    cards=[row for row in session.exec(select(m.Message).where(m.Message.conversation_id==conv.id))
           if any(a.get('type')=='confirm_required' for a in row.actions)]
    assert len(cards)==1 and cards[0].actions[0]['args']['agent_id']==run.agent_id
    assert cards[0].actions[0]['args']['parent_run_id']==run.id
    assert len(list(session.exec(select(m.AgentRun))))==1
    async def approve():
        async with conversation_owner(session,conv.id):
            return await execute_confirmation(session,conv,cards[0],approve=True)
    result=asyncio.run(approve())
    assert result['status']=='completed',result
    child=session.get(m.AgentRun,result['toolResult']['run_id'])
    assert child.parent_run_id==run.id and child.agent_id==run.agent_id


def test_withdrawing_timer_after_claim_releases_card_for_manual_choice(resources):
    from datetime import timedelta
    from sqlalchemy import event
    from sqlmodel import Session
    from app.personal_agent.confirmations.policy import save_policy,ApprovalPolicyIn
    session,conv,_,_,_=resources
    save_policy(session,conv.user_id,ApprovalPolicyIn(mode='timeout',timeoutMinutes=1))
    card=pending(resources,'routine_create',{'name':'认领后撤销自动授权','cron':'1h','prompt':'核对'})
    action=deepcopy(card.actions[0]);action['confirmation']['createdAt']=(m.utcnow()-timedelta(minutes=2)).isoformat()
    card.actions=[action];session.add(card);session.commit()
    revoked=[]
    def withdraw(committed):
        if revoked:return
        with Session(session.get_bind()) as other:
            claimed=other.get(m.Message,card_id)
            if claimed.actions[0]['type']=='confirm_executing':
                save_policy(other,owner,ApprovalPolicyIn(mode='manual'));revoked.append(True)
    card_id=card.id;owner=conv.user_id
    event.listen(session,'after_commit',withdraw)
    async def decide(automatic):
        async with conversation_owner(session,conv.id):
            return await execute_confirmation(session,conv,card,approve=True,automatic=automatic)
    with pytest.raises(HTTPException):asyncio.run(decide(True))
    assert revoked
    session.refresh(card);assert card.actions[0]['type']=='confirm_required'
    assert list(session.exec(select(m.ScheduledTask)))==[]
    assert asyncio.run(decide(False))['status']=='completed'
    assert len(list(session.exec(select(m.ScheduledTask))))==1


def test_inspection_cannot_expose_out_of_scope_future_group_plan(resources):
    session,_,bot,rows,_=resources
    bot.trust_level=0;bot.tool_allowlist=['check_async_task'];bot.allowed_agent_ids=['writer.chapter']
    session.delete(rows['run'])
    rows['group'].plan_json={'tasks':[{'agent_id':'qc.de_ai','instruction':'尚未运行的受限计划'}]}
    session.add_all([bot,rows['group']]);session.commit()
    with pytest.raises(HTTPException):invoke(resources,'check_async_task',{'task_group_id':rows['group'].id})


def test_pending_continuation_binds_parent_output_versions(resources):
    session,conv,_,rows,_=resources
    parent=rows['run'];parent.status='succeeded';parent.output_artifact_ids=[rows['artifact'].id]
    session.add(parent);session.commit()
    card=pending(resources,'run_agent',{'project_id':conv.project_id,'agent_id':parent.agent_id,
        'instruction':'继续核对上一版','parent_run_id':parent.id})
    rows['artifact'].version+=1;session.add(rows['artifact']);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)
