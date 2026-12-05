import {captureAcceptance,currentAgentSkill} from '../src/acceptanceEvidence.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {getAgent} from '@xiezuomanju/agent-runtime';
import {doneContractHash,assertReceiptContract,assertDescendantContracts} from '../src/contractEvidence.js';

test('contract additions invalidate old success while the unchanged contract remains reusable',()=>{
 const contract=getAgent('topic.logline_title').doneContract;
 const result={receipt:{doneContractHash:doneContractHash(contract)}};
 assert.doesNotThrow(()=>assertReceiptContract(result,contract));
 assert.throws(()=>assertReceiptContract(result,[...contract,{type:'gate_pass',gates:['ExtraGate']}]),{code:'RUN_CONTRACT_CHANGED'});
 assert.throws(()=>assertReceiptContract({},contract),{code:'RUN_CONTRACT_CHANGED'});
});

test('an accepted descendant cannot conceal an obsolete contract behind a current parent receipt',()=>{
 const steps=[{kind:'subagent',payload:{phase:'admitted',spawned_run_id:'child',agent_id:'topic.logline_title'}},
 {kind:'receipt',payload:{child_run_id:'child',nestedTerminalResult:{status:'succeeded',receipt:{doneContractHash:'old'}}}}];
 assert.throws(()=>assertDescendantContracts(steps,new Set(['child'])),{code:'RUN_CONTRACT_CHANGED'});
 steps[1].payload.nestedTerminalResult.receipt.doneContractHash=doneContractHash(getAgent('topic.logline_title').doneContract);
 steps[1].payload.nestedTerminalResult.receipt.acceptance=captureAcceptance(getAgent('topic.logline_title'),currentAgentSkill(getAgent('topic.logline_title')));
 assert.doesNotThrow(()=>assertDescendantContracts(steps,new Set(['child'])));
});
