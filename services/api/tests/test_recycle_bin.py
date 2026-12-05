import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine, select

from app.models import Project, Artifact, ArtifactVersion, ProjectSnapshot, Job, AgentRun, ActivityLog
from app.routers import projects
from app.schemas import PatchProjectIn, PatchArtifactIn, CreateArtifactIn


@pytest.fixture
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'trash.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(Project(id='p', user_id='demo', title='作品', format='manju', stage='S0',
                      cover_meta={'logline':'原始梗概', 'platform':'保留平台'}))
        s.add(Artifact(id='a', project_id='p', title='正文', type='other', version=3, body_markdown='正文', status='adopted'))
        s.add(ArtifactVersion(id='v', artifact_id='a', version=3, title='正文', status='adopted', body_markdown='正文'))
        s.add(ProjectSnapshot(id='snap', project_id='p', name='备份', stage='S0', status='active'))
        s.add(Job(id='j', project_id='p', type='agent', user_id='demo', status='running'))
        s.add(AgentRun(id='r', project_id='p', agent_id='writer', status='running', lease_version=7))
        s.commit()
        yield s
    engine.dispose()


def test_project_trash_restore_preserves_versions_snapshots_and_stops_work(session):
    projects.delete_project('p', session)
    assert session.get(Project, 'p') is not None
    assert session.get(Project, 'p').deleted_at is not None
    assert projects.list_projects(session=session) == []
    assert [p.id for p in projects.list_projects(trash=True, session=session)] == ['p']
    assert session.get(Artifact, 'a').version == 3
    assert session.get(ArtifactVersion, 'v').body_markdown == '正文'
    assert session.get(ProjectSnapshot, 'snap') is not None
    audit = session.exec(select(ActivityLog).where(ActivityLog.action == 'project_trash')).one()
    assert audit.detail['manifest'] == {'artifactVersions': {'a': 3}, 'versionSnapshotIds': ['v'],
                                        'projectSnapshotIds': ['snap'], 'referencesRetained': True}
    assert session.get(Job, 'j').status == 'cancelled'
    run = session.get(AgentRun, 'r')
    assert run.status == 'cancelled' and run.lease_version == 8 and run.control_signal == 'stop'
    with pytest.raises(HTTPException):
        projects.create_artifact('p', CreateArtifactIn(type='other', title='迟到的写入'), session)
    restored = projects.restore_project('p', session)
    assert restored.deleted_at is None and restored.status == 'active'
    assert session.get(Artifact, 'a').version == 3
    assert session.get(Job, 'j').status == 'cancelled'
    assert len(projects.list_projects(session=session)) == 1


def test_artifact_trash_restore_and_explicit_purge(session):
    with pytest.raises(HTTPException):
        projects.purge_artifact('p', 'a', session)
    projects.delete_artifact('p', 'a', session)
    assert session.get(Artifact, 'a').deleted_at is not None
    assert projects.list_artifacts('p', type=None, session=session) == []
    assert [a.id for a in projects.list_artifacts('p', type=None, trash=True, session=session)] == ['a']
    with pytest.raises(HTTPException):
        projects.patch_artifact('p', 'a', PatchArtifactIn(title='迟到编辑'), session)
    projects.restore_artifact('p', 'a', session)
    assert session.get(Artifact, 'a').status == 'adopted'
    assert session.get(Artifact, 'a').version == 3
    projects.delete_artifact('p', 'a', session)
    projects.purge_artifact('p', 'a', session)
    assert session.get(Artifact, 'a') is None and session.get(ArtifactVersion, 'v') is None
    assert session.get(ProjectSnapshot, 'snap') is not None
    assert any(a.action == 'artifact_purge' for a in session.exec(select(ActivityLog)))


def test_project_purge_requires_trash_and_audits_scope(session):
    with pytest.raises(HTTPException):
        projects.purge_project('p', session)
    projects.delete_project('p', session)
    projects.purge_project('p', session)
    assert session.get(Project, 'p') is None and session.get(Artifact, 'a') is None
    assert session.get(ArtifactVersion, 'v') is None and session.get(ProjectSnapshot, 'snap') is None
    audit = session.exec(select(ActivityLog).where(ActivityLog.action == 'project_purge')).one()
    assert audit.detail['deletedProjectId'] == 'p' and audit.project_id is None


def test_synopsis_compare_and_swap_preserves_draft_and_other_metadata(session):
    projects.patch_project('p', PatchProjectIn(cover_meta={'logline':'新梗概'}, expected_logline='原始梗概'), session)
    assert session.get(Project, 'p').cover_meta == {'logline':'新梗概', 'platform':'保留平台'}
    with pytest.raises(HTTPException) as conflict:
        projects.patch_project('p', PatchProjectIn(cover_meta={'logline':'旧页覆盖'}, expected_logline='原始梗概'), session)
    assert conflict.value.status_code == 409
    assert session.get(Project, 'p').cover_meta['logline'] == '新梗概'


def test_snapshot_restore_trashes_newer_drafts_and_keeps_prior_trash_in_undo(session):
    from app.models import utcnow
    session.add(Artifact(id='already-trash', project_id='p', title='旧回收稿', type='other', deleted_at=utcnow()))
    session.commit()
    projects.restore_snapshot('p', 'snap', session)
    assert session.get(Artifact, 'a') is not None
    assert session.get(Artifact, 'a').deleted_at is not None
    assert session.get(ArtifactVersion, 'v') is not None
    assert session.get(Job, 'j').status == 'cancelled'
    undo = session.exec(select(ProjectSnapshot).where(ProjectSnapshot.name == '回滚前自动快照')).one()
    projects.restore_snapshot('p', undo.id, session)
    assert session.get(Artifact, 'a').deleted_at is None
    assert session.get(Artifact, 'already-trash').deleted_at is not None


def test_project_trash_disables_all_bound_schedules_and_restore_keeps_them_off(session):
    from app.models import ScheduledTask, Conversation
    session.add(Conversation(id='linked-conversation', project_id='p', user_id='demo', title='项目例程'))
    tasks = [
        ScheduledTask(id='direct', name='项目周期任务', cron_or_interval='1h', enabled=True,
                      payload_template={'projectId':'p'}),
        ScheduledTask(id='nested', name='Dream', cron_or_interval='1h', enabled=True,
                      payload_template={'input':{'project_id':'p'}}),
        ScheduledTask(id='trust-routine', name='同事例程', cron_or_interval='1h', enabled=True,
                      bot_id='shared-bot', event_filter={'project_id':'p'}),
        ScheduledTask(id='follow-up', name='项目提醒', cron_or_interval='1h', enabled=True,
                      payload_template={'delivery':{'conversation_id':'linked-conversation'}}),
        ScheduledTask(id='other', name='其他项目', cron_or_interval='1h', enabled=True,
                      payload_template={'projectId':'other'}),
    ]
    session.add_all(tasks)
    session.commit()
    projects.delete_project('p', session)
    for task in tasks[:-1]:
        assert session.get(ScheduledTask,task.id).enabled is False
        assert session.get(ScheduledTask,task.id).next_run_at is None
    assert session.get(ScheduledTask,'other').enabled is True
    projects.restore_project('p',session)
    assert all(session.get(ScheduledTask,t.id).enabled is False for t in tasks[:-1])
    projects.delete_project('p',session)
    projects.purge_project('p',session)
    assert all(session.get(ScheduledTask,t.id) is None for t in tasks[:-1])
    assert session.get(ScheduledTask,'other').enabled is True


def test_trashed_project_schedule_cannot_be_created_or_reactivated(session):
    from app.models import ScheduledTask
    from app.routers.misc import create_scheduled, patch_scheduled
    from app.schemas import CreateScheduledTaskIn
    session.add(ScheduledTask(id='disabled', name='原有例程', cron_or_interval='0 * * * *',
                              enabled=False, payload_template={'project_id':'p'}))
    session.commit()
    projects.delete_project('p', session)
    with pytest.raises(HTTPException) as create_error:
        create_scheduled(CreateScheduledTaskIn(id='new',name='新例程',cron_or_interval='0 * * * *',
                          payload_template={'input':{'projectId':'p'}}), session)
    assert create_error.value.status_code == 409
    session.rollback()
    with pytest.raises(HTTPException) as enable_error:
        patch_scheduled('disabled', session=session, enabled=True, body=None)
    assert enable_error.value.status_code == 409
    session.rollback()
    assert session.get(ScheduledTask,'disabled').enabled is False
    assert session.get(ScheduledTask,'new') is None


def test_project_purge_removes_owned_conversation_and_memory_history_without_touching_shared_data(session):
    from app.models import (Conversation, Message, AgentEvent, InboxKey, InboxLease, RunStep, RunStepCounter,
                            MemoryFile, MemoryVersion, MemoryStore, MemoryMount, OntoObject, OntoObjectVersion,
                            OntoLink, DreamJob, DreamChange, utcnow)
    from datetime import timedelta
    owned_path = '/memories/projects/p/bible.md'
    historical_only = '/memories/projects/p/removed-before-purge.md'
    other_path = '/memories/projects/other/bible.md'
    session.add_all([
        Conversation(id='owned-conv',project_id='p',user_id='demo'),
        Conversation(id='other-conv',project_id='other',user_id='demo'),
        Message(id='owned-message',conversation_id='owned-conv',content='正文及待确认操作',actions=[{'type':'confirm'}]),
        Message(id='other-message',conversation_id='other-conv',content='其他项目正文'),
        AgentEvent(id='owned-event',conversation_id='owned-conv',payload={'text':'项目指令'}),
        AgentEvent(id='other-event',conversation_id='other-conv',payload={'text':'其他项目指令'}),
        InboxKey(conversation_id='owned-conv',dedupe_key='confirm',event_id='owned-event'),
        InboxKey(conversation_id='other-conv',dedupe_key='confirm',event_id='other-event'),
        InboxLease(conversation_id='owned-conv',token='lease',expires_at=utcnow()+timedelta(minutes=1)),
        RunStep(id='owned-step',conversation_id='owned-conv',payload={'text':'旧稿'},run_id=None),
        RunStep(id='canonical-step',conversation_id='project:p',payload={'text':'旧创作台稿'},run_id=None),
        RunStep(id='other-step',conversation_id='other-conv',payload={'text':'其他稿'},run_id=None),
        RunStepCounter(conversation_id='owned-conv',last_seq=1),
        MemoryStore(id='project.p.bible',name='作品设定',kind='project',scope_ref='p'),
        MemoryStore(id='project.other.bible',name='其他设定',kind='project',scope_ref='other'),
        MemoryMount(id='owned-mount',store_id='project.p.bible'),
        MemoryMount(id='other-mount',store_id='project.other.bible'),
        MemoryFile(path=owned_path,project_id='p',user_id='demo',content='作品当前记忆'),
        MemoryVersion(id='owned-memory-version',path=owned_path,content='作品历史记忆'),
        MemoryVersion(id='orphan-memory-version',path=historical_only,content='已移除文件的历史'),
        MemoryFile(path=other_path,project_id='other',user_id='demo',content='其他当前记忆'),
        MemoryVersion(id='other-memory-version',path=other_path,content='其他历史记忆'),
        MemoryFile(path='/memories/user/preferences.md',user_id='demo',content='共享偏好',source_conversation_id='owned-conv'),
        OntoObject(rid='owned-rid',type_api_name='Manuscript',project_id='p'),
        OntoObject(rid='other-rid',type_api_name='Manuscript',project_id='other'),
        OntoObjectVersion(id='owned-object-version',rid='owned-rid',version=1,properties={'text':'旧稿'}),
        OntoObjectVersion(id='other-object-version',rid='other-rid',version=1,properties={'text':'其他稿'}),
        OntoLink(id='dangling-link',project_id='other',link_type='reference',from_rid='other-rid',to_rid='owned-rid'),
        OntoLink(id='other-link',project_id='other',link_type='reference',from_rid='other-rid',to_rid='other-rid'),
        DreamJob(id='owned-dream',project_id='p',store_id='project.p.bible'),
        DreamChange(id='owned-dream-change',dream_job_id='owned-dream',path='/memories/user/preferences.md',after_content='待确认建议'),
    ])
    session.commit()
    projects.delete_project('p',session)
    projects.purge_project('p',session)
    for model, key in [(Conversation,'owned-conv'),(Message,'owned-message'),(AgentEvent,'owned-event'),
                       (InboxLease,'owned-conv'),(RunStep,'owned-step'),(RunStep,'canonical-step'),
                       (RunStepCounter,'owned-conv'),(MemoryFile,owned_path),
                       (MemoryVersion,'owned-memory-version'),(MemoryVersion,'orphan-memory-version'),
                       (MemoryStore,'project.p.bible'),(MemoryMount,'owned-mount'),
                       (OntoObjectVersion,'owned-object-version'),(OntoLink,'dangling-link'),
                       (DreamChange,'owned-dream-change')]:
        assert session.get(model,key) is None, (model.__name__,key)
    assert session.get(InboxKey,('owned-conv','confirm')) is None
    for model, key in [(Conversation,'other-conv'),(Message,'other-message'),(AgentEvent,'other-event'),
                       (RunStep,'other-step'),(MemoryFile,other_path),(MemoryVersion,'other-memory-version'),
                       (MemoryStore,'project.other.bible'),(MemoryMount,'other-mount'),
                       (OntoObjectVersion,'other-object-version'),(OntoLink,'other-link'),
                       (MemoryFile,'/memories/user/preferences.md')]:
        assert session.get(model,key) is not None, (model.__name__,key)
    assert session.get(InboxKey,('other-conv','confirm')) is not None
