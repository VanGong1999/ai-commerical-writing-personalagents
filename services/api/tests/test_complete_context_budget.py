from __future__ import annotations

import pytest
from app.routers import personal_agent as pa

BUDGET = {'windowTokens': 6000, 'outputTokens': 1000, 'marginTokens': 100, 'inputTokens': 4900}


def test_final_request_compacts_history_only_after_accounting_for_system_and_tools():
    old = {'role':'assistant','content':'old observation ' * 600}
    instruction = {'role':'user','content':'批准：角色名必须保持「甲」'}
    latest = {'role':'user','content':'当前引用 version=42 hash=abc 原文保留'}
    messages = [{'role':'system','content':'平台规则' * 50}, instruction, old, latest]
    tools = [{'type':'function','function':{'name':'read','description':'schema说明' * 50}}]
    out = pa._budget_personal_request(messages,tools,budget=BUDGET)
    assert old not in out
    assert latest in out
    assert instruction['content'] in ''.join(m.get('content','') for m in out)
    assert messages[2] is old


def test_final_request_rejects_large_tool_table_without_clipping_user_or_system():
    messages=[{'role':'system','content':'固定平台规则'},{'role':'user','content':'原始引用 version=7'}]
    tools=[{'type':'function','function':{'name':'big','description':'中' * 3000}}]
    with pytest.raises(pa.ContextBudgetExceeded) as error:
        pa._budget_personal_request(messages,tools,budget=BUDGET)
    assert getattr(error.value,'code','')=='context_budget_exceeded'
    assert messages[1]['content']=='原始引用 version=7'


def test_final_request_keeps_latest_exact_tool_pair_and_versioned_receipt():
    entry=pa._HistoryEntry(role='tool',tool_call_id='old',content='body' * 3000)
    entry.note={'messageId':'m1','tool_call_id':'old','artifactId':'a','version':42,'contentHash':'hash'}
    messages=[{'role':'system','content':'system'}, {'role':'user','content':'任务'},
              {'role':'assistant','tool_calls':[{'id':'old','function':{'name':'write','arguments':'{}'}}]}, entry,
              {'role':'assistant','content':'observation' * 1000}, {'role':'user','content':'继续'},
              {'role':'assistant','tool_calls':[{'id':'last','function':{'name':'read','arguments':'{}'}}]},
              {'role':'tool','tool_call_id':'last','content':'exact latest body version=43'}]
    out=pa._budget_personal_request(messages,None,budget=BUDGET)
    assert out[-2:]==messages[-2:]
    text=''.join(m.get('content','') for m in out)
    assert 'hash' in text and '42' in text and 'm1' in text
