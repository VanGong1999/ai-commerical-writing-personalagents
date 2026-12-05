/** scene-design tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { allPassed, runGateBattery } from "@xiezuomanju/agent-runtime";

export function createSceneDesignTools(toolContext) {
  return [

    {
      name: "clip_candidate_extract",
      label: "Clip candidates",
      description: "Extract short clip-worthy moments from scene text",
      parameters: Type.Object({
        text: Type.String(),
        limit: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const text = String(params.text || "");
        const limit = Number(params.limit ?? 5);
        const sentences = text
          .split(/[。！？\n]/)
          .map((s) => s.trim())
          .filter((s) => s.length >= 8);
        const verbs = /(打|撕|摔|跪|扇|冲|砸|跪|甩|爆|反杀|掉马|揭穿|跪下|扇耳光)/;
        const scored = sentences
          .map((s) => ({
            text: s,
            score: (verbs.test(s) ? 3 : 0) + Math.min(2, Math.floor(s.length / 40)),
          }))
          .filter((x) => x.score > 0)
          .sort((a, b) => b.score - a.score)
          .slice(0, limit);
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                clip_candidates: scored.map((x, i) => ({
                  id: `clip_${i + 1}`,
                  text: x.text,
                  reason: verbs.test(x.text) ? "强动作/冲突" : "可拍信息密度",
                })),
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "format_scene_header",
      label: "Format scene header",
      description: "Normalize scene header fields",
      parameters: Type.Object({
        time: Type.Optional(Type.String()),
        intExt: Type.Optional(Type.String()),
        location: Type.Optional(Type.String()),
        characters: Type.Optional(Type.Array(Type.String())),
      }),
      async execute(_toolCallId, params) {
        const time = params.time || "日";
        const ie = params.intExt || "内";
        const loc = params.location || "未命名地点";
        const chars = (params.characters || []).join("、") || "待定";
        const header = `【${time}/${ie}/${loc}】人物：${chars}`;
        return { content: [{ type: "text", text: JSON.stringify({ header }) }], details: {} };
      },
    },

    {
      name: "same_loc_task_change_check",
      label: "Same-loc task change",
      description: "同地点同目标仅记入 warns，可结合新增信息复核。",
      parameters: Type.Object({
        scenes: Type.Array(Type.Any()),
      }),
      async execute(_toolCallId, params) {
        const scenes = params.scenes || [];
        const warns = [];
        for (let i = 1; i < scenes.length; i++) {
          const a = scenes[i - 1] || {};
          const b = scenes[i] || {};
          const locA = String(a.location || a.loc || "");
          const locB = String(b.location || b.loc || "");
          const taskA = String(a.task || a.goal || "");
          const taskB = String(b.task || b.goal || "");
          if (locA && locA === locB && taskA && taskA === taskB) {
            warns.push({ index: i, location: locB, message: "地点与目标相同，可结合场内新增信息审读" });
          }
        }
        return {
          content: [{ type: "text", text: JSON.stringify({ ok: true, sameTaskFlagged: warns.length > 0, warns }) }],
          details: {},
        };
      },
    },

    {
      name: "finger_simplify",
      label: "Finger simplify",
      description: "Suggest simplifying over-complex gold-finger rules",
      parameters: Type.Object({
        rules: Type.Array(Type.String()),
        maxRules: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const rules = params.rules || [];
        const maxRules = Number(params.maxRules ?? 3);
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                keep: rules.slice(0, maxRules),
                drop: rules.slice(maxRules),
                advice:
                  rules.length > maxRules
                    ? `规则 ${rules.length} > ${maxRules}，建议砍到核心限制`
                    : "复杂度可接受",
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "midpoint_locator",
      label: "Midpoint locator",
      description: "请按具体情节填写身份反转、目标升级、盟友背叛、真相半露、代价结算之一，或对应序号 1–5。",
      parameters: Type.Object({
        midpoint: Type.Union([Type.String(), Type.Integer({minimum:1,maximum:5})]),
        beatIndex: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const checks = runGateBattery("MidpointPosition", {
          body: { midpoint: params.midpoint, beat: params.beatIndex },
        });
        return {
          content: [{ type: "text", text: JSON.stringify({ passed: allPassed(checks), checks, ...(!allPassed(checks) ? {next:"请结合具体情节选身份反转、目标升级、盟友背叛、真相半露、代价结算之一，或序号 1–5。"} : {}) }) }],
          details: {},
        };
      },
    },

    {
      name: "witness_suggest",
      label: "Witness suggest",
      description: "提供四种传播模板，请结合在场人物、视线和动机选定见证人。",
      parameters: Type.Object({
        scene: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const scene = String(params.scene || "");
        const suggestions = [
          "当场路人起哄扩散",
          "宿敌心腹传话到上层",
          "直播/群聊二次传播",
          "权威角色改口承认",
        ];
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                scenePreview: scene.slice(0, 80),
                suggestions,
              }),
            },
          ],
          details: {},
        };
      },
    }
  ];
}
