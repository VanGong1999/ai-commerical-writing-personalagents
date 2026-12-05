#!/usr/bin/env python3
"""Job worker — consumes Redis/in-memory queue for KB / crawler / eval / usage heavy work."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from pathlib import Path

# Import API package modules
API_ROOT = Path(__file__).resolve().parents[1] / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from sqlalchemy import func, or_, update  # noqa: E402
from sqlmodel import Session, select  # noqa: E402

from app.db import engine, init_db  # noqa: E402
from app.models import Job, KnowledgeDoc, utcnow, new_id  # noqa: E402
from app.queue import claim_job, is_cancelled, publish_job_event  # noqa: E402
from app.scheduling import MAINTENANCE_NOOP, WORKER_JOB_TYPES  # noqa: E402
from app.settings import get_settings  # noqa: E402
from app.job_worker_lease import claim, finish, LeaseKeeper, WorkerLeaseLost, guarded_session, recover_expired  # noqa: E402
from worker_handlers import (  # noqa: E402
    JobCancelledError,
    handle_analytics_review,
    handle_crawler_run,
    handle_eval_patrol,
    handle_eval_run,
    handle_eval_score_artifact,
    handle_hotspot_refresh,
    handle_kb_analyze,
    handle_kb_ingest,
    handle_kb_reindex_all,
    handle_knowledge_reindex,
    handle_prioritize_proposals,
    handle_run_digest,
    handle_usage_rollup,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("job-worker")

_UNSET = object()

def mark_job(session: Session, job: Job, status: str, error: str | None = None, *, expected_attempt=None, expected_execution=_UNSET) -> None:
    if (job.payload or {}).get('workerExecutionId'):
        raise WorkerLeaseLost('租约任务必须使用领取时保存的执行身份完成，不能采用当前对象身份')
    if job.type in {'kb.ingest','kb.analyze','kb.report','kb.reindex_all'} and status in {'succeeded','failed','cancelled','dead'}:
        values={'status':status,'finished_at':utcnow()}
        if error:values['error']=error
        attempt=job.attempts if expected_attempt is None else expected_attempt
        execution=(job.payload or {}).get('kbExecutionId') if expected_execution is _UNSET else expected_execution
        session.execute(update(Job).where(Job.id==job.id,Job.status=='running',Job.attempts==attempt,Job.payload['kbExecutionId'].as_string()==execution)
            .values(**values).execution_options(synchronize_session=False))
        session.commit();session.refresh(job)
        publish_job_event(job.id,{'type':'status','status':job.status,'jobId':job.id,'error':job.error})
        return
    job.status = status
    if status == "running" and not job.started_at:
        job.started_at = utcnow()
    if status in {"succeeded", "failed", "cancelled", "dead"}:
        job.finished_at = utcnow()
    if error:
        job.error = error
    job.attempts += 1 if status == "running" else 0
    session.add(job)
    session.commit()
    session.refresh(job)
    publish_job_event(job.id, {"type": "status", "status": status, "jobId": job.id, "error": error})


def recover_orphaned_jobs(session: Session) -> None:
    recovered = recover_expired(session.get_bind())
    for identity in recovered:
        publish_job_event(identity, {'type':'status','jobId':identity,'status':'failed',
                                    'error':'Worker 心跳已过期，任务中断；可重试'})
        publish_job_event(identity, {'type':'done','status':'failed'})
    if recovered:
        logger.info('recovered %d expired execution(s)', len(recovered))


def _claim_kb_job(session, job_id):
    return claim(session, job_id, ttl_s=get_settings().job_worker_lease_seconds) is not None


def _claim_run_digest(session, job_id):
    return claim(session, job_id, ttl_s=get_settings().job_worker_lease_seconds) is not None


async def process_one(job_id: str, envelope: dict) -> None:
    with Session(engine) as session:
        ttl = get_settings().job_worker_lease_seconds
        scope = claim(session, job_id, ttl_s=ttl)
        if scope is None:
            return
        job = session.get(Job, job_id, populate_existing=True)

        def terminal(status, error=None):
            accepted = finish(session, scope, status, error)
            session.refresh(job)
            if accepted:
                publish_job_event(job_id, {'type':'status','status':job.status,'jobId':job_id,'error':job.error})
                publish_job_event(job_id, {'type':'done','status':job.status})
            return accepted

        with LeaseKeeper(engine, scope, ttl), guarded_session(session, scope):
            try:
                if is_cancelled(job_id):
                    terminal('cancelled')
                    return
                publish_job_event(job_id, {'type':'status','status':'running','jobId':job_id,'error':None})
                publish_job_event(job_id, {'type':'token','text':f'开始处理 {job.type}…\n'})
                if job.type == "kb.ingest":
                    await handle_kb_ingest(session, job)
                elif job.type in {"kb.analyze", "kb.report"}:
                    await handle_kb_analyze(session, job)
                elif job.type == "kb.reindex_all":
                    await handle_kb_reindex_all(session, job)
                elif job.type in {"knowledge.vector_ingest", "knowledge.reindex"}:
                    await handle_knowledge_reindex(session, job)
                elif job.type == "crawler.run":
                    await handle_crawler_run(session, job)
                elif job.type == "hotspot.refresh":
                    await handle_hotspot_refresh(session, job)
                elif job.type == "analytics.review":
                    await handle_analytics_review(session, job)
                elif job.type == "run.digest":
                    await handle_run_digest(session, job)
                elif job.type == "usage.rollup":
                    await handle_usage_rollup(session, job)
                elif job.type == "gap_scan.prioritize":
                    await handle_prioritize_proposals(session, job)
                elif job.type == "eval.run":
                    await handle_eval_run(session, job)
                elif job.type == "eval.score_artifact":
                    await handle_eval_score_artifact(session, job)
                elif job.type == "eval.patrol":
                    await handle_eval_patrol(session, job)
                elif job.type == MAINTENANCE_NOOP:
                    job.result_ref = job.result_ref or "noop"
                else:
                    raise ValueError(f"未知任务类型 {job.type}")
                terminal('cancelled' if is_cancelled(job_id) else 'succeeded')
            except WorkerLeaseLost:
                session.rollback()
                logger.warning('execution authority lost for %s; discarded late result', job_id)
            except JobCancelledError as exc:
                session.rollback()
                terminal('cancelled', str(exc))
            except Exception as exc:
                session.rollback()
                logger.exception('job failed %s', job_id)
                if terminal('dead' if scope.attempt >= job.max_attempts else 'failed', str(exc)):
                    publish_job_event(job_id, {'type':'error','message':str(exc)})


def next_queued_worker_job(session):
    job = session.exec(select(Job).where(Job.status == 'queued', Job.type.in_(WORKER_JOB_TYPES),
        or_(Job.scheduled_at.is_(None), Job.scheduled_at <= utcnow()))
        .order_by(Job.priority.desc(), Job.created_at, Job.id).limit(1)).first()
    return {'jobId':job.id, 'type':job.type} if job else None


async def main_loop() -> None:
    init_db()
    settings = get_settings()
    logger.info("job-worker started redis=%s db=%s", settings.redis_url, settings.database_url)
    try:
        with Session(engine) as session:
            recover_orphaned_jobs(session)
    except Exception:
        logger.exception('startup recovery unavailable; retrying during idle sweep')
    last_recovery = time.monotonic()
    while True:
        if time.monotonic() - last_recovery >= 10:
            try:
                with Session(engine) as session:
                    recover_orphaned_jobs(session)
            except Exception:
                logger.exception('expired lease sweep unavailable; worker remains available')
            last_recovery = time.monotonic()
        try:
            envelope = claim_job(timeout_s=2.0)
        except Exception:
            logger.warning('queue unavailable; checking durable queued work', exc_info=True)
            envelope = None
        if not envelope:
            with Session(engine) as session:
                envelope = next_queued_worker_job(session)
        if not envelope:
            await asyncio.sleep(0.05)
            continue
        job_id = envelope.get("jobId") or envelope.get("job_id")
        if not job_id:
            continue
        try:
            await process_one(job_id, envelope)
        except Exception:
            logger.exception('dispatch failed for %s; worker remains available', job_id)
            await asyncio.sleep(.2)


if __name__ == "__main__":
    try:
        asyncio.run(main_loop())
    except KeyboardInterrupt:
        logger.info("job-worker stopped")
