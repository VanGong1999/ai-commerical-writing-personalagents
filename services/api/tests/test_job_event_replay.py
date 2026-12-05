import json
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool
from app import queue
from app.models import Job, RunStep
from app.routers import jobs


@pytest.fixture
def session(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(queue, '_get_redis', lambda: None)
    queue.reset_queue_clients()
    with Session(engine) as session:
        session.add(Job(id='j', user_id='u', type='agent.run', status='succeeded', result_ref='r'))
        session.commit()
        yield session
    queue.reset_queue_clients()
    engine.dispose()


async def frames(session, after_id=None, last_event_id=None):
    response = await jobs.job_events('j', session=session, after_id=after_id, last_event_id=last_event_id)
    return [frame async for frame in response.body_iterator]


def test_memory_poller_cursor_is_exclusive_and_monotonic(session):
    queue.publish_job_event('j', {'type':'token', 'text':'a'})
    queue.publish_job_event('j', {'type':'token', 'text':'b'})
    stream = queue.poll_job_events('j')
    a, b = next(stream), next(stream)
    assert a[0] != b[0]
    resumed = queue.poll_job_events('j', a[0])
    assert next(resumed) == b
    assert next(resumed)[1]['type'] == 'ping'


@pytest.mark.asyncio
async def test_terminal_reconnect_drains_history_and_resumes_without_duplicates(session):
    queue.publish_job_event('j', {'type':'token', 'text':'first'})
    queue.publish_job_event('j', {'type':'token', 'text':'second'})
    result = await frames(session)
    assert 'first' in result[0] and result[0].startswith('id: ')
    cursor = result[0].splitlines()[0][4:]
    resumed = await frames(session, after_id=cursor)
    assert not any('first' in frame for frame in resumed)
    assert 'second' in resumed[0]
    assert '"type": "done"' in resumed[-1]
    # EventSource header wins over its original URL cursor on reconnect.
    cursor2 = resumed[0].splitlines()[0][4:]
    assert len(await frames(session, after_id=cursor, last_event_id=cursor2)) == 1


@pytest.mark.asyncio
async def test_terminal_fallback_replays_persisted_steps_with_cursor(session):
    session.add(RunStep(id='step-a', conversation_id='c', run_id='r', seq=1, kind='reply', payload={'text':'saved-first'}))
    session.add(RunStep(id='step-b', conversation_id='c', run_id='r', seq=2, kind='tool_result', payload={'result':'saved-second'}))
    session.commit()
    result = await frames(session)
    assert result[0].startswith('id: step:1:step-a\n')
    assert 'saved-first' in result[0] and 'saved-second' in result[1]
    result = await frames(session, after_id='step:1:step-a')
    assert 'saved-second' in result[0]
    assert not any('saved-first' in frame for frame in result)


@pytest.mark.asyncio
@pytest.mark.parametrize('cursor', ['junk', '1\ndata: injected', '-1-0', 'memory:-1', 'step:0:'])
async def test_invalid_cursor_rejected_before_streaming(session, cursor):
    with pytest.raises(HTTPException) as error:
        await frames(session, after_id=cursor)
    assert error.value.status_code == 422


def test_redis_poller_preserves_exclusive_stream_id(session, monkeypatch):
    calls=[]
    class Redis:
        def xrange(self, *args, **kwargs):
            return [('123-1', {'data':'{}'})]
        def xread(self, streams, **kwargs):
            calls.append(streams)
            return [('key', [('123-2', {'data':'{"type":"token","text":"new"}'})])]
    monkeypatch.setattr(queue, '_get_redis', lambda: Redis())
    assert next(queue.poll_job_events('j', '123-1')) == ('123-2', {'type':'token','text':'new'})
    assert next(iter(calls[0].values())) == '123-1'


@pytest.mark.asyncio
async def test_latest_queue_cursor_does_not_duplicate_history_using_fallback(session):
    session.add(RunStep(id='s', conversation_id='c', run_id='r', seq=1, payload={'text':'already-seen'}))
    session.commit()
    queue.publish_job_event('j', {'type':'token','text':'already-seen'})
    cursor = next(queue.poll_job_events('j'))[0]
    result = await frames(session, after_id=cursor)
    assert len(result) == 1 and '"type": "done"' in result[0]


def test_http_header_validation_and_terminal_replay(session):
    from app.main import app, api
    from app.db import get_session
    from fastapi.testclient import TestClient
    api.dependency_overrides[get_session] = lambda: session
    try:
        queue.publish_job_event('j', {'type':'token','text':'http-replay'})
        client = TestClient(app)
        response = client.get('/api/v1/jobs/j/events')
        assert response.status_code == 200
        assert 'http-replay' in response.text and response.text.startswith('id: ')
        assert client.get('/api/v1/jobs/j/events', headers={'Last-Event-ID':'invalid'}).status_code == 422
    finally:
        api.dependency_overrides.pop(get_session, None)


@pytest.mark.asyncio
async def test_lost_memory_events_recover_from_durable_steps(session):
    queue.publish_job_event('j', {'type':'token', 'text':'temporary'})
    cursor = next(queue.poll_job_events('j'))[0]
    queue.reset_queue_clients()
    session.add(RunStep(id='saved', conversation_id='c', run_id='r', seq=3, payload={'text':'durable'}))
    session.commit()
    result = await frames(session, after_id=cursor)
    assert 'replay_gap' in result[0]
    assert 'durable' in result[1]
    assert result[1].startswith('id: step:3:saved')


@pytest.mark.asyncio
async def test_expired_redis_cursor_recovers_durable_steps(session, monkeypatch):
    class Redis:
        def xrange(self, *args, **kwargs): return []
        def xread(self, *args, **kwargs): return []
    monkeypatch.setattr(queue, '_get_redis', lambda: Redis())
    session.add(RunStep(id='saved', conversation_id='c', run_id='r', seq=3, payload={'text':'durable'}))
    session.commit()
    result = await frames(session, after_id='123-1')
    assert 'replay_gap' in result[0] and 'durable' in result[1]


@pytest.mark.asyncio
async def test_retained_terminal_markers_cannot_close_a_retried_running_job(session, monkeypatch):
    job = session.get(Job, 'j')
    job.status = 'running'
    session.add(job)
    session.commit()
    # A stale cancellation flag is also weaker than the current persisted attempt.
    monkeypatch.setattr(jobs, 'is_cancelled', lambda *args: True)
    events = [('10-1', {'type':'status','status':'failed'}),
              ('10-2', {'type':'done','status':'failed'}),
              ('10-3', {'type':'token','text':'new attempt progress'})]
    events += [('10-3', {'type':'ping'})] * 8
    monkeypatch.setattr(jobs, 'poll_job_events', lambda *args: (event for event in events))
    response = await jobs.job_events('j', session=session, after_id=None, last_event_id=None)
    stream = response.body_iterator
    try:
        initial = await anext(stream)
        progress = await anext(stream)
        keepalive = await anext(stream)
        assert '"status": "running"' in initial
        assert 'new attempt progress' in progress
        assert keepalive == ': keepalive\n\n'
    finally:
        await stream.aclose()


@pytest.mark.asyncio
async def test_completion_uses_current_status_and_latest_drained_cursor(session):
    queue.publish_job_event('j', {'type':'done','status':'failed'})
    queue.publish_job_event('j', {'type':'token','text':'later persisted output'})
    result = await frames(session)
    assert 'later persisted output' in result[0]
    assert '"status": "succeeded"' in result[-1]
    assert result[-1].splitlines()[0] == result[0].splitlines()[0]


@pytest.mark.asyncio
async def test_trimmed_redis_suffix_resets_to_authoritative_durable_history(session, monkeypatch):
    calls = []
    class Redis:
        def xrange(self, *args, **kwargs): return []
        def xread(self, *args, **kwargs):
            if calls: return []
            calls.append('suffix')
            return [('key', [('20-1', {'data':'{"type":"done","status":"failed"}'})])]
    monkeypatch.setattr(queue, '_get_redis', lambda: Redis())
    session.add(RunStep(id='receipt', conversation_id='c', run_id='r', seq=3,
                        kind='tool_result', payload={'artifactId':'must-survive'}))
    session.commit()
    result = await frames(session, after_id='10-1')
    assert '"reset": true' in result[0] and '"source": "durable_steps"' in result[0]
    assert result[0].startswith('id: step:start\n')
    assert 'must-survive' in result[1]
    assert '"status": "succeeded"' in result[-1]
    assert result[-1].startswith('id: step:3:receipt\n')
    assert calls == []


@pytest.mark.asyncio
async def test_durable_cursor_continues_running_job_until_current_terminal_state(session, monkeypatch):
    job = session.get(Job, 'j')
    job.status = 'running'
    session.add(job)
    session.add(RunStep(id='new', conversation_id='c', run_id='r', seq=2, payload={'text':'new work'}))
    session.commit()
    async def finish_after_poll(_delay):
        job = session.get(Job, 'j')
        job.status = 'succeeded'
        session.add(job)
        session.commit()
    monkeypatch.setattr(jobs.asyncio, 'sleep', finish_after_poll)
    result = await frames(session, after_id='step:1:old')
    assert 'new work' in result[0]
    assert '"status": "succeeded"' in result[-1]
