"""Real mutations must report resources; successful advice is not a write receipt."""
import asyncio
import pytest
from app import models as m
from app.agent_inbox import conversation_owner
from app.personal_agent.confirmations.execution import execute_confirmation
from test_confirmation_resource_targets import resources,pending


def execute(resources,card):
    session,conv,*_=resources
    async def run():
        async with conversation_owner(session,conv.id):
            return await execute_confirmation(session,conv,card,approve=True)
    return asyncio.run(run())


@pytest.mark.parametrize('tool,make_args,check',[
    ('bot_update',lambda r:{'bot_id':r['bot'].id,'patch':{'tone':'新的语气'}},lambda s,r: s.get(m.Bot,r['bot'].id).tone=='新的语气'),
    ('skill_update',lambda r:{'skill_id':r['skill'].id,'steps_md':'新的执行步骤'},lambda s,r:s.get(m.BotSkill,r['skill'].id).steps_md=='新的执行步骤'),
    ('cancel_async_task',lambda r:{'task_group_id':r['group'].id},lambda s,r:s.get(m.AsyncTaskGroup,r['group'].id).status=='cancelled'),
    ('halt_pipeline',lambda r:{'run_id':r['run'].id,'reason':'暂停检查'},lambda s,r:s.get(m.AgentRun,r['run'].id).status=='cancelled'),
    ('create_project',lambda r:{'title':'批准后新建','format':'male_long'},lambda s,r:True),
    ('follow_up',lambda r:{'when':'+1h','note':'核对本项目'},lambda s,r:True),
    ('learn_correction',lambda r:{'correction':'作者明确修改称呼','context':'当前作品'},lambda s,r:True),
    ('deliver_result',lambda r:{'summary':'结果消息','evidence':[{'kind':'artifact','id':r['artifact'].id}]},lambda s,r:True),
])
def test_actual_successful_mutators_have_completed_receipts(resources,tool,make_args,check):
    session,_,_,rows,_=resources
    card=pending(resources,tool,make_args(rows))
    result=execute(resources,card)
    assert result['status']=='completed' and result['executed'],result
    session.expire_all();assert check(session,rows)
    if tool=='create_project':assert session.get(m.Project,result['toolResult']['project']['id']) is not None
    if tool=='follow_up':assert session.get(m.ScheduledTask,result['toolResult']['task_id']) is not None
    if tool=='learn_correction':assert session.get(m.MemoryFile,result['toolResult']['path']) is not None
    if tool=='deliver_result':assert session.get(m.Message,result['toolResult']['delivery_message_id']) is not None


def test_halt_without_any_actual_target_does_not_claim_success(resources):
    session,conv,actor,_,_=resources
    from app.bot_runtime import execute_bot_tool
    async def run():
        async with conversation_owner(session,conv.id):
            return await execute_bot_tool('halt_pipeline',{'reason':'缺少明确目标'},session,conv,actor)
    text,detail=asyncio.run(run())
    assert detail.get('error')=='halt_target_required' and not detail.get('halt'),text


def test_failed_file_edit_reports_failed_not_unknown(resources):
    _,_,_,rows,_=resources
    card=pending(resources,'edit',{'path':rows['memory'].path,'old':'原文不存在的片段','new':'不应生效'})
    result=execute(resources,card)
    assert result['status']=='failed' and not result['executed']
    assert result['toolResult']['error']=='no_match'
