/** editorial-checks tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { getCatalogEntry } from "../toolCatalog.js";
import { Type } from "@sinclair/typebox";
import { speakAloud } from '../writingToolSupport.js';

export function createEditorialChecksTools(toolContext) {
  return [

    {
      name: "cool_stack_score",
      label: "Cool stack score",
      description: getCatalogEntry("cool_stack_score").description,
      parameters: Type.Object({
        beats: Type.Array(Type.String({ description: "节拍原文，保持现有措辞。" })),
        window: Type.Optional(Type.Integer({
          minimum: 1,
          maximum: Number.MAX_SAFE_INTEGER,
          default: 5,
          description: "触发词面堆叠提示所需的最少节拍数。命中数与密度不受此值影响。",
        })),
      }),
      async execute(_toolCallId, params) {
        const { beats, window = 5 } = params ?? {};
        if (!Array.isArray(beats) || !beats.every((beat) => typeof beat === "string")) {
          return {
            content: [{ type: "text", text: JSON.stringify({
              error: { code: "invalid_beats", message: "beats 必须是节拍原文的字符串数组。" },
            }) }],
            details: {},
          };
        }
        if (!Number.isSafeInteger(window) || window < 1) {
          return {
            content: [{ type: "text", text: JSON.stringify({
              error: { code: "invalid_window", message: "window 必须是 1 到 9007199254740991 之间的整数。" },
            }) }],
            details: {},
          };
        }
        const signalCounts = new Map(
          ["打脸", "反杀", "装逼", "碾压", "揭穿", "逆袭", "爽"].map((signal) => [signal, 0]),
        );
        let hits = 0;
        for (const beat of beats) {
          const matched = [...signalCounts.keys()].filter((signal) => beat.includes(signal));
          if (matched.length > 0) hits += 1;
          for (const signal of matched) signalCounts.set(signal, signalCounts.get(signal) + 1);
        }
        const density = beats.length ? hits / beats.length : 0;
        const stacked = density > 0.55 && beats.length >= window;
        const matchedSignals = [...signalCounts]
          .filter(([, count]) => count > 0)
          .map(([signal, beatCount]) => ({ signal, beatCount }));
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                status: beats.some((beat) => beat.trim()) ? "ok" : "empty_input",
                measurement: "keyword_heuristic",
                advisory: true,
                semanticAssessment: "unknown",
                beatCount: beats.length,
                window,
                hits,
                density: Number(density.toFixed(2)),
                stacked,
                warn: stacked ? "关键词命中较密集，可结合节拍原文检查节奏。" : null,
                matchedSignals,
                limitations: "每个节拍最多计一次命中，匹配仅基于词面。零命中时实际爽点仍未知，命中也不能证明叙事回报、质量或市场表现。window 仅影响堆叠提示的最少节拍数。",
                nextAction: {
                  code: "review_story_and_deliver",
                  rescoreRequiresNewStoryEvidence: true,
                  message: "根据困境、反转与观众回报做判断，继续岗位交付。不要为分数改写措辞或虚构回报。仅调整 window 不构成新情节证据。",
                },
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "option_enumerate",
      label: "Option enumerate",
      description: "Enumerate N labeled options for human/AI choice",
      parameters: Type.Object({
        topic: Type.String(),
        options: Type.Array(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const opts = (params.options || []).map((o, i) => ({ id: i + 1, text: o }));
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ topic: params.topic, options: opts, pickHint: "选 1 条深化" }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "speak_aloud_lint",
      label: "Speak aloud lint",
      description: "可选朗读建议：列出句长和逗号线索。",
      parameters: Type.Object({
        lines: Type.Array(Type.String()),
        maxChars: Type.Optional(Type.Number()),
      }),
      execute: speakAloud,
    },

    {
      name: "ab_pingpong_detect",
      label: "AB pingpong detect",
      description: "统计对白轮次中的 A-B-A 交替模式，仅凭交替率无法判断剧情信息增量。",
      parameters: Type.Object({
        speakers: Type.Array(Type.String(), { description: "按对白轮次传稳定的说话人标识，每轮一项，如 [甲,乙,甲,乙]。同一角色重复使用同一标识，只传角色名或 ID，省略台词正文。" }),
      }),
      async execute(_toolCallId, params) {
        const sp = params.speakers || [];
        let pingpong = 0;
        for (let i = 2; i < sp.length; i++) {
          if (sp[i] === sp[i - 2] && sp[i] !== sp[i - 1]) pingpong += 1;
        }
        const ratio = sp.length > 2 ? pingpong / (sp.length - 2) : 0;
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                pingpong,
                ratio: Number(ratio.toFixed(2)),
                warn: ratio >= 0.7 ? "说话人交替率高；请结合台词内容评估信息增量" : null,
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "suspense_budget_check",
      label: "Suspense budget check",
      description: "withinBudget 比较开放伏笔数与预算，超出时可结合回收计划复核。",
      parameters: Type.Object({
        openHooks: Type.Array(Type.String()),
        payoffs: Type.Optional(Type.Array(Type.String())),
        maxOpen: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const open = params.openHooks || [];
        const payoffs = params.payoffs || [];
        const maxOpen = params.maxOpen ?? 3;
        const withinBudget = open.length <= maxOpen;
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                open: open.length,
                payoffs: payoffs.length,
                maxOpen,
                ok: true,
                withinBudget,
                message: withinBudget ? "悬念预算可接受" : `未收钩过多（${open.length}>${maxOpen}）`,
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "speak_aloud_hint",
      label: "Speak aloud hint",
      description: "可选朗读建议：列出句长和逗号线索。",
      parameters: Type.Object({
        lines: Type.Array(Type.String()),
        maxChars: Type.Optional(Type.Number()),
      }),
      execute: speakAloud,
    },

    {
      name: "ner_realworld",
      label: "Real-world NER scan",
      description: "hits 列出词表命中，是否涉及真实对象需结合语境复核。",
      parameters: Type.Object({
        text: Type.String(),
        extraTerms: Type.Optional(Type.Array(Type.String())),
      }),
      async execute(_toolCallId, params) {
        const text = String(params.text || "");
        const base = [
          "习近平",
          "共产党",
          "腾讯",
          "阿里巴巴",
          "字节跳动",
          "华为",
          "苹果公司",
          "特朗普",
          "拜登",
          ...(params.extraTerms || []),
        ];
        const hits = [...new Set(base.filter((t) => t && text.includes(t)))];
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                hits,
                ok: true,
                assessment: hits.length ? "pending_context_review" : "no_term_match",
                message: hits.length ? "命中专名词表，可结合引用语境复核" : "未命中常见专名表",
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "duration_risk_flag",
      label: "Duration risk flag",
      description: "flags 提示动作词或长度风险，实际时长未知。",
      parameters: Type.Object({
        beats: Type.Array(Type.String()),
        maxSeconds: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const maxSeconds = params.maxSeconds ?? 3;
        const hot = ["爆炸", "群架", "车祸", "追杀", "坠楼", "枪战"];
        const flags = [];
        for (const [i, b] of (params.beats || []).entries()) {
          const t = String(b || "");
          if (hot.some((h) => t.includes(h)) || t.length > 80) {
            flags.push({ at: i, risk: `可能超 ${maxSeconds}s 镜头`, beat: t.slice(0, 40) });
          }
        }
        return {
          content: [{ type: "text", text: JSON.stringify({ flags, maxSeconds, ok: true, durationAssessment: "unknown" }) }],
          details: {},
        };
      },
    },

    {
      name: "spec_pitch_validate",
      label: "Spec pitch validate",
      description: "meetsSpec 检查导语是否填写、小传及大纲数量，另列建议字数；提交依实际合同。",
      parameters: Type.Object({
        logline: Type.Optional(Type.String()),
        bioCount: Type.Optional(Type.Number()),
        outlineCount: Type.Optional(Type.Number()),
        manuscriptCount: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const issues = [];
        const logline = String(params.logline || "").trim();
        if (!logline) issues.push("缺导语");
        const warnings = logline && (logline.length < 20 || logline.length > 120) ? ["导语建议 20–120 字"] : [];
        if ((params.bioCount ?? 0) < 4) issues.push("人物小传 < 4");
        if ((params.outlineCount ?? 0) < 10) issues.push("分集大纲 < 10");
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ ok: true, meetsSpec: issues.length === 0, requiredIssues: issues, warnings, issues: [...issues, ...warnings], hint: "提交仍需独立检查 PitchFourPack" }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "lapi_checklist",
      label: "LAPI checklist",
      description: "Male/female pull-apart six-dimension checklist template",
      parameters: Type.Object({
        path: Type.String(),
        filled: Type.Optional(Type.Object({})),
      }),
      async execute(_toolCallId, params) {
        const path = String(params.path || "");
        const dims =
          path.includes("女") || path.toLowerCase().includes("f")
            ? ["人设共情", "虐点密度", "拉扯节奏", "付费点", "道德审判", "结局兑现"]
            : ["金手指限制", "打脸密度", "升级循环", "对手强度", "世界观规则", "开篇钩"];
        const filled = params.filled || {};
        const rows = dims.map((d) => ({
          dim: d,
          ok: Boolean(filled[d] || filled[d.replace(/\s/g, "")]),
          note: filled[d] || "",
        }));
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                path,
                rows,
                ok: rows.every((r) => r.ok),
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "voice_diversity_score",
      label: "Voice diversity score",
      description: "maxOverlap 测量样本字面重叠，可结合台词语境复核。",
      parameters: Type.Object({
        bySpeaker: Type.Object({}, {additionalProperties:Type.Union([Type.String(),Type.Array(Type.String())]),description:"每个角色名映射到台词字符串或字符串数组"}),
      }),
      async execute(_toolCallId, params) {
        const by = params.bySpeaker || {};
        const grams = (text) => {
          const t = (Array.isArray(text) ? text.join(" ") : text).replace(/\s/g, "");
          const set = new Set();
          for (let i = 0; i < t.length - 1; i++) set.add(t.slice(i, i + 2));
          return set;
        };
        const entries = Object.entries(by);
        for (const [speaker, lines] of entries) {
          if (typeof lines !== "string" && !(Array.isArray(lines) && lines.every(line => typeof line === "string"))) {
            return {content:[{type:"text",text:JSON.stringify({ok:false, isError:true, error:"bySpeaker."+speaker+" 必须为台词字符串或字符串数组"})}],details:{}};
          }
        }
        let maxOverlap = 0;
        for (let i = 0; i < entries.length; i++) {
          for (let j = i + 1; j < entries.length; j++) {
            const a = grams(entries[i][1]);
            const b = grams(entries[j][1]);
            if (!a.size || !b.size) continue;
            let hit = 0;
            for (const g of a) if (b.has(g)) hit += 1;
            maxOverlap = Math.max(maxOverlap, hit / Math.min(a.size, b.size));
          }
        }
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                maxOverlap: Number(maxOverlap.toFixed(2)),
                warn: maxOverlap >= 0.45 ? "样本存在字面重叠，请结合上下文审读" : null,
                coverage: "只测所给台词样本的相邻双字重叠，不能据此判断人设质量",
                ok: true,
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "info_asymmetry_tag",
      label: "Info asymmetry tag",
      description: "Tag audience vs character knowledge advantage",
      parameters: Type.Object({
        beats: Type.Array(
          Type.Object({
            text: Type.String(),
            audienceKnows: Type.Optional(Type.Boolean()),
            characterKnows: Type.Optional(Type.Boolean()),
          }),
        ),
      }),
      async execute(_toolCallId, params) {
        const tags = (params.beats || []).map((b, i) => {
          const a = b.audienceKnows !== false;
          const c = Boolean(b.characterKnows);
          let tag = "对称";
          if (a && !c) tag = "观众>";
          else if (!a && c) tag = "角色>";
          return { at: i, tag, text: String(b.text || "").slice(0, 40) };
        });
        return {
          content: [{ type: "text", text: JSON.stringify({ tags }) }],
          details: {},
        };
      },
    },

    {
      name: "prompt_4part_build",
      label: "Prompt 4-part build",
      description: "Assemble role/task/constraints/format prompt block",
      parameters: Type.Object({
        role: Type.String(),
        task: Type.String(),
        constraints: Type.Optional(Type.Array(Type.String())),
        format: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const cons = (params.constraints || []).map((c) => `- ${c}`).join("\n");
        const md = [
          `## 角色\n${params.role}`,
          `## 任务\n${params.task}`,
          `## 约束\n${cons || "- （无）"}`,
          `## 输出格式\n${params.format || "结构化中文"}`,
        ].join("\n\n");
        return { content: [{ type: "text", text: md }], details: {} };
      },
    },

    {
      name: "line_split_attitude_info_subtext",
      label: "Dialogue triple split",
      description: "用分隔符拆已标注的三层台词，未标注文本需结合上下文推断。",
      parameters: Type.Object({
        line: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const line = String(params.line || "").trim();
        const parts = line.split(/[—–\-｜|]/).map((s) => s.trim()).filter(Boolean);
        const result = {
          attitude: parts[0] || line.slice(0, Math.min(12, line.length)),
          info: parts[1] || line,
          subtext: parts[2] || "（待补潜台词）",
          raw: line,
        };
        return { content: [{ type: "text", text: JSON.stringify(result) }], details: {} };
      },
    },

    {
      name: "one_plus_one_suggest",
      label: "One-plus-one suggest",
      description: "pairs 给出伏笔配对，meetsExerciseTarget 仅表示是否达到练习目标。",
      parameters: Type.Object({
        openHooks: Type.Array(Type.String()),
        payoffs: Type.Optional(Type.Array(Type.String())),
      }),
      async execute(_toolCallId, params) {
        const open = params.openHooks || [];
        const payoffs = params.payoffs || [];
        const pairs = open.map((h, i) => ({
          hook: h,
          payoff: payoffs[i] || "（待设计收钩）",
          status: payoffs[i] ? "paired" : "open",
        }));
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                pairs,
                ok: true,
                meetsExerciseTarget: open.length >= 2 && pairs.filter((p) => p.status === "paired").length >= 1,
                hint: "悬念一加一：可选练习目标是保留两个未收钩并设计对应收束",
              }),
            },
          ],
          details: {},
        };
      },
    }
  ];
}
