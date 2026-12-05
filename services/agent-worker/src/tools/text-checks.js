/** text-checks tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { allPassed, checkHookPresence, checkLengthBand, codepointCount, runGateBattery } from "@xiezuomanju/agent-runtime";

export function createTextChecksTools(toolContext) {
  return [

    {
      name: "scan_banned_phrases",
      label: "Scan banned phrases",
      description: "Review contextual style signals (advisory only). Dialogue, purposeful imagery and pacing are allowed; never treat phrase hits as proof of AI authorship or a hard rejection.",
      parameters: Type.Object({
        text: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const result = await api.detectDeai(params.text);
        return {
          content: [{ type: "text", text: JSON.stringify({ ...result, passed: true, advisory: true }) }],
          details: {},
        };
      },
    },

    {
      name: "scan_length",
      label: "Scan length",
      description: "Check character length band",
      parameters: Type.Object({
        text: Type.String(),
        minChars: Type.Number(),
        maxChars: Type.Number(),
      }),
      async execute(_toolCallId, params) {
        const check = checkLengthBand(params.text || "", params.minChars, params.maxChars);
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                n: codepointCount((params.text || "").trim()),
                passed: check.result === "pass",
                check,
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "scan_hook_present",
      label: "Scan hook",
      description:
        "Heuristic end-hook presence. 判定看文末 400 字是否含钩子信号词：悬念 / 钩子 / 下集 / 突然 / 却发现 / 未完 / ？ / ?。要让检测通过，集尾卡点文案请自然包含这些信号（如疑问、反转、悬念词），不要只写陈述句。",
      parameters: Type.Object({
        text: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const check = checkHookPresence(params.text || "");
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ passed: check.result === "pass", check }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "scene_triple_validate",
      label: "Validate scene triple",
      description: "逐字段验证 goal/conflict/turn，显式外层字段优先，可在 body 中提供其余字段。",
      parameters: Type.Object({
        goal: Type.Optional(Type.String()),
        conflict: Type.Optional(Type.String()),
        turn: Type.Optional(Type.String()),
        body: Type.Optional(Type.Object({goal:Type.Optional(Type.String()),conflict:Type.Optional(Type.String()),turn:Type.Optional(Type.String())},{additionalProperties:true})),
      }),
      async execute(_toolCallId, params) {
        const body = {
          ...params.body,
          goal: params.goal ?? params.body?.goal,
          conflict: params.conflict ?? params.body?.conflict,
          turn: params.turn ?? params.body?.turn,
        };
        const checks = runGateBattery("SceneTriple", { body });
        return {
          content: [{ type: "text", text: JSON.stringify({ passed: allPassed(checks), checks }) }],
          details: {},
        };
      },
    },

    {
      name: "beat20_scaffold",
      label: "Beat20 scaffold",
      description: "Scaffold empty 20-beat slots then validate completeness",
      parameters: Type.Object({
        beats: Type.Optional(Type.Array(Type.Any())),
        fillPlaceholders: Type.Optional(Type.Boolean()),
      }),
      async execute(_toolCallId, params) {
        let beats = params.beats || [];
        if (params.fillPlaceholders !== false && beats.length < 20) {
          const next = [...beats];
          while (next.length < 20) {
            next.push({
              beat: next.length + 1,
              summary: "",
              function: "",
            });
          }
          beats = next;
        }
        const checks = runGateBattery("BeatCompleteness", { beats, expect: 20 });
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ beats, passed: allPassed(checks), checks }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "paywall_slots",
      label: "Paywall slots",
      description: "Validate paywall/cliff slots coverage for early episodes",
      parameters: Type.Object({
        slots: Type.Array(Type.Any()),
        minSlots: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const checks = runGateBattery("PaywallCoverage", {
          slots: params.slots,
          min_slots: params.minSlots ?? 3,
        });
        return {
          content: [{ type: "text", text: JSON.stringify({ passed: allPassed(checks), checks }) }],
          details: {},
        };
      },
    },

    {
      name: "regex_redline",
      label: "Regex redline",
      description: "Optional lexical risk evidence. Context determines meaning.",
      parameters: Type.Object({
        text: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const checks = runGateBattery("RedlineHard", { text: params.text });
        return {
          content: [{ type: "text", text: JSON.stringify({ ok: true, assessment: checks.some(c => c.result === "warn") ? "pending_context_review" : "no_pattern_match", checks }) }],
          details: {},
        };
      },
    },

    {
      name: "want_how_concretize",
      label: "Want-how concretize",
      description: "Validate want/how/via_what topic triple",
      parameters: Type.Object({
        want: Type.String(),
        how: Type.String(),
        via_what: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const checks = runGateBattery("PayMotive", {
          body: { want: params.want, how: params.how, via_what: params.via_what },
        });
        return {
          content: [{ type: "text", text: JSON.stringify({ passed: allPassed(checks), checks }) }],
          details: {},
        };
      },
    },

    {
      name: "trope_coverage",
      label: "Trope coverage",
      description: "可选标签统计，minHit 为参考数量",
      parameters: Type.Object({
        tropes: Type.Array(Type.String()),
        minHit: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const tropes = Array.isArray(params.tropes) ? params.tropes : [];
        const minHit = Number(params.minHit ?? 3);
        const checks = runGateBattery("EightTropeCoverage", {
          tropes,
          min_hit: minHit,
        });
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ advisory:true, passed: allPassed(checks), checks, tropes }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "location_merge_suggest",
      label: "Location merge suggest",
      description: "相似地点合并建议（去空格/统一家别墅等），返回 merged 与 suggestions",
      parameters: Type.Object({
        locations: Type.Array(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const CANON_RULES = [
          { re: /(别墅|豪宅|家里|家中|我家|你家|他家)/, canon: "家" },
          { re: /(客厅|起居室)/, canon: "客厅" },
          { re: /(卧室|睡房)/, canon: "卧室" },
          { re: /(公司|办公室|写字楼|职场)/, canon: "公司" },
          { re: /(咖啡|咖啡馆|咖啡厅)/, canon: "咖啡厅" },
          { re: /(餐厅|饭店|酒楼)/, canon: "餐厅" },
          { re: /(医院|诊所|病房)/, canon: "医院" },
          { re: /(学校|教室|校园)/, canon: "学校" },
          { re: /(宴会|宴会厅|大厅)/, canon: "宴会厅" },
          { re: /(街道|路边|马路)/, canon: "街道" },
        ];
        function normalize(raw) {
          let s = String(raw || "")
            .replace(/\s+/g, "")
            .replace(/[·•．.。，,、|/／]/g, "")
            .trim();
          for (const rule of CANON_RULES) {
            if (rule.re.test(s)) return rule.canon;
          }
          return s;
        }
        const locations = Array.isArray(params.locations) ? params.locations : [];
        const groups = new Map();
        for (const loc of locations) {
          const key = normalize(loc);
          if (!key) continue;
          if (!groups.has(key)) groups.set(key, []);
          groups.get(key).push(String(loc));
        }
        const merged = [...groups.keys()];
        const suggestions = [];
        for (const [canon, aliases] of groups.entries()) {
          const uniq = [...new Set(aliases)];
          if (uniq.length > 1 || (uniq.length === 1 && normalize(uniq[0]) !== uniq[0])) {
            suggestions.push({
              to: canon,
              from: uniq,
              reason: uniq.length > 1 ? "近义/变体合并" : "归一化命名",
            });
          }
        }
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                merged,
                suggestions,
                unique_count: merged.length,
                over_budget: merged.length > 12,
              }),
            },
          ],
          details: {},
        };
      },
    }
  ];
}
