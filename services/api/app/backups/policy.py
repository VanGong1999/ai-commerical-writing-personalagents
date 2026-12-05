"""Explicit backup column inventory: schema additions must be classified first.

Shared tables are instance-wide catalogs/configuration already shared by the
local product. Private data selection is performed by backup_export.
"""
import hashlib
import json
from sqlmodel import SQLModel
from .. import models  # register all model tables


class BackupExportError(ValueError):
    """Public stable error without raw data, addresses or credential values."""


# Deliberate schema snapshot; do not replace this with runtime auto-inclusion.
COLUMNS = {
    'backupoperation': 'id,user_id,kind,status,package_hash,schema_fingerprint,package_bytes,package_size,summary_json,preview_json,result_json,revision,plan_hash,request_id,request_hash,error_code,created_at,expires_at,completed_at',
    'activitylog': 'id,actor,action,summary,project_id,conversation_id,detail,created_at',
    'agentevent': 'id,conversation_id,source,dedupe_key,payload,status,reply_delivery,owner_token,claimed_at,execution_started,priority,target_bot_id,created_at,processed_at',
    'agentrun': 'knowledge_role_version,id,project_id,conversation_id,agent_id,status,input_json,output_artifact_ids,token_prompt,token_completion,model,gate_results,receipt_id,parent_run_id,created_at,finished_at,task_group_id,depends_on_run_ids,approval_state,progress_pct,progress_stage,checkpoint,label,lease_owner,lease_until,lease_version,heartbeat_at,operator_resumed_at_s,attempt,max_attempts,exec_checkpoint,control_signal',
    'analysisreport': 'id,doc_id,report_type,title,body_markdown,body_json,schema_version,favorited,source_fragments,created_at',
    'analyticssnapshot': 'id,project_id,views,favorites,retention,meta,created_at',
    'appsetting': 'key,value_json,updated_at',
    'artifact': 'id,project_id,type,title,status,deleted_at,body_markdown,body_json,schema_version,parent_id,batch_id,version,created_by_run_id,adopted_at,created_at,updated_at',
    'artifactfeedback': 'id,artifact_id,artifact_version,project_id,format,artifact_type,span_start,span_end,span_text,polarity,reason_tags,note,actor,created_at',
    'artifactversion': 'id,artifact_id,version,title,status,body_markdown,body_json,note,actor,created_at',
    'asynctaskgroup': 'id,user_id,conversation_id,title,goal,kind,approval_mode,max_concurrency,status,plan_json,created_at,finished_at,updated_at',
    'bot': 'id,name,aliases,avatar,persona,tone,duties,never_do,role_kind,delegate_only,execution,allowed_agent_ids,tool_allowlist,model_profile,trust_level,veto_window_min,restate_before_act,notify_policy,weekly_token_budget,pinned,is_system,template_id,status,owner_user_id,created_at,updated_at',
    'botskill': 'id,bot_id,name,slash,when_to_use,inputs,steps_md,evidence_required,confirm_when,version,trust_stage,clean_runs,source_conversation_id,created_at,updated_at',
    'botteam': 'id,name,member_bot_ids,lead_bot_id,rules_md,truth_source_path,speak_policy,max_rounds,owner_user_id,template_id,created_at,updated_at',
    'conversation': 'id,source,user_id,project_id,title,kind,bot_id,team_id,member_bot_ids,group_rules,external_chat_id,external_open_id,scratchpad,created_at,updated_at',
    'crawlersource': 'id,name,scope,interval,enabled,robots_ack,last_run_at,status,needs_cookie,last_error,last_item_count,cookie',
    'crawlreport': 'id,source_id,platform,board_name,title,body_markdown,body_json,item_count,needs_cookie,cookie_hint,status,error,created_at',
    'dreamchange': 'id,candidate_key,provenance,dream_job_id,path,op,before_content,after_content,edited_content,before_hash,rationale,status,conflict_detail,created_at',
    'dreamjob': 'id,store_id,project_id,status,title,window_hours,session_ids,run_ids,instructions,report_markdown,token_estimate,error,created_by,created_at,finished_at,merged_at',
    'evalcase': 'id,suite_id,title,input_json,reference_markdown,expected_behavior,label,tags,origin,source_ref,enabled,created_at,updated_at',
    'evalcasecandidate': 'id,artifact_id,artifact_version,project_id,agent_run_id,signal,attribution,attribution_suggestion,fix_suggestion,status,detail,created_at,updated_at',
    'evaljudgment': 'id,trial_id,artifact_version_id,artifact_id,rubric_key,grader,verdict,evidence_quote,reasoning,judge_model,annotator,blind,created_at',
    'evalrubric': 'id,key,name,format,artifact_type,source,source_ref,grader,code_gate,question,guidance,severity,weight,w_codes,pass_example,fail_example,version,enabled,created_at,updated_at',
    'evalrun': 'id,suite_id,mode,variant_json,baseline_run_id,status,metrics_json,gate_verdict,token_cost,job_id,progress_pct,error,created_at,finished_at',
    'evalsuite': 'id,name,kind,tier,format,target_agent_id,pipeline,rubric_keys,trials_k,thresholds_json,description,enabled,created_at,updated_at',
    'evaltrial': 'id,eval_run_id,case_id,trial_idx,agent_run_id,artifact_id,artifact_version_id,output_snapshot,passed,score,cost,process_metrics,created_at',
    'feishudeliverybind': 'id,conversation_id,chat_id,open_id,updated_at',
    'feishuidentity': 'id,open_id,user_id,created_at',
    'feishureplypart': 'id,conversation_id,message_id,position,chat_id,msg_type,body,status,attempts,total_attempts,manual_retries,first_attempt,due,lease,ambiguous,remote_id,detail',
    'graphsnapshot': 'id,doc_id,nodes,edges',
    'hotspot': 'id,title,genre,source,summary,fetched_at,status,meta',
    'inboxkey': 'conversation_id,dedupe_key,event_id',
    'inboxlease': 'conversation_id,token,expires_at',
    'inspiration': 'id,user_id,level,source_text,candidates,tags,format_hint,created_at,updated_at',
    'job': 'id,type,payload,status,priority,project_id,conversation_id,user_id,attempts,max_attempts,scheduled_at,started_at,finished_at,error,result_ref,parent_job_id,idempotency_key,created_at,task_group_id,progress_pct,progress_stage',
    'jobworkerlease': 'job_id,owner,execution_id,attempt,heartbeat_at,lease_until',
    'kbbinding': 'id,doc_id,project_id,target_type,target_id,mode,created_at',
    'kbfolder': 'id,name,user_id,created_at',
    'kbjobsource': 'job_id,doc_id,title,admission,byte_admission,outcome,error,receipt,updated_at',
    'knowledgedoc': 'id,title,source,author,doc_type,gender_channel,tags,status,word_count,storage_uri,hash,visibility,analysis_report_ids,graph_id,folder_id,user_id,created_at,updated_at',
    'manuscriptimport': 'id,user_id,project_id,source_deleted,filename,encoding,split_mode,source_hash,text_hash,raw_source,source_text,sections_json,warnings_json,preview_json,result_json,status,revision,commit_request_id,commit_hash,created_at,expires_at',
    'memoryfile': 'path,user_id,project_id,store_id,frozen,hash,source_run_id,source_conversation_id,actor,content,is_hypothesis,memory_kind,updated_at,confidence,access_count,last_accessed_at',
    'memorymount': 'id,store_id,conversation_id,run_id,agent_id,access,prompt_hint,priority,created_at',
    'memorystore': 'id,name,kind,scope_ref,description,status,shared,created_at,updated_at',
    'memoryversion': 'id,path,store_id,content,hash,precondition_hash,note,change_summary,actor,source_run_id,source_conversation_id,created_at',
    'message': 'id,conversation_id,role,content,tool_calls,actions,reply_delivery,run_id,bot_id,mentions,evidence,created_at',
    'ontoactionrun': 'id,run_rid,action_api_name,project_id,actor,job_id,parameters,criteria,edits,side_effects,ok,error,started_at,finished_at',
    'ontolink': 'id,project_id,link_type,from_rid,to_rid,properties,created_at',
    'ontoobject': 'rid,type_api_name,project_id,user_id,status,properties,content_hash,version,backing_artifact_id,scenario_id,created_at,updated_at',
    'ontoobjectversion': 'id,rid,version,properties,content_hash,status,action_run_id,actor,created_at',
    'ontoscenario': 'rid,project_id,label,status,base_rids,forked_properties,created_at,updated_at',
    'preferencepair': 'id,context_key,prompt,chosen_text,rejected_text,reason_tags,source,format,project_id,artifact_id,chosen_artifact_id,rejected_artifact_id,meta,created_at',
    'project': 'id,user_id,title,format,genre_tags,market,stage,status,deleted_at,progress,cover_meta,budget_tokens,prompt_pack_id,token_used,created_at,updated_at,last_opened_at',
    'projectsnapshot': 'id,project_id,name,note,stage,status,progress,cover_meta,artifacts,created_at',
    'projectstageevent': 'id,project_id,from_stage,to_stage,actor,reason,created_at',
    'prompttemplaterow': 'id,name,format,stage,locked_system,editable_instruction,locked_hash,required_phrases,variables,gates,version',
    'providerconfig': 'id,name,base_url,api_key_enc,api_key_masked,models,selected_model,enabled,is_default,pricing',
    'rundigest': 'id,run_id,narrative,artifacts,memory_changes,gates,leftover,created_at',
    'runstep': 'id,conversation_id,run_id,turn_id,seq,actor,kind,payload,created_at',
    'runstepcounter': 'conversation_id,last_seq',
    'scheduledtask': 'id,name,cron_or_interval,enabled,owner_scope,last_run_at,next_run_at,description,payload_template,bot_id,prompt,trigger_type,event_filter,quiet_policy,active_window,run_count,last_cost_tokens',
    'storyfingerprint': 'id,doc_id,vector,genre,gold_finger,hook_category,emotion_curve,trope_tags,unit_purposes,created_at',
    'swapplan': 'id,user_id,project_id,source_doc_id,degree,mapping_json,created_at,updated_at',
    'taskproposal': 'id,type,message,project_id,actions,status,read,priority,created_at',
    'threadsubscription': 'id,thread_key,conversation_id,run_id,agent_id,project_id,status,mode,created_at,updated_at',
    'tropeclip': 'id,name,summary,source_doc_id,source_locator,tags,emotion_peak,applicable_genres,swap_hints,favorited',
    'usageevent': 'id,user_id,project_id,run_id,agent_id,bot_id,model,prompt_tokens,completion_tokens,cache_hit_tokens,cache_miss_tokens,cost_est,duration_ms,created_at',
}

EXCLUDED = frozenset({
    'backupoperation',
    'providerconfig', 'feishuidentity', 'feishudeliverybind', 'feishureplypart',
    'inboxlease', 'inboxkey', 'jobworkerlease',
})
SHARED = frozenset({
    'crawlersource', 'crawlreport', 'hotspot', 'prompttemplaterow',
    'evalrubric', 'evalsuite', 'evalcase',
})
OWNED = frozenset({
    'project', 'conversation', 'job', 'asynctaskgroup', 'usageevent',
    'knowledgedoc', 'kbfolder', 'memoryfile', 'inspiration', 'swapplan',
    'manuscriptimport', 'bot', 'botteam',
})
RELATED = frozenset({
    'activitylog','agentevent','agentrun','analysisreport','analyticssnapshot',
    'artifact','artifactfeedback','artifactversion','botskill','dreamchange',
    'dreamjob','evalcasecandidate','evaljudgment','evalrun','evaltrial',
    'graphsnapshot','kbbinding','kbjobsource','memorymount','memorystore',
    'memoryversion','message','ontoactionrun','ontolink','ontoobject',
    'ontoobjectversion','ontoscenario','preferencepair','projectsnapshot',
    'projectstageevent','rundigest','runstep','runstepcounter','scheduledtask',
    'storyfingerprint','taskproposal','threadsubscription','tropeclip',
})
CONFIG = frozenset({'appsetting'})
REBUILDABLE_TABLES = frozenset({
    'kb_doc_vector', 'kb_fts', 'kb_fts_config', 'kb_fts_content', 'kb_fts_data',
    'kb_fts_docsize', 'kb_fts_idx', 'kb_index_bindings', 'kb_segment_positions',
})

# Concrete references only. Virtual child run IDs and repository catalog IDs
# are not physical database foreign keys and must not be guessed into rows.
REFERENCES = {
    'artifact': {'parent_id': ('artifact', 'id')},
    'artifactversion': {'artifact_id': ('artifact', 'id')},
    'artifactfeedback': {'artifact_id': ('artifact', 'id')},
    'knowledgedoc': {'folder_id': ('kbfolder', 'id'), 'graph_id': ('graphsnapshot', 'id')},
    'analysisreport': {'doc_id': ('knowledgedoc', 'id')},
    'graphsnapshot': {'doc_id': ('knowledgedoc', 'id')},
    'storyfingerprint': {'doc_id': ('knowledgedoc', 'id')},
    'tropeclip': {'source_doc_id': ('knowledgedoc', 'id')},
    'kbbinding': {'doc_id': ('knowledgedoc', 'id')},
    'kbjobsource': {'job_id': ('job', 'id'), 'doc_id': ('knowledgedoc', 'id')},
    'memoryfile': {'store_id': ('memorystore', 'id')},
    'memoryversion': {'store_id': ('memorystore', 'id')},
    'memorymount': {'store_id': ('memorystore', 'id')},
    'dreamjob': {'store_id': ('memorystore', 'id')},
    'dreamchange': {'dream_job_id': ('dreamjob', 'id')},
    'botskill': {'bot_id': ('bot', 'id')},
    'botteam': {'lead_bot_id': ('bot', 'id')},
    'conversation': {'bot_id': ('bot', 'id'), 'team_id': ('botteam', 'id')},
    'job': {'parent_job_id': ('job', 'id'), 'task_group_id': ('asynctaskgroup', 'id')},
    'agentrun': {'task_group_id': ('asynctaskgroup', 'id')},
    'agentevent': {'target_bot_id': ('bot', 'id')},
    'ontoobject': {'backing_artifact_id': ('artifact', 'id'), 'scenario_id': ('ontoscenario', 'rid')},
    'ontolink': {'from_rid': ('ontoobject', 'rid'), 'to_rid': ('ontoobject', 'rid')},
    'ontoobjectversion': {'rid': ('ontoobject', 'rid'), 'action_run_id': ('ontoactionrun', 'id')},
    'preferencepair': {'artifact_id': ('artifact', 'id'), 'chosen_artifact_id': ('artifact', 'id'), 'rejected_artifact_id': ('artifact', 'id')},
    'swapplan': {'source_doc_id': ('knowledgedoc', 'id')},
    'evalcase': {'suite_id': ('evalsuite', 'id')},
    'evalrun': {'suite_id': ('evalsuite', 'id'), 'job_id': ('job', 'id')},
    'evaltrial': {'eval_run_id': ('evalrun', 'id'), 'case_id': ('evalcase', 'id'), 'artifact_id': ('artifact', 'id'), 'artifact_version_id': ('artifactversion', 'id')},
    'evaljudgment': {'trial_id': ('evaltrial', 'id'), 'artifact_id': ('artifact', 'id'), 'artifact_version_id': ('artifactversion', 'id')},
    'evalcasecandidate': {'artifact_id': ('artifact', 'id')},
}


def validate_policy(metadata=None):
    metadata = SQLModel.metadata if metadata is None else metadata
    groups = (EXCLUDED, SHARED, OWNED, RELATED, CONFIG)
    if set().union(*groups) != set(COLUMNS) or sum(map(len, groups)) != len(COLUMNS):
        raise BackupExportError('unclassified_schema')
    if set(metadata.tables) != set(COLUMNS):
        raise BackupExportError('unclassified_schema')
    for name, columns in COLUMNS.items():
        if set(metadata.tables[name].c.keys()) != set(columns.split(',')):
            raise BackupExportError('unclassified_schema')


def schema_fingerprint():
    validate_policy()
    shape = {name: [{'name': c.name, 'type': str(c.type), 'nullable': c.nullable,
                     'primary': c.primary_key} for c in table.columns]
             for name, table in sorted(SQLModel.metadata.tables.items())}
    return hashlib.sha256(json.dumps({'policyVersion':1,'tables':shape},sort_keys=True,separators=(',',':')).encode()).hexdigest()


def row_key(name, row):
    return tuple(row[column.name] for column in SQLModel.metadata.tables[name].primary_key.columns)


def _unique_fields(table):
    fields = {column.name for column in table.columns if column.unique}
    for index in table.indexes:
        if index.unique and len(index.columns) == 1:
            fields.update(index.columns.keys())
    return fields

