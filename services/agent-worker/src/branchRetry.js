import {isDeepStrictEqual} from 'node:util';

const invalid = message => Object.assign(new Error(message || 'Branch retry authorization changed'),{code:'BRANCH_RETRY_INVALID'});
export function authorizedBranchRetry(steps,{admissionId,runId,jobId,revision,leaseVersion}) {
  if (!admissionId) return undefined;
  const request=steps.find(s=>s.id===admissionId && s.kind==='branch_retry' && s.actor==='user' && s.runId===runId);
  const latest=steps.findLast(s=>s.kind==='branch_retry' && s.actor==='user' && s.payload?.jobId===jobId);
  const p=request?.payload;
  if (!p || latest?.id!==admissionId || p.jobId!==jobId || (p.parentSteerRevision ?? null)!==(revision ?? null) ||
      !(leaseVersion > p.request?.expectedLeaseVersion)) throw invalid();
  const source=steps.find(s=>s.kind==='tool_call' && !s.payload?.child_run_id && s.payload?.id===p.sourceCallId && s.payload.name==='subagent_spawn');
  const original=steps.find(s=>s.kind==='subagent' && s.payload?.phase==='admitted' && s.payload.spawning_run_id===runId &&
    s.payload.spawned_run_id===p.sourceChildRunId && s.payload.branchId===p.branchId);
  const outcome=steps.find(s=>s.id===p.expectedOutcomeId && s.kind==='subagent' && s.payload?.spawned_run_id===p.sourceChildRunId && ['failed','cancelled'].includes(s.payload.status));
  if (!source || !original || !outcome || !isDeepStrictEqual(source.payload.args,p.args) ||
      original.payload.inputIndex!==p.inputIndex || !p.branchId) throw invalid();
  return {...p,admissionId,executionCallId:`branch-retry:${admissionId}:${leaseVersion}`,active:false};
}

export function assertRetryPins(retry,artifacts,projectId) {
  for (const [id,version] of Object.entries(retry.artifactVersionPins || {})) {
    const row=artifacts.find(a=>a.id===id && a.projectId===projectId);
    if (!row || row.version!==version || row.deletedAt || ['archived','rejected'].includes(row.status)) throw invalid('Branch retry source version changed; request fresh author approval');
  }
}
