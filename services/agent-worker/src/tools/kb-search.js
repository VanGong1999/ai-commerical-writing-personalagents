/** kb-search tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { searchKb, KB_SOURCE_SCOPES } from "../kbRetrieval.js";
import { api } from "../apiClient.js";
import { searchKnowledgeLocal } from '../writingToolSupport.js';

export function createKbSearchTools(toolContext) {
  return [

    {
      name: "kb_search",
      label: "KB search",
      description: toolContext.knowledge ? "查找授权文档中的原文。命中返回 docId、snippet 和片段起点 offset，可从片段复制引文。"
        : "Search references. sourceScope: methodology (legacy default), documents (uploaded manuscripts), tropes, all. Returns compact snippets and source positions; use kb_read to page source text. Distinct from project memory_search.",
      parameters: Type.Object({
        query: Type.String(),
        sourceScope: Type.Optional(Type.Union(KB_SOURCE_SCOPES.map((s) => Type.Literal(s)))),
        category: Type.Optional(Type.String()),
        limit: Type.Optional(Type.Number({ minimum: 1, maximum: 40 })),
        mode: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const res = toolContext.knowledge ? await api.knowledgeSearch(toolContext.runId,toolContext.ctx.jobId,params.query,params.limit ?? 8,toolContext.knowledge.version) : await searchKb(api, params.query, params, searchKnowledgeLocal);
        return { content: [{ type: "text", text: JSON.stringify(res) }], details: {} };
      },
    }
  ];
}
