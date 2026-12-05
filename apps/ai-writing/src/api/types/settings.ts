/** API response and input DTOs; no transport or view dependencies. */
import type { ActiveRunItem, ThreadSubItem, TimerItem, WatchdogAlertItem } from "./execution.ts";


export type BackendOverview = {
  stuckMinutes: number;
  activeRuns: ActiveRunItem[];
  subscriptions: ThreadSubItem[];
  timers: TimerItem[];
  alerts: WatchdogAlertItem[];
  inflightEvents: Array<{
    id: string;
    source: string;
    status: string;
    conversationId?: string | null;
    conversationTitle?: string | null;
    createdAt: string;
    waitMs?: number | null;
  }>;
};

export type DashboardSummary = {
  totals: {
    projects: number;
    active: number;
    flowDone: number;
    packageDone: number;
    wordCount: number;
    manuscripts: number;
    adopted: number;
    adoptionRate: number;
    tokenUsed: number;
  };
  byFormat: Array<{
    format: string;
    label: string;
    projects: number;
    flowDone: number;
    packageDone: number;
    wordCount: number;
    manuscripts: number;
    adopted: number;
  }>;
  byStatus: Array<{ status: string; count: number }>;
  usageTrend: Array<{ day: string; tokens: number }>;
};

export type UsageSummary = {
  used: number;
  costEst?: number;
  budget: number | null;
  remaining: number | null;
  over: boolean;
  byModel: Array<{ model: string; tokens: number }>;
  byBot?: Array<{ botId: string; name: string; tokens: number }>;
  byAgent?: Array<{ agentId: string; tokens: number }>;
  byRoutine?: Array<{
    id: string;
    name: string;
    botId?: string | null;
    runCount?: number;
    lastCostTokens?: number;
    enabled?: boolean;
  }>;
};

export type AppSettings = {
  usageBudgetMonthly: number | null;
  featureToggles?: Record<string, boolean>;
};

export type ApprovalPolicy = {
  mode: "manual" | "veto" | "timeout";
  timeoutMinutes: number;
  grantId: string | null;
};

export type LlmTrafficSettings = {
  cap: number;
  effective: number;
  inflight: number;
  throttleUntil?: number | null;
  throttled: boolean;
  adaptiveEnabled: boolean;
  failoverEnabled: boolean;
  fleetDefaultConcurrency: number;
  paDeferWhenBusy: boolean;
  successStreak: number;
  cooldowns?: Record<string, number>;
};
