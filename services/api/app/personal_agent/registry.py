"""One explicit name-to-capability registry; imports do not call providers."""
from . import feedback
from . import projects
from . import delegation
from . import discovery
from . import proposals
from . import memory
from . import workspace, timers
from . import lifecycle
from . import async_tasks

TOOL_HANDLERS = {
    'record_writing_feedback': feedback.execute,
    'create_project': projects.execute,
    'get_project': projects.execute,
    'list_projects': projects.execute,
    'create_fleet': delegation.execute,
    'get_stage_graph': delegation.execute,
    'list_agents': delegation.execute,
    'run_agent': delegation.execute,
    'search_agents': delegation.execute,
    'subagent_spawn': delegation.execute,
    'scratchpad': discovery.execute,
    'search_tools': discovery.execute,
    'tool_search': discovery.execute,
    'approve_proposal': proposals.execute,
    'cowrite': proposals.execute,
    'list_proposals': proposals.execute,
    'read_memory': memory.execute,
    'write_memory': memory.execute,
    'crawl_hotspots': workspace.execute,
    'edit': workspace.execute,
    'find': workspace.execute,
    'grep': workspace.execute,
    'ls': workspace.execute,
    'navigate': workspace.execute,
    'plan': workspace.execute,
    'read': workspace.execute,
    'schedule_task': timers.execute,
    'list_schedules': timers.execute,
    'manage_schedule': timers.execute,
    'search_knowledge': workspace.execute,
    'write': workspace.execute,
    'agent_inspect': lifecycle.execute,
    'agent_pause': lifecycle.execute,
    'agent_ps': lifecycle.execute,
    'agent_resume': lifecycle.execute,
    'agent_status': lifecycle.execute,
    'follow_up': timers.execute,
    'steer_agent': lifecycle.execute,
    'stop_agent': lifecycle.execute,
    'cancel_async_task': async_tasks.execute,
    'check_async_task': async_tasks.execute,
    'list_async_tasks': async_tasks.execute,
    'start_async_task': async_tasks.execute,
    'update_async_task': async_tasks.execute,
}
