"""Bound target/source metadata, without duplicating manuscript bodies in approvals."""
from ... import models as m
from ...context_refs import live_context_refs
from ...agent_colleagues import bot_id_aliases
from .target_records import record as _record,stale,owned_run,document
from .target_files import file_targets
from .target_resources import resource_targets
from .target_roles import role_targets


def snapshots(session, conv, name, args, *, actor=None, refs=(),validate_versions=True):
    result = []
    if name=='scratchpad':
        op=str(args.get('op') or 'get').lower()
        pad=conv.scratchpad or {}
        if op=='set':
            key=str(args.get('key') or 'note')
            result.append(['scratchpad',op,key,key in pad,pad.get(key)])
        elif op=='clear':result.append(['scratchpad',op,pad])
    projects = {conv.project_id} if conv.project_id else set()
    if args.get('project_id'): projects.add(args['project_id'])
    for key in ('tasks','steps','members'):
        for item in args.get(key) or []:
            if isinstance(item,dict) and (item.get('project_id') or item.get('projectId')):
                projects.add(item.get('project_id') or item.get('projectId'))
    for project_id in sorted(projects):
        row = _record(session,m.Project,project_id,('id','user_id','format','stage','deleted_at'))
        if not row or row['user_id'] != conv.user_id or row['deleted_at'] is not None: stale()
        result.append(['project',row])
    artifact_id = args.get('artifact_id')
    if artifact_id:
        row = _record(session,m.Artifact,artifact_id,('id','project_id','version','status','deleted_at'))
        if not row or row['project_id'] not in projects or row.get('deleted_at') is not None: stale()
        if validate_versions and args.get('expectedVersion') is not None and args['expectedVersion'] != row['version']: stale()
        result.append(['artifact',row])
        if args.get('version_id'):
            history=_record(session,m.ArtifactVersion,args['version_id'],('id','artifact_id','version','status','created_at'))
            if not history or history['artifact_id']!=artifact_id:stale()
            result.append(['artifact_history',history])
    result.extend(file_targets(session,conv,name,args,actor=actor,validate_versions=validate_versions))
    result.extend(resource_targets(session,conv,name,args,actor))
    result.extend(role_targets(session,conv,name,args,actor))
    if args.get('parent_run_id'):
        parent=owned_run(session,conv,args['parent_run_id'])
        from .authority import agent_id_allowed
        if parent['project_id']!=(args.get('project_id') or conv.project_id) or (actor and not agent_id_allowed(parent['agent_id'],actor.allowed_agent_ids)):stale()
        outputs=_record(session,m.AgentRun,parent['id'],('output_artifact_ids',))['output_artifact_ids'] or []
        result.append(['parent_run',parent,outputs])
        for identity in outputs:
            source=_record(session,m.Artifact,identity,('id','project_id','version','status','deleted_at'))
            if not source or source['project_id']!=parent['project_id'] or source['deleted_at'] is not None:stale()
            result.append(['parent_output',source])
    if args.get('run_id'):
        row=owned_run(session,conv,args['run_id'])
        if actor:
            from .authority import agent_id_allowed
            if not agent_id_allowed(row['agent_id'],actor.allowed_agent_ids):stale()
        result.append(['run',row])
    if args.get('routine_id'):
        row = _record(session,m.ScheduledTask,args['routine_id'],('id','bot_id','enabled','cron_or_interval','prompt','payload_template','trigger_type','event_filter','active_window','quiet_policy'))
        if not row or actor is None or row['bot_id'] not in bot_id_aliases(actor.id): stale()
        result.append(['routine',row])
    if args.get('doc_id'):
        result.append(['document',document(session,conv,args['doc_id'])])
    # Selection quotes remain in their original message; approvals bind only compact source identities.
    if len(live_context_refs(session,list(refs),conv.user_id)) != len(refs): stale()
    for ref in refs:
        if ref.get('projectId'):
            project = _record(session,m.Project,ref['projectId'],('id','user_id','deleted_at'))
            if not project or project['user_id'] != conv.user_id or project['deleted_at'] is not None: stale()
        kind,identity=ref.get('kind'),ref.get('sourceId')
        if kind == 'artifact':
            row = _record(session,m.Artifact,identity,('id','project_id','version','deleted_at'))
            if not row or row.get('deleted_at') is not None: stale()
            project = _record(session,m.Project,row['project_id'],('id','user_id','deleted_at'))
            if not project or project['user_id'] != conv.user_id or project['deleted_at'] is not None: stale()
            result.append(['artifact_ref',row])
        elif kind in {'kb_doc','report'}:
            if kind == 'report':
                report = _record(session,m.AnalysisReport,identity,('id','doc_id','schema_version'))
                if not report: stale()
                result.append(['report_ref',report]);identity=report['doc_id']
            result.append(['document_ref',document(session,conv,identity)])
        elif kind=='file':
            from ...personal_read_pages import vfs_source_metadata,admit_vfs
            from ..context import _shared_memory_eligible
            from ...vfs import VfsError
            try:
                path=admit_vfs(session,str(identity or ''),conv,_shared_memory_eligible)
                row=vfs_source_metadata(session,path,conv,_shared_memory_eligible)
            except (ValueError,VfsError,OSError):stale()
            if row is None:stale()
            result.append(['file_ref',row])
        if ref.get('snapshotId'):
            path='/memories/context_refs/'+ref['snapshotId']+'.json'
            row=_record(session,m.MemoryFile,path,('path','user_id','project_id','hash','frozen'))
            if not row or row['user_id']!=conv.user_id or not row['frozen']:stale()
            result.append(['snapshot_ref',row])
    return result


def admit_mutation_targets(session,conv,name,args,*,actor=None):
    from ...trust_policy import READONLY_TOOLS
    from .authority import DISCOVERY
    inspection=name in {'agent_ps','agent_inspect','agent_status','check_async_task','list_async_tasks'}
    if name in DISCOVERY or (name in READONLY_TOOLS and not inspection):return
    if inspection and actor is None:
        from .control import inspection_actor
        actor=inspection_actor(session,conv)
    # Leaf mutations retain their precise CAS error contract; proposal creation
    # and verification additionally bind the expected/current version above.
    snapshots(session,conv,name,args,actor=actor,validate_versions=False)
