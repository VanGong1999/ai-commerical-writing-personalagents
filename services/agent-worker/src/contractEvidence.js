import {assertApiReceipt} from './apiAcceptance.js';
import {assertAcceptance,currentAgentSkill} from './acceptanceEvidence.js';
import {createHash} from 'node:crypto';
import {getAgent} from '@xiezuomanju/agent-runtime';

export function doneContractHash(contract) {
  return createHash('sha256').update(JSON.stringify(contract),'utf8').digest('hex').slice(0,24);
}
export function assertReceiptContract(result,contract) {
  if (!Array.isArray(contract) || result.receipt?.doneContractHash!==doneContractHash(contract))
    throw Object.assign(new Error('岗位验收契约已变化或缺少版本证明；旧成功结果暂不复用，请核对已有候选并按当前契约重新验收。'),
      {code:'RUN_CONTRACT_CHANGED',retryable:false});
}
export function assertReceiptAcceptance(result,agent,{skill,enforcement}={}) {
  assertReceiptContract(result,agent?.doneContract);
  assertApiReceipt(result);
  assertAcceptance(result.receipt?.acceptance,agent,skill || currentAgentSkill(agent),enforcement);
}
export function assertDescendantContracts(steps,ids) {
  for (const id of ids) {
    const admission=steps.find(s=>s.kind==='subagent' && s.payload?.phase==='admitted' && s.payload.spawned_run_id===id);
    const result=steps.findLast(s=>s.kind==='receipt' && s.payload?.child_run_id===id && s.payload.nestedTerminalResult?.status==='succeeded')?.payload.nestedTerminalResult;
    assertReceiptAcceptance(result || {},getAgent(admission?.payload.agent_id));
  }
}
