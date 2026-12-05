"""Current capability boundaries, using actual registered schemas and Bot values."""
from app.bot_runtime import tools_for_bot, studio_tool_denial
from app.models import Bot
from app.personal_agent.catalog import SUPERVISOR_TOOLS_ALL
from app.trust_policy import READONLY_TOOLS, requires_confirm


def names(bot):
    return {row['function']['name'] for row in tools_for_bot(bot, SUPERVISOR_TOOLS_ALL)}


def test_explicit_allowlist_is_not_bypassed_by_coordination_or_bot_extra_tools():
    bot = Bot(name='限制同事', trust_level=2, tool_allowlist=['read_memory'])
    visible = names(bot)
    assert 'read_memory' in visible
    assert 'tool_search' in visible
    assert not visible & {'write_memory', 'run_agent', 'create_fleet', 'start_async_task', 'routine_create', 'skill_save', 'ask_bot'}


def test_readonly_empty_allowlist_does_not_grant_persistent_writes():
    bot = Bot(name='观察同事', trust_level=0, role_kind='designer')
    visible = names(bot)
    assert 'read_memory' in visible and 'read_artifact' in visible
    assert not visible - (READONLY_TOOLS | {'tool_search', 'tool_invoke', 'invoke_tool', 'record_writing_feedback'})
    assert not visible & {'write_memory', 'routine_create', 'bot_update', 'learn_correction'}


def test_propose_role_keeps_explicit_writes_but_requires_human_confirmation():
    bot = Bot(name='提案同事', trust_level=1, tool_allowlist=['write_memory'])
    assert 'write_memory' in names(bot)
    assert requires_confirm(tool_name='write_memory', trust_level=1)[0] is True
    assert 'routine_create' not in names(bot)


def test_normal_dispatch_and_batch_use_same_current_agent_allowlist():
    bot = Bot(name='仅评审', trust_level=2, tool_allowlist=['run_agent', 'start_studio_batch'], allowed_agent_ids=['qc.*'])
    assert studio_tool_denial(bot, 'run_agent', {'agent_id': 'prose.novel_body'})
    assert not studio_tool_denial(bot, 'run_agent', {'agent_id': 'qc.de_ai'})
    assert studio_tool_denial(bot, 'start_studio_batch', {'steps': [{'agentId': 'prose.novel_body'}]})


def test_native_virtual_colleague_can_only_dispatch_its_actual_catalog_role():
    from app.agent_colleagues import load_catalog_by_id, virtual_bot_from_agent
    role = next(iter(load_catalog_by_id().values()))
    bot = virtual_bot_from_agent(role)
    assert 'run_agent' in names(bot)
    assert not studio_tool_denial(bot, 'run_agent', {'agent_id':role['id']})
    assert studio_tool_denial(bot, 'run_agent', {'agent_id':'not-the-current-role'})


def test_propose_mode_requires_approval_for_omitted_mutators_and_scratchpad_write():
    for name in ('follow_up','crawl_hotspots','subagent_spawn','learn_correction'):
        assert requires_confirm(tool_name=name,trust_level=1)[0],name
    assert requires_confirm(tool_name='scratchpad',trust_level=1,args={'op':'set'})[0]
    assert not requires_confirm(tool_name='scratchpad',trust_level=1,args={'op':'get'})[0]


def test_readonly_discovery_is_free_but_compatibility_wrapper_uses_target_risk():
    assert not requires_confirm(tool_name='tool_search',trust_level=0,args={'query':'memory'})[0]
    assert requires_confirm(tool_name='tool_invoke',trust_level=1,args={'name':'write_memory','args':{}})[0]
    assert not requires_confirm(tool_name='tool_invoke',trust_level=1,args={'name':'read_memory','args':{}})[0]


def test_legacy_supervisor_uses_same_mutation_risk_for_follow_up_and_correction():
    from app.routers.personal_agent import _requires_confirm
    assert _requires_confirm('follow_up',{'when':'+1h','note':'检查'})
    assert _requires_confirm('learn_correction',{'correction':'作者偏好'})
    assert _requires_confirm('scratchpad',{'op':'set','key':'k','value':'v'})
    assert _requires_confirm('scratchpad',{'op':'get'}) is None
