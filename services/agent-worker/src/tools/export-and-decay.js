/** export-and-decay tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { allPassed, checkLengthDecay } from "@xiezuomanju/agent-runtime";

export function createExportAndDecayTools(toolContext) {
  return [

    {
      name: "export_doc",
      label: "Export doc",
      description: "Bundle markdown sections into a deliverable document string",
      parameters: Type.Object({
        title: Type.String(),
        sections: Type.Array(
          Type.Object({
            heading: Type.String(),
            body: Type.String(),
          }),
        ),
      }),
      async execute(_toolCallId, params) {
        const parts = [`# ${params.title}`, ""];
        for (const s of params.sections || []) {
          parts.push(`## ${s.heading}`, s.body || "", "");
        }
        return { content: [{ type: "text", text: parts.join("\n") }], details: {} };
      },
    },

    {
      name: "hook_100word_check",
      label: "100-word hook check",
      description: "lengthWithinRange 检查指定字数范围，关键词仅作提示，人工批准另行确认。",
      parameters: Type.Object({
        text: Type.String(),
        minChars: Type.Optional(Type.Number()),
        maxChars: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const text = String(params.text || "").trim();
        const minChars = params.minChars ?? 60;
        const maxChars = params.maxChars ?? 160;
        const issues = [];
        const lengthWithinRange = text.length >= minChars && text.length <= maxChars;
        if (!lengthWithinRange) {
          issues.push(`字数 ${text.length} 不在 ${minChars}-${maxChars}`);
        }
        const hasConflict = /冲突|反杀|对峙|揭穿|破产|倒计时/.test(text);
        const hasIdentity = /重生|穿越|假|隐藏|破产|继承人|系统/.test(text);
        if (!hasConflict) issues.push("未命中冲突词表，可结合情节审读");
        if (!hasIdentity) issues.push("未命中身份词表，可结合设定审读");
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                chars: text.length, minChars, maxChars, lengthWithinRange,
                ok: true,
                issues,
                gate: "Logline100Ack",
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "decay_detect",
      label: "Decay detect",
      description: "Evaluate supplied counts for review. Queue dependencies follow the saved manuscript gate at run completion.",
      parameters: Type.Object({
        lengths: Type.Array(Type.Number()),
        minChars: Type.Optional(Type.Number()),
        ratio: Type.Optional(Type.Number()),
        cancelOnFail: Type.Optional(Type.Boolean({ description: "Compatibility flag; this diagnostic does not change job state." })),
      }),
      async execute(_toolCallId, params) {
        const lengths = params.lengths || [];
        const minChars = params.minChars ?? 800;
        const ratio = params.ratio ?? 0.7;
        const gate = checkLengthDecay({ lengths, minChars, ratio });
        const warns = [];
        for (let i = 1; i < lengths.length; i++) {
          const currentDrop = i === lengths.length - 1 && gate.result === "warn";
          if (currentDrop || (lengths[i] < lengths[i - 1] * 0.85 && lengths[i] >= lengths[i - 1] * ratio)) {
            warns.push({ at: i, from: lengths[i - 1], to: currentDrop ? Math.trunc(lengths[i]) : lengths[i] });
          }
        }
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                warns,
                fails: gate.result === "fail" ? [{ message: gate.message }] : [],
                ok: allPassed([gate]),
                diagnostic: true,
                hardStop: false,
                gate,
                cancelled: [],
                ...(params.cancelOnFail ? { cancellationNote: "本次仅检查传入的字数。任务完成时以已保存正文核验依赖。" } : {}),
                message: gate.message,
              }),
            },
          ],
          details: {},
        };
      },
    }
  ];
}
