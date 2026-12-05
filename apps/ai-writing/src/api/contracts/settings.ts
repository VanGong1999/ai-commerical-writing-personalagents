import type { SaveProviderInput, TestProviderInput, TestProviderResult } from "../types/providers.ts";
import type { AppSettings, ApprovalPolicy, LlmTrafficSettings, UsageSummary } from "../types/settings.ts";
import type { ProviderConfig, UsageEvent } from "@xiezuomanju/domain";

export type SettingsApi = {
  getApprovalPolicy: () => Promise<ApprovalPolicy>;
  patchApprovalPolicy: (body: Pick<ApprovalPolicy,"mode"|"timeoutMinutes">) => Promise<ApprovalPolicy>;
  listUsage: () => Promise<UsageEvent[]>;
  getUsageSummary: () => Promise<UsageSummary>;
  getAppSettings: () => Promise<AppSettings>;
  patchAppSettings: (body: {
    usageBudgetMonthly?: number | null;
    featureToggles?: Record<string, boolean>;
  }) => Promise<AppSettings>;
  getLlmTraffic: () => Promise<LlmTrafficSettings>;
  patchLlmTraffic: (body: {
    workerConcurrencyCap?: number;
    adaptiveEnabled?: boolean;
    failoverEnabled?: boolean;
    fleetDefaultConcurrency?: number;
    paDeferWhenBusy?: boolean;
  }) => Promise<LlmTrafficSettings>;
  recalcTokenUsage: () => Promise<{ updatedProjects: number; total: number; events: number }>;
  listProviders: () => Promise<ProviderConfig[]>;
  saveProvider: (input: SaveProviderInput) => Promise<ProviderConfig>;
  deleteProvider: (id: string) => Promise<{ status: string }>;
  setDefaultProvider: (id: string) => Promise<ProviderConfig>;
  testProvider: (input: TestProviderInput) => Promise<TestProviderResult>;
};
