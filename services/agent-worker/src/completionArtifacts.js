import { createHash } from "node:crypto";
import {retainedCompletionArtifacts} from './retainedArtifacts.js';
import { CoreHookFullBodySchema } from "../../../packages/domain/src/nines-workflow.ts";

export function isActiveCompletionArtifact(artifact) {
  return artifact.status !== "archived" && artifact.status !== "rejected";
}

export function assertDeliveryVersions(result,rows,projectId) {
  if (!Array.isArray(result.artifactIds)) throw Object.assign(new Error('Missing delivery version evidence'),{code:'SUBAGENT_OUTPUT_STALE'});
  for (const id of new Set([...result.artifactIds,...Object.keys(result.outputVersions || {})])) {
    const row=rows.find(a=>a.id===id),version=result.outputVersions?.[id];
    if (!row || row.projectId!==projectId || !Number.isSafeInteger(version) || version<1 || row.version!==version ||
        row.deletedAt || !isActiveCompletionArtifact(row)) throw Object.assign(new Error('Saved delivery is missing or has changed'),{code:'SUBAGENT_OUTPUT_STALE'});
  }
}

export function childOutcomeEvidence(child) {
  const unavailable = child.status === 'succeeded' && Boolean(child.terminalProofRequired);
  const withheld = Boolean(child.withheld || unavailable);
  return {status:child.status,required:child.required !== false,withheld,
    usable:child.status === 'succeeded' && !withheld,
    exitReason:unavailable ? 'nested_output_unavailable' : child.exitReason,
    errorCode:unavailable ? 'nested_output_unavailable' : child.errorCode};
}

// Read the stored aliases directly. The adoption normalizer can derive missing
// motivation from other fields, which cannot prove a candidate was delivered.
const hookFields = CoreHookFullBodySchema.pick({
  titleHook: true, coreHook: true, motivation: true, openingStructure: true,
  crisis: true, tags: true, openingBeats: true,
});

function isSavedCoreHook(row, artifactTitle) {
  const candidate = row?.candidate ?? row;
  if (!candidate || typeof candidate !== "object" || Array.isArray(candidate)) return false;
  const rawMotivation = candidate.motivation;
  const motivation = rawMotivation && typeof rawMotivation === "object" && !Array.isArray(rawMotivation)
    ? Object.values(rawMotivation).filter(line => typeof line === "string" && line.trim()).join("；")
    : rawMotivation;
  const parsed = hookFields.safeParse({
    ...candidate,
    motivation,
    titleHook: candidate.titleHook ?? candidate.title ?? candidate.title_hook ?? artifactTitle,
    coreHook: candidate.coreHook ?? candidate.core_hook,
    openingStructure: candidate.openingStructure ?? candidate.opening_structure ?? candidate.opening,
    openingBeats: candidate.openingBeats ?? candidate.opening_beats,
  });
  if (!parsed.success) return false;
  const hook = parsed.data;
  return [hook.titleHook, hook.coreHook, hook.motivation, hook.openingStructure, hook.crisis]
    .every(value => value?.trim()) && hook.tags.length > 0 && hook.tags.every(tag => tag.trim());
}

export function countCompletionArtifacts(scopedArtifacts) {
  const counts = {};
  for (const artifact of scopedArtifacts) {
    const type = artifact.type || artifact.artifactType || "other";
    let units = 1;
    if (type === "core_hook") {
      const body = artifact.bodyJson;
      if (body && Object.hasOwn(body, "items")) {
        units = Array.isArray(body.items) ? body.items.filter(row => isSavedCoreHook(row)).length : 0;
      } else {
        units = Number(isSavedCoreHook(body, artifact.title));
      }
    }
    counts[type] = (counts[type] || 0) + units;
  }
  return counts;
}

/** Completion evidence belongs to this task. Existing project artifacts remain
 * readable dependencies, but count only when explicitly selected for reuse.
 * Descendant IDs must come from acknowledged successful child execution facts.
 */
export function selectCompletionArtifacts(artifacts, { runId, projectId, reuseArtifactIds = [], reuseArtifactVersions, descendantRunIds = [], descendantArtifactVersions, retainedRecovery } = {}) {
  if (retainedRecovery) return retainedCompletionArtifacts(retainedRecovery,artifacts || []);
  if (!Array.isArray(reuseArtifactIds) || reuseArtifactIds.length > 100 ||
      reuseArtifactIds.some(id => typeof id !== "string" || !id.trim())) {
    throw new Error("复用产物必须是最多 100 个有效产物 ID");
  }
  const rows = Array.isArray(artifacts) ? artifacts : [];
  assertReusableArtifacts(rows,{projectId,reuseArtifactIds,reuseArtifactVersions});
  if (descendantArtifactVersions) for (const [id,version] of descendantArtifactVersions) {
    const row=rows.find(a=>a.id===id);
    if (!row || row.version!==version || row.deletedAt || !isActiveCompletionArtifact(row))
      throw Object.assign(new Error('Confirmed child delivery is missing or has changed'),{code:'SUBAGENT_OUTPUT_STALE'});
  }
  const existing = new Set(rows.map(a => a.id));
  if (reuseArtifactIds.some(id => !existing.has(id))) throw new Error("复用产物不存在或不属于当前项目");
  const reused = new Set(reuseArtifactIds);
  const owners = new Set([...(runId ? [runId] : []), ...descendantRunIds]);
  return rows.filter(a => isActiveCompletionArtifact(a) &&
    (reused.has(a.id) || (descendantArtifactVersions
      ? a.createdByRunId===runId || a.created_by_run_id===runId || descendantArtifactVersions.get(a.id)===a.version
      : owners.has(a.createdByRunId ?? a.created_by_run_id))));
}

// A selection authorizes one version, rather than whichever draft happens to
// occupy the same ID when the model finishes its checks.
export function assertReusableArtifacts(rows,{projectId,reuseArtifactIds=[],reuseArtifactVersions}={}) {
  const stale=()=>Object.assign(new Error('复用产物版本或可用状态已变化；请重新选择明确版本后验收。'),
    {code:'RUN_CONTRACT_CHANGED',retryable:false,changedComponents:['reuseArtifactVersions']});
  if (!Array.isArray(reuseArtifactIds) || reuseArtifactIds.length>100 ||
      new Set(reuseArtifactIds).size!==reuseArtifactIds.length ||
      reuseArtifactIds.some(id=>typeof id!=='string'||!id.trim())) throw stale();
  if (!reuseArtifactIds.length && reuseArtifactVersions==null) return;
  if (!reuseArtifactVersions || typeof reuseArtifactVersions!=='object' || Array.isArray(reuseArtifactVersions) ||
      Object.keys(reuseArtifactVersions).length!==reuseArtifactIds.length) throw stale();
  for (const id of reuseArtifactIds) {
    const row=rows.find(a=>a.id===id),version=reuseArtifactVersions[id];
    if (!Object.hasOwn(reuseArtifactVersions,id) || !Number.isSafeInteger(version) || version<1 || !row ||
        row.version!==version || projectId && row.projectId!==projectId || row.deletedAt || !isActiveCompletionArtifact(row)) throw stale();
  }
}

function childOutcomes(steps) {
  const admissions = new Map();
  const outcomes = new Map();
  for (const step of steps || []) {
    if ((step.kind || step.type) !== "subagent") continue;
    const p = step.payload || {};
    const parent = p.spawning_run_id || p.parent_run_id;
    const child = p.spawned_run_id || p.child_run_id;
    if (!parent || !child || parent === child) continue;
    const key = JSON.stringify([parent, child]);
    if (p.phase === "admitted") admissions.set(key, p);
    if (p.status) outcomes.set(key, {parent, child, outcome:p, outcomeId:step.id});
  }
  const byParent = new Map();
  const superseded = new Set();
  for (const [key, branch] of outcomes) {
    const admission = admissions.get(key);
    const revision = admission?.parentSteerRevision ?? null;
    if (admission?.retryAdmissionId) {
      const request = (steps || []).find(s=>s.id === admission.retryAdmissionId && s.kind === 'branch_retry' && s.actor === 'user');
      const original = outcomes.get(JSON.stringify([branch.parent,admission.retryOfChildRunId]));
      const originalAdmission = admissions.get(JSON.stringify([branch.parent,admission.retryOfChildRunId]));
      const proof = (steps || []).find(s=>s.kind === 'run_end' && s.payload?.child_run_id === branch.child && s.payload.status === branch.outcome.status);
      if (!request || request.runId !== branch.parent || !original || !originalAdmission || !proof ||
          request.payload.branchId !== admission.branchId || request.payload.sourceChildRunId !== admission.retryOfChildRunId ||
          request.payload.expectedOutcomeId !== original.outcomeId ||
          originalAdmission.branchId !== admission.branchId || (originalAdmission.parentSteerRevision ?? null) !== revision) continue;
      superseded.add(JSON.stringify([branch.parent,admission.retryOfChildRunId]));
    }
    // Legacy terminal rows can inherit their marked admission, or belong to
    // the original unsteered task when neither record carried a revision.
    if (Object.hasOwn(branch.outcome, "parentSteerRevision") &&
        (!admission || branch.outcome.parentSteerRevision !== revision)) continue;
    const siblings = byParent.get(branch.parent) || [];
    siblings.push({...branch, outcome:{...branch.outcome, required:(admission?.required ?? branch.outcome.required) !== false}, revision});
    byParent.set(branch.parent, siblings);
  }
  for (const [parent,branches] of byParent) byParent.set(parent,branches.filter(branch=>!superseded.has(JSON.stringify([parent,branch.child]))));
  return byParent;
}

export function currentChildOutcomes(steps, runId, revision) {
  return (childOutcomes(steps).get(runId) || [])
    .filter(branch => branch.revision === (revision ?? null));
}

export function successfulDescendantRunIds(steps, runId, revision) {
  const byParent = childOutcomes(steps);
  const descendants = new Set();
  const visit = (parent, limits) => {
    for (const branch of byParent.get(parent) || []) {
      const {child, outcome} = branch;
      if (outcome.status !== "succeeded" || outcome.withheld || child === runId || descendants.has(child) ||
          (parent === runId && branch.revision !== (revision ?? null)) ||
          limits.some(limit => !limit.has(child))) continue;
      descendants.add(child);
      // This child certified its own descendants at its own local revision.
      // Each claimed ID still needs a successful chain of ledger entries.
      const declared = outcome.descendant_run_ids;
      visit(child, Array.isArray(declared) ? [...limits, new Set(declared)] : limits);
    }
  };
  visit(runId, []);
  return descendants;
}

export function successfulDescendantArtifactVersions(steps,runId,revision) {
  const descendants=successfulDescendantRunIds(steps,runId,revision);
  const versions=new Map();
  for (const branches of childOutcomes(steps).values()) for (const {child,outcome} of branches) {
    if (!descendants.has(child)) continue;
    const terminal=steps.find(s=>s.kind==='run_end' && s.payload?.child_run_id===child && s.payload.status==='succeeded');
    const receipt=steps.findLast(s=>s.kind==='receipt' && s.payload?.child_run_id===child && s.payload.nestedTerminalResult?.status==='succeeded');
    if (!terminal || !receipt) continue;
    const result=receipt.payload.nestedTerminalResult;
    for (const id of outcome.artifact_ids || []) {
      const version=outcome.outputVersions?.[id];
      if (Number.isSafeInteger(version) && version>0 && result.artifactIds?.includes(id) && result.outputVersions?.[id]===version) versions.set(id,version);
    }
  }
  return versions;
}

/** Join both durable tables. A project artifact alone cannot certify a KB save. */
export function completedKbArtifacts(artifacts, reports, {docId, runId, projectId}) {
  const types = new Set();
  return selectCompletionArtifacts(artifacts, {runId}).filter(a => {
    const r = reports.find(row => row.id === a.bodyJson?.reportId);
    const meta = r?.bodyJson;
    if (a.type !== "analysis_report" || a.createdByRunId !== runId || !docId ||
        r?.docId !== docId || meta?.status !== "completed" || meta.projectId !== projectId ||
        meta.runId !== runId || meta.artifactId !== a.id || r.reportType !== a.bodyJson.reportType ||
        !r.bodyMarkdown?.trim() || a.bodyMarkdown !== r.bodyMarkdown || a.bodyJson.docId !== docId ||
        createHash("sha256").update(r.bodyMarkdown).digest("hex") !== meta.contentHash || types.has(r.reportType)) return false;
    types.add(r.reportType);
    return true;
  });
}
