import {createHash} from 'node:crypto';

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(key=>[key,canonical(value[key])]));
  return value;
}

// Identity belongs to the admitted plan, never its task label or completion order.
export function delegationIdentity(plan) {
  const delegationId = 'del_' + createHash('sha256').update(JSON.stringify(canonical(plan))).digest('hex');
  return inputIndex => ({delegationId, branchId:`${delegationId}:${inputIndex}`, inputIndex});
}

export function branchAttemptCounter(steps, parentRunId) {
  const branches = new Map();
  for (const step of steps || []) {
    const p = step.payload || {};
    if ((step.kind || step.type) !== 'subagent' || p.phase !== 'admitted' ||
        p.spawning_run_id !== parentRunId || !p.branchId || !p.spawned_run_id) continue;
    const state = branches.get(p.branchId) || {max:0, children:new Set()};
    state.children.add(p.spawned_run_id);
    state.max = Math.max(state.max, Number.isSafeInteger(p.attempt) && p.attempt > 0 ? p.attempt : 0, state.children.size);
    branches.set(p.branchId,state);
  }
  return branchId => {
    if (!branchId) return 1;
    const state = branches.get(branchId) || {max:0,children:new Set()};
    branches.set(branchId,state);
    return ++state.max;
  };
}
