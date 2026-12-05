/** API response and input DTOs; no transport or view dependencies. */


export type BotAvatar = {
  emoji?: string;
  color?: string;
  image?: string;
  [key: string]: unknown;
};

export type KnowledgeExecution = {enabled?:boolean; projectId?:string; formats?:string[]; stage?:string; documentIds?:string[]};

export type Bot = {
  execution?: KnowledgeExecution;
  id: string;
  name: string;
  aliases: string[];
  avatar: BotAvatar;
  persona: string;
  tone: string;
  duties: string[];
  neverDo: string[];
  roleKind: string;
  delegateOnly: boolean;
  allowedAgentIds: string[];
  toolAllowlist: string[];
  modelProfile: string;
  trustLevel: number;
  vetoWindowMin: number;
  restateBeforeAct: boolean;
  /** 代主人操作系统时的通知策略：all 全部 / important 仅重要 / none 静默（审计始终记录） */
  notifyPolicy?: NotifyPolicy;
  weeklyTokenBudget?: number | null;
  pinned: boolean;
  isSystem: boolean;
  templateId?: string | null;
  status: string;
  ownerUserId: string;
  createdAt: string;
  updatedAt: string;
};

export type NotifyPolicy = "all" | "important" | "none";

export type BotCreateInput = {
  execution?: KnowledgeExecution;
  name: string;
  aliases?: string[];
  avatar?: BotAvatar;
  persona?: string;
  tone?: string;
  duties?: string[];
  neverDo?: string[];
  roleKind?: string;
  delegateOnly?: boolean;
  allowedAgentIds?: string[];
  toolAllowlist?: string[];
  modelProfile?: string;
  trustLevel?: number;
  vetoWindowMin?: number;
  restateBeforeAct?: boolean;
  notifyPolicy?: NotifyPolicy;
  weeklyTokenBudget?: number | null;
  pinned?: boolean;
  templateId?: string | null;
};

export type BotPatchInput = Partial<
  Omit<BotCreateInput, "templateId"> & { status?: string }
>;

export type BotSkill = {
  id: string;
  botId?: string | null;
  name: string;
  slash: string;
  whenToUse: string;
  inputs: Array<Record<string, unknown>>;
  stepsMd: string;
  evidenceRequired: boolean;
  confirmWhen: string;
  version: number;
  trustStage: string;
  cleanRuns: number;
  sourceConversationId?: string | null;
  createdAt: string;
  updatedAt: string;
};

export type BotSkillCreateInput = {
  name: string;
  slash?: string;
  whenToUse?: string;
  inputs?: Array<Record<string, unknown>>;
  stepsMd?: string;
  evidenceRequired?: boolean;
  confirmWhen?: string;
  sourceConversationId?: string | null;
};

export type BotTeam = {
  id: string;
  name: string;
  memberBotIds: string[];
  leadBotId?: string | null;
  rulesMd: string;
  truthSourcePath?: string | null;
  speakPolicy: string;
  maxRounds: number;
  ownerUserId: string;
  templateId?: string | null;
  createdAt: string;
  updatedAt: string;
};

export type BotTeamCreateInput = {
  name: string;
  memberBotIds?: string[];
  leadBotId?: string | null;
  rulesMd?: string;
  truthSourcePath?: string | null;
  speakPolicy?: string;
  maxRounds?: number;
  templateId?: string | null;
};

export type BotTeamPatchInput = Partial<Omit<BotTeamCreateInput, "templateId">>;

export type BotTemplate = {
  id: string;
  kind: "bot" | "team" | string;
  name: string;
  description: string;
  payload: Record<string, unknown>;
};

export type BotImportInput = {
  templateId?: string | null;
  payload?: Record<string, unknown> | null;
  nameOverride?: string | null;
};

export type BotImportResult =
  | { kind: "bot"; bot: Bot }
  | { kind: "team"; team: BotTeam };

export type RosterColleague = {
  projectId?: string;
  id: string;
  agentId?: string;
  name: string;
  displayName?: string;
  catalogName?: string;
  team: string;
  teamColor: string;
  emoji: string;
  summary: string;
  when: string;
  formats?: string[];
  formatLabels?: string[];
  stage?: string | null;
  tools?: Array<{ id: string; label: string; desc: string }>;
  upstream?: Array<{ id: string; agentId: string; name: string }>;
  downstream?: Array<{ id: string; agentId: string; name: string }>;
  examplePrompts?: string[];
  roleKind?: string;
  isVirtual?: boolean;
  pinned?: boolean;
  advanced?: boolean;
  aliases?: string[];
};

export type RosterTeamGroup = {
  team: string;
  teamColor: string;
  emoji: string;
  count: number;
  members: RosterColleague[];
};

export type BotRoster = {
  chief: RosterColleague;
  eggbot: RosterColleague;
  teams: RosterTeamGroup[];
  stats: { domainAgents: number; teams: number };
};

export type SquadPreset = {
  id: string;
  kind: "workflow" | "team" | string;
  format?: string | null;
  name: string;
  description: string;
  speakPolicy: string;
  leadBotId: string;
  memberBotIds: string[];
  stages: Array<{
    id?: string;
    name?: string;
    requiresUserAck?: boolean;
    mode?: string;
    next?: string[];
    agentIds?: string[];
    memberBotIds?: string[];
  }>;
  coverageTeams: string[];
};

export type CoverageReport = {
  selectedCount: number;
  selectedTeams: string[];
  requiredCount: number;
  missing: Array<{
    agentId: string;
    botId: string;
    name: string;
    stage?: string;
    stageName?: string;
    team?: string;
  }>;
  coverageRatio: number;
};

export type BotMemoryFile = {
  path: string;
  content: string;
  hash?: string;
  updatedAt?: string;
};

export type BotRoutine = {
  id: string;
  name: string;
  cronOrInterval: string;
  enabled: boolean;
  prompt?: string | null;
  triggerType?: string;
  quietPolicy?: string;
  runCount?: number;
  lastCostTokens?: number;
  activeWindow?: Record<string, unknown> | null;
  eventFilter?: Record<string, unknown>;
  description?: string | null;
  botId?: string | null;
};

export type BotUsageSummary = {
  botId: string;
  days: number;
  promptTokens: number;
  completionTokens: number;
  totalTokens: number;
  costEst: number | null;
  weeklyTokenBudget?: number | null;
  budgetRatio?: number | null;
  events: number;
};

export type InterviewQuestion = {
  key: string;
  prompt: string;
  type: string;
  default?: number | string;
};
