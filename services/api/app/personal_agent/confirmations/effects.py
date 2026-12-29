"""Classify actual resource receipts; explanatory text cannot prove a write."""
from ...trust_policy import READONLY_TOOLS

EVIDENCE={
    'routine_create':('routine_id',),'routine_update':('routine_id',),
    'skill_save':('skill_id',),'skill_update':('skill_id',),
    'write_memory':('path','hash'),'write':('path','hash'),'edit':('path','hash'),
    'learn_correction':('path','hash'),'run_agent':('run_id',),'subagent_spawn':('run_id',),
    'start_async_task':('task_group_id',),'create_fleet':('fleetId',),
    'manage_schedule':('task_id','action'),'schedule_task':('task_id',),'follow_up':('task_id',),'approve_proposal':('proposalId','runId'),
    'create_project':('project',),'bot_create':('created_bot_id',),'bot_update':('updated_bot_id',),
    'save_artifact':('artifact_id','versionAfter'),'rollback_artifact':('artifact_id','versionAfter'),
    'adopt_artifact':('artifact_id','versionAfter'),'start_studio_batch':('taskGroupId','runIds'),
    'delegate_to_bot':('target_conversation_id',),'report_to':('target_conversation_id','event_id'),
    'ask_bot':('consultation_conversation_id','consultation_event_id'),'deliver_result':('delivery_message_id',),
    'agent_pause':('run_id',),'agent_resume':('run_id',),'stop_agent':('run_id','status'),
    'update_async_task':('run_id','strategy'),'cowrite':('result',),'record_writing_feedback':('feedback',),
}


def outcome(name,detail):
    if any(detail.get(key) for key in ('error','blocked','conflict','needs_hash')):return 'failed'
    if name=='crawl_hotspots':return 'completed' if detail.get('status') in {'done','partial'} else 'failed'
    if name=='halt_pipeline':return 'completed' if detail.get('halt') and (detail.get('run_id') or detail.get('task_group_id')) else 'failed'
    if name=='cancel_async_task':return 'completed' if detail.get('status') and (detail.get('run_id') or detail.get('task_group_id')) else 'failed'
    if name=='steer_agent':return 'completed' if detail.get('run_id') and (detail.get('steered') or detail.get('released')) else 'failed'
    if name in READONLY_TOOLS:return 'completed'
    keys=EVIDENCE.get(name)
    if keys and all(bool(detail.get(key)) for key in keys):return 'completed'
    return 'uncertain'
