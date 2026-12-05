/** prompt-and-usage tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";

export function createPromptAndUsageTools(toolContext) {
  return [

    {
      name: "prompt_validate_lock",
      label: "Validate prompt lock",
      description: "Validate canonical prompt by promptId; do not transcribe locked text. Optional lockedSystem tests an explicit edited version against the saved hash.",
      parameters: Type.Object({
        promptId: toolContext.promptAuthor ? Type.String({description:"当前项目中已保存的模板 ID"}) : Type.Optional(Type.String()),
        lockedSystem: Type.Optional(Type.String()),
        lockedHash: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const check = await toolContext.validatePrompt(params);
        toolContext.promptLockBlocked = check.result === "fail";
        toolContext.rememberGateEvidence([check], "PromptLock");
        return {content:[{type:"text",text:JSON.stringify(check)}],details:{},...(toolContext.promptLockBlocked ? {isError:true} : {})};
      },
    },

    {
      name: "usage_log",
      label: "Log usage",
      description: "Record token usage note",
      parameters: Type.Object({
        promptTokens: Type.Number(),
        completionTokens: Type.Number(),
        model: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        toolContext.publish({ type: "usage", ...params });
        return { content: [{ type: "text", text: "ok" }], details: {} };
      },
    },

    {
      name: "web_search",
      label: "Web search",
      description: "Search current public web sources. Required for current/latest trends; preserve links, fetchedAt, enabled/error status. Never invent results when unavailable.",
      parameters: Type.Object({
        query: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const res = await api.webSearch(params.query);
        const web = res.web || { enabled: false, source: "error", results: [],
          summary: "联网接口未返回搜索结果，当前来源未核验。" };
        return { content: [{ type: "text", text: JSON.stringify(web) }], details: {} };
      },
    }
  ];
}
