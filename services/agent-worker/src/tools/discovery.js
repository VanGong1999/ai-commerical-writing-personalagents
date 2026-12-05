/** discovery tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { searchCatalog } from "../toolCatalog.js";
import { closestToolNames, lookupTool, normalizeToolName } from "../toolNames.js";
import { toProviderSchema, validateArgs } from '../toolSchema.js';

export function createDiscoveryTools(toolContext) {
  return [

    {
      name: "tool_search",
      label: "Search writing tools",
      description:
        "Search tools by keyword (Chinese or English). Hits are loaded into the next turn's tools list with full schemas — call them directly by name (no tool_invoke).",
      parameters: Type.Object({
        query: Type.String(),
        limit: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const limit = Math.min(20, Math.max(1, Number(params.limit) || 8));
        const searchable = toolContext.ctx._searchableSet || null;
        const scored = searchCatalog(params.query, { limit, searchable });
        // 附上真实 description（来自工具实现）
        const enriched = scored.map((s) => {
          const hit = lookupTool(toolContext.ctx._toolIndex, s.name);
          return {
            name: s.name,
            category: s.category,
            keywords: s.keywords,
            description: hit?.description || "",
            score: s.score,
          };
        });
        const load = enriched.slice(0, 5).map((t) => t.name);
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                query: params.query,
                tools: enriched,
                load,
                hint: enriched.length ? "命中的工具可按权限加载到下一轮 functions。请直接按函数名调用。"
                  : "当前岗位没有匹配的可调用工具。请核对任务要求和已有交付，不要连续换同义词搜索或编造工具名。",
              }),
            },
          ],
          details: { count: enriched.length, load },
        };
      },
    },

    {
      name: "tool_schema_get",
      label: "Get tool schema (compat)",
      description:
        "Compat only: return parameter schema. Prefer tool_search then call the tool directly.",
      parameters: Type.Object({
        name: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const hit = lookupTool(toolContext.ctx._toolIndex, params.name);
        if (!hit) {
          const close = closestToolNames(toolContext.ctx._toolNames || [], params.name, 3);
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "tool_not_found",
                  message: `找不到工具 ${params.name}。${
                    close.length ? `最接近：${close.join(" / ")}。` : ""
                  }下一步：tool_search 换关键词。`,
                }),
              },
            ],
            details: {},
          };
        }
        const parameters = toProviderSchema(hit.parameters);
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                name: hit.name,
                description: hit.description,
                parameters,
                hint: "直接调用该函数名即可；下一轮会注入完整 schema。",
              }),
            },
          ],
          details: { load: [hit.name] },
        };
      },
    },

    {
      name: "tool_invoke",
      label: "Invoke discovered tool (compat)",
      description:
        "Compat only: execute a tool by name. Prefer calling the tool directly after tool_search.",
      parameters: toolContext.invokeToolParameters,
      async execute(toolCallId, params) {
        const outer = validateArgs(params,toolContext.invokeToolParameters);
        if (!outer.ok) return {content:[{type:'text',text:JSON.stringify(outer.error)}],details:{}};
        params = outer.args;
        const rawName = String(params.name || "");
        const name = normalizeToolName(rawName);
        const callable = toolContext.ctx._callableSet || toolContext.ctx._invokeAllowSet;
        if (callable && !callable.has(name) && !callable.has(normalizeToolName(rawName))) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "tool_not_allowed",
                  message: `工具 ${name} 不可用。下一步：tool_search 找允许的工具，或换 Agent。`,
                  retryable: false,
                }),
              },
            ],
            details: {},
          };
        }
        // 优先走安全门包装后的执行器
        const gated =
          lookupTool(toolContext.ctx._gatedToolIndex, name) || lookupTool(toolContext.ctx._toolIndex, name);
        if (!gated?.execute) {
          const close = closestToolNames(toolContext.ctx._toolNames || [], name, 3);
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "tool_not_found",
                  message: `无执行器：${name}。${
                    close.length ? `最接近：${close.join(" / ")}。` : ""
                  }请经 tool_search 确认正确名字后再调用。`,
                }),
              },
            ],
            details: {},
          };
        }
        const validated = validateArgs(params.args || {},gated.parameters);
        if (!validated.ok) return {content:[{type:'text',text:JSON.stringify(validated.error)}],details:{}};
        return gated.execute(toolCallId, validated.args);
      },
    }
  ];
}
