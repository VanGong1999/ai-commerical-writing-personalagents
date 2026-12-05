import type { BotsApi } from "../contracts/bots.ts";
import { http } from "../transport.ts";
import type { Bot, BotImportResult, BotRoster, BotRoutine, BotSkill, BotTeam, BotTemplate, BotUsageSummary, CoverageReport, InterviewQuestion, SquadPreset } from "../types/bots.ts";

export const botsApi: BotsApi = {
  colleagueScan: () =>
    http<{ ok: boolean; proposalsCreated: number }>("/colleague/scan", { method: "POST" }),
  listBots: (opts) => {
    const qs = new URLSearchParams();
    if (opts?.includeArchived) qs.set("include_archived", "true");
    const q = qs.toString();
    return http<Bot[]>(`/bots${q ? `?${q}` : ""}`);
  },
  createBot: (input) =>
    http<Bot>("/bots", { method: "POST", body: JSON.stringify(input) }),
  getBot: (botId) => http<Bot>(`/bots/${encodeURIComponent(botId)}`),
  patchBot: (botId, patch) =>
    http<Bot>(`/bots/${encodeURIComponent(botId)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteBot: (botId) =>
    http(`/bots/${encodeURIComponent(botId)}`, { method: "DELETE" }),
  pinBot: (botId, pinned = true) =>
    http<Bot>(`/bots/${encodeURIComponent(botId)}/pin?pinned=${pinned ? "true" : "false"}`, {
      method: "POST",
    }),
  listBotMemories: (botId,projectId) =>
    http(`/bots/${encodeURIComponent(botId)}/memories?${new URLSearchParams(projectId ? {project_id:projectId} : {})}`),
  listBotSkills: (botId) =>
    http<BotSkill[]>(`/bots/${encodeURIComponent(botId)}/skills`),
  createBotSkill: (botId, input) =>
    http<BotSkill>(`/bots/${encodeURIComponent(botId)}/skills`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  listBotRoutines: (botId) =>
    http<BotRoutine[]>(`/bots/${encodeURIComponent(botId)}/routines`),
  getBotUsage: (botId, days = 7) =>
    http<BotUsageSummary>(`/bots/${encodeURIComponent(botId)}/usage?days=${days}`),
  interviewBot: (botId, input) =>
    http(`/bots/${encodeURIComponent(botId)}/interview`, {
      method: "POST",
      body: JSON.stringify({
        answers: input.answers || {},
        freeText: input.freeText,
      }),
    }),
  exportBot: (botId) =>
    http(`/bots/${encodeURIComponent(botId)}/export`),
  listBotTemplates: () => http<BotTemplate[]>("/bots/templates"),
  importBotTemplate: (input) =>
    http<BotImportResult>("/bots/import", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  listInterviewQuestions: () =>
    http<{ questions: InterviewQuestion[] }>("/bots/interview/questions"),
  listBotTeams: () => http<BotTeam[]>("/bots/teams"),
  createBotTeam: (input) =>
    http<BotTeam>("/bots/teams", { method: "POST", body: JSON.stringify(input) }),
  getBotTeam: (teamId) => http<BotTeam>(`/bots/teams/${encodeURIComponent(teamId)}`),
  patchBotTeam: (teamId, patch) =>
    http<BotTeam>(`/bots/teams/${encodeURIComponent(teamId)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteBotTeam: (teamId) =>
    http(`/bots/teams/${encodeURIComponent(teamId)}`, { method: "DELETE" }),
  getBotRoster: (opts) => {
    const qs = new URLSearchParams();
    if (opts?.format) qs.set("format", opts.format);
    if (opts?.team) qs.set("team", opts.team);
    if (opts?.projectId) qs.set("project_id",opts.projectId);
    const q = qs.toString();
    return http<BotRoster>(`/bots/roster${q ? `?${q}` : ""}`);
  },
  listSquads: () => http<{ squads: SquadPreset[] }>("/bots/squads"),
  botCoverage: (input) =>
    http<CoverageReport>("/bots/coverage", {
      method: "POST",
      body: JSON.stringify({
        memberBotIds: input.memberBotIds,
        format: input.format,
      }),
    }),
};
