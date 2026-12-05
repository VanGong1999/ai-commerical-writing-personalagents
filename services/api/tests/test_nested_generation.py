import json
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5
import pytest
from sqlmodel import SQLModel, Session, create_engine
from app.models import AgentRun, Project, RunStep, utcnow
from app.nested_generation import nested_generation_actor

@pytest.fixture
def admitted():
    engine=create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        root=AgentRun(id='root',project_id='p',agent_id='orch.writing',status='running',lease_version=2,
                      lease_until=utcnow()+timedelta(minutes=5),input_json={})
        source=RunStep(id='call',run_id='root',conversation_id='project:p',seq=1,kind='tool_call',
                       payload={'id':'spawn','name':'subagent_spawn','args':{'role':'custom','agentId':'topic.logline_title'}})
        admission=RunStep(id='admission',run_id='root',conversation_id='project:p',seq=2,kind='subagent',
            payload={'phase':'admitted','spawning_run_id':'root','spawned_run_id':'child',
                     'sourceCallId':'spawn','agent_id':'topic.logline_title'})
        s.add(Project(id='p',user_id='owner',title='稿',format='manju',stage='setup'))
        s.add(root);s.add(source);s.add(admission);s.commit()
        yield s,root,source,admission
    engine.dispose()

def test_admitted_writer_uses_child_provenance_without_child_agent_run(admitted):
    s,*_=admitted
    assert s.get(AgentRun,'child') is None
    assert nested_generation_actor(s,'p','child')=='agent:child'

@pytest.mark.parametrize('change',['closed','lease','cancelled','stale','readonly','wrong_agent','wrong_source_owner','foreign'])
def test_invalid_or_closed_child_cannot_write(admitted,change):
    s,root,source,admission=admitted
    project='p'
    if change=='closed':
        identity=str(uuid5(NAMESPACE_URL,json.dumps(['child_run_end','root','child'])))
        s.add(RunStep(id=identity,run_id='root',conversation_id='project:p',seq=3,kind='run_end',payload={'child_run_id':'child','status':'succeeded'}))
    elif change=='lease':root.lease_until=utcnow()-timedelta(seconds=1)
    elif change=='cancelled':root.control_signal='stop'
    elif change=='stale':root.input_json={'steerRevision':'changed'}
    elif change=='readonly':source.payload={**source.payload,'args':{'role':'scout'}}
    elif change=='wrong_agent':source.payload={**source.payload,'args':{'role':'custom','agentId':'other'}}
    elif change=='wrong_source_owner':source.payload={**source.payload,'child_run_id':'sibling'}
    elif change=='foreign':project='other'
    s.add(root);s.add(source);s.commit()
    with pytest.raises(ValueError):nested_generation_actor(s,project,'child')
