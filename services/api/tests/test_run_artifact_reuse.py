import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select
from app.models import AgentRun, Artifact, Job, Project
from app.routers import jobs
from app.schemas import CreateRunIn


@pytest.fixture
def store(monkeypatch):
    engine=create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Project(id='p',user_id=jobs._demo_user(),title='Own',format='manju',stage='S0_SETUP'),
                         Artifact(id='a',project_id='p',type='logline',title='Saved',version=2,status='candidate')])
        session.commit()
        monkeypatch.setattr(jobs,'enqueue_job',lambda *a: None)
        monkeypatch.setattr(jobs,'publish_job_event',lambda *a: None)
        yield session
    engine.dispose()


def test_create_run_persists_submission_version_without_mutating_caller_input(store):
    original={'reuseArtifactIds':['a']}
    request=CreateRunIn(projectId='p',agentId='topic.logline_title',inputJson=original)
    result=jobs.create_run(request,store)
    assert result.input_json['reuseArtifactVersions']=={'a':2}
    job=store.exec(select(Job).where(Job.result_ref==result.id)).one()
    assert job.payload['input']['reuseArtifactVersions']=={'a':2}
    assert original=={'reuseArtifactIds':['a']}


@pytest.mark.parametrize('selection',[
 {'reuseArtifactIds':['a'],'reuseArtifactVersions':{'a':1}},
 {'reuseArtifactIds':['a'],'reuseArtifactVersions':{'a':True}},
 {'reuseArtifactIds':['a'],'reuseArtifactVersions':{}},
 {'reuseArtifactIds':['a'],'reuseArtifactVersions':{'a':2,'extra':1}},
 {'reuseArtifactIds':['a','a']},
 {'reuseArtifactIds':'a'},
 {'reuseArtifactIds':['missing']},
 {'reuseArtifactIds':[],'reuseArtifactVersions':{'a':2}},
])
def test_invalid_selection_never_creates_a_run_or_job(store,selection):
    with pytest.raises(HTTPException) as error:
        jobs.create_run(CreateRunIn(projectId='p',agentId='topic.logline_title',inputJson=selection),store)
    assert error.value.status_code in (409,422)
    assert not store.exec(select(Job)).all() and not store.exec(select(AgentRun)).all()


@pytest.mark.parametrize('change',['foreign','deleted','archived','rejected'])
def test_submission_cannot_reuse_unavailable_or_foreign_artifact(store,change):
    row=store.get(Artifact,'a')
    if change=='foreign':row.project_id='other'
    elif change=='deleted':
        from app.models import utcnow
        row.deleted_at=utcnow()
    else:row.status=change
    store.add(row);store.commit()
    with pytest.raises(HTTPException):
        jobs.create_run(CreateRunIn(projectId='p',agentId='topic.logline_title',inputJson={'reuseArtifactIds':['a']}),store)
    assert not store.exec(select(Job)).all()


@pytest.mark.parametrize('kind',['agent.run','agent.batch'])
def test_job_entry_also_binds_versions_before_enqueue(store,kind):
    from app.schemas import CreateJobIn
    job=jobs.create_job(CreateJobIn(projectId='p',type=kind,payload={'agentId':'topic.logline_title','input':{'reuseArtifactIds':['a']}}),store)
    assert job.payload['input']['reuseArtifactVersions']=={'a':2}


def test_job_entry_rejects_stale_expected_version_before_creating_job(store):
    from app.schemas import CreateJobIn
    with pytest.raises(HTTPException) as error:
        jobs.create_job(CreateJobIn(projectId='p',type='agent.run',payload={'agentId':'topic.logline_title',
            'input':{'reuseArtifactIds':['a'],'reuseArtifactVersions':{'a':1}}}),store)
    assert error.value.status_code==409
    assert not store.exec(select(Job)).all()
