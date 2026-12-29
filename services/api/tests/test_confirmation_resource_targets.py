"""Approval selectors use actual owned records and bounded filesystem metadata."""
from copy import deepcopy
import hashlib
import asyncio
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel,Session,create_engine
from app import models as m
from app.seed import DEMO_USER
from app.agent_inbox import conversation_owner
from app.personal_agent.confirmations.contracts import prepare_confirmation,verify_confirmation
from app.personal_agent.confirmations.dispatch import dispatch_tool


@pytest.fixture
def resources(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'targets.db'))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project=m.Project(user_id=DEMO_USER,title='目标绑定',format='male_long',stage='S0_SETUP')
        bot=m.Bot(owner_user_id=DEMO_USER,name='设计同事',role_kind='designer',trust_level=1)
        target=m.Bot(owner_user_id=DEMO_USER,name='被调整同事')
        conv=m.Conversation(user_id=DEMO_USER,project_id=project.id,bot_id=bot.id)
        proposal=m.TaskProposal(type='agent_task',message='核对稿件',project_id=project.id,
            actions=[{'type':'agent.run','agentId':'qc.de_ai'}])
        skill=m.BotSkill(bot_id=bot.id,name='核对步骤',slash='check',steps_md='原步骤')
        group=m.AsyncTaskGroup(user_id=DEMO_USER,conversation_id=conv.id,title='本组')
        run=m.AgentRun(project_id=project.id,conversation_id=conv.id,agent_id='qc.de_ai',task_group_id=group.id)
        artifact=m.Artifact(project_id=project.id,type='manuscript',title='实际证据',body_markdown='已保存原稿')
        path=f'/memories/projects/{project.id}/note.md'
        memory=m.MemoryFile(path=path,user_id=DEMO_USER,project_id=project.id,content='原文',hash=hashlib.sha256('原文'.encode()).hexdigest())
        session.add_all([project,bot,target,conv,proposal,skill,group,run,memory,artifact]);session.commit()
        yield session,conv,bot,{'project':project,'bot':target,'proposal':proposal,'skill':skill,'group':group,'run':run,'memory':memory,'artifact':artifact},tmp_path
    engine.dispose()


def pending(resources,tool,args):
    session,conv,actor,*_=resources
    action=prepare_confirmation(session,conv,{'type':'confirm_required','tool':tool,'args':args},bot_id=actor.id)
    message=m.Message(conversation_id=conv.id,role='assistant',bot_id=actor.id,actions=[action])
    session.add(message);session.commit()
    return message


@pytest.mark.parametrize('tool,target,key,args',[
    ('approve_proposal','proposal','status',lambda r:{'proposal_id':r['proposal'].id}),
    ('bot_update','bot','persona',lambda r:{'bot_id':r['bot'].id,'patch':{'tone':'简洁'}}),
    ('skill_update','skill','steps_md',lambda r:{'skill_id':r['skill'].id,'steps_md':'提议步骤'}),
    ('cancel_async_task','group','status',lambda r:{'task_group_id':r['group'].id}),
])
def test_waiting_card_rejects_changed_actual_resource(resources,tool,target,key,args):
    session,conv,_,rows,_=resources
    card=pending(resources,tool,args(rows))
    record=rows[target];setattr(record,key,'paused' if target=='group' else 'changed')
    session.add(record);session.commit()
    with pytest.raises(HTTPException) as error:verify_confirmation(session,conv,card)
    assert error.value.status_code==409


@pytest.mark.parametrize('tool',['write','edit'])
def test_memory_file_changes_invalidate_both_generic_file_mutations(resources,tool):
    session,conv,_,rows,_=resources
    memory=rows['memory']
    args={'path':memory.path,'content':'提议正文'} if tool=='write' else {'path':memory.path,'old':'原文','new':'提议正文'}
    card=pending(resources,tool,args)
    memory.content='作者后来修改';memory.hash=hashlib.sha256(memory.content.encode()).hexdigest()
    session.add(memory);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_group_membership_is_bound_even_without_group_timestamp_change(resources):
    session,conv,_,rows,_=resources
    card=pending(resources,'cancel_async_task',{'task_group_id':rows['group'].id})
    session.add(m.AgentRun(project_id=conv.project_id,conversation_id=conv.id,agent_id='qc.de_ai',task_group_id=rows['group'].id))
    session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_edited_resource_ids_cannot_redirect_an_existing_proposal(resources):
    session,conv,_,rows,_=resources
    card=pending(resources,'approve_proposal',{'proposal_id':rows['proposal'].id})
    another=m.TaskProposal(type='agent_task',message='其它提案',project_id=conv.project_id,actions=deepcopy(rows['proposal'].actions))
    session.add(another);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card,edited_args={'proposal_id':another.id})


def test_mounted_source_change_or_remount_invalidates_proposal(resources):
    from app.directory_mounts import put_mount,read_text
    session,conv,_,_,folder=resources
    root=folder/'mounted';root.mkdir();source=root/'draft.md';source.write_text('原文件')
    put_mount(session,'drafts',str(root),read_only=False)
    path='/files/drafts/draft.md'
    card=pending(resources,'write',{'path':path,'content':'提议内容','expected_hash':read_text(session,path)['hash']})
    source.write_text('作者后来修改')
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_normal_dispatch_cannot_cancel_foreign_group(resources):
    session,conv,bot,_,_=resources
    group=m.AsyncTaskGroup(user_id='another-owner',title='不可取消');session.add(group);session.commit()
    async def act():
        async with conversation_owner(session,conv.id):
            return await dispatch_tool(session,conv,'cancel_async_task',{'task_group_id':group.id},bot_id=bot.id)
    with pytest.raises(HTTPException):asyncio.run(act())
    session.refresh(group);assert group.status=='running'


def test_proposal_agent_list_cannot_bypass_actor_allowed_agents(resources):
    session,_,bot,rows,_=resources
    bot.allowed_agent_ids=['qc.*'];session.add(bot)
    rows['proposal'].actions=[{'type':'agent.run','agentId':'prose.novel_body'}]
    session.add(rows['proposal']);session.commit()
    with pytest.raises(HTTPException):pending(resources,'approve_proposal',{'proposal_id':rows['proposal'].id})


def test_create_project_does_not_reuse_a_foreign_or_deleted_same_title(resources):
    session,conv,bot,_,_=resources
    foreign=m.Project(user_id='another-owner',title='同名作品',format='male_long',stage='S0_SETUP')
    session.add(foreign);session.commit()
    async def act():
        async with conversation_owner(session,conv.id):
            return await dispatch_tool(session,conv,'create_project',{'title':'同名作品','format':'male_long'},bot_id=bot.id)
    _,detail=asyncio.run(act())
    assert detail['project']['id']!=foreign.id
    assert session.get(m.Project,detail['project']['id']).user_id==conv.user_id


def test_new_project_proposal_cannot_silently_rebind_to_later_created_same_name(resources):
    session,conv,_,_,_=resources
    card=pending(resources,'create_project',{'title':'尚未创建的书','format':'male_long'})
    existing=m.Project(user_id=conv.user_id,title='尚未创建的书',format='male_long',stage='S0_SETUP')
    session.add(existing);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_current_file_reference_revocation_invalidates_immutable_quote_approval(resources):
    from app.directory_mounts import put_mount,delete_mount
    session,conv,bot,rows,folder=resources
    root=folder/'ref-files';root.mkdir();(root/'draft.md').write_text('授权原文')
    put_mount(session,'refs',str(root),read_only=True)
    ref={'id':'selected-file','kind':'file','sourceId':'/files/refs/draft.md','quote':'授权','projectId':conv.project_id}
    action=prepare_confirmation(session,conv,{'type':'confirm_required','tool':'skill_update',
        'args':{'skill_id':rows['skill'].id,'steps_md':'提议步骤'}},bot_id=bot.id,evidence=[{'kind':'context_ref','ref':ref}])
    card=m.Message(conversation_id=conv.id,role='assistant',bot_id=bot.id,actions=[action],evidence=[{'kind':'context_ref','ref':ref}])
    session.add(card);session.commit()
    delete_mount(session,'refs')
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_correction_append_binds_existing_private_note_version(resources):
    from app.bot_runtime import _correction_path
    session,conv,bot,_,_=resources
    card=pending(resources,'learn_correction',{'correction':'新的明确纠正'})
    row=m.MemoryFile(path=_correction_path(bot.id,conv),user_id=conv.user_id,project_id=conv.project_id,
        content='等待期间作者新写的纠正',hash=hashlib.sha256('等待期间作者新写的纠正'.encode()).hexdigest())
    session.add(row);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_rollback_source_history_is_bound_and_cannot_disappear_while_waiting(resources):
    session,conv,_,rows,_=resources
    art=rows['artifact']
    history=m.ArtifactVersion(artifact_id=art.id,title=art.title,status='draft',version=1,body_markdown='历史原稿')
    session.add(history);session.commit()
    card=pending(resources,'rollback_artifact',{'project_id':conv.project_id,'artifact_id':art.id,
        'expectedVersion':art.version,'version_id':history.id})
    session.delete(history);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_prompt_never_recommends_hidden_write_tools_to_readonly_colleague(resources):
    from app.bot_runtime import build_bot_system_prompt
    session,conv,bot,_,_=resources
    bot.trust_level=0;bot.tool_allowlist=['read_memory'];session.add(bot);session.commit()
    text,_=build_bot_system_prompt(session,bot,conv,skills=[])
    assert '可用 skill_save' not in text
    assert '交活必须附证据（deliver_result）' not in text
    assert '只调用本次工具Schema' in text


def test_native_prompt_distinguishes_worker_tools_from_conversation_schema(resources):
    from app.bot_runtime import build_bot_system_prompt
    from app.agent_colleagues import load_catalog_by_id,virtual_bot_from_agent
    session,conv,_,_,_=resources
    native=virtual_bot_from_agent(next(iter(load_catalog_by_id().values())))
    _,sections=build_bot_system_prompt(session,native,conv,skills=[])
    binding=next(section['text'] for section in sections if section['name']=='agent_bind')
    assert 'Worker内部工具' in binding and '本次对话' in binding


def test_scheduled_external_target_cannot_change_while_approval_waits(resources):
    session,conv,_,_,_=resources
    conv.source='feishu';conv.external_chat_id='fixture-original-chat'
    session.add(conv);session.commit()
    card=pending(resources,'follow_up',{'when':'+1h','note':'核对进展'})
    conv.external_chat_id='fixture-rebound-chat';session.add(conv);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


@pytest.mark.parametrize('changed',['persona','document','skill'])
def test_delegated_custom_role_binds_instructions_source_and_skills(resources,changed):
    session,conv,_,rows,_=resources
    target=rows['bot']
    doc=m.KnowledgeDoc(user_id=conv.user_id,title='已授权资料',doc_type='text',storage_uri='inline:授权原文')
    session.add(doc)
    target.tool_allowlist=['kb_search','kb_read','artifact_create','gate_run','done_check']
    target.execution={'enabled':True,'formats':['male_long'],'projectId':conv.project_id,'documentIds':[doc.id]}
    skill=m.BotSkill(bot_id=target.id,name='分析规则',slash='analysis',steps_md='原执行规则')
    session.add_all([target,skill]);session.commit()
    card=pending(resources,'run_agent',{'project_id':conv.project_id,'agent_id':target.id,'instruction':'核查授权资料'})
    if changed=='persona':target.persona='已改为不同分析岗位';session.add(target)
    elif changed=='document':doc.hash='new-source-hash';session.add(doc)
    else:skill.steps_md='已经变更的执行规则';session.add(skill)
    session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_group_future_plan_is_bound_before_pending_runs_are_created(resources):
    session,conv,_,rows,_=resources
    card=pending(resources,'cancel_async_task',{'task_group_id':rows['group'].id})
    group=rows['group'];group.plan_json={'tasks':[{'agent_id':'prose.novel_body','instruction':'新增后续任务'}]}
    session.add(group);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_actor_instruction_policy_change_invalidates_old_card(resources):
    session,conv,bot,rows,_=resources
    card=pending(resources,'skill_update',{'skill_id':rows['skill'].id,'steps_md':'待批准步骤'})
    bot.never_do=['不再修改执行技能'];session.add(bot);session.commit()
    with pytest.raises(HTTPException):verify_confirmation(session,conv,card)


def test_timer_control_card_cannot_change_after_scheduler_tick(resources):
    session,conv,*_=resources
    task=m.ScheduledTask(id='alarm',name='核对',owner_scope='assistant',enabled=True,
        cron_or_interval='1h',payload_template={'conversation_id':conv.id,'type':'assistant.follow_up'})
    session.add(task);session.commit()
    card=pending(resources,'manage_schedule',{'task_id':task.id,'action':'pause'})
    task.last_run_at=m.utcnow()
    session.commit()
    with pytest.raises(HTTPException) as error:verify_confirmation(session,conv,card)
    assert error.value.status_code==409
