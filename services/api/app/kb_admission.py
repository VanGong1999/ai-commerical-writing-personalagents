"""Bounded durable source admission; original pins survive retries/restarts."""
import hashlib,json
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Job,KnowledgeDoc


def source_pin(doc):
    fields={'schema':1,'docId':doc.id,'owner':doc.user_id,
            'uriHash':hashlib.sha256((doc.storage_uri or '').encode()).hexdigest(),'sourceHash':doc.hash}
    return {**fields,'id':hashlib.sha256(json.dumps(fields,sort_keys=True,separators=(',',':')).encode()).hexdigest()}


def validate_source_admission(session,doc,job,*,admission=None):
    from .kb_work_scope import KbSourceRevoked
    pin=admission if admission is not None else (job.payload or {}).get('sourceAdmission')
    current=source_pin(doc) if doc is not None else None
    if not isinstance(pin,dict) or doc is None or doc.user_id!=job.user_id:
        raise KbSourceRevoked('任务缺少有效来源准入或来源已撤销，请重新发起')
    if pin==current:return pin
    # A completed, fenced ingest may normalize an uploaded binary/BOM/legacy
    # source. Its atomic checkpoint is proof, not permission to adopt arbitrary edits.
    candidates=session.execute(select(Job.payload).where(Job.type=='kb.ingest',Job.user_id==job.user_id,
        Job.payload['docId'].as_string()==doc.id)).scalars()
    for payload in candidates:
        checkpoint=(payload or {}).get('sourceCheckpoint') or {}
        if (payload.get('sourceAdmission')==pin and checkpoint.get('admissionId')==pin.get('id')
                and checkpoint.get('binding')==current):return pin
    raise KbSourceRevoked('原文版本或归属已变化，旧任务不能自动改读新来源，请重新发起')


def ensure_source_admission(session,doc,job):
    from .kb_work_scope import KbSourceRevoked
    if (job.payload or {}).get('sourceAdmission') is None:
        # The legacy first attempt is admitted once. A prior execution with no
        # proof cannot reconstruct historical source ownership on retry.
        with Session(session.get_bind()) as durable:
            if durable.get_bind().dialect.name=='sqlite':
                durable.connection().exec_driver_sql('BEGIN IMMEDIATE')
            stored=durable.get(Job,job.id)
            if (not stored or stored.user_id!=job.user_id or stored.attempts!=job.attempts
                    or (stored.payload or {}).get('kbExecutionId')!=(job.payload or {}).get('kbExecutionId')):
                raise KbSourceRevoked('任务执行权已变化')
            current=durable.execute(select(KnowledgeDoc).where(KnowledgeDoc.id==doc.id,KnowledgeDoc.user_id==job.user_id)).scalar_one_or_none()
            if current is None:
                raise KbSourceRevoked('任务来源不存在或无权执行')
            existing=(stored.payload or {}).get('sourceAdmission')
            if existing is None:
                if stored.attempts>1 or stored.status not in ('queued','running') or source_pin(current)!=source_pin(doc):
                    raise KbSourceRevoked('历史任务缺少原始来源证明，请重新发起')
                existing=source_pin(current)
                stored.payload={**(stored.payload or {}),'sourceAdmission':existing}
                durable.commit()
            job.payload={**(job.payload or {}),'sourceAdmission':existing}
    return validate_source_admission(session,doc,job)


def ensure_source_bytes(fence, raw_hash):
    """First-read legacy proof; never flush pending source ORM state."""
    import hashlib
    from .kb_work_scope import KbSourceRevoked
    proof = {'admissionId':fence.admission_id,
             'uriHash':hashlib.sha256((fence.storage_uri or '').encode()).hexdigest(), 'rawHash':raw_hash}
    with Session(fence.session.get_bind()) as durable:
        if durable.get_bind().dialect.name == 'sqlite':
            durable.connection().exec_driver_sql('BEGIN IMMEDIATE')
        fence.guard(durable.connection(), write=True)
        job = durable.get(Job, fence.job_id)
        from .models import KbJobSource
        source = durable.get(KbJobSource, (fence.job_id, fence.doc_id)) if fence.bulk else None
        recorded = source.byte_admission if source is not None else (job.payload or {}).get('sourceByteAdmission')
        if recorded is not None and recorded != proof:
            raise KbSourceRevoked('原文字节与本任务首次读取不一致，请重新发起')
        if recorded is None:
            if source is not None:source.byte_admission = proof
            else:job.payload = {**(job.payload or {}), 'sourceByteAdmission':proof}
            durable.commit()
    if fence.bulk:
        from sqlalchemy.orm.attributes import set_committed_value
        row = fence.session.get(KbJobSource, (fence.job_id, fence.doc_id))
        set_committed_value(row, 'byte_admission', proof)
    else:
        job = fence.session.get(Job, fence.job_id)
        job.payload = {**(job.payload or {}), 'sourceByteAdmission':proof}
