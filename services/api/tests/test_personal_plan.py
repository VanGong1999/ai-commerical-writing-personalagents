"""Offline contract tests; real MiniMax acceptance is separately recorded."""
import json
from types import SimpleNamespace

import pytest
from app.personal_agent_output import IncompleteAgentOutput, validate_tool_batch
from app.routers import personal_agent as pa


@pytest.mark.parametrize('step', [
    {'stage':'检查','agents':{}}, {'stage':'检查','agents':'orch.writing'},
    {'stage':'检查','agents':[42]}, {'stage':'检查','requiresAck':'false'},
    {'stage':42}, {'name':[]}, {'stage':'  '}, {'custom':'no visible label'},
])
def test_known_plan_step_contract_rejects_bad_types_before_dispatch(step):
    with pytest.raises(IncompleteAgentOutput):
        validate_tool_batch([{'function':{'name':'plan','arguments':{'goal':'验收','steps':[step]}}}],pa.SUPERVISOR_TOOLS_ALL)


@pytest.mark.asyncio
async def test_plan_receipt_matches_exact_accepted_dynamic_fields_and_is_plan_only():
    args={'goal':'安排核对','steps':[{'stage':'核对','agents':[],'requiresAck':False,
          'custom_contract_field':{'arbitrary_key':'中文😀'}}]}
    before=json.dumps(args,ensure_ascii=False)
    text,detail=await pa._execute_tool_impl('plan',args,None,SimpleNamespace(project_id=None))
    assert json.loads(text)==detail
    assert detail['steps']==args['steps']
    assert detail['executionStatus']=='planned' and detail['ok'] is True
    assert json.dumps(args,ensure_ascii=False)==before
    assert len(text.encode())<=6000


@pytest.mark.asyncio
async def test_direct_plan_execution_rejects_bad_known_fields_without_echoing_body():
    text,detail=await pa._execute_tool_impl('plan',{'goal':'PRIVATE_VALUE','steps':[{'stage':'x','agents':{}}]},None,SimpleNamespace(project_id=None))
    assert detail['ok'] is False and detail['error']=='invalid_plan'
    assert 'PRIVATE_VALUE' not in text
    assert 'steps' not in detail


@pytest.mark.asyncio
async def test_full_plan_budget_refuses_without_truncating_or_claiming_success():
    args={'goal':'安排','steps':[{'stage':'检查','custom':{'text':'😀'*2000}}]}
    text,detail=await pa._execute_tool_impl('plan',args,None,SimpleNamespace(project_id=None))
    assert detail['ok'] is False and detail['error']=='plan_response_too_large'
    assert len(text.encode())<=6000
    assert '😀' not in text
    assert args['steps'][0]['custom']['text']=='😀'*2000


@pytest.mark.asyncio
async def test_all_registered_format_graphs_produce_valid_complete_bounded_plans():
    from app.routers.agents_catalog import _load_stage_graphs
    for fmt,rows in _load_stage_graphs().items():
        text,detail=await pa._execute_tool_impl('plan',{'goal':'安排','format':fmt},None,SimpleNamespace(project_id=None))
        assert detail['ok'] is True
        assert len(detail['steps'])==len(rows)
        assert detail['steps'][0]['agents']==rows[0]['agentIds']
        assert json.loads(text)==detail
        assert len(text.encode())<=6000


def test_missing_format_graph_is_an_explicit_failure_not_an_empty_success():
    from app.personal_plan import plan_result
    text,detail=plan_result({'goal':'安排','format':'manju'}, {})
    assert detail['ok'] is False and detail['error']=='plan_format_unavailable'
    assert 'steps' not in detail


@pytest.mark.asyncio
async def test_explicit_plan_does_not_depend_on_template_io_and_template_failure_is_bounded(monkeypatch):
    from app.routers import agents_catalog
    def broken():raise json.JSONDecodeError('PRIVATE_FILE_CONTENT','PRIVATE_FILE_CONTENT',0)
    monkeypatch.setattr(agents_catalog,'_load_stage_graphs',broken)
    args={'goal':'安排','format':'manju','steps':[{'stage':'检查','agents':[]}]}
    text,detail=await pa._execute_tool_impl('plan',args,None,SimpleNamespace(project_id=None))
    assert detail['ok'] is True and json.loads(text)['steps']==args['steps']
    text,detail=await pa._execute_tool_impl('plan',{'goal':'安排','format':'manju'},None,SimpleNamespace(project_id=None))
    assert detail['error']=='plan_format_unavailable'
    assert 'PRIVATE' not in text


def test_bounded_plan_receipt_survives_later_tool_round_without_json_truncation():
    from app.personal_plan import plan_result
    text,detail=plan_result({'goal':'安排','steps':[{'stage':'检查','extension':'x'*1500}]},{})
    history=[{'role':'user','content':'安排'},
        {'role':'assistant','tool_calls':[{'id':'plan','function':{'name':'plan','arguments':'{}'}}]},
        {'role':'tool','tool_call_id':'plan','content':text},
        {'role':'assistant','tool_calls':[{'id':'next','function':{'name':'list_agents','arguments':'{}'}}]},
        {'role':'tool','tool_call_id':'next','content':'next result'}]
    prepared=pa._compact_history(history)
    actual=next(m['content'] for m in prepared if m.get('tool_call_id')=='plan')
    assert actual==text and json.loads(actual)==detail
    # A different tool returning a copied plan is not a plan receipt.
    history[1]['tool_calls'][0]['function']['name']='get_project'
    assert '[truncated' in next(m['content'] for m in pa._compact_history(history) if m.get('tool_call_id')=='plan')


@pytest.mark.parametrize('label',['\uFEFF','\x85','\x1c'])
def test_invisible_only_labels_are_rejected_consistently(label):
    from app.personal_plan import plan_result
    assert plan_result({'goal':'安排','steps':[{'stage':label}]},{})[1]['ok'] is False
