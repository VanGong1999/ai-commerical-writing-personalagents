"""Owner-scoped resumable bulk index writes; no model inference."""
import json
from pathlib import Path
from sqlalchemy import or_,select,update
from app.models import Job,KnowledgeDoc,KbJobSource,utcnow
from app.kb_admission import source_pin
from app.kb_bulk import ensure_snapshot
from app.kb_work_scope import guarded_source,current_fence,KbSourceRevoked
from app.source_paths import FileSnapshot,SourceChangedError
from app.queue import publish_job_event

INDEX_VERSION='kb-fts-v3-source-binding'

def _lease_valid(identity,execution):
    from app.job_worker_lease import lease_condition
    return or_(Job.payload['workerExecutionId'].as_string().is_(None),lease_condition(identity,execution))



def active(session,identity,owner,attempt,execution):
    return session.execute(select(Job.id).where(Job.id==identity,Job.user_id==owner,
        Job.attempts==attempt,Job.payload['kbExecutionId'].as_string()==execution,_lease_valid(identity,execution),Job.status.in_(['queued','running']))).first() is not None


def _index_present(session,identity):
    try:
        return session.connection().exec_driver_sql('SELECT 1 WHERE EXISTS (SELECT 1 FROM kb_fts WHERE doc_id=?) AND EXISTS (SELECT 1 FROM kb_doc_vector WHERE doc_id=?) AND EXISTS (SELECT 1 FROM kb_index_bindings WHERE doc_id=?) AND NOT EXISTS (SELECT 1 FROM kb_fts f LEFT JOIN kb_segment_positions p ON p.fts_rowid=f.rowid AND p.doc_id=f.doc_id WHERE f.doc_id=? AND p.fts_rowid IS NULL)',(identity,identity,identity,identity)).first() is not None
    except Exception:
        session.rollback()
        return False


def _cached(session,doc,job,fence,row):
    receipt=row.receipt or {}
    if row.outcome!='indexed' or receipt.get('version')!=INDEX_VERSION or receipt.get('bindingId')!=source_pin(doc)['id']:
        return False
    observed=receipt.get('file')
    if observed:
        snapshot=FileSnapshot(observed['requested'],Path(observed['path']),tuple(observed['signature']))
        try:snapshot.check()
        except (OSError,ValueError,RuntimeError):return False
        object.__setattr__(fence,'file_snapshot',snapshot)
    elif not (doc.storage_uri or '').startswith('inline:'):
        return False
    fence.guard()
    return _index_present(session,doc.id)


@guarded_source
async def reindex_one(session,doc,job):
    from kb_pipeline import _extract_text_from_storage
    from kb_retrieval import index_document
    fence=current_fence(session,job)
    row=session.get(KbJobSource,(job.id,doc.id),populate_existing=True)
    if _cached(session,doc,job,fence,row):return True
    text=_extract_text_from_storage(doc)
    receipt={'version':INDEX_VERSION,'bindingId':source_pin(doc)['id']}
    if fence.file_snapshot is not None:
        snapshot=fence.file_snapshot
        receipt['file']={'requested':snapshot.requested,'path':str(snapshot.path),'signature':list(snapshot.signature)}
    def committed(connection):
        fence.guard(connection,write=True)
        connection.execute(update(KbJobSource).where(KbJobSource.job_id==fence.job_id,KbJobSource.doc_id==fence.doc_id)
            .values(outcome='indexed',error=None,receipt=receipt,updated_at=utcnow()))
    index_document(doc.id,doc.title,text,guard=fence.guard,on_indexed=committed)
    return False


def _summary(session,identity,owner,attempt,execution,cached):
    states=session.execute(select(KbJobSource.outcome).where(KbJobSource.job_id==identity)).scalars().all()
    result={'total':len(states),'reindexed':states.count('indexed'),'failed':states.count('failed'),
            'revoked':states.count('revoked'),'pending':states.count('pending'),'cached':cached}
    session.execute(update(Job).where(Job.id==identity,Job.user_id==owner,Job.attempts==attempt,Job.payload['kbExecutionId'].as_string()==execution,_lease_valid(identity,execution))
        .values(result_ref=json.dumps(result,ensure_ascii=False)).execution_options(synchronize_session=False))
    session.commit()
    return result


async def run_reindex(session,job):
    from worker_handlers import JobCancelledError
    identity,owner,attempt,execution=job.id,job.user_id,job.attempts,(job.payload or {}).get('kbExecutionId')
    cached=0;previous=session.autoflush;session.autoflush=False
    try:
        ensure_snapshot(session,job)
        sources=session.execute(select(KbJobSource.doc_id).where(KbJobSource.job_id==identity).order_by(KbJobSource.doc_id)).scalars().all()
        for doc_id in sources:
            if not active(session,identity,owner,attempt,execution):raise JobCancelledError('重建已取消或执行权已变化')
            try:
                doc=session.execute(select(KnowledgeDoc).where(KnowledgeDoc.id==doc_id,KnowledgeDoc.user_id==owner)
                    .execution_options(populate_existing=True)).scalar_one_or_none()
                cached+=int(await reindex_one(session,doc,job,_source_attempt=attempt,_source_execution=execution))
            except Exception as exc:
                session.rollback()
                if not active(session,identity,owner,attempt,execution):raise JobCancelledError('重建已取消或执行权已变化') from exc
                outcome='revoked' if isinstance(exc,KbSourceRevoked) else 'failed'
                message=str(exc)[:500]
                condition=select(Job.id).where(Job.id==identity,Job.user_id==owner,Job.attempts==attempt,Job.payload['kbExecutionId'].as_string()==execution,_lease_valid(identity,execution),
                    Job.status.in_(['queued','running'])).exists()
                session.execute(update(KbJobSource).where(KbJobSource.job_id==identity,KbJobSource.doc_id==doc_id,condition)
                    .values(outcome=outcome,error=message,updated_at=utcnow()))
                session.commit()
                publish_job_event(identity,{'type':'token','text':f'来源 {doc_id} 未完成：{message}\n'})
        result=_summary(session,identity,owner,attempt,execution,cached)
        if not active(session,identity,owner,attempt,execution):raise JobCancelledError('重建已取消或执行权已变化')
        if result['failed'] or result['revoked'] or result['pending']:
            raise RuntimeError(f"索引未全部完成：{result['reindexed']}/{result['total']}，失败 {result['failed']}，来源失效 {result['revoked']}；重试保留原来源清单，新资料请重新更新搜索")
        publish_job_event(identity,{'type':'token','text':f"索引已更新 {result['reindexed']}/{result['total']}，复用 {cached}。\n"})
    except KbSourceRevoked as exc:
        session.rollback();raise JobCancelledError(str(exc)) from exc
    except JobCancelledError:
        session.rollback();_summary(session,identity,owner,attempt,execution,cached);raise
    finally:
        session.autoflush=previous
        session.refresh(job)
