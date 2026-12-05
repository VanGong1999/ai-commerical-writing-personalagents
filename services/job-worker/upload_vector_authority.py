"""Uploaded vectors are admitted by live document owner and content version."""
from dataclasses import dataclass
from sqlmodel import Session,select
from app.models import KnowledgeDoc
from app.job_worker_lease import WorkerLeaseLost,guard_current_worker


@dataclass(frozen=True)
class UploadSnapshot:
    identity:str
    owner:str
    source_hash:str|None
    uri:str|None

    def check(self):
        if snapshot(self.identity)!=self:
            raise WorkerLeaseLost('Uploaded source changed during embedding; stale vectors discarded')
        from app.db import engine
        with engine.connect() as connection:guard_current_worker(connection)


def snapshot(identity):
    from app.db import engine
    with Session(engine) as session:
        row=session.exec(select(KnowledgeDoc.id,KnowledgeDoc.user_id,KnowledgeDoc.hash,KnowledgeDoc.storage_uri)
            .where(KnowledgeDoc.id==identity)).first()
        if row is None:raise WorkerLeaseLost('Uploaded source was removed; stale vectors discarded')
        return UploadSnapshot(*row)


def admitted(hits,owner):
    from app.db import engine
    identities=list({hit['docId'] for hit in hits})
    versions={}
    with Session(engine) as session:
        for start in range(0,len(identities),256):
            for identity,version in session.exec(select(KnowledgeDoc.id,KnowledgeDoc.hash).where(
                KnowledgeDoc.user_id==owner,KnowledgeDoc.id.in_(identities[start:start+256]))):
                if version:versions[identity]=version
    return [hit for hit in hits if hit.get('_owner')==owner and hit.get('contentHash')==versions.get(hit['docId']) and hit.get('contentHash')]
