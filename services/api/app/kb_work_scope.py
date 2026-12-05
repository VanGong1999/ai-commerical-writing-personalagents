"""Short-lived source authority fences for background knowledge operations."""
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from sqlalchemy import event, select, update
from .models import KnowledgeDoc, Job, AnalysisReport, GraphSnapshot, TropeClip, StoryFingerprint, KbJobSource


_UNSET = object()


class KbSourceRevoked(RuntimeError):
    pass


class KbSourceBytesChanged(KbSourceRevoked):
    pass


@dataclass(frozen=True)
class SourceFence:
    session: object
    doc_id: str
    job_id: str
    owner: str
    storage_uri: str | None
    source_hash: str | None
    admission_id: str
    attempt: int
    bulk: bool = False
    execution_id: str | None = None
    file_snapshot: object = field(default=None, repr=False, compare=False)
    normalized_snapshot: object = field(default=None, repr=False, compare=False)
    worker_execution: str | None = None

    @classmethod
    def capture(cls, session, doc, job, *, expected_attempt=None, expected_execution=_UNSET):
        bulk = job.type == 'kb.reindex_all'
        if doc is None or (not bulk and (job.payload or {}).get('docId') != doc.id):
            raise KbSourceRevoked('知识来源与任务不匹配，已停止写回')
        from .kb_admission import ensure_source_admission, validate_source_admission
        if bulk:
            row = session.get(KbJobSource, (job.id, doc.id), populate_existing=True)
            if row is None:raise KbSourceRevoked('文档不在本次重建来源清单内')
            pin = validate_source_admission(session, doc, job, admission=row.admission)
        else:
            pin = ensure_source_admission(session, doc, job)
        return cls(session, doc.id, job.id, job.user_id, doc.storage_uri, doc.hash, pin['id'],
                   job.attempts if expected_attempt is None else expected_attempt, bulk,
                   (job.payload or {}).get('kbExecutionId') if expected_execution is _UNSET else expected_execution,
                   worker_execution=(job.payload or {}).get('workerExecutionId'))

    def expected_bytes_hash(self):
        if self.source_hash is not None:
            return self.source_hash
        job = self.session.get(Job, self.job_id)
        row = self.session.get(KbJobSource, (self.job_id, self.doc_id)) if self.bulk else None
        proof = row.byte_admission if row is not None else (job.payload or {}).get('sourceByteAdmission')
        if proof is None:
            return None
        import hashlib
        if (not isinstance(proof, dict) or proof.get('admissionId') != self.admission_id
                or proof.get('uriHash') != hashlib.sha256((self.storage_uri or '').encode()).hexdigest()):
            raise KbSourceRevoked('原文字节证明与本任务来源不符')
        return proof['rawHash']

    def bind_file(self, read):
        from .source_paths import SourceChangedError
        from .kb_admission import ensure_source_bytes
        if self.file_snapshot is not None:
            try:self.file_snapshot.check()
            except SourceChangedError as exc:raise KbSourceBytesChanged(str(exc)) from exc
            if self.file_snapshot != read.snapshot:
                raise KbSourceRevoked('任务期间不能改绑其他物理原文')
        object.__setattr__(self, 'file_snapshot', read.snapshot)
        if self.source_hash is None:
            ensure_source_bytes(self, read.raw_hash)

    def guard(self, connection=None, *, write=False):
        from .source_paths import SourceChangedError
        for snapshot in (self.file_snapshot, self.normalized_snapshot):
            if snapshot is not None:
                try:snapshot.check()
                except (SourceChangedError, ValueError) as exc:raise KbSourceBytesChanged(str(exc)) from exc
        connection = self.session.connection() if connection is None else connection
        membership = (select(KbJobSource.job_id).where(KbJobSource.job_id == self.job_id,
            KbJobSource.doc_id == self.doc_id, KbJobSource.admission['id'].as_string() == self.admission_id).exists()
            if self.bulk else (Job.payload['docId'].as_string() == self.doc_id)
                & (Job.payload['sourceAdmission']['id'].as_string() == self.admission_id))
        conditions = (
            KnowledgeDoc.id == self.doc_id, KnowledgeDoc.user_id == self.owner,
            KnowledgeDoc.storage_uri == self.storage_uri, KnowledgeDoc.hash == self.source_hash,
            select(Job.id).where(Job.id == self.job_id, Job.user_id == self.owner,
                Job.attempts == self.attempt, Job.payload['kbExecutionId'].as_string() == self.execution_id, Job.status.in_(['queued', 'running']),
                Job.type == 'kb.reindex_all' if self.bulk else Job.type.in_(['kb.ingest','kb.analyze','kb.report']),
                membership).exists(),
        )
        if self.worker_execution is not None:
            from .job_worker_lease import lease_condition
            conditions += (lease_condition(self.job_id, self.worker_execution),)
        if write:
            result = connection.execute(update(KnowledgeDoc).where(*conditions).values(updated_at=KnowledgeDoc.updated_at))
            allowed = result.rowcount == 1
        else:
            allowed = connection.execute(select(KnowledgeDoc.id).where(*conditions)).first() is not None
        if not allowed:
            raise KbSourceRevoked('知识来源已撤销、变更或任务已取消；迟到结果未采纳')


_current = ContextVar('kb_source_fence', default=None)


def current_fence(session, job=None):
    scope = _current.get()
    return scope if scope and scope.session is session and (job is None or scope.job_id == job.id) else None


def guarded_source(function):
    @wraps(function)
    async def run(session, doc, job, *args, **kwargs):
        with session.no_autoflush:
            scope = SourceFence.capture(session, doc, job, expected_attempt=kwargs.pop("_source_attempt", None), expected_execution=kwargs.pop("_source_execution", _UNSET))
            scope.guard()
        def before_flush(active, context, instances):
            related = (KnowledgeDoc, AnalysisReport, GraphSnapshot, TropeClip, StoryFingerprint)
            rows = [row for row in (*active.new, *active.dirty, *active.deleted) if isinstance(row, related)]
            if rows:
                for row in rows:
                    identity = row.id if isinstance(row, KnowledgeDoc) else row.source_doc_id if isinstance(row, TropeClip) else row.doc_id
                    if identity != scope.doc_id:
                        raise KbSourceRevoked('知识任务不能写入其他来源')
                # The no-op conditional update locks the source within the same
                # transaction as derived writes. No lock spans a model await.
                scope.guard(active.connection(), write=True)
        token = _current.set(scope)
        previous_autoflush = session.autoflush
        session.autoflush = False
        event.listen(session, 'before_flush', before_flush)
        try:
            return await function(session, doc, job, *args, **kwargs)
        except KbSourceRevoked:
            session.rollback()
            raise
        finally:
            session.autoflush = previous_autoflush
            event.remove(session, 'before_flush', before_flush)
            _current.reset(token)
    return run


def fence_for_document(doc):
    scope = _current.get()
    return scope if scope is not None and scope.doc_id == doc.id else None
