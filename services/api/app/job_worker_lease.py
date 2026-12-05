"""Durable Python worker execution authority; no queue or provider dependency."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
import logging
import os
import socket
import threading

from sqlalchemy import case, delete, event, func, insert, or_, select, update
from sqlmodel import Session

from .models import Job, JobWorkerLease, KnowledgeDoc, new_id, utcnow
from .scheduling import WORKER_JOB_TYPES

logger = logging.getLogger(__name__)
KB_TYPES = frozenset({'kb.ingest', 'kb.analyze', 'kb.report', 'kb.reindex_all'})
WORKER_OWNER = f'{socket.gethostname()}:{os.getpid()}:{new_id()}'
_CURRENT_WORKER=ContextVar('current_job_worker_claim',default=None)


class WorkerLeaseLost(RuntimeError):
    pass


@dataclass(frozen=True)
class WorkerClaim:
    job_id: str
    owner: str
    execution_id: str
    attempt: int
    user_id: str


def _clock(now=None):
    # SQLite evaluates this after obtaining its write lock. Never bind a time
    # captured before a potentially long busy wait to production lease checks.
    return now if now is not None else func.strftime('%Y-%m-%d %H:%M:%f', 'now')


def _expiry(now, ttl_s):
    return now + timedelta(seconds=ttl_s) if now is not None else func.strftime(
        '%Y-%m-%d %H:%M:%f', 'now', f'+{float(ttl_s)} seconds')


def _live(now=None):
    return func.julianday(JobWorkerLease.lease_until) > func.julianday(_clock(now))


def claim(session, identity, *, owner=WORKER_OWNER, ttl_s=90, now=None):
    execution = new_id()
    payload = func.json_set(Job.payload, '$.workerExecutionId', execution)
    kb_payload = func.json_set(Job.payload, '$.workerExecutionId', execution, '$.kbExecutionId', execution)
    with session.no_autoflush:
        row = session.execute(update(Job).where(Job.id == identity, Job.status == 'queued',
            Job.type.in_(WORKER_JOB_TYPES), or_(Job.scheduled_at.is_(None), Job.scheduled_at <= _clock(now))).values(status='running', attempts=Job.attempts + 1,
            started_at=func.coalesce(Job.started_at, _clock(now)), finished_at=None, error=None,
            payload=case((Job.type.in_(KB_TYPES), kb_payload), else_=payload))
            .returning(Job.attempts, Job.user_id).execution_options(synchronize_session=False)).first()
        if row is None:
            session.rollback()
            return None
        session.execute(delete(JobWorkerLease).where(JobWorkerLease.job_id == identity))
        session.execute(insert(JobWorkerLease).values(job_id=identity, owner=owner,
            execution_id=execution, attempt=row[0], heartbeat_at=_clock(now),
            lease_until=_expiry(now, ttl_s)))
        session.commit()
    return WorkerClaim(identity, owner, execution, row[0], row[1])


def lease_condition(identity, execution, *, now=None, owner=None, attempt=None):
    conditions = [JobWorkerLease.job_id == identity, JobWorkerLease.execution_id == execution,
                  _live(now)]
    if owner is not None:
        conditions.append(JobWorkerLease.owner == owner)
    if attempt is not None:
        conditions.append(JobWorkerLease.attempt == attempt)
    return select(JobWorkerLease.job_id).where(*conditions).exists()


def _job_condition(scope, now=None):
    return (Job.id == scope.job_id, Job.user_id == scope.user_id, Job.status == 'running', Job.attempts == scope.attempt,
            Job.payload['workerExecutionId'].as_string() == scope.execution_id,
            lease_condition(scope.job_id, scope.execution_id, now=now, owner=scope.owner, attempt=scope.attempt))


def guard(connection, scope, *, write=False):
    conditions = _job_condition(scope)
    if write:
        changed = connection.execute(update(Job).where(*conditions).values(priority=Job.priority))
        allowed = changed.rowcount == 1
    else:
        allowed = connection.execute(select(Job.id).where(*conditions)).first() is not None
    if not allowed:
        raise WorkerLeaseLost('后台任务执行权已过期、撤销或变化；旧执行结果未采纳')


@contextmanager
def guarded_session(session, scope):
    def before_flush(active, *_):
        if active.new or active.dirty or active.deleted:
            guard(active.connection(), scope, write=True)
    token=_CURRENT_WORKER.set(scope)
    event.listen(session, 'before_flush', before_flush)
    try:
        yield
    finally:
        event.remove(session, 'before_flush', before_flush)
        _CURRENT_WORKER.reset(token)


def guard_current_worker(connection, *, write=False):
    scope=_CURRENT_WORKER.get()
    if scope is not None:guard(connection,scope,write=write)


def renew(bind, scope, *, ttl_s=90, now=None):
    with Session(bind) as session:
        job_active = select(Job.id).where(Job.id == scope.job_id, Job.user_id == scope.user_id, Job.status == 'running',
            Job.attempts == scope.attempt,
            Job.payload['workerExecutionId'].as_string() == scope.execution_id).exists()
        changed = session.execute(update(JobWorkerLease).where(JobWorkerLease.job_id == scope.job_id,
            JobWorkerLease.owner == scope.owner, JobWorkerLease.execution_id == scope.execution_id,
            JobWorkerLease.attempt == scope.attempt, _live(now), job_active)
            .values(heartbeat_at=_clock(now), lease_until=_expiry(now, ttl_s)))
        session.commit()
        return changed.rowcount == 1


class LeaseKeeper:
    """Independent heartbeat survives a blocked asyncio loop or synchronous parser."""
    def __init__(self, bind, scope, ttl_s=90):
        self.bind, self.scope, self.ttl_s = bind, scope, ttl_s
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, name='job-lease-heartbeat', daemon=True)

    def _run(self):
        interval = min(10, max(.25, self.ttl_s / 3))
        while not self.stop_event.wait(interval):
            try:
                if not renew(self.bind, self.scope, ttl_s=self.ttl_s):
                    return
            except Exception:
                # A short SQLite lock is transient; never resurrect an expired lease.
                logger.warning('job heartbeat unavailable for %s', self.scope.job_id, exc_info=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop_event.set()
        self.thread.join(timeout=2)


def finish(session, scope, status, error=None):
    """Flush under authority, then atomically finish only this still-live execution."""
    with session.no_autoflush:
        # A DB cancellation may already have committed while the handler unwound.
        active = session.connection().execute(select(Job.status, Job.payload, Job.user_id).where(Job.id == scope.job_id)).first()
        if active is None:
            session.rollback()
            return False
        if active[0] != 'running':
            session.rollback()
            return active[0] == 'cancelled' and active[2] == scope.user_id and (active[1] or {}).get('workerExecutionId') == scope.execution_id
        session.flush()
        changed = session.execute(update(Job).where(*_job_condition(scope)).values(status=status,
            finished_at=_clock(), error=error).execution_options(synchronize_session=False))
        if not changed.rowcount:
            session.rollback()
            return False
        if changed.rowcount:
            session.execute(delete(JobWorkerLease).where(JobWorkerLease.job_id == scope.job_id,
                JobWorkerLease.execution_id == scope.execution_id, JobWorkerLease.owner == scope.owner))
        session.commit()
        return changed.rowcount == 1


def restore_source_after_stopped_job(session, job):
    if job.type not in {'kb.ingest', 'kb.analyze', 'kb.report'}:
        return
    identity = (job.payload or {}).get('docId')
    doc = session.execute(select(KnowledgeDoc).where(KnowledgeDoc.id == identity,
        KnowledgeDoc.user_id == job.user_id)).scalar_one_or_none()
    if doc is None:
        return
    from .kb_admission import validate_source_admission
    from .kb_work_scope import KbSourceRevoked
    try:
        validate_source_admission(session, doc, job)
    except KbSourceRevoked:
        return
    competing = session.execute(select(Job.id).where(Job.id != job.id, Job.user_id == job.user_id,
        Job.status == 'running', Job.type.in_(KB_TYPES), Job.payload['docId'].as_string() == identity)).first()
    if competing:
        return
    if doc.status == 'analyzing' and job.type in {'kb.analyze', 'kb.report'}:
        doc.status = 'ready'
    elif doc.status in {'processing', 'parsing'} and job.type == 'kb.ingest':
        doc.status = 'failed'
    session.add(doc)


def recover_expired(bind, *, now=None, limit=100):
    """A renewed/replaced lease wins; unproven legacy running jobs are untouched."""
    recovered = []
    with Session(bind) as session:
        rows = session.execute(select(JobWorkerLease.job_id, JobWorkerLease.execution_id,
            JobWorkerLease.owner, JobWorkerLease.lease_until, JobWorkerLease.attempt)
            .join(Job, Job.id == JobWorkerLease.job_id).where(Job.status == 'running',
            Job.type.in_(WORKER_JOB_TYPES), func.julianday(JobWorkerLease.lease_until) <= func.julianday(_clock(now)))
            .order_by(JobWorkerLease.lease_until).limit(limit)).all()
        for identity, execution, owner, until, attempt in rows:
            # Generation + current expiry is the CAS. ORM timestamp text may
            # round-trip with a different fractional precision; renewal into the
            # future must win regardless of its serialized representation.
            observed = select(JobWorkerLease.job_id).where(JobWorkerLease.job_id == identity,
                JobWorkerLease.execution_id == execution, JobWorkerLease.owner == owner,
                JobWorkerLease.attempt == attempt,
                func.julianday(JobWorkerLease.lease_until) <= func.julianday(_clock(now))).exists()
            changed = session.execute(update(Job).where(Job.id == identity, Job.status == 'running',
                Job.attempts == attempt, Job.payload['workerExecutionId'].as_string() == execution, observed)
                .values(status='failed', finished_at=_clock(now), error='Worker 心跳已过期，任务中断；可重试并复用已提交成果')
                .execution_options(synchronize_session=False))
            if changed.rowcount:
                job = session.get(Job, identity, populate_existing=True)
                restore_source_after_stopped_job(session, job)
                session.execute(delete(JobWorkerLease).where(JobWorkerLease.job_id == identity,
                    JobWorkerLease.execution_id == execution, JobWorkerLease.owner == owner))
                recovered.append(identity)
            session.commit()
    return recovered
