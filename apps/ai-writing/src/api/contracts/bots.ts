import type { Bot, BotCreateInput, BotImportInput, BotImportResult, BotMemoryFile, BotPatchInput, BotRoster, BotRoutine, BotSkill, BotSkillCreateInput, BotTeam, BotTeamCreateInput, BotTeamPatchInput, BotTemplate, BotUsageSummary, CoverageReport, InterviewQuestion, SquadPreset } from "../types/bots.ts";

export type BotsApi = {
  colleagueScan: () => Promise<{ ok: boolean; proposalsCreated: number }>;
  listBots: (opts?: { includeArchived?: boolean }) => Promise<Bot[]>;
  createBot: (input: BotCreateInput) => Promise<Bot>;
  getBot: (botId: string) => Promise<Bot>;
  patchBot: (botId: string, patch: BotPatchInput) => Promise<Bot>;
  deleteBot: (botId: string) => Promise<{ ok: boolean; status?: string }>;
  pinBot: (botId: string, pinned?: boolean) => Promise<Bot>;
  listBotMemories: (botId: string, projectId?:string) => Promise<{ botId: string; files: BotMemoryFile[] }>;
  listBotSkills: (botId: string) => Promise<BotSkill[]>;
  createBotSkill: (botId: string, input: BotSkillCreateInput) => Promise<BotSkill>;
  listBotRoutines: (botId: string) => Promise<BotRoutine[]>;
  getBotUsage: (botId: string, days?: number) => Promise<BotUsageSummary>;
  interviewBot: (
    botId: string,
    input: { answers?: Record<string, unknown>; freeText?: string | null },
  ) => Promise<{ draft?: Record<string, unknown>; bot?: Bot; questions?: InterviewQuestion[] }>;
  exportBot: (botId: string) => Promise<Record<string, unknown>>;
  listBotTemplates: () => Promise<BotTemplate[]>;
  importBotTemplate: (input: BotImportInput) => Promise<BotImportResult>;
  listInterviewQuestions: () => Promise<{ questions: InterviewQuestion[] }>;
  listBotTeams: () => Promise<BotTeam[]>;
  createBotTeam: (input: BotTeamCreateInput) => Promise<BotTeam>;
  getBotTeam: (teamId: string) => Promise<BotTeam>;
  patchBotTeam: (teamId: string, patch: BotTeamPatchInput) => Promise<BotTeam>;
  deleteBotTeam: (teamId: string) => Promise<{ ok: boolean }>;
  getBotRoster: (opts?: { projectId?:string; format?: string; team?: string }) => Promise<BotRoster>;
  listSquads: () => Promise<{ squads: SquadPreset[] }>;
  botCoverage: (input: {
    memberBotIds: string[];
    format?: string | null;
  }) => Promise<CoverageReport>;
};
