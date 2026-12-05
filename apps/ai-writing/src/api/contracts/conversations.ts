import type { AssistantChatResult, Conversation, ConversationMessage, ConversationRuntime, CowriteResult, FeishuReplyPart } from "../types/conversations.ts";
import type { InboxEventItem, RunStepItem, ThreadSubItem } from "../types/execution.ts";
import type { ActivityItem } from "../types/projects.ts";
import type { BackendOverview } from "../types/settings.ts";

export type ConversationsApi = {
  assistantChat: (input: {
    message: string;
    projectId?: string;
    format?: string;
    path?: string;
  }) => Promise<AssistantChatResult>;
  assistantContext: () => Promise<{
    projects: Array<{ id: string; title: string; format: string; stage: string }>;
    scheduledTasks: Array<Record<string, unknown>>;
    crawlerSources: Array<Record<string, unknown>>;
    recentActivity: ActivityItem[];
  }>;
  assistantLlmChat: (input: {
    message: string;
    projectId?: string;
    format?: string;
    path?: string;
  }) => Promise<AssistantChatResult>;
  cowrite: (input: {
    text: string;
    mode: "continue" | "polish" | "deai" | "expand";
    instruction?: string;
    projectId?: string;
  }) => Promise<CowriteResult>;
  listConversations: (opts?: { source?: string; projectId?: string }) => Promise<Conversation[]>;
  createConversation: (input: {
    source?: string;
    projectId?: string;
    title?: string;
    kind?: "dm" | "group" | "routine" | "bot_dm";
    botId?: string | null;
    teamId?: string | null;
    memberBotIds?: string[];
    groupRules?: Record<string, unknown>;
  }) => Promise<Conversation>;
  getConversation: (id: string) => Promise<Conversation>;
  getFeishuDelivery: (conversationId: string, messageId: string) => Promise<{parts: FeishuReplyPart[]}>;
  retryFeishuReply: (conversationId: string, messageId: string) => Promise<{ok: boolean}>;
  listMessages: (conversationId: string) => Promise<ConversationMessage[]>;
  getTimeline: (conversationId: string) => Promise<{
    conversationId: string;
    projectId?: string | null;
    events: Array<Record<string, unknown>>;
  }>;
  listConversationSteps: (
    conversationId: string,
    opts?: { afterSeq?: number; afterId?: string; limit?: number; runId?: string; actor?: string },
  ) => Promise<{
    conversationId: string;
    steps: RunStepItem[];
  }>;
  getConversationRuntime: (conversationId: string) => Promise<ConversationRuntime>;
  getBackendOverview: () => Promise<BackendOverview>;
  getConversationInbox: (
    conversationId: string,
    opts?: { status?: string; limit?: number },
  ) => Promise<{ conversationId: string; events: InboxEventItem[] }>;
  listSubscriptions: (conversationId: string) => Promise<{
    conversationId: string;
    subscriptions: ThreadSubItem[];
  }>;
  updateSubscription: (
    conversationId: string,
    subId: string,
    body: { mode?: string; release?: boolean },
  ) => Promise<ThreadSubItem>;
  respondConversation: (
    conversationId: string,
    input: { approve: boolean; messageId?: string; editedArgs?: Record<string, unknown> },
  ) => Promise<Record<string, unknown>>;
};
