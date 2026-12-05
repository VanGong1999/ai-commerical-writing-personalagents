/** skills tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { getAgent, listSkillIndex, resolveSkill, formatSkillCatalogForPrompt } from "@xiezuomanju/agent-runtime";
import { api } from "../apiClient.js";

export function createSkillsTools(toolContext) {
  return [

    {
      name: "skill_list",
      label: "List skills",
      description:
        "List project-relevant skill paths, active skill first. Pass allFormats to browse the full catalog. Use skill_read to load a body.",
      parameters: Type.Object({
        limit: Type.Optional(Type.Number()),
        allFormats: Type.Optional(Type.Boolean()),
      }),
      async execute(_toolCallId, params) {
        const entries = listSkillIndex();
        const agent = toolContext.parentAgentId && getAgent(toolContext.parentAgentId);
        const format = params.allFormats ? undefined
          : toolContext.ctx.bodyInput?.format || (toolContext.projectId && (await api.getProject(toolContext.projectId)).format);
        const text = formatSkillCatalogForPrompt(entries, params.limit ?? 60, {
          activePath: agent?.skillPath,
          format,
          fullList: true,
        });
        return { content: [{ type: "text", text }], details: { count: entries.length } };
      },
    },

    {
      name: "skill_read",
      label: "Read skill body",
      description:
        "Load full SKILL.md by relativePath or name from the skill catalog (e.g. manju/core-hook/SKILL.md). Use gate_run for gate names such as LogicAck.",
      parameters: Type.Object({
        ref: Type.Optional(
          Type.String({ description: "relativePath or skill name, e.g. manju/core-hook/SKILL.md" }),
        ),
        relativePath: Type.Optional(
          Type.String({ description: "Alias of ref for compatibility" }),
        ),
      }),
      async execute(_toolCallId, params) {
        const ref = String(params.ref || params.relativePath || "").trim();
        const resolved = resolveSkill(ref);
        if (!resolved.ok) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "skill_not_found",
                  message: resolved.message,
                  close: resolved.close.map((e) => ({
                    name: e.name,
                    relativePath: e.relativePath,
                  })),
                  retryable: true,
                  next: "用 skill_list 确认后传完整 relativePath；门禁名请用 gate_run。",
                }),
              },
            ],
            details: {},
          };
        }
        const { skill, entry } = resolved;
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                name: skill.name,
                relativePath: entry.relativePath,
                description: skill.description,
                gatesNote:
                  "下列 gates 是门禁名，不是技能；请用 gate_run({name}) 执行，不要 skill_read。",
                gates: skill.gates,
                locks: skill.locks,
                body: skill.body,
              }),
            },
          ],
          details: { relativePath: entry.relativePath },
        };
      },
    }
  ];
}
