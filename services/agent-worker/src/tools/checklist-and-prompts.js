/** checklist-and-prompts tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { getAgent } from "@xiezuomanju/agent-runtime";
import { artifactWriteResult, buildArtifactPayload, reportWriteResult } from '../writingToolSupport.js';

export function createChecklistAndPromptsTools(toolContext) {
  return [

    {
      name: "checklist_open",
      label: "Open checklist",
      description: toolContext.proactive ? "保存 1–5 条待用户批准的任务提案。提交成功后运行 HumanConfirm 门禁。"
        : "Persist a checklist as qc_report artifact",
      parameters: Type.Object({
        title: toolContext.proactive ? Type.String({pattern:"\\S"}) : Type.String(),
        items: toolContext.proactive ? Type.Array(Type.Object({
          message: Type.String({pattern:"\\S", description:"说明项目缺口和批准后要执行的任务。"}),
          agentId: Type.String({pattern:"\\S", description:"可执行该任务的已注册 Agent ID。"}),
          needsApproval: Type.Literal(true, {description:"JSON 布尔值 true。"}),
          priority: Type.Union([Type.Literal("P0"), Type.Literal("P1"), Type.Literal("P2")]),
          done: Type.Optional(Type.Literal(false, {description:"待办状态，可省略。填写时使用 JSON 布尔值 false。"})),
        }), {minItems:1, maxItems:5}) : Type.Array(Type.Any()),
      }),
      async execute(_toolCallId, params) {
        const invalid = params.items.findIndex(it => it && typeof it === "object" && Object.hasOwn(it, "done") && typeof it.done !== "boolean");
        if (invalid >= 0) {
          return {content:[{type:"text",text:JSON.stringify({ok:false,error:"invalid_checklist",message:`items.${invalid}.done: expected boolean`})}],details:{ok:false}};
        }
        if (toolContext.proactive) {
          const report = await api.saveProposalChecklist(toolContext.projectId, toolContext.runId, {title:params.title, items:params.items});
          return reportWriteResult(report, report, toolContext.runId, `agent:${toolContext.runId}`);
        }
        const art = await api.createArtifact(
          toolContext.projectId,
          buildArtifactPayload({
            runId: toolContext.runId,
            type: "qc_report",
            title: params.title,
            bodyMarkdown: (params.items || [])
              .map((it, i) => `- [${it?.done === true ? "x" : " "}] ${it?.text || it?.title || (typeof it === "string" ? it : JSON.stringify(it))}`)
              .join("\n"),
            bodyJson: { items: params.items },
            status: "draft",
          }),
        );
        return artifactWriteResult(art);
      },
    },

    {
      name: "prompt_render",
      label: "Render prompt",
      description: "Load one current-agent prompt. Omit promptId for the active template; pack IDs resolve to this agent's template. Unknown IDs return a compact index, never all bodies.",
      parameters: Type.Object({promptId:Type.Optional(Type.String())}),
      async execute(_toolCallId, params) {
        const prompts = await toolContext.loadPrompts();
        const agent = toolContext.parentAgentId ? getAgent(toolContext.parentAgentId) : undefined;
        const activePath = agent?.skillPath?.replace(/^skills\//, "").replace(/\/SKILL\.md$/, "");
        const active = activePath ? prompts.find(p => (p.variables || []).some(v => v.key === "_skillPath" && String(v.defaultValue || "").replace(/^skills\//, "").replace(/\/SKILL\.md$/, "") === activePath)) : undefined;
        const requested = params.promptId;
        const packFormat = requested?.startsWith("pack.") ? requested.split(".")[1] : null;
        const hit = requested && !packFormat ? prompts.find(p => p.id === requested)
          : active && (!packFormat || active.format?.includes(packFormat)) ? active : null;
        const formats = !toolContext.promptAuthor && !hit && agent?.format?.includes("*") ? [(await api.getProject(toolContext.projectId)).format] : agent?.format;
        const compact = prompts.filter(p => toolContext.promptAuthor || !agent || p.format?.includes("*") || p.format?.some(f => formats?.includes(f)))
          .map(p => ({id:p.id,name:p.name,format:p.format,stage:p.stage}));
        const out = hit || {count:compact.length,prompts:compact,...(requested ? {error:"prompt_not_found",message:"请选择列表中的具体 promptId；不会加载无关模板全文"} : {})};
        return {content:[{type:"text",text:JSON.stringify(out)}],details:{}};
      },
    }
  ];
}
