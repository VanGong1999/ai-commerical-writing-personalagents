from types import SimpleNamespace
import redis
from app import queue


def test_first_redis_outage_recovers_without_process_restart(monkeypatch):
    now = [100.0]
    calls = []
    def connect(*args, **kwargs):
        calls.append(now[0])
        if len(calls) == 1:
            raise ConnectionError("still starting")
        return SimpleNamespace(ping=lambda: True)
    queue.reset_queue_clients()
    monkeypatch.setattr(redis.Redis, "from_url", connect)
    monkeypatch.setattr(queue, "time", SimpleNamespace(monotonic=lambda: now[0]))
    try:
        assert queue._get_redis() is None
        assert queue._get_redis() is None
        assert len(calls) == 1
        now[0] += 15
        assert queue._get_redis().ping()
        assert len(calls) == 2
    finally:
        queue.reset_queue_clients()
