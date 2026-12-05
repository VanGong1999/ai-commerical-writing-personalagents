import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel,Session,create_engine,select
from app.models import Project,AgentRun,Artifact,RunStep,Job,AsyncTaskGroup
from app import revalidations as rv

@pytest.fixture
def store(monkeypatch):
 engine=create_engine('sqlite://');SQLModel.metadata.create_all(engine)
 with Session(engine) as s:
  s.add(Project(id='p',user_id='author',title='稿',format='manju',stage='setup'))
  s.add(AgentRun(id='old',project_id='p',agent_id='topic.logline_title',status='succeeded'))
  s.add(Artifact(id='a',project_id='p',type='logline',title='旧稿',version=2,created_by_run_id='old'))
  result={'runId':'old','status':'succeeded','artifactIds':['a'],'outputVersions':{'a':1},'descendantRunIds':[]}
  s.add(RunStep(id='receipt-step',run_id='old',seq=1,conversation_id='project:p',kind='receipt',actor='agent:topic.logline_title',payload={'terminalResult':result}))
  s.commit();monkeypatch.setattr(rv,'enqueue_job',lambda *a:None);monkeypatch.setattr(rv,'publish_job_event',lambda *a:None)
  yield s
 engine.dispose()

def request(s):
 c=rv.revalidation_context(s,'old','author');g=c['groups'][0]
 return rv.RevalidationRequest(requestId='b79ee733-59a4-4f4a-96f2-4fda48dd4a61',sourceOwnerRunId=g['sourceOwnerRunId'],expectedSourceProof=c['sourceProof'],expectedDefinitionHash=g['definitionHash'],artifactVersions={'a':2})

def test_author_revalidates_current_edition_in_a_separate_readonly_run(store):
 req=request(store);before=store.exec(select(RunStep)).all()
 out=rv.submit_revalidation(store,'old','author',req)
 run=store.get(AgentRun,out['runId']);job=store.get(Job,out['jobId'])
 assert run.id!='old' and run.agent_id=='topic.logline_title'
 assert run.input_json['reuseArtifactVersions']=={'a':2}
 assert job.payload['revalidation']['sourceRootRunId']=='old' and job.payload['securityMode']=='readonly'
 assert len(store.exec(select(AsyncTaskGroup)).all())==1
 assert len(store.exec(select(RunStep)).all())==len(before)
 assert store.get(Artifact,'a').version==2 and store.get(AgentRun,'old').status=='succeeded'
 assert rv.submit_revalidation(store,'old','author',req)==out
 assert len(store.exec(select(Job)).all())==1
 assert rv.revalidation_admission(store,run.id,job.id,'author')==job.payload['revalidation']

@pytest.mark.parametrize('change',['version','source','definition','foreign','missing','inactive'])
def test_stale_or_foreign_selection_does_not_create_a_task(store,change):
 req=request(store)
 if change=='version':req.artifactVersions={'a':1}
 elif change=='source':req.expectedSourceProof='0'*64
 elif change=='definition':req.expectedDefinitionHash='0'*64
 elif change=='foreign':req.artifactVersions={'other':1}
 elif change=='missing':req.artifactVersions={}
 else:
  row=store.get(Artifact,'a');row.status='archived';store.add(row);store.commit()
 with pytest.raises(HTTPException):rv.submit_revalidation(store,'old','author',req)
 assert not store.exec(select(Job)).all() and not store.exec(select(AsyncTaskGroup)).all()

def test_request_id_cannot_be_repurposed_and_foreign_author_cannot_read(store):
 req=request(store);rv.submit_revalidation(store,'old','author',req)
 req.artifactVersions={'a':3}
 with pytest.raises(HTTPException):rv.submit_revalidation(store,'old','author',req)
 with pytest.raises(HTTPException):rv.revalidation_context(store,'old','other-author')

def test_action_contract_is_visible_and_cannot_be_silently_reduced(store):
 run=store.get(AgentRun,'old');run.agent_id='prose.storyboard';store.add(run)
 receipt=store.get(RunStep,'receipt-step');receipt.actor='agent:prose.storyboard';store.add(receipt);store.commit()
 context=rv.revalidation_context(store,'old','author')
 assert not context['groups'][0]['eligible'] and context['groups'][0]['reason']
 req=request(store)
 with pytest.raises(HTTPException):rv.submit_revalidation(store,'old','author',req)
 assert not store.exec(select(Job)).all()


def test_admission_rechecks_author_edit_before_execution(store):
 req=request(store);out=rv.submit_revalidation(store,'old','author',req)
 row=store.get(Artifact,'a');row.version=3;store.add(row);store.commit()
 with pytest.raises(HTTPException):rv.revalidation_admission(store,out['runId'],out['jobId'],'author')


def test_parent_context_uses_the_admitted_child_role_and_versions(store):
 root=store.get(AgentRun,'old');root.agent_id='orch.writing';store.add(root)
 art=store.get(Artifact,'a');art.created_by_run_id='child';store.add(art)
 receipt=store.get(RunStep,'receipt-step');receipt.actor='agent:orch.writing';receipt.seq=5
 receipt.payload={'terminalResult':{**receipt.payload['terminalResult'],'descendantRunIds':['child']}}
 store.add(receipt)
 store.add_all([
  RunStep(id='admitted',run_id='old',seq=1,conversation_id='project:p',kind='subagent',payload={'phase':'admitted','spawned_run_id':'child','agent_id':'topic.logline_title'}),
  RunStep(id='child-receipt',run_id='old',seq=2,conversation_id='project:p',kind='receipt',payload={'child_run_id':'child','nestedTerminalResult':{'status':'succeeded','artifactIds':['a'],'outputVersions':{'a':1}}}),
  RunStep(id='child-end',run_id='old',seq=3,conversation_id='project:p',kind='run_end',payload={'child_run_id':'child','status':'succeeded'})]);store.commit()
 context=rv.revalidation_context(store,'old','author');group=context['groups'][0]
 assert group['eligible'] and group['sourceOwnerRunId']=='child' and group['agentId']=='topic.logline_title'
 out=rv.submit_revalidation(store,'old','author',request(store))
 assert store.get(AgentRun,out['runId']).agent_id=='topic.logline_title'


@pytest.mark.parametrize('missing',['artifact','version'])
def test_incomplete_original_delivery_is_visible_and_never_becomes_a_smaller_eligible_group(store,missing):
 receipt=store.get(RunStep,'receipt-step');result=receipt.payload['terminalResult']
 result={**result,'artifactIds':['a','purged-b'],'outputVersions':{**result['outputVersions'],'purged-b':1}}
 if missing=='version':result['outputVersions'].pop('a')
 receipt.payload={'terminalResult':result};store.add(receipt);store.commit()
 context=rv.revalidation_context(store,'old','author')
 assert context['unavailableArtifacts'] and context['reason']
 assert not any(g['eligible'] for g in context['groups'])
 req=rv.RevalidationRequest(requestId='b79ee733-59a4-4f4a-96f2-4fda48dd4a61',sourceOwnerRunId='old',expectedSourceProof=context['sourceProof'],
  expectedDefinitionHash=rv.call_gate('__revalidation_policy__','topic.logline_title')['definitionHash'],artifactVersions={'a':2})
 with pytest.raises(HTTPException):rv.submit_revalidation(store,'old','author',req)
 assert not store.exec(select(Job)).all()
