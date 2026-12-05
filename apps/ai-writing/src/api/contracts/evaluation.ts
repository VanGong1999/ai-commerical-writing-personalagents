import type { EvalAgreement, EvalAnnotateItem, EvalCase, EvalCaseCandidate, EvalConfig, EvalJudgment, EvalMatrix, EvalOverview, EvalRubric, EvalRubricStats, EvalRun, EvalScoreResult, EvalSuite, EvalTrialDetail } from "../types/evaluation.ts";

export type EvaluationApi = {
  // Agent Eval
  evalSeed: () => Promise<Record<string, number>>;
  evalOverview: () => Promise<EvalOverview>;
  evalConfig: () => Promise<EvalConfig>;
  putEvalConfig: (body: Partial<EvalConfig>) => Promise<EvalConfig>;
  listEvalRubrics: (opts?: { format?: string; artifactType?: string; grader?: string }) => Promise<{ rubrics: EvalRubric[]; count: number }>;
  patchEvalRubric: (key: string, body: Partial<EvalRubric>) => Promise<EvalRubric>;
  evalRubricStats: (key: string) => Promise<EvalRubricStats>;
  listEvalSuites: (opts?: { format?: string; tier?: string }) => Promise<{ suites: EvalSuite[]; count: number }>;
  createEvalSuite: (body: Record<string, unknown>) => Promise<EvalSuite>;
  // 人工偏好
  postArtifactFeedback: (body: {
    artifactId: string;
    spanText: string;
    polarity: "good" | "bad";
    reasonTags?: string[];
    note?: string;
    projectId?: string;
    format?: string;
    artifactType?: string;
    artifactVersion?: number;
  }) => Promise<{ id: string; polarity: string; reasonTags: string[] }>;
  listFeedbackTags: () => Promise<{ tags: { code: string; label: string }[] }>;
  getExemplars: (params: {
    format?: string;
    artifactType?: string;
    tags?: string[];
    maxChars?: number;
  }) => Promise<{ enabled: boolean; text: string; chars: number; good: unknown[]; bad: unknown[] }>;
  postBestOfNRank: (body: {
    candidates: { id: string; text: string }[];
    format?: string;
    includeLlm?: boolean;
  }) => Promise<{
    best: string | null;
    ranked: { id: string; rank: number; passed: boolean; score: number; assessment: string; advisoryJudgments: EvalJudgment[]; failedRubrics: string[]; chars: number }[];
  }>;
  postBestOfNPick: (body: {
    candidates: { id: string; text: string }[];
    pickedId: string;
    prompt?: string;
    format?: string;
    projectId?: string;
    artifactId?: string;
    step?: string;
  }) => Promise<{ created: string[]; count: number; contextKey: string }>;
  postPreference: (body: {
    chosenText: string;
    rejectedText: string;
    source: "ab_pick" | "bestofn_pick" | "manual";
    prompt?: string;
    contextKey?: string;
    reasonTags?: string[];
    format?: string;
    projectId?: string;
    artifactId?: string;
    chosenArtifactId?: string;
    rejectedArtifactId?: string;
    step?: string;
    meta?: Record<string, unknown>;
  }) => Promise<{ id: string; contextKey: string }>;
  listEvalCases: (suiteId: string) => Promise<{ cases: EvalCase[]; count: number }>;
  createEvalCase: (suiteId: string, body: Record<string, unknown>) => Promise<EvalCase>;
  evalCaseFromArtifact: (body: { artifactId: string; suiteId: string; label?: string; title?: string }) => Promise<EvalCase>;
  createEvalRun: (body: {
    suiteId: string;
    variant?: Record<string, unknown>;
    trialsK?: number;
    baselineRunId?: string;
    includeLlm?: boolean;
    async?: boolean;
  }) => Promise<EvalRun>;
  listEvalRuns: (opts?: { suiteId?: string; limit?: number }) => Promise<{ runs: EvalRun[]; count: number }>;
  getEvalRun: (runId: string) => Promise<EvalRun & { matrix?: EvalMatrix }>;
  compareEvalRuns: (runId: string, baselineId: string) => Promise<{ candidate: EvalRun; baseline: EvalRun; compare: Record<string, unknown> }>;
  getEvalTrial: (trialId: string) => Promise<EvalTrialDetail>;
  overrideEvalJudgment: (trialId: string, body: { rubricKey: string; verdict: string; reasoning?: string }) => Promise<EvalJudgment>;
  scoreArtifact: (body: {
    artifactId?: string;
    text?: string;
    format?: string;
    artifactType?: string;
    rubricKeys?: string[];
    includeLlm?: boolean;
    reference?: string;
  }) => Promise<EvalScoreResult>;
  listEvalCasePool: (opts?: { status?: string; signal?: string; limit?: number }) => Promise<{ candidates: EvalCaseCandidate[]; count: number }>;
  triageEvalCandidate: (id: string, body: { status: string; attribution?: string; suiteId?: string }) => Promise<EvalCaseCandidate>;
  attributeEvalCandidate: (id: string) => Promise<EvalCaseCandidate>;
  flagEvalArtifact: (body: { artifactId: string; projectId?: string; good: boolean }) => Promise<EvalCaseCandidate>;
  evalAnnotateQueue: (limit?: number) => Promise<{ queue: EvalAnnotateItem[]; count: number }>;
  evalAnnotate: (body: Record<string, unknown>) => Promise<EvalJudgment>;
  evalAgreement: () => Promise<EvalAgreement>;
  evalPairwise: (body: { textA: string; textB: string; criteria?: string[] }) => Promise<Record<string, unknown>>;
  evalPromptSuggestions: (agentId?: string) => Promise<{ suggestions: Array<Record<string, unknown>> }>;
};
