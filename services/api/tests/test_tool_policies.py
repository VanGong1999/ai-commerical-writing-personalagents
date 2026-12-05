import json,shutil,subprocess
from pathlib import Path
import pytest
from app.tool_policies import declared_tool_effect,tool_policy,native_read_tool_names
from app.tool_catalog_meta import lookup_tool

@pytest.mark.parametrize('name',['checklist_open','exchange_chain_step','payoff_ledger'])
def test_persistent_helpers_are_not_described_as_readonly(name):
    assert lookup_tool(name)['security']=='safe'
    assert tool_policy(name)['risk']=='write'
    assert name not in native_read_tool_names()


def test_unknown_calls_and_missing_operation_evidence_are_not_replayable_reads():
    assert declared_tool_effect('unknown_helper_xyz')!='none'
    assert declared_tool_effect('payoff_ledger')=='memory_write'
    assert declared_tool_effect('payoff_ledger',{'action':None})=='memory_write'
    assert declared_tool_effect('payoff_ledger',{})=='none'
    assert declared_tool_effect('payoff_ledger',{'action':'load'})=='none'
    assert declared_tool_effect('payoff_ledger',{'entries':[{'id':'one'}]})=='memory_write'
    assert declared_tool_effect('payoff_ledger_read',{})=='none'
    assert lookup_tool('payoff_ledger_read')['security']=='readonly'


def test_node_worker_and_python_use_identical_effects_and_risk_for_all_native_tools():
    node=shutil.which('node')
    if not node:pytest.skip('Node 22 required for cross-executor parity')
    root=Path(__file__).resolve().parents[3]
    manifest=json.loads((root/'packages/agent-runtime/tool-policies.json').read_text())
    cases=[{'name':name,'args':{}} for name in manifest['tools']]
    cases += [{'name':'payoff_ledger','args':args} for args in [None,{},[],{'action':None},{'action':'load'},{'action':'audit'},
        {'action':'plant'},{'action':'payoff'},{'action':'replace'},{'entries':[]},{'entries':[{'id':'F1'}]},{'entries':None},
        {'action':'load','entries':{}},{'action':'typo'},{'action':False}]]
    cases += [*[{'name':name,'args':{}} for name in ['unknown_helper_xyz','constructor','__proto__','toString']],{'name':'artifact.create','args':{}},{'name':' FS.READ ','args':{}}]
    code="""
import {declaredToolEffect} from './packages/agent-runtime/src/toolPolicies.ts';
import {TOOL_CATALOG} from './services/agent-worker/src/toolCatalog.js';
let input='';for await(const chunk of process.stdin)input+=chunk;
console.log(JSON.stringify({effects:JSON.parse(input).map(x=>declaredToolEffect(x.name,x.args)),
 risks:Object.fromEntries(TOOL_CATALOG.map(x=>[x.name,x.risk]))}));
"""
    result=subprocess.run([node,'--experimental-strip-types','--input-type=module','-e',code],input=json.dumps(cases),
                          text=True,cwd=root,capture_output=True,check=True)
    output=json.loads(result.stdout)
    assert output['effects']==[declared_tool_effect(case['name'],case['args']) for case in cases]
    assert output['risks']=={name:policy['risk'] for name,policy in manifest['tools'].items()}


def test_api_discovery_includes_all_native_policy_names():
    from app.tool_catalog_meta import tools_catalog_for
    from app.tool_policies import _manifest
    exposed={item['id'] for item in tools_catalog_for()}
    assert set(_manifest()['tools'])<=exposed


def test_actual_overview_lists_native_deferred_capabilities_and_counts_unique_ids():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import init_db
    from app.tool_policies import native_tool_names
    init_db()
    response=TestClient(app).get('/api/v1/agents/overview')
    assert response.status_code==200
    body=response.json()
    identities=[tool['id'] for tool in body['toolsCatalog']]
    assert set(native_tool_names())<=set(identities)
    assert len(identities)==len(set(identities))==body['stats']['tools']
