/** API response and input DTOs; no transport or view dependencies. */
import type { ActiveRunItem, ThreadSubItem, TimerItem, WatchdogAlertItem } from "./execution.ts";
import type { ContextRef } from "./references.ts";


export type AssistantAction = {
  type: string;
  label: string;
  to?: string;
  agentId?: string;
  projectId?: string;
  taskId?: string;
  sourceId?: string;
  payload?: Record<string, unknown>;
};

export type AssistantChatResult = {
  reply: string;
  actions: AssistantAction[];
  toolResults: Array<Record<string, unknown>>;
  runId?: string | null;
};

export type CowriteResult = {
  result: string;
  hint: string;
};

export type Conversation = {
  id: string;
  source: string;
  userId: string;
  projectId?: string | null;
  title: string;
  kind?: "dm" | "group" | "routine" | "bot_dm" | string;
  botId?: string | null;
  teamId?: string | null;
  memberBotIds?: string[];
  groupRules?: Record<string, unknown>;
  createdAt: string;
  updatedAt: string;
};

export type FeishuReplyPart = { position: number; status: string; attempts: number; retries: number; receipt?: string; detail?: string };

export type ConversationMessage = {
  id: string;
  conversationId: string;
  role: "user" | "assistant" | "tool" | "system";
  content: string;
  toolCalls: Array<Record<string, unknown>>;
  actions: Array<Record<string, unknown>>;
  confirm?: boolean;
  runId?: string | null;
  botId?: string | null;
  mentions?: string[];
  evidence?: Array<Record<string, unknown>>;
  contextRefs?: ContextRef[];
  createdAt: string;
};

export type ConversationEvent = {
  event: string;
  reply?: string;
  tool?: string;
  args?: Record<string, unknown>;
  detail?: Record<string, unknown>;
  messageId?: string;
  message?: string;
  [key: string]: unknown;
};

export type ConversationRuntime = {
  conversationId: string;
  state: "idle" | "thinking" | "waiting_confirm" | string;
  pending: number;
  processing: number;
  activeRuns: ActiveRunItem[];
  subscriptions: ThreadSubItem[];
  timers: TimerItem[];
  specDrafts: Array<Record<string, unknown>>;
  alerts: WatchdogAlertItem[];
  waitingConfirm?: boolean;
};
