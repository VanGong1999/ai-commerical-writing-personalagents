from dataclasses import dataclass
from typing import Callable

@dataclass(frozen=True)
class ToolServices:
    _detect_agent: Callable
    _execute_supervisor_tool: Callable
    _json_safe: Callable
    _lifecycle_tool: Callable
    _log: Callable
    _memory_metadata: Callable
    _route_collaboration_tool: Callable
    _shared_memory_eligible: Callable
    _trigger_agent: Callable


@dataclass(frozen=True)
class SupervisorServices:
    CHIEF_ID: object
    ContextBudgetExceeded: object
    ContextSourceUnavailable: object
    FEISHU_IM_HINT: object
    HTTPException: object
    IncompleteAgentOutput: object
    MAX_TURNS: object
    SUPERVISOR_SYSTEM: object
    SUPERVISOR_TOOLS_ALL: object
    _CORE_NAMES: object
    _TOOL_INDEX: object
    _append_message: object
    _append_run_step: object
    _audit_safe: object
    _budget_personal_request: object
    _clean_dsml: object
    _compact_history: object
    _core_facts_block: object
    _emit_budget_delivery: object
    _execute_supervisor_tool: object
    _extract_dsml_tool_calls: object
    _json_safe: object
    _load_history: object
    _parse_tool_args: object
    _personal_model_context: object
    _requires_confirm: object
    _route_collaboration_calls: object
    _tools_for_loaded: object
    actual_usage: object
    chat_completion: object
    check_owner: object
    context_manifest: object
    get_settings: object
    new_id: object
    personal_project_dispatch: object
    validate_agent_output: object
    validate_tool_batch: object
