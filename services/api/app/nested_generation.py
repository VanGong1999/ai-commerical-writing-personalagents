"""Validate a child writer against the owning run's durable delegation and lease."""
from uuid import NAMESPACE_URL, uuid5
import json
from sqlalchemy import update
from sqlmodel import select
from .models import AgentRun, RunStep, utcnow


def nested_generation_actor(session, project_id, child_id, *, retained_revision=False):
    admissions = list(session.exec(select(RunStep).where(RunStep.kind == 'subagent',
        RunStep.payload['phase'].as_string() == 'admitted',
        RunStep.payload['spawned_run_id'].as_string() == child_id)).all())
    if len(admissions) != 1:
        raise ValueError('invalid_generation_run')
    admission = admissions[0]
    recovery = session.get(RunStep, admission.payload.get('retryAdmissionId')) if admission.payload.get('retryAdmissionId') else None
    if recovery and recovery.kind == 'branch_retry' and recovery.actor == 'user' and recovery.payload.get('retainedArtifactVersions') and not retained_revision:
        raise ValueError('retained_generation_create_forbidden')
    root = session.get(AgentRun, admission.run_id)
    if not root or root.project_id != project_id:
        raise ValueError('invalid_generation_run')
    # Lock the control run through the artifact transaction. Cancellation or
    # lease replacement cannot race past this writer's admission check.
    if not session.execute(update(AgentRun).where(AgentRun.id == root.id, AgentRun.status == 'running',
        AgentRun.lease_version == root.lease_version, AgentRun.lease_until > utcnow(),
        AgentRun.control_signal.is_(None)).values(status='running').execution_options(synchronize_session=False)).rowcount:
        raise ValueError('invalid_generation_run')
    seen = set()
    current = admission
    while True:
        p = current.payload
        node = p.get('spawned_run_id')
        parent = p.get('spawning_run_id')
        if not isinstance(node, str) or not isinstance(parent, str) or node in seen:
            raise ValueError('invalid_generation_run')
        seen.add(node)
        terminal_id = str(uuid5(NAMESPACE_URL, json.dumps(['child_run_end', root.id, node])))
        if session.get(RunStep, terminal_id):
            raise ValueError('closed_generation_run')
        if parent == root.id:
            if (p.get('parentSteerRevision') or None) != (root.input_json.get('steerRevision') or None):
                raise ValueError('stale_generation_run')
            break
        parent_id = str(uuid5(NAMESPACE_URL, json.dumps(['child_admission', root.id, parent])))
        current = session.get(RunStep, parent_id)
        if not current or current.kind != 'subagent' or current.payload.get('phase') != 'admitted':
            raise ValueError('invalid_generation_run')
    source_id = admission.payload.get('sourceCallId')
    source = session.exec(select(RunStep).where(RunStep.run_id == root.id, RunStep.kind == 'tool_call',
        RunStep.payload['id'].as_string() == source_id, RunStep.payload['name'].as_string() == 'subagent_spawn')).first() if source_id else None
    args = source.payload.get('args') if source else None
    source_owner = source.payload.get('child_run_id') or root.id if source else None
    if (source_owner != admission.payload.get('spawning_run_id') or
            not isinstance(args, dict) or args.get('role') not in {'worker', 'custom'} or
            args.get('agentId') and args['agentId'] != admission.payload.get('agent_id')):
        raise ValueError('generation_role_not_writable')
    return f'agent:{child_id}'
