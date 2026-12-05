/** API response and input DTOs; no transport or view dependencies. */
import type { AgentRun } from "@xiezuomanju/domain";


export type RunStepItem = {
  id: string;
  seq: number;
  actor: string;
  kind: string;
  payload: Record<string, unknown>;
  runId?: string | null;
  turnId?: string | null;
  createdAt: string;
};

export type ProjectReplayEvent = {
  at: string;
  kind: string;
  actor: string;
  summary: string;
  payload: Record<string, unknown>;
};

export type ProjectReplay = {
  projectId: string;
  title: string;
  stage: string;
  runCount: number;
  stepCount: number;
  events: ProjectReplayEvent[];
  runs: Array<{
    id: string;
    agentId: string;
    status: string;
    model?: string | null;
    artifactCount: number;
    createdAt: string;
    finishedAt?: string | null;
    execCheckpoint?: Record<string, unknown>;
  }>;
};

export type RunReplay = {
  run: {
    id: string;
    projectId?: string | null;
    conversationId?: string | null;
    agentId: string;
    status: string;
    model?: string | null;
    inputJson?: Record<string, unknown>;
    outputArtifactIds?: string[];
    gateResults?: Array<Record<string, unknown>>;
    receiptId?: string | null;
    tokenPrompt?: number;
    tokenCompletion?: number;
    execCheckpoint?: Record<string, unknown>;
    attempt?: number;
    createdAt: string;
    finishedAt?: string | null;
  };
  steps: RunStepItem[];
};

export type BranchRetryRequest = {
  requestId:string; branchId:string; sourceChildRunId:string; expectedOutcomeId:string; expectedLeaseVersion:number;
  retainedArtifactVersions?:Record<string,number>;
};
export type BranchRetryContext = {
  runId:string|null; expectedLeaseVersion:number;
  branches:Array<{branchId:string;sourceChildRunId:string;expectedOutcomeId:string;task:string;eligible:boolean;reason:string;
    artifactVersionPins?:Record<string,number>;resumeEligible?:boolean;retainedArtifactVersions?:Record<string,number>;
    retainedArtifacts?:Array<{id:string;projectId:string;version:number;title?:string;type?:string}>}>;
};

export type InboxEventItem = {
  id: string;
  source: string;
  status: string;
  payload: Record<string, unknown>;
  dedupeKey?: string | null;
  createdAt: string;
  processedAt?: string | null;
  waitMs?: number | null;
};

export type ThreadSubItem = {
  id: string;
  threadKey: string;
  runId?: string | null;
  runStatus?: string | null;
  agentId?: string | null;
  projectId?: string | null;
  projectTitle?: string | null;
  conversationId?: string | null;
  conversationTitle?: string | null;
  mode: string;
  status: string;
  createdAt: string;
};

export type ActiveRunItem = {
  runId: string;
  jobId?: string | null;
  agentId: string;
  label?: string | null;
  status: string;
  projectId?: string | null;
  projectTitle?: string | null;
  conversationId?: string | null;
  conversationTitle?: string | null;
  progressPct?: number;
  progressStage?: string | null;
  taskGroupId?: string | null;
  startedAt?: string;
  stuck?: boolean;
};

export type TimerItem = {
  id: string;
  name: string;
  cron?: string;
  nextRunAt?: string | null;
  lastRunAt?: string | null;
  note?: string | null;
  jobType?: string | null;
  ownerScope?: string;
  conversationId?: string | null;
  conversationTitle?: string | null;
};

export type WatchdogAlertItem = {
  id: string;
  seq: number;
  payload: Record<string, unknown>;
  runId?: string | null;
  conversationId?: string | null;
  conversationTitle?: string | null;
  createdAt: string;
};

export type AgentRunWithJob = AgentRun & {
  jobId?: string | null;
};

export type CreateRunOptions = {
  inputJson?: Record<string, unknown>;
  /** 控制平面恢复：resume | refuse | mark_done */
  operatorDecision?: string;
  /** 仅 createRunAndStream：中止 SSE */
  signal?: AbortSignal;
};

export type AutopilotStepIn = {
  id: string;
  agentId: string;
  label: string;
  adoptType?: string;
  adoptMode?: "draft" | "strong";
  episodeNo?: number;
  dependsOn?: string[];
};

export type AutopilotStartBody = {
  mode: "auto" | "step";
  steps: AutopilotStepIn[];
};

export type PolicyResumeInput = {
  lastEventType?: string;
  sideEffect?: string;
  alreadyApplied?: boolean;
  operatorDecision?: "resume" | "refuse" | "mark_done" | string;
};

export type PolicyResumeResult = {
  action: string;
  reason: string;
  recordFact?: string;
};

export type ToolCatalogItem = {
  id: string;
  label: string;
  category: string;
  description: string;
  security?: string;
  parameters?: Record<string, unknown>;
  required?: string[];
};

export type AgentCatalogItem = {
  custom?: boolean; projectId?: string; projectTitle?: string; documentCount?: number;
  id: string;
  name: string;
  summary: string;
  skillPath: string;
  when: string;
  persona?: string;
  team?: string;
  formats?: string[];
  stage?: string | null;
  tools?: string[];
  toolDetails?: ToolCatalogItem[];
  toolCount?: number;
  modelProfile?: string;
  doneContract?: Array<Record<string, unknown>>;
};

export type AgentsOverview = {
  personalAgent: {
    id: string;
    name: string;
    persona: string;
    role: string;
    summary: string;
    capabilities: Array<{ id: string; title: string; desc: string }>;
    asyncPrimitives: string[];
    tools: ToolCatalogItem[];
    vfsPaths: string[];
  };
  stats: {
    personalAgents: number;
    domainAgents: number;
    skills: number;
    tools: number;
    workflows: number;
    byTeam: Record<string, number>;
    byFormat: Record<string, number>;
    byModelProfile: Record<string, number>;
  };
  agents: AgentCatalogItem[];
  toolsCatalog: ToolCatalogItem[];
  workflows: Record<
    string,
    {
      format: string;
      stageCount: number;
      ackCount: number;
      stages: Array<{
        id: string;
        name: string;
        agentIds?: string[];
        next?: string[];
        requiresUserAck?: boolean;
        mode?: string;
      }>;
    }
  >;
  skillCount: number;
  hint?: string;
};

export type EditorialRevision = {
  revisionId: string;
  expectedLeaseVersion: number;
  sourceCallId: string;
  sourceTextHash: string;
  selectedQuote: string;
  operation: "shorten" | "rewrite";
  instructions: string;
};

export type RetryContext = { eligible: false; requiresRevision: boolean; reason?: string } | {
  eligible: true; requiresRevision: true; runId: string; jobId: string;
  sourceText: string; count: number; outline: {id: string; version: number};
  expectedLeaseVersion: number; sourceCallId: string; sourceTextHash: string;
};

export type TaskGroupRun = {
  runId: string;
  agentId: string;
  projectId?: string;
  status: string;
  label: string;
  progressPct: number;
  progressStage?: string | null;
  approvalState: string;
  checkpoint?: boolean;
  dependsOn?: string[];
  outputArtifactIds?: string[];
  jobId?: string | null;
  createdAt?: string;
  finishedAt?: string | null;
  /** Agent Instance 生命周期（created/queued/running/paused/completed/failed/cancelled/dead…） */
  lifecycleState?: string;
  attempt?: number;
  leaseExpiresInS?: number | null;
};

export type AgentInstance = {
  runId: string;
  jobId?:string|null;
  agentId: string;
  label: string;
  projectId?: string | null;
  taskGroupId?: string | null;
  state: string;
  status: string;
  progressPct: number;
  progressStage?: string | null;
  attempt: number;
  maxAttempts: number;
  attention?: "lease_expired" | "lease_expiring" | "retrying" | "dead" | null;
  lease: { owner?: string | null; version: number; expiresInS?: number | null; heartbeatAt?: string | null };
  checkpoint: { turn?: number; stage?: string; artifactCount?: number; compactions?: number; handoffs?: number };
};

export type AuditAction = {
  id: string;
  actor: string;
  action: string;
  summary: string;
  target?: string | null;
  onBehalfOfUser: boolean;
  botId?: string | null;
  undo?: { action: "agent_pause" | "agent_resume"; runId: string } | null;
  projectId?: string | null;
  conversationId?: string | null;
  createdAt: string;
};

export type InstanceMetrics = {
  total: number;
  byState: Record<string, number>;
  retried: number;
  dead: number;
  leaseExpiring: number;
  tokenPrompt: number;
  tokenCompletion: number;
};

export type TaskGroup = {
  id: string;
  title: string;
  goal: string;
  kind: string;
  approvalMode: string;
  maxConcurrency: number;
  status: string;
  conversationId?: string | null;
  progress: { pct: number; total: number; done: number; running: number; waiting: number };
  createdAt?: string;
  finishedAt?: string | null;
  updatedAt?: string;
  runs: TaskGroupRun[];
};

/** 单个任务组详情（GET /tasks/groups/{id}），与 listTaskGroups 的元素结构一致。 */
export type TaskGroupDetail = TaskGroup;

export type TasksSummary = {
  running: number;
  queued: number;
  waitingApproval: number;
  slots: number;
  activeGroups: number;
};

export type SkillItem = {
  id: string;
  name: string;
  description: string;
  gates: string[];
  locks: string[];
  path: string;
  body: string;
  folder: string;
};
