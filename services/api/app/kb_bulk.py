"""Server-owned bulk source snapshots, stored outside model-facing Job payloads."""
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlmodel import select
from .models import Job,KnowledgeDoc,KbJobSource
from .kb_admission import source_pin
from .kb_work_scope import KbSourceRevoked


def snapshot_sources(session,job):
    docs=session.exec(select(KnowledgeDoc).where(KnowledgeDoc.user_id==job.user_id).order_by(KnowledgeDoc.id)).all()
    job.payload={'sourceSnapshotVersion':1,'sourceCount':len(docs)}
    session.add(job)
    for doc in docs:
        session.add(KbJobSource(job_id=job.id,doc_id=doc.id,title=doc.title,admission=source_pin(doc)))


def ensure_snapshot(session,job):
    if (job.payload or {}).get('sourceSnapshotVersion')==1:
        expected=job.payload.get('sourceCount')
        actual=session.execute(select(func.count()).select_from(KbJobSource).where(KbJobSource.job_id==job.id)).scalar_one()
        if type(expected) is not int or expected<0 or expected!=actual:
            raise KbSourceRevoked('重建来源记录不完整，请重新发起')
        return
    with Session(session.get_bind()) as durable:
        if durable.get_bind().dialect.name=='sqlite':durable.connection().exec_driver_sql('BEGIN IMMEDIATE')
        current=durable.get(Job,job.id)
        if (not current or current.user_id!=job.user_id or current.attempts!=job.attempts
                or (current.payload or {}).get('kbExecutionId')!=(job.payload or {}).get('kbExecutionId')
                or current.status not in ('queued','running')):
            raise KbSourceRevoked('重建任务已取消或执行权已变化')
        if (current.payload or {}).get('sourceSnapshotVersion')!=1:
            if current.attempts>1:raise KbSourceRevoked('旧重建任务没有原始来源清单，请重新发起')
            # SQLAlchemy Session has execute rather than SQLModel exec.
            # Use the same bind/transaction via SQL queries below.
            docs=durable.execute(select(KnowledgeDoc).where(KnowledgeDoc.user_id==current.user_id).order_by(KnowledgeDoc.id)).scalars().all()
            current.payload={'sourceSnapshotVersion':1,'sourceCount':len(docs),
                             **({'kbExecutionId':current.payload['kbExecutionId']} if (current.payload or {}).get('kbExecutionId') else {})}
            durable.add_all([KbJobSource(job_id=current.id,doc_id=d.id,title=d.title,admission=source_pin(d)) for d in docs])
            durable.commit()
        payload=dict(current.payload)
    from sqlalchemy.orm.attributes import set_committed_value
    set_committed_value(job, 'payload', payload)
