import type { JobEvent } from "../sse.ts";
import type { AgentCatalogItem, AgentRunWithJob, AgentsOverview, AutopilotStartBody, CreateRunOptions, PolicyResumeInput, PolicyResumeResult, RunReplay, SkillItem } from "../types/execution.ts";
import type { RevalidationContext, RevalidationRequest, RevalidationResult } from "../types/revalidation.ts";
import type { AgentRun, GateCheck, PromptTemplate, RunDigest } from "@xiezuomanju/domain";

export type ExecutionApi = {
  policyResume: (input: PolicyResumeInput) => Promise<PolicyResumeResult>;
  getRun: (runId: string) => Promise<AgentRun>;
  getRunDigest: (runId: string) => Promise<RunDigest>;
  getRunReplay: (runId: string) => Promise<RunReplay>;
  getRevalidationContext:(runId:string)=>Promise<RevalidationContext>;
  revalidateArtifacts:(runId:string,body:RevalidationRequest)=>Promise<RevalidationResult>;
  listPrompts: () => Promise<PromptTemplate[]>;
  validatePrompt: (input: {
    lockedSystem: string;
    lockedHash: string;
    editableInstruction: string;
    requiredPhrases: string[];
  }) => Promise<GateCheck[]>;
  createRun: (
    projectId: string,
    agentId: string,
    options?: CreateRunOptions,
  ) => Promise<AgentRunWithJob>;
  createRunAndStream: (
    projectId: string,
    agentId: string,
    options?: CreateRunOptions,
  ) => AsyncIterable<JobEvent & { run?: AgentRunWithJob }>;
  startAutopilot: (
    projectId: string,
    body: AutopilotStartBody,
  ) => Promise<{ taskGroupId: string; runIds: string[] }>;
  listAgentCatalog: (format?: string, projectId?:string) => Promise<{
    agents: AgentCatalogItem[];
    hint: string;
    count?: number;
  }>;
  getAgentsOverview: (projectId?:string) => Promise<AgentsOverview>;
  listSkills: () => Promise<{ skills: SkillItem[]; hint: string; count?: number }>;
  getSkill: (skillId: string) => Promise<SkillItem>;
  getStageGraph: (format: string) => Promise<{
    format: string;
    stages: Array<{
      id: string;
      name: string;
      agentIds: string[];
      next: string[];
      requiresUserAck?: boolean;
    }>;
    hint?: string;
  }>;
  stageLock: (body: {
    format: string;
    currentStageId: string;
    completed?: string[];
    action: "inspect" | "ack" | "advance" | "can_jump";
    targetStageId?: string;
    force?: boolean;
    reason?: string;
  }) => Promise<{
    ok: boolean;
    locked?: boolean;
    requiresUserAck?: boolean;
    reason?: string;
    nextStageIds?: string[];
    state?: { format: string; currentStageId: string; completed: string[] };
    message?: string;
    migrationHint?: string;
  }>;
  steerRun: (runId: string, message: string) => Promise<{ ok: boolean; eventId?: string }>;
};
