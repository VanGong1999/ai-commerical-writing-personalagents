from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool

from app import health
from app.models import AgentRun, ProviderConfig
from app.settings import Settings


@pytest.fixture
def store():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def config():
    return Settings(_env_file=None, minimax_api_key='', deepseek_api_key='', openai_compat_api_key='')


def test_database_query_and_schema_checked_without_a_model_call(store, config, monkeypatch):
    calls = []
    monkeypatch.setattr(health, 'call_gate', lambda *args: calls.append(args) or {'result': 'fail'})
    report = health.readiness_report(store, config)
    assert report['status'] == 'ready'
    assert report['checks']['database']['status'] == 'ready'
    assert report['checks']['schema']['status'] == 'ready'
    assert report['checks']['model']['status'] == 'missing'
    assert report['checks']['worker']['status'] == 'unknown'
    assert report['capabilities']['localEditing'] is True
    assert report['capabilities']['agentExecution'] == 'unavailable'
    assert calls == [('checkLogicAck', False)]


def test_missing_table_prevents_readiness(store, config, monkeypatch):
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    with store.begin() as connection:
        connection.execute(text('DROP TABLE artifactversion'))
    report = health.readiness_report(store, config)
    assert report['status'] == 'not_ready'
    assert report['checks']['schema']['status'] == 'unavailable'
    assert report['capabilities']['localEditing'] is False


def test_database_connection_failure_is_not_liveness_success(tmp_path, config, monkeypatch):
    broken = create_engine('sqlite:///' + str(tmp_path / 'missing-directory' / 'private.db'))
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    report = health.readiness_report(broken, config)
    assert report['status'] == 'not_ready'
    assert report['checks']['database']['status'] == 'unavailable'
    assert report['checks']['schema']['status'] == 'unknown'
    assert report['checks']['model']['status'] == 'unknown'
    assert str(tmp_path) not in str(report)


def test_missing_gate_only_blocks_quality_operations(store, config, monkeypatch):
    def fail(*args):
        raise health.GateEngineError('private runtime path')
    monkeypatch.setattr(health, 'call_gate', fail)
    report = health.readiness_report(store, config)
    assert report['status'] == 'not_ready'
    assert report['capabilities']['localEditing'] is True
    assert report['capabilities']['qualityChecks'] is False
    assert 'private runtime path' not in str(report)


def test_worker_requirement_does_not_invent_idle_registration(store, config, monkeypatch):
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    config.readiness_require_worker = True
    assert health.readiness_report(store, config)['status'] == 'not_ready'
    now = datetime.now(timezone.utc)
    with Session(store) as session:
        session.add(AgentRun(agent_id='orch.writing', status='running', heartbeat_at=now,
                             lease_owner='private-owner', lease_until=now + timedelta(seconds=90)))
        session.commit()
    report = health.readiness_report(store, config)
    assert report['status'] == 'ready'
    assert report['checks']['worker']['status'] == 'observed_recently'
    assert report['checks']['worker']['idleAvailability'] == 'unknown'
    assert 'private-owner' not in str(report)
    with store.begin() as connection:
        connection.execute(text("UPDATE agentrun SET heartbeat_at = '2000-01-01 00:00:00'"))
    report = health.readiness_report(store, config)
    assert report['status'] == 'not_ready'
    assert report['checks']['worker']['status'] == 'unknown'


def test_configured_model_is_not_claimed_reachable_or_leaked(store, config, monkeypatch):
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    config.deepseek_api_key = 'secret-health-check-key'
    report = health.readiness_report(store, config)
    assert report['checks']['model']['status'] == 'configured'
    assert report['checks']['model']['connectivity'] == 'unknown'
    assert report['capabilities']['agentExecution'] == 'unknown'
    assert 'secret-health-check-key' not in str(report)


def test_undecipherable_provider_secret_is_missing(store, config, monkeypatch):
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    with Session(store) as session:
        session.add(ProviderConfig(name='test', base_url='https://example.com', api_key_enc='invalid-token', models=['model']))
        session.commit()
    assert health.readiness_report(store, config)['checks']['model']['status'] == 'missing'


def test_routes_distinguish_liveness_from_readiness(store, config, monkeypatch):
    from app import main
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main, 'engine', store)
    monkeypatch.setattr(main, 'settings', config)
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    client = TestClient(main.app)
    assert client.get('/health').status_code == 200
    assert client.get('/ready').status_code == 200
    assert client.get('/api/v1/diagnostics/readiness').json()['capabilities']['localEditing'] is True
    with store.begin() as connection:
        connection.execute(text('DROP TABLE project'))
    assert client.get('/ready').status_code == 503
    assert client.get('/api/v1/diagnostics/readiness').status_code == 503
    assert client.get('/health').status_code == 200


def test_healthy_store_and_real_gate_bridge_are_ready(store, config):
    report = health.readiness_report(store, config)
    assert report['status'] == 'ready'
    assert report['checks']['gateEngine']['status'] == 'ready'


def test_existing_table_with_missing_migration_column_is_not_ready(store, config, monkeypatch):
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    with store.begin() as connection:
        connection.execute(text('ALTER TABLE agentrun DROP COLUMN operator_resumed_at_s'))
    report = health.readiness_report(store, config)
    assert report['status'] == 'not_ready'
    assert report['checks']['schema']['incompleteTables'] == ['agentrun']


@pytest.mark.parametrize('heartbeat_seconds,lease_seconds', [(0, -10), (120, 100), (-30, 100)])
def test_invalid_lease_or_old_or_future_heartbeat_cannot_establish_worker(store, config, monkeypatch, heartbeat_seconds, lease_seconds):
    monkeypatch.setattr(health, 'call_gate', lambda *args: {'result': 'fail'})
    config.readiness_require_worker = True
    now = datetime.now(timezone.utc)
    with Session(store) as session:
        session.add(AgentRun(agent_id='orch.writing', status='running',
            heartbeat_at=now - timedelta(seconds=heartbeat_seconds), lease_owner='owner',
            lease_until=now + timedelta(seconds=lease_seconds)))
        session.commit()
    report = health.readiness_report(store, config)
    assert report['status'] == 'not_ready'
    assert report['checks']['worker']['status'] == 'unknown'
