from test_nested_generation import admitted
from app.models import Artifact, ArtifactVersion, Job, RunStep
from app.schemas import PatchArtifactIn
from app.routers.projects import patch_artifact
from sqlmodel import select
from fastapi import HTTPException
import pytest


def authorized(admitted):
    s,root,source,admission=admitted
    admission.payload={**admission.payload,'retryAdmissionId':'author','retryOfChildRunId':'failed','branchId':'branch'}
    s.add(admission)
    s.add(Job(id='j',project_id='p',user_id='owner',type='agent.run',status='running',result_ref='root',payload={'branchRetryAdmissionId':'author'}))
    s.add(RunStep(id='author',run_id='root',conversation_id='project:p',seq=3,kind='branch_retry',actor='user',payload={
        'request':{'retainedArtifactVersions':{'a':1}},'jobId':'j','branchId':'branch','sourceChildRunId':'failed','retainedArtifactVersions':{'a':1},'retainedArtifactOwners':{'a':'failed'}}))
    s.add(Artifact(id='a',project_id='p',title='原稿',type='logline',version=1,status='candidate',created_by_run_id='failed',body_markdown='原稿'))
    s.commit()
    return s


def test_retained_writer_revises_same_id_and_records_new_version_actor(admitted):
    s=authorized(admitted)
    for version in (1,2):
        art=patch_artifact('p','a',PatchArtifactIn(generationRunId='child',generationLeaseVersion=2,expectedVersion=version,bodyMarkdown='修订'+str(version)),s)
        assert art.version==version+1 and art.id=='a' and art.created_by_run_id=='failed'
    versions=s.exec(select(ArtifactVersion).where(ArtifactVersion.artifact_id=='a',ArtifactVersion.version>1)).all()
    assert [v.actor for v in versions]==['agent:child','agent:child']
    assert len(s.exec(select(Artifact)).all())==1


@pytest.mark.parametrize('change',['foreign_candidate','author_edit','adopted','stale_selection','changed_authorization','closed'])
def test_retained_writer_cannot_cross_author_selection_or_overwrite_author_edits(admitted,change):
    from uuid import NAMESPACE_URL,uuid5
    import json
    s=authorized(admitted)
    if change=='foreign_candidate':
        s.add(Artifact(id='b',project_id='p',title='兄弟稿',type='logline',status='candidate',created_by_run_id='sibling'))
    elif change=='author_edit':
        patch_artifact('p','a',PatchArtifactIn(expectedVersion=1,bodyMarkdown='作者新稿'),s)
    elif change=='adopted':
        row=s.get(Artifact,'a');row.status='adopted';s.add(row)
    elif change=='stale_selection':
        row=s.get(Artifact,'a');row.version=2;s.add(row)
    elif change=='changed_authorization':
        row=s.get(Job,'j');row.payload={'branchRetryAdmissionId':'new'};s.add(row)
    else:
        identity=str(uuid5(NAMESPACE_URL,json.dumps(['child_run_end','root','child'])))
        s.add(RunStep(id=identity,run_id='root',conversation_id='project:p',seq=4,kind='run_end',payload={'child_run_id':'child','status':'failed'}))
    s.commit()
    identity='b' if change=='foreign_candidate' else 'a'
    expected=s.get(Artifact,identity).version
    with pytest.raises(HTTPException) as failure:
        patch_artifact('p',identity,PatchArtifactIn(generationRunId='child',generationLeaseVersion=2,expectedVersion=expected,bodyMarkdown='禁止覆盖'),s)
    assert failure.value.status_code==409
    assert s.get(Artifact,identity).body_markdown!='禁止覆盖'


def test_retained_generation_cannot_create_another_artifact_or_use_an_old_control_lease(admitted):
    from app.nested_generation import nested_generation_actor
    s=authorized(admitted)
    with pytest.raises(ValueError,match='retained_generation_create_forbidden'):
        nested_generation_actor(s,'p','child')
    s.rollback()
    with pytest.raises(HTTPException) as failure:
        patch_artifact('p','a',PatchArtifactIn(generationRunId='child',generationLeaseVersion=1,expectedVersion=1,bodyMarkdown='迟到写入'),s)
    assert failure.value.status_code==409
    assert s.get(Artifact,'a').version==1
