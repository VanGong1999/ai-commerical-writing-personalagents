"""Native write evidence for explicit continuation of saved branch candidates."""
from .models import RunStep


def retained_candidates(steps, admission, rows, project_id):
    child = admission.payload.get('spawned_run_id')
    prior_id = admission.payload.get('retryAdmissionId')
    prior = next((s for s in steps if s.id == prior_id and s.kind == 'branch_retry' and s.actor == 'user'), None)
    inherited = prior.payload if prior and prior.run_id == admission.run_id and prior.payload.get('branchId') == admission.payload.get('branchId') else {}
    versions = dict(inherited.get('retainedArtifactVersions') or {})
    owners = dict(inherited.get('retainedArtifactOwners') or {})
    valid = True
    committed = []
    for result in steps:
        p = result.payload or {}
        write = p.get('artifactWrite')
        if result.kind != 'tool_result' or p.get('child_run_id') != child or p.get('status') != 'done' or not isinstance(write, dict):
            continue
        committed.append(write)
        pair = [s for s in steps if s.kind in {'tool_call', 'tool_result'} and
                s.payload.get('child_run_id') == child and s.payload.get('id') == p.get('id')]
        call = pair[0] if pair else None
        valid = valid and (len(pair) == 2 and pair[1] == result and call.kind == 'tool_call' and
            call.seq < result.seq and call.payload.get('name') == p.get('name') and
            p.get('name') in {'artifact_create', 'artifact_update', 'fs_write', 'fs_edit', 'ontology_action'} and
            write.get('projectId') == project_id and type(write.get('version')) is int and write['version'] > 0)
        identity = write.get('id')
        if not isinstance(identity, str):
            valid = False
            continue
        versions[identity] = write.get('version')
        owners.setdefault(identity, child)
    details = []
    for identity, version in versions.items():
        row = rows.get(identity)
        if (not row or row.project_id != project_id or row.version != version or row.status != 'candidate' or
                row.deleted_at or row.created_by_run_id != owners.get(identity)):
            valid = False
        details.append({'id':identity, 'projectId':project_id, 'version':version,
                        **({'title':row.title,'type':row.type} if row else {})})
    for row in rows.values():
        if row.created_by_run_id == child and row.id not in versions:
            valid = False
            details.append({'id':row.id,'projectId':project_id,'version':row.version,'title':row.title,'type':row.type})
    return {'versions':versions, 'owners':owners, 'details':details or committed, 'valid':valid and bool(versions)}


def retained_revision_actor(session, project_id, child_id, artifact, expected_version, lease_version):
    """Keep the original creator; only this admitted retry can add later versions."""
    from sqlmodel import select
    from .models import AgentRun, ArtifactVersion, Job
    from .nested_generation import nested_generation_actor
    actor = nested_generation_actor(session, project_id, child_id, retained_revision=True)
    admission = session.exec(select(RunStep).where(RunStep.kind == 'subagent',
        RunStep.payload['phase'].as_string() == 'admitted',
        RunStep.payload['spawned_run_id'].as_string() == child_id)).one()
    authorization = session.get(RunStep, admission.payload.get('retryAdmissionId'))
    p = authorization.payload if authorization else {}
    root = session.get(AgentRun, admission.run_id)
    baseline = (p.get('retainedArtifactVersions') or {}).get(artifact.id)
    job = session.get(Job, p.get('jobId')) if p.get('jobId') else None
    if (not authorization or authorization.actor != 'user' or authorization.kind != 'branch_retry' or
            authorization.run_id != admission.run_id or p.get('branchId') != admission.payload.get('branchId') or
            p.get('sourceChildRunId') != admission.payload.get('retryOfChildRunId') or not job or
            job.payload.get('branchRetryAdmissionId') != authorization.id or
            not root or root.lease_version != lease_version or type(lease_version) is not int or
            (p.get('request') or {}).get('retainedArtifactVersions') != p.get('retainedArtifactVersions') or
            type(baseline) is not int or artifact.created_by_run_id != (p.get('retainedArtifactOwners') or {}).get(artifact.id) or
            artifact.status != 'candidate' or artifact.deleted_at or type(expected_version) is not int or
            artifact.version != expected_version or expected_version < baseline):
        raise ValueError('retained_candidate_authorization_changed')
    if expected_version > baseline:
        versions = list(session.exec(select(ArtifactVersion).where(ArtifactVersion.artifact_id == artifact.id,
            ArtifactVersion.version > baseline, ArtifactVersion.version <= expected_version)).all())
        if (len(versions) != expected_version - baseline or any(v.actor != actor for v in versions) or
                {v.version for v in versions} != set(range(baseline + 1, expected_version + 1))):
            raise ValueError('retained_candidate_version_changed')
    return actor
