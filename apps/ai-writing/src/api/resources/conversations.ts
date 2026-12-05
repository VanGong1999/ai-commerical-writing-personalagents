import type { ConversationsApi } from "../contracts/conversations.ts";
import { http } from "../transport.ts";
import type { ConversationRuntime } from "../types/conversations.ts";
import type { InboxEventItem, RunStepItem } from "../types/execution.ts";
import type { BackendOverview } from "../types/settings.ts";

export const conversationsApi: ConversationsApi = {
  assistantChat: (input) =>
    http("/assistant/chat", {
      method: "POST",
      body: JSON.stringify({
        message: input.message,
        projectId: input.projectId,
        format: input.format,
        path: input.path,
      }),
    }),
  assistantContext: () => http("/assistant/context"),
  assistantLlmChat: (input) =>
    http("/assistant/llm-chat", {
      method: "POST",
      body: JSON.stringify({
        message: input.message,
        projectId: input.projectId,
        format: input.format,
        path: input.path,
      }),
    }),
  cowrite: (input) =>
    http("/assistant/cowrite", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  listConversations: (opts) => {
    const sp = new URLSearchParams();
    if (opts?.source) sp.set("source", opts.source);
    if (opts?.projectId) sp.set("projectId", opts.projectId);
    const q = sp.toString();
    return http(`/conversations${q ? `?${q}` : ""}`);
  },
  createConversation: (input) =>
    http("/conversations", {
      method: "POST",
      body: JSON.stringify({
        source: input.source,
        projectId: input.projectId,
        title: input.title,
        kind: input.kind,
        botId: input.botId,
        teamId: input.teamId,
        memberBotIds: input.memberBotIds,
        groupRules: input.groupRules,
      }),
    }),
  getConversation: (id) => http(`/conversations/${encodeURIComponent(id)}`),
  getFeishuDelivery: (cid, mid) => http(`/conversations/${encodeURIComponent(cid)}/messages/${encodeURIComponent(mid)}/feishu-delivery`),
  retryFeishuReply: (cid, mid) => http(`/conversations/${encodeURIComponent(cid)}/messages/${encodeURIComponent(mid)}/feishu-retry`, {method: "POST"}),
  listMessages: (conversationId) =>
    http(`/conversations/${encodeURIComponent(conversationId)}/messages`),
  getTimeline: (conversationId) =>
    http(`/conversations/${encodeURIComponent(conversationId)}/timeline`),
  listConversationSteps: (conversationId, opts) => {
    const qs = new URLSearchParams();
    if (opts?.afterSeq !== undefined) qs.set("after_seq", String(opts.afterSeq));
    if (opts?.afterId !== undefined) qs.set("after_id", opts.afterId);
    if (opts?.limit !== undefined) qs.set("limit", String(opts.limit));
    if (opts?.runId) qs.set("run_id", opts.runId);
    if (opts?.actor) qs.set("actor", opts.actor);
    const q = qs.toString();
    return http<{ conversationId: string; steps: RunStepItem[] }>(
      `/conversations/${encodeURIComponent(conversationId)}/steps${q ? `?${q}` : ""}`,
    );
  },
  getConversationRuntime: (conversationId) =>
    http<ConversationRuntime>(`/conversations/${encodeURIComponent(conversationId)}/runtime`),
  getBackendOverview: () => http<BackendOverview>(`/conversations/_backend/overview`),
  getConversationInbox: (conversationId, opts) => {
    const qs = new URLSearchParams();
    if (opts?.status) qs.set("status", opts.status);
    if (opts?.limit) qs.set("limit", String(opts.limit));
    const q = qs.toString();
    return http<{ conversationId: string; events: InboxEventItem[] }>(
      `/conversations/${encodeURIComponent(conversationId)}/inbox${q ? `?${q}` : ""}`,
    );
  },
  listSubscriptions: (conversationId) =>
    http(`/conversations/${encodeURIComponent(conversationId)}/subscriptions`),
  updateSubscription: (conversationId, subId, body) =>
    http(`/conversations/${encodeURIComponent(conversationId)}/subscriptions/${encodeURIComponent(subId)}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  respondConversation: (conversationId, input) =>
    http(`/conversations/${encodeURIComponent(conversationId)}/respond`, {
      method: "POST",
      body: JSON.stringify({
        approve: input.approve,
        messageId: input.messageId,
        editedArgs: input.editedArgs,
      }),
    }),
};
