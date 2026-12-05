from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine

from app import run_lease, task_daemon
from app.models import AgentRun, Job, utcnow


@pytest.mark.parametrize('failure', [HTTPException(404, 'project missing'), RuntimeError('queue transport failed'), None])
def test_reclaim_failure_preserves_checkpoint_and_recovers_other_runs(monkeypatch, failure):
    engine = create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    now = utcnow()
    with Session(engine) as session:
        failed = AgentRun(agent_id='missing', status='running', lease_owner='old',
                          lease_until=now - timedelta(seconds=10), lease_version=3,
                          attempt=1, max_attempts=3, exec_checkpoint={'turn': 7})
        healthy = AgentRun(agent_id='healthy', status='running', lease_owner='old',
                           lease_until=now - timedelta(seconds=10), attempt=1, max_attempts=3)
        job = Job(type='agent.run', user_id='test', result_ref=failed.id, status='running')
        session.add_all([failed, healthy, job])
        session.commit()
        attempts = []

        def enqueue(session, run):
            attempts.append(run.id)
            if run.id == failed.id:
                if failure is None:
                    return False
                raise failure
            run.status = 'queued'
            session.add(run)
            session.commit()
            return True

        monkeypatch.setattr(task_daemon, '_enqueue_run', enqueue)
        monkeypatch.setattr(run_lease, 'publish_task_event', lambda event: None)
        result = run_lease.reclaim_expired(session, now=now, announce=False)
        session.refresh(failed)
        session.refresh(healthy)
        session.refresh(job)
        assert result['requeued'] == 1
        assert result['recoveryFailed'] == 1
        assert set(attempts) == {failed.id, healthy.id}
        assert failed.status == 'paused'
        assert failed.exec_checkpoint == {'turn': 7}
        assert failed.lease_owner is None
        assert failed.lease_version == 3
        assert '恢复入队失败' in failed.progress_stage
        assert healthy.status == 'queued'
        assert job.status == 'paused'
        assert 'queue transport' not in failed.progress_stage


def test_reclaim_dispatch_error_cannot_pause_new_worker(monkeypatch):
    engine = create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    now = utcnow()
    with Session(engine) as session:
        run = AgentRun(agent_id='worker', status='running', lease_owner='old',
                       lease_until=now - timedelta(seconds=10), lease_version=3, attempt=1)
        session.add(run)
        session.commit()

        def enqueue(session, run):
            run.status = 'queued'
            session.add(run)
            session.commit()
            assert run_lease.acquire(session, run.id, 'new-worker')['ok']
            raise RuntimeError('notification failed after dispatch')

        monkeypatch.setattr(task_daemon, '_enqueue_run', enqueue)
        monkeypatch.setattr(run_lease, 'publish_task_event', lambda event: None)
        run_lease.reclaim_expired(session, now=now, announce=False)
        session.refresh(run)
        assert run.status == 'running'
        assert run.lease_owner == 'new-worker'
        assert run.lease_version == 4


@pytest.mark.parametrize("intervention", ["renew", "acquire", "pause", "stop"])
@pytest.mark.parametrize("exhausted", [False, True])
def test_reclaim_respects_changes_after_expired_selection(monkeypatch, tmp_path, intervention, exhausted):
    engine = create_engine(f"sqlite:///{tmp_path / 'reclaim.db'}")
    SQLModel.metadata.create_all(engine)
    now = utcnow()
    with Session(engine) as session:
        run = AgentRun(agent_id="worker", status="running", lease_owner="old",
                       lease_until=now - timedelta(seconds=10), lease_version=3,
                       attempt=3 if exhausted else 1, max_attempts=3)
        session.add(run)
        session.commit()
        run_id = run.id
        real_exec = session.exec
        selected = False

        def select_then_change(statement, *args, **kwargs):
            nonlocal selected
            result = real_exec(statement, *args, **kwargs)
            if selected:
                return result
            selected = True
            rows = list(result)
            with Session(engine) as worker:
                if intervention == "renew":
                    assert run_lease.heartbeat(worker, run_id, "old", 3, now=now)["ok"]
                elif intervention == "acquire":
                    assert run_lease.acquire(worker, run_id, "new", now=now)["ok"]
                else:
                    current = worker.get(AgentRun, run_id)
                    current.status = "paused" if intervention == "pause" else "cancelled"
                    current.control_signal = intervention
                    worker.add(current)
                    worker.commit()
            return rows

        monkeypatch.setattr(session, "exec", select_then_change)
        deliveries = []
        monkeypatch.setattr(task_daemon, "_enqueue_run", lambda *args: deliveries.append(args) or True)
        monkeypatch.setattr(run_lease, "publish_task_event", lambda event: None)
        result = run_lease.reclaim_expired(session, now=now, announce=False)
        session.refresh(run)
        assert result == {"requeued": 0, "dead": 0}
        assert deliveries == []
        if intervention in {"renew", "acquire"}:
            assert run.status == "running"
            assert run.lease_owner == ("old" if intervention == "renew" else "new")
            assert run_lease._aware(run.lease_until) > now
            assert run.lease_version == (3 if intervention == "renew" else 4)
        else:
            assert run.status == ("paused" if intervention == "pause" else "cancelled")
            assert run.control_signal == intervention
    engine.dispose()
