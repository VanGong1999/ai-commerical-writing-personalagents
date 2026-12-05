import type { SettingsApi } from "../contracts/settings.ts";
import { http } from "../transport.ts";
import type { TestProviderResult } from "../types/providers.ts";
import type { AppSettings, ApprovalPolicy, LlmTrafficSettings, UsageSummary } from "../types/settings.ts";
import type { ProviderConfig, UsageEvent } from "@xiezuomanju/domain";

export const settingsApi: SettingsApi = {
  getApprovalPolicy: () => http<ApprovalPolicy>("/settings/approval-policy"),
  patchApprovalPolicy: (body) => http<ApprovalPolicy>("/settings/approval-policy",{method:"PATCH",body:JSON.stringify(body)}),
  listUsage: () => http<UsageEvent[]>("/usage"),
  getUsageSummary: () => http<UsageSummary>("/usage/summary"),
  getAppSettings: () => http<AppSettings>("/settings/app"),
  patchAppSettings: (body) =>
    http<AppSettings>("/settings/app", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  getLlmTraffic: () => http<LlmTrafficSettings>("/settings/llm-traffic"),
  patchLlmTraffic: (body) =>
    http<LlmTrafficSettings>("/settings/llm-traffic", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  recalcTokenUsage: () =>
    http<{ updatedProjects: number; total: number; events: number }>(
      "/maintenance/recalc-token-usage",
      {
        method: "POST",
      },
    ),
  listProviders: () => http<ProviderConfig[]>("/settings/providers"),
  saveProvider: (input) =>
    http<ProviderConfig>("/settings/providers", {
      method: "POST",
      body: JSON.stringify({
        id: input.id,
        name: input.name,
        baseUrl: input.baseUrl,
        apiKey: input.apiKey,
        models: input.models,
        selectedModel: input.selectedModel,
        enabled: input.enabled,
        isDefault: input.isDefault,
        pricing: input.pricing,
      }),
    }),
  deleteProvider: (id) =>
    http<{ status: string }>(`/settings/providers/${id}`, { method: "DELETE" }),
  setDefaultProvider: (id) =>
    http<ProviderConfig>(`/settings/providers/${id}/default`, { method: "PATCH" }),
  testProvider: (input) =>
    http<TestProviderResult>("/settings/providers/test", {
      method: "POST",
      body: JSON.stringify(input),
    }),
};
