import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine
from app.models import AgentRun, Job, Project
from app.routers.jobs import RunStepIn, append_run_step, get_run_replay
from app.seed import DEMO_USER

CHILD = 'nested_root_1_recovery_run'
INPUT_HASH = 'a' * 64


@pytest.fixture
def session():
    engine = create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Project(id='p', user_id=DEMO_USER, title='recovery', format='manju', stage='setup'))
        db.add(AgentRun(id='root', project_id='p', agent_id='orch.writing'))
        db.add(Job(id='j', project_id='p', user_id=DEMO_USER, type='agent.run', result_ref='root', payload={'agentId': 'orch.writing'}))
        db.commit()
        yield db
    engine.dispose()


def admit(db, **extra):
    return append_run_step('root', RunStepIn(job_id='j', kind='subagent', payload={
        'phase': 'admitted', 'spawning_run_id': 'root', 'spawned_run_id': CHILD,
        'agent_id': 'char.bio_manju', 'inputHash': INPUT_HASH, 'task': '原始任务',
        'branchId': 'branch:0', 'required': True, **extra}), db)


def receipt(db, result=None, **extra):
    return append_run_step('root', RunStepIn(job_id='j', actor='agent:char.bio_manju', kind='receipt', payload={
        'child_run_id': CHILD, 'parent_run_id': 'root', 'status': 'succeeded',
        'nestedTerminalResult': result or {'runId': CHILD, 'status': 'succeeded', 'artifactIds': [],
                                          'outputVersions': {}, 'receipt': {'inputHash': INPUT_HASH[:24]}}, **extra}), db)


@pytest.mark.parametrize('change', [{'inputHash': 'b' * 64}, {'task': '换任务'}, {'branchId': 'other'}, {'required': False}])
def test_child_admission_cannot_rebind_execution_input(session, change):
    first = admit(session)
    assert admit(session)['id'] == first['id']
    with pytest.raises(HTTPException) as exc:
        admit(session, **change)
    assert exc.value.status_code == 409


@pytest.mark.parametrize('change', [{'runId': 'sibling'}, {'status': 'failed'}, {'receipt': {'inputHash': 'wrong'}}])
def test_child_result_is_bound_to_its_admission(session, change):
    admit(session)
    result = {'runId': CHILD, 'status': 'succeeded', 'artifactIds': [], 'outputVersions': {},
              'receipt': {'inputHash': INPUT_HASH[:24]}, **change}
    with pytest.raises(HTTPException) as exc:
        receipt(session, result)
    assert exc.value.status_code in (403, 409)


def test_recoverable_child_result_is_acknowledged_once_in_control_ledger(session):
    admit(session)
    first = receipt(session)
    assert receipt(session)['id'] == first['id']
    rows = [s for s in get_run_replay('root', session)['steps'] if s['kind'] == 'receipt']
    assert len(rows) == 1
    assert rows[0]['payload']['nestedTerminalResult']['runId'] == CHILD
    with pytest.raises(HTTPException) as missing:
        get_run_replay(CHILD, session)
    assert missing.value.status_code == 404
    with pytest.raises(HTTPException) as conflict:
        receipt(session, reason='changed evidence')
    assert conflict.value.status_code == 409


@pytest.mark.parametrize('digest', [None, 7, 'not-a-hash', 'g' * 64])
def test_malformed_input_binding_is_rejected_before_child_admission(session, digest):
    with pytest.raises(HTTPException) as exc:
        admit(session, inputHash=digest)
    assert exc.value.status_code == 422
