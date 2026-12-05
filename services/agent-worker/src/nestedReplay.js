import {createHash} from 'node:crypto';
import {ownsRetainedCandidate} from './retainedArtifacts.js';

export function nestedInputHash(input) {
  return createHash('sha256').update(JSON.stringify(input)).digest('hex');
}

export function assertNestedOutputs(result,rows,projectId,steps = [],retainedRecovery) {
  const invalid = () => {throw Object.assign(new Error('Nested outputs no longer match acknowledged versions or owners'),{code:'SUBAGENT_OUTPUT_STALE'});};
  if (!Array.isArray(result.artifactIds) || result.artifactIds.some(id=>typeof id !== 'string' || !id) ||
      new Set(result.artifactIds).size !== result.artifactIds.length || !Array.isArray(rows)) invalid();
  const owners = new Set([result.runId,...(Array.isArray(result.descendantRunIds) ? result.descendantRunIds : [])]);
  const nativeWrites = new Set();
  const ownerOf = step => step.payload?.child_run_id || step.runId;
  for (const observation of steps) {
    const p = observation.payload || {};
    const written = p.artifactWrite;
    if (observation.kind !== 'tool_result' || p.status !== 'done' || !p.id || !written ||
        written.projectId !== projectId || !owners.has(ownerOf(observation))) continue;
    const pair = steps.filter(s=>s.payload?.id === p.id && ownerOf(s) === ownerOf(observation) && ['tool_call','tool_result'].includes(s.kind));
    const call = pair[0];
    if (pair.length !== 2 || pair[1] !== observation || call.kind !== 'tool_call' ||
        !Number.isInteger(call.seq) || !(call.seq < observation.seq) || call.payload.name !== p.name ||
        !['artifact_update','fs_write','fs_edit'].includes(p.name)) continue;
    const turns = [call,observation].flatMap(s=>[s.turnId,s.turn_id,s.payload.turnId,s.payload.turn_id]).filter(v=>v!=null);
    if (new Set(turns).size > 1) continue;
    if (p.name === 'artifact_update' && (call.payload.args?.artifactId !== written.id || call.payload.args?.expectedVersion !== written.version-1)) continue;
    nativeWrites.add(JSON.stringify([written.id,written.version]));
  }
  if (result.outputVersions && (typeof result.outputVersions !== 'object' || Array.isArray(result.outputVersions))) invalid();
  for (const id of new Set([...result.artifactIds,...Object.keys(result.outputVersions || {})])) {
    const row = rows.find(a=>a.id === id);
    const version = result.outputVersions?.[id];
    if (!row || row.projectId !== projectId || (!owners.has(row.createdByRunId) && !nativeWrites.has(JSON.stringify([id,version])) && !ownsRetainedCandidate(retainedRecovery,row)) ||
        !Number.isSafeInteger(version) || version < 1 || row.version !== version ||
        row.status === 'archived' || row.status === 'rejected' || row.deletedAt) invalid();
  }
}
function unavailable(message = 'Cannot verify nested execution replay') {
  return Object.assign(new Error(message),{code:'SUBAGENT_REPLAY_UNAVAILABLE'});
}

// Nested executions share the owning RunStep ledger, not an AgentRun row.
// Project only the admitted branch; parent and sibling messages are never input.
export function projectNestedReplay(replay,{controlRunId,parentRunId,runId,agentId,projectId,input,jobId}) {
  if (!Array.isArray(replay?.steps) || replay.run?.id !== controlRunId || replay.run.projectId !== projectId) throw unavailable();
  const admissions = new Map();
  const children = new Map();
  const conflicts = new Set();
  for (const step of replay.steps) {
    const p = step.payload || {};
    if (step.kind !== 'subagent' || p.phase !== 'admitted' || !p.spawning_run_id || !p.spawned_run_id) continue;
    const prior = admissions.get(p.spawned_run_id);
    if (prior && (prior.agent_id !== p.agent_id || prior.spawning_run_id !== p.spawning_run_id || prior.inputHash !== p.inputHash)) conflicts.add(p.spawned_run_id);
    admissions.set(p.spawned_run_id,p);
    const siblings = children.get(p.spawning_run_id) || new Set();
    siblings.add(p.spawned_run_id); children.set(p.spawning_run_id,siblings);
  }
  const admitted = admissions.get(runId);
  const hash = nestedInputHash(input);
  if (!admitted || conflicts.has(runId) || admitted.spawning_run_id !== parentRunId || admitted.agent_id !== agentId || admitted.inputHash !== hash) throw unavailable();
  const ancestors = new Set([runId]);
  let ancestor = parentRunId;
  let rootAdmission = admitted;
  while (ancestor !== controlRunId) {
    if (ancestors.has(ancestor) || conflicts.has(ancestor) || !admissions.has(ancestor)) throw unavailable();
    ancestors.add(ancestor); rootAdmission = admissions.get(ancestor); ancestor = rootAdmission.spawning_run_id;
  }
  if ((rootAdmission.parentSteerRevision ?? null) !== (replay.run.inputJson?.steerRevision ?? null)) throw unavailable();
  const branch = new Set([runId]);
  for (const id of branch) for (const child of children.get(id) || []) {
    if (conflicts.has(child)) throw unavailable();
    branch.add(child);
  }
  const own = replay.steps.filter(s=>s.payload?.child_run_id === runId);
  const terminal = own.findLast(s=>s.kind === 'run_end');
  const receipt = own.findLast(s=>s.kind === 'receipt' && (!terminal || s.seq <= terminal.seq) &&
    s.payload?.nestedTerminalResult?.runId === runId &&
    s.payload.nestedTerminalResult.status === s.payload.status &&
    (!terminal || s.payload.status === terminal.payload.status) &&
    s.payload.nestedTerminalResult.receipt?.inputHash === hash.slice(0,24));
  if ((terminal || receipt) && (!receipt || receipt.payload.status !== 'succeeded')) {
    throw Object.assign(new Error('Nested execution is already terminal; inspect acknowledged evidence before retry'),{code:'SUBAGENT_ALREADY_TERMINAL'});
  }
  const steps = replay.steps.filter(s=>branch.has(s.payload?.child_run_id)).map(step=>{
    if (step.payload.child_run_id !== runId) return {...step,runId};
    const {child_run_id, parent_run_id, ...payload} = step.payload;
    return {...step,runId,payload:{...payload,...(step === receipt ? {
      terminalResult:payload.nestedTerminalResult,jobId,
    } : {})}};
  });
  return {run:{id:runId,projectId,agentId,inputJson:input},steps,nestedTerminal:Boolean(terminal || receipt),
    nestedTerminalPending:Boolean(receipt && !terminal)};
}
