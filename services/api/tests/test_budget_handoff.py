import pytest
from fastapi import HTTPException
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel,Session,create_engine,select
from app.models import Project,AgentRun,Artifact,Job,RunStep
from app.settings import get_settings
from app.routers import jobs


@pytest.fixture
def scoped():
 engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
 SQLModel.metadata.create_all(engine)
 with Session(engine) as db:
  owner=get_settings().demo_user_id
  project=Project(user_id=owner,title='budget',format='manju',stage='S0_SETUP')
  run=AgentRun(project_id=project.id,agent_id='orch.writing',status='running')
  job=Job(type='agent.run',status='running',project_id=project.id,user_id=owner,result_ref=run.id,payload={'runId':run.id,'agentId':run.agent_id})
  db.add_all([project,run,job]);db.commit()
  yield db,project,run,job,engine


def test_budget_metadata_only_queries_this_run_without_loading_source_bodies(scoped):
 db,project,run,job,engine=scoped
 other=AgentRun(project_id=project.id,agent_id='orch.writing')
 own=Artifact(project_id=project.id,created_by_run_id=run.id,type='other',title='own',body_markdown='PRIVATE_BODY')
 foreign=Artifact(project_id=project.id,created_by_run_id=other.id,type='other',title='old')
 deleted=Artifact(project_id=project.id,created_by_run_id=run.id,type='other',title='deleted')
 from app.models import utcnow
 deleted.deleted_at=utcnow()
 db.add_all([other,own,foreign,deleted]);db.commit();ids=(run.id,own.id);db.expire_all()
 statements=[]
 def observe(conn,cursor,statement,parameters,context,executemany):statements.append(statement)
 event.listen(engine,'before_cursor_execute',observe)
 try:result=jobs.run_artifact_metadata(ids[0],db)
 finally:event.remove(engine,'before_cursor_execute',observe)
 assert result=={'artifacts':[{'id':ids[1],'version':1,'type':'other'}],'hasMore':False}
 assert not any('body_markdown' in statement.lower() or 'body_json' in statement.lower() for statement in statements)


def test_budget_handoff_event_identity_is_idempotent_and_payload_is_bounded(scoped):
 db,project,run,job,_=scoped
 payload={'version':1,'complete':False,'event_id':'budget:r:recovery','runId':run.id,'phase':'limit_reached'}
 body=jobs.RunStepIn(job_id=job.id,kind='budget_handoff',payload=payload)
 first=jobs.append_run_step(run.id,body,db)
 again=jobs.append_run_step(run.id,body,db)
 assert first['id']==again['id']
 assert len(db.exec(select(RunStep).where(RunStep.run_id==run.id)).all())==1
 with pytest.raises(HTTPException) as changed:
  jobs.append_run_step(run.id,body.model_copy(update={'payload':{**payload,'complete':True}}),db)
 assert changed.value.status_code==409
 with pytest.raises(HTTPException) as large:
  jobs.append_run_step(run.id,body.model_copy(update={'payload':{**payload,'event_id':'new','extra':'😀'*2100}}),db)
 assert large.value.status_code==400


def test_virtual_child_metadata_requires_actual_parent_binding(scoped):
 db,project,run,job,_=scoped
 child=f'nested_{run.id}_fixture_run'
 row=Artifact(project_id=project.id,created_by_run_id=child,type='other',title='child',body_markdown='PRIVATE')
 db.add(row);db.commit()
 with pytest.raises(HTTPException) as denied:
  jobs.run_artifact_metadata(run.id,db,child_run_id=child,parent_run_id=run.id)
 assert denied.value.status_code==403
 db.add(RunStep(id=jobs._child_admission_id(run.id,child),run_id=run.id,conversation_id='project:'+project.id,
  actor='agent:orch.writing',kind='subagent',seq=1,payload={'spawning_run_id':run.id,'agent_id':'topic.core_hook_batch'}))
 db.commit()
 result=jobs.run_artifact_metadata(run.id,db,child_run_id=child,parent_run_id=run.id)
 assert result=={'artifacts':[{'id':row.id,'version':1,'type':'other'}],'hasMore':False}
