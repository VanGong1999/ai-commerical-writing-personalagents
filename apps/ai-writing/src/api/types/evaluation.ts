/** API response and input DTOs; no transport or view dependencies. */


export type EvalRubric = {
  id: string;
  key: string;
  name: string;
  format: string;
  artifactType: string;
  source: string;
  sourceRef: string;
  grader: string;
  codeGate?: string | null;
  question: string;
  guidance: string;
  severity: string;
  weight: number;
  wCodes: string[];
  passExample: string;
  failExample: string;
  version: number;
  enabled: boolean;
};

export type EvalRubricStats = {
  rubricKey: string;
  total: number;
  passRate: number;
  failRate: number;
  unknownRate: number;
  humanMachineAgreement: number | null;
  cohenKappa: number | null;
  pairedCount: number;
};

export type EvalSuite = {
  id: string;
  name: string;
  kind: string;
  tier: string;
  format: string;
  targetAgentId?: string | null;
  pipeline?: string | null;
  rubricKeys: string[];
  trialsK: number;
  thresholds: Record<string, unknown>;
  description: string;
  enabled: boolean;
  caseCount?: number;
};

export type EvalCase = {
  id: string;
  suiteId: string;
  title: string;
  inputJson: Record<string, unknown>;
  referenceMarkdown: string;
  expectedBehavior: string;
  label: string;
  tags: string[];
  origin: string;
  sourceRef: string;
  enabled: boolean;
};

export type EvalRun = {
  id: string;
  suiteId?: string | null;
  mode: string;
  variant: Record<string, unknown>;
  baselineRunId?: string | null;
  status: string;
  metrics: Record<string, unknown>;
  gateVerdict?: string | null;
  tokenCost: number;
  jobId?: string | null;
  progressPct: number;
  error?: string | null;
  createdAt?: string | null;
  finishedAt?: string | null;
};

export type EvalMatrix = {
  runId: string;
  caseIds: string[];
  rubricKeys: string[];
  cells: Array<{ caseId: string; rubricKey: string; verdict: string; trials: number }>;
  cases: Record<string, { id: string; title: string; label: string }>;
  trials: Array<{ id: string; caseId: string; trialIdx: number; passed?: boolean; score: number }>;
  metrics?: Record<string, unknown>;
  gateVerdict?: string | null;
};

export type EvalJudgment = {
  id: string;
  trialId?: string | null;
  artifactId?: string | null;
  rubricKey: string;
  grader: string;
  verdict: string;
  evidenceQuote?: string;
  reasoning?: string;
  judgeModel?: string | null;
  severity?: string;
  annotator?: string | null;
};

export type EvalTrialDetail = {
  processMetrics?: { assessment?: string; advisoryKeys?: string[] };
  id: string;
  evalRunId: string;
  caseId?: string | null;
  trialIdx: number;
  outputSnapshot: string;
  passed?: boolean | null;
  score: number;
  judgments: EvalJudgment[];
  agentRunId?: string | null;
  artifactId?: string | null;
};

export type EvalScoreResult = {
  passed: boolean;
  score: number;
  judgments: EvalJudgment[];
  detail: Record<string, unknown>;
  evalRunId?: string;
  trialId?: string;
  artifactId?: string;
  format?: string;
  artifactType?: string;
};

export type EvalCaseCandidate = {
  id: string;
  artifactId?: string | null;
  projectId?: string | null;
  signal: string;
  attribution?: string | null;
  attributionSuggestion?: string;
  fixSuggestion?: string;
  status: string;
  detail: Record<string, unknown>;
  createdAt?: string | null;
};

export type EvalAnnotateItem = {
  judgmentId: string;
  trialId?: string | null;
  artifactId?: string | null;
  rubricKey: string;
  question: string;
  outputPreview: string;
};

export type EvalAgreement = {
  pairedCount: number;
  humanMachineAgreement: number | null;
  cohenKappa: number | null;
  perRubric: Array<{
    rubricKey: string;
    agreement: number;
    kappa: number;
    n: number;
    needsRewrite: boolean;
  }>;
};

export type EvalConfig = {
  judgeModel?: string | null;
  monthlyBudgetTokens?: number;
  onlineSampleRate?: number;
  autoReviseEnabled?: boolean;
  autoReviseThreshold?: number;
  regressionTolerance?: number;
  tokensUsedThisMonth?: number;
  budgetRemaining?: number;
};

export type EvalOverview = {
  scorecards: Array<Record<string, unknown>>;
  trend: Array<Record<string, unknown>>;
  judgmentScopeCounts?: { required: number; advisory: number; unscoped: number };
  topFailingRubrics: Array<Record<string, unknown>>;
  wCodeDistribution: Record<string, number>;
  agreement: Record<string, unknown>;
  cost: Record<string, unknown>;
  maturity: {
    dimensions: Record<string, number>;
    shortestBoard: string;
    hint: string;
  };
  recentRegressionGate?: EvalRun | null;
  counts: Record<string, number>;
  config: EvalConfig;
};
