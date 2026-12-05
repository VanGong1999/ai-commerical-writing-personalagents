import json
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine, select
from app.models import AgentRun, Job, Project, RunStep
from app.seed import DEMO_USER
from app.routers import jobs

@pytest.fixture
def fixture(monkeypatch):
    engine=create_engine('sqlite://');SQLModel.metadata.create_all(engine)
    for name in ['enqueue_job','publish_job_event','clear_cancel','clear_interrupt']:
        monkeypatch.setattr(jobs,name,lambda *a,**kw:None)
    with Session(engine) as s:
        s.add(Project(id='p',user_id=DEMO_USER,title='p',format='manju',stage='setup'))
        s.add(AgentRun(id='r',project_id='p',agent_id='orch.writing',status='failed',lease_version=4,input_json={}))
        s.add(Job(id='j',project_id='p',user_id=DEMO_USER,type='agent.run',status='failed',result_ref='r',payload={'agentId':'orch.writing'}))
        def put(seq,kind,payload,actor='agent:orch.writing'):
            s.add(RunStep(id='s'+str(seq),run_id='r',conversation_id='project:p',seq=seq,kind=kind,payload=payload,actor=actor))
        put(1,'tool_call',{'id':'spawn','name':'subagent_spawn','args':{'role':'scout','mode':'parallel','tasks':['a','b']}})
        for index,child in enumerate(['good','bad']):
            put(index+2,'subagent',{'phase':'admitted','spawning_run_id':'r','spawned_run_id':child,'branchId':'branch:'+str(index),
                'delegationId':'plan','inputIndex':index,'attempt':1,'agent_id':'orch.writing','task':['a','b'][index],'required':True,'inputHash':'a'*64})
            put(index+4,'run_end',{'child_run_id':child,'parent_run_id':'r','status':['succeeded','failed'][index]})
            put(index+6,'subagent',{'spawning_run_id':'r','spawned_run_id':child,'branchId':'branch:'+str(index),'status':['succeeded','failed'][index]})
        put(8,'tool_result',{'id':'spawn','name':'subagent_spawn','status':'done','result':json.dumps({'ok':False,'results':[{'branchId':'branch:0','runId':'good'}],
            'failed':[{'branchId':'branch:1','runId':'bad'}]})})
        s.commit();yield s,put
    engine.dispose()

def request(**kw):
    return jobs.RetryRequest.model_validate({'branchRetry':{'requestId':str(uuid4()),'branchId':'branch:1','sourceChildRunId':'bad','expectedOutcomeId':'s7','expectedLeaseVersion':4,**kw}})

def test_selected_branch_retry_keeps_successful_sibling_and_is_idempotent(fixture):
    s,_=fixture;body=request()
    jobs.retry_job('j',s,body)
    job=s.get(Job,'j');run=s.get(AgentRun,'r')
    assert job.status=='queued' and run.lease_version==5
    marker=job.payload['branchRetryAdmissionId']
    admission=s.get(RunStep,marker)
    assert admission.actor=='user' and admission.kind=='branch_retry'
    assert admission.payload['branchId']=='branch:1'
    assert admission.payload['args']['tasks']==['a','b']
    assert s.get(RunStep,'s6').payload['status']=='succeeded'
    jobs.retry_job('j',s,body)
    assert s.get(AgentRun,'r').lease_version==5
    assert len(s.exec(select(RunStep).where(RunStep.kind=='branch_retry')).all())==1

@pytest.mark.parametrize('change',[{'branchId':'branch:0','sourceChildRunId':'good','expectedOutcomeId':'s6'},
    {'expectedLeaseVersion':3},{'expectedOutcomeId':'old'},{'sourceChildRunId':'other'}])
def test_retry_rejects_success_or_stale_selection(fixture,change):
    s,_=fixture
    with pytest.raises(HTTPException) as exc:jobs.retry_job('j',s,request(**change))
    assert exc.value.status_code==409
    assert s.get(Job,'j').status=='failed'

def test_unknown_child_write_must_be_inspected_before_retry(fixture):
    s,put=fixture
    put(9,'tool_call',{'child_run_id':'bad','parent_run_id':'r','name':'artifact_create','id':'pending','args':{}})
    s.commit()
    with pytest.raises(HTTPException) as exc:jobs.retry_job('j',s,request())
    assert exc.value.status_code==409

def test_author_retry_dispatch_is_lease_bound_and_one_child_per_request(fixture):
    from datetime import timedelta
    from app.models import utcnow
    s,_=fixture;jobs.retry_job('j',s,request())
    marker=s.get(Job,'j').payload['branchRetryAdmissionId']
    run=s.get(AgentRun,'r');run.status='running';run.lease_version=6;run.lease_until=utcnow()+timedelta(minutes=1);s.add(run);s.commit()
    payload={'phase':'admitted','spawning_run_id':'r','spawned_run_id':'nested_r_1_retry_run','agent_id':'orch.writing',
        'branchId':'branch:1','inputIndex':1,'attempt':2,'task':'b','inputHash':'b'*64,'sourceCallId':'spawn',
        'retryAdmissionId':marker,'retryOfChildRunId':'bad','controlLeaseVersion':6}
    def dispatch(**change):return jobs.append_run_step('r',jobs.RunStepIn(job_id='j',kind='subagent',payload={**payload,**change}),s)
    first=dispatch()
    assert dispatch()['id']==first['id']
    for change in [{'spawned_run_id':'nested_r_1_duplicate_run'},{'controlLeaseVersion':5},{'retryOfChildRunId':'good'},{'branchId':'branch:0'}]:
        with pytest.raises(HTTPException) as exc:dispatch(**change)
        assert exc.value.status_code==409
    run.lease_version=7;s.add(run);s.commit()
    assert dispatch(controlLeaseVersion=7)['id']==first['id']


def test_worker_cannot_append_author_retry_authorization(fixture):
    s,_=fixture
    with pytest.raises(HTTPException) as exc:
        jobs.append_run_step('r',jobs.RunStepIn(job_id='j',kind='branch_retry',payload={}),s)
    assert exc.value.status_code==403


def test_failed_writer_with_saved_output_is_preserved_for_inspection(fixture):
    from app.branch_retry import branch_context
    s,put=fixture
    put(9,'tool_call',{'child_run_id':'bad','name':'artifact_create','id':'write','args':{}})
    put(10,'tool_result',{'child_run_id':'bad','name':'artifact_create','id':'write','status':'done',
                        'artifactWrite':{'id':'saved','projectId':'p','version':1}})
    s.commit()
    selected=next(b for b in branch_context(s,s.get(Job,'j'))['branches'] if b['sourceChildRunId']=='bad')
    assert not selected['eligible']
    assert selected['retainedArtifacts']==[{'id':'saved','projectId':'p','version':1}]
    with pytest.raises(HTTPException) as failure:jobs.retry_job('j',s,request())
    assert failure.value.status_code==409
    assert s.get(Job,'j').status=='failed'


def saved_writer(s,put):
    from app.models import Artifact
    source=s.get(RunStep,'s1');source.payload={**source.payload,'args':{'role':'custom','agentId':'topic.logline_title','mode':'parallel','tasks':['a','b']}}
    s.add(source)
    for identity in ['s2','s3']:
        row=s.get(RunStep,identity);row.payload={**row.payload,'agent_id':'topic.logline_title'};s.add(row)
    s.add(Artifact(id='saved',project_id='p',type='logline',title='重生破产前夜',status='candidate',created_by_run_id='bad',version=1,
                   body_json={'titles':[{'text':'重生破产前夜'}],'logline':'林舟谈判夺回公司。'}))
    put(9,'tool_call',{'child_run_id':'bad','name':'artifact_create','id':'write','args':{'type':'logline'}})
    put(10,'tool_result',{'child_run_id':'bad','name':'artifact_create','id':'write','status':'done',
                        'artifactWrite':{'id':'saved','projectId':'p','version':1}})
    s.commit()


def test_author_can_continue_exact_saved_candidate_versions(fixture):
    from app.branch_retry import branch_context
    s,put=fixture;saved_writer(s,put)
    selected=next(b for b in branch_context(s,s.get(Job,'j'))['branches'] if b['sourceChildRunId']=='bad')
    assert not selected['eligible']
    assert selected['resumeEligible']
    body=request(retainedArtifactVersions={'saved':1})
    jobs.retry_job('j',s,body)
    marker=s.get(Job,'j').payload['branchRetryAdmissionId']
    saved=s.get(RunStep,marker).payload
    assert saved['retainedArtifactVersions']=={'saved':1}
    assert saved['retainedArtifactOwners']=={'saved':'bad'}
    jobs.retry_job('j',s,body)
    assert len(s.exec(select(RunStep).where(RunStep.kind=='branch_retry')).all())==1


@pytest.mark.parametrize('change',['edited','adopted','foreign_owner','unpaired'])
def test_saved_candidate_changes_or_missing_native_proof_prevent_continue(fixture,change):
    from app.models import Artifact
    from app.branch_retry import branch_context
    s,put=fixture;saved_writer(s,put)
    art=s.get(Artifact,'saved')
    if change=='edited':art.version=2
    elif change=='adopted':art.status='adopted'
    elif change=='foreign_owner':art.created_by_run_id='other'
    else:s.delete(s.get(RunStep,'s9'))
    s.add(art);s.commit()
    selected=next(b for b in branch_context(s,s.get(Job,'j'))['branches'] if b['sourceChildRunId']=='bad')
    assert not selected['resumeEligible']
    with pytest.raises(HTTPException) as exc:jobs.retry_job('j',s,request(retainedArtifactVersions={'saved':1}))
    assert exc.value.status_code==409
    assert s.get(Job,'j').status=='failed'


def test_legacy_null_reports_disable_recovery_instead_of_crashing(fixture):
    from app.branch_retry import branch_context
    s,_=fixture
    row=s.get(RunStep,'s8');row.payload={**row.payload,'result':json.dumps({'results':None,'failed':None})};s.add(row);s.commit()
    assert not any(b['eligible'] for b in branch_context(s,s.get(Job,'j'))['branches'])


def test_saved_child_artifact_without_write_receipt_cannot_be_blindly_regenerated(fixture):
    from app.models import Artifact
    from app.branch_retry import branch_context
    s,_=fixture
    s.add(Artifact(id='unverified',project_id='p',type='qc_report',title='旧清单',status='candidate',created_by_run_id='bad'))
    s.commit()
    selected=next(b for b in branch_context(s,s.get(Job,'j'))['branches'] if b['sourceChildRunId']=='bad')
    assert not selected['eligible'] and not selected['resumeEligible']
    assert selected['retainedArtifacts'][0]['id']=='unverified'
