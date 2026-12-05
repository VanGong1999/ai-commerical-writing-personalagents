import type { EvaluationApi } from "../contracts/evaluation.ts";
import { http } from "../transport.ts";

export const evaluationApi: EvaluationApi = {
  evalSeed: () => http("/eval/seed", { method: "POST", body: "{}" }),
  evalOverview: () => http("/eval/overview"),
  evalConfig: () => http("/eval/config"),
  putEvalConfig: (body) =>
    http("/eval/config", { method: "PUT", body: JSON.stringify(body) }),
  listEvalRubrics: (opts) => {
    const q = new URLSearchParams();
    if (opts?.format) q.set("format", opts.format);
    if (opts?.artifactType) q.set("artifactType", opts.artifactType);
    if (opts?.grader) q.set("grader", opts.grader);
    const qs = q.toString();
    return http(`/eval/rubrics${qs ? `?${qs}` : ""}`);
  },
  patchEvalRubric: (key, body) =>
    http(`/eval/rubrics/${encodeURIComponent(key)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  evalRubricStats: (key) => http(`/eval/rubrics/${encodeURIComponent(key)}/stats`),
  listEvalSuites: (opts) => {
    const q = new URLSearchParams();
    if (opts?.format) q.set("format", opts.format);
    if (opts?.tier) q.set("tier", opts.tier);
    const qs = q.toString();
    return http(`/eval/suites${qs ? `?${qs}` : ""}`);
  },
  createEvalSuite: (body) =>
    http("/eval/suites", { method: "POST", body: JSON.stringify(body) }),
  postArtifactFeedback: (body) =>
    http("/eval/feedback", { method: "POST", body: JSON.stringify(body) }),
  listFeedbackTags: () => http("/eval/feedback/tags"),
  getExemplars: (params) => {
    const q = new URLSearchParams();
    if (params.format) q.set("format", params.format);
    if (params.artifactType) q.set("artifactType", params.artifactType);
    if (params.tags?.length) q.set("tags", params.tags.join(","));
    if (params.maxChars) q.set("maxChars", String(params.maxChars));
    return http(`/eval/exemplars?${q.toString()}`);
  },
  postBestOfNRank: (body) =>
    http("/eval/best-of-n/rank", { method: "POST", body: JSON.stringify(body) }),
  postBestOfNPick: (body) =>
    http("/eval/best-of-n/pick", { method: "POST", body: JSON.stringify(body) }),
  postPreference: (body) =>
    http("/eval/preferences", { method: "POST", body: JSON.stringify(body) }),
  listEvalCases: (suiteId) => http(`/eval/suites/${encodeURIComponent(suiteId)}/cases`),
  createEvalCase: (suiteId, body) =>
    http(`/eval/suites/${encodeURIComponent(suiteId)}/cases`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  evalCaseFromArtifact: (body) =>
    http("/eval/cases/from-artifact", { method: "POST", body: JSON.stringify(body) }),
  createEvalRun: (body) =>
    http("/eval/runs", { method: "POST", body: JSON.stringify(body) }),
  listEvalRuns: (opts) => {
    const q = new URLSearchParams();
    if (opts?.suiteId) q.set("suiteId", opts.suiteId);
    if (opts?.limit) q.set("limit", String(opts.limit));
    const qs = q.toString();
    return http(`/eval/runs${qs ? `?${qs}` : ""}`);
  },
  getEvalRun: (runId) => http(`/eval/runs/${encodeURIComponent(runId)}`),
  compareEvalRuns: (runId, baselineId) =>
    http(`/eval/runs/${encodeURIComponent(runId)}/compare/${encodeURIComponent(baselineId)}`),
  getEvalTrial: (trialId) => http(`/eval/trials/${encodeURIComponent(trialId)}`),
  overrideEvalJudgment: (trialId, body) =>
    http(`/eval/trials/${encodeURIComponent(trialId)}/override`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  scoreArtifact: (body) =>
    http("/eval/score-artifact", { method: "POST", body: JSON.stringify(body) }),
  listEvalCasePool: (opts) => {
    const q = new URLSearchParams();
    if (opts?.status) q.set("status", opts.status);
    if (opts?.signal) q.set("signal", opts.signal);
    if (opts?.limit) q.set("limit", String(opts.limit));
    const qs = q.toString();
    return http(`/eval/case-pool${qs ? `?${qs}` : ""}`);
  },
  triageEvalCandidate: (id, body) =>
    http(`/eval/case-pool/${encodeURIComponent(id)}/triage`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  attributeEvalCandidate: (id) =>
    http(`/eval/case-pool/${encodeURIComponent(id)}/attribute`, { method: "POST", body: "{}" }),
  flagEvalArtifact: (body) =>
    http("/eval/case-pool/flag", { method: "POST", body: JSON.stringify(body) }),
  evalAnnotateQueue: (limit = 20) => http(`/eval/annotate/queue?limit=${limit}`),
  evalAnnotate: (body) =>
    http("/eval/annotate", { method: "POST", body: JSON.stringify(body) }),
  evalAgreement: () => http("/eval/agreement"),
  evalPairwise: (body) =>
    http("/eval/pairwise", { method: "POST", body: JSON.stringify(body) }),
  evalPromptSuggestions: (agentId) => {
    const q = agentId ? `?agentId=${encodeURIComponent(agentId)}` : "";
    return http(`/eval/feedback/prompt-suggestions${q}`);
  },
};
