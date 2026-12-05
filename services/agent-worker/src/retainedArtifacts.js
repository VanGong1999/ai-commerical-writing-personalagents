import {isDeepStrictEqual} from 'node:util';

const invalid=()=>Object.assign(new Error('Saved candidate authorization or version changed'),{code:'SUBAGENT_RETAINED_OUTPUT_STALE'});
export function resolveRetainedRecovery(replay,input,{runId,parentRunId,projectId}) {
  const marker=input?.branchRecovery?.admissionId;
  if (!marker) return undefined;
  const steps=replay?.steps;
  if (!Array.isArray(steps) || replay.run?.id!==parentRunId || replay.run.projectId!==projectId) throw invalid();
  const authorization=steps.find(s=>s.id===marker && s.kind==='branch_retry' && s.actor==='user' && s.runId===parentRunId);
  const p=authorization?.payload;
  const admission=steps.find(s=>s.kind==='subagent' && s.payload?.phase==='admitted' && s.payload.spawned_run_id===runId &&
    s.payload.spawning_run_id===parentRunId && s.payload.retryAdmissionId===marker);
  const versions=p?.retainedArtifactVersions;
  if (!p || !versions || !Object.keys(versions).length || Object.keys(versions).length>100 || !admission ||
      p.branchId!==admission.payload.branchId || p.sourceChildRunId!==admission.payload.retryOfChildRunId ||
      (p.parentSteerRevision ?? null)!==(replay.run.inputJson?.steerRevision ?? null) ||
      !isDeepStrictEqual(versions,p.request?.retainedArtifactVersions) ||
      Object.entries(versions).some(([id,v])=>!id || !Number.isSafeInteger(v) || v<1 || typeof p.retainedArtifactOwners?.[id]!=='string')) throw invalid();
  const observed={...versions};
  for (const result of steps) {
    const r=result.payload || {},w=r.artifactWrite;
    if (result.kind!=='tool_result' || r.child_run_id!==runId || r.status!=='done' || r.name!=='artifact_update' || !w || !Object.hasOwn(versions,w.id)) continue;
    const call=steps.find(s=>s.kind==='tool_call' && s.payload?.child_run_id===runId && s.payload.id===r.id && s.seq<result.seq);
    if (call?.payload.name!=='artifact_update' || call.payload.args?.artifactId!==w.id ||
        call.payload.args.expectedVersion!==observed[w.id] || w.version!==observed[w.id]+1 || w.projectId!==projectId) throw invalid();
    observed[w.id]=w.version;
  }
  return {admissionId:marker,sourceChildRunId:p.sourceChildRunId,projectId,runId,
    baselineVersions:{...versions},versions:observed,owners:{...p.retainedArtifactOwners}};
}

export function ownsRetainedCandidate(recovery,row) {
  return Boolean(recovery && row && Object.hasOwn(recovery.versions,row.id) && row.projectId===recovery.projectId &&
    row.version===recovery.versions[row.id] && row.createdByRunId===recovery.owners[row.id] && row.status==='candidate' && !row.deletedAt);
}

export function retainedCompletionArtifacts(recovery,rows) {
  const selected=Object.keys(recovery.versions).map(id=>rows.find(row=>row.id===id));
  if (selected.some(row=>!ownsRetainedCandidate(recovery,row))) throw invalid();
  return selected;
}

export function acceptRetainedWrite(recovery,row,expectedVersion) {
  if (!recovery) return;
  if (!Object.hasOwn(recovery.versions,row.id) || recovery.versions[row.id]!==expectedVersion ||
      row.version!==expectedVersion+1 || row.createdByRunId!==recovery.owners[row.id] || row.projectId!==recovery.projectId ||
      row.status!=='candidate' || row.deletedAt) throw invalid();
  recovery.versions[row.id]=row.version;
}
