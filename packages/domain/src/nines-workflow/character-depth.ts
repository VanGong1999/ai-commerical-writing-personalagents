/** character-depth: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { MasterOutlineBody } from "./foundations.ts";
import type { RelationshipNetRow } from "./inspiration-story.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 10.md：人设深度 CharacterDepthWorkflow ───────────────────── */

export const CreationPurposeSchema = z.enum(["commercial", "literary"]);
export type CreationPurpose = z.infer<typeof CreationPurposeSchema>;

export const CreationPurposeGateSchema = z.object({
  purpose: CreationPurposeSchema.optional(),
  exclusiveConfirmed: z.boolean().default(false),
  note: z.string().default("择一为重：商业则压风花雪月"),
});
export type CreationPurposeGate = z.infer<typeof CreationPurposeGateSchema>;

export const BigFiveTraitSlotSchema = z.object({
  level: z.number().int().min(1).max(5).default(3),
  fitBehavior: z.string().default(""),
  unfitBehavior: z.string().default(""),
});
export type BigFiveTraitSlot = z.infer<typeof BigFiveTraitSlotSchema>;

export const BigFiveBlendSchema = z.object({
  openness: BigFiveTraitSlotSchema.default({}),
  conscientiousness: BigFiveTraitSlotSchema.default({}),
  extraversion: BigFiveTraitSlotSchema.default({}),
  agreeableness: BigFiveTraitSlotSchema.default({}),
  neuroticism: BigFiveTraitSlotSchema.default({}),
  templateId: z.string().default(""),
  blendNote: z.string().default(""),
});
export type BigFiveBlend = z.infer<typeof BigFiveBlendSchema>;

export const DesireFearSecretSchema = z.object({
  desireSurface: z.string().default(""),
  desireDeep: z.string().default(""),
  fearShadow: z.string().default(""),
  ultimateSecret: z.string().default(""),
  secretAsTwist: z.boolean().default(false),
});
export type DesireFearSecret = z.infer<typeof DesireFearSecretSchema>;

export const DiffCpPresetSchema = z.enum([
  "tsundere_mad_x_true_monk",
  "schemer_x_interest",
  "salted_fish_x_grinder",
  "custom",
]);
export type DiffCpPreset = z.infer<typeof DiffCpPresetSchema>;

export const DIFF_CP_PRESET_LABELS: Record<DiffCpPreset, string> = {
  tsundere_mad_x_true_monk: "傲娇疯批×真佛子",
  schemer_x_interest: "腹黑×利益至上",
  salted_fish_x_grinder: "咸鱼×卷王",
  custom: "自定义",
};

export const DiffCpComboSchema = z.object({
  preset: DiffCpPresetSchema.default("custom"),
  customLabel: z.string().default(""),
  openingChecklist: z.array(z.string()).default([]),
  climaxChecklist: z.array(z.string()).default([]),
  note: z.string().default(""),
});
export type DiffCpCombo = z.infer<typeof DiffCpComboSchema>;

export const CharacterSheetSevenSchema = z.object({
  basic: z.string().default(""),
  appearance: z.string().default(""),
  mbtiProsCons: z.string().default(""),
  motiveThree: z.string().default(""),
  hallmarkProp: z.string().default(""),
  relationNetRef: z.string().default(""),
  behaviorBoundary: z.string().default(""),
  sevenStepsDone: z.boolean().default(false),
});
export type CharacterSheetSeven = z.infer<typeof CharacterSheetSevenSchema>;

/** 10.md 课内原文三问 */
export const SOUL_PROBE_QUESTIONS = [
  "这人面对此事会做什么、为什么？",
  "「渣事」真无情还是有苦衷？",
  "相反行为是否违背底色？",
] as const;

export const SoulProbeRowSchema = z.object({
  id: z.string(),
  beatLabel: z.string().default(""),
  q1Pass: z.boolean().default(false),
  q2Pass: z.boolean().default(false),
  q3Pass: z.boolean().default(false),
  oocFix: z.string().default(""),
});
export type SoulProbeRow = z.infer<typeof SoulProbeRowSchema>;

export const SoulProbeThreeSchema = z.object({
  rows: z.array(SoulProbeRowSchema).default([]),
  questions: z.array(z.string()).default([...SOUL_PROBE_QUESTIONS]),
});
export type SoulProbeThree = z.infer<typeof SoulProbeThreeSchema>;

export const ForeshadowRecoverItemSchema = z.object({
  id: z.string(),
  plant: z.string().default(""),
  recover: z.string().default(""),
  recovered: z.boolean().default(false),
});
export type ForeshadowRecoverItem = z.infer<typeof ForeshadowRecoverItemSchema>;

export const SHORT_HAND_EDIT_12_LABELS = [
  "清 AI 痕迹",
  "标点正常化",
  "精炼语句",
  "去官方词",
  "补冲突",
  "埋伏笔",
  "情绪递进",
  "爆点写实",
  "回收伏笔",
  "删冗余",
  "去说教",
  "升华留白",
] as const;

export const ShortFictionHandEdit12Schema = z.object({
  steps: z
    .array(z.object({ id: z.string(), label: z.string(), done: z.boolean().default(false) }))
    .default(
      SHORT_HAND_EDIT_12_LABELS.map((label, i) => ({
        id: `he${i + 1}`,
        label,
        done: false,
      })),
    ),
  note: z.string().default("短篇手搓12步；≠漫剧十二检"),
});
export type ShortFictionHandEdit12 = z.infer<typeof ShortFictionHandEdit12Schema>;

export const ShortSubmitGateSchema = z.object({
  wordCount: z.number().int().nonnegative().default(0),
  targetWords: z.number().int().default(12000),
  zhihuOverlongWarned: z.boolean().default(false),
  chapterTitlePlain: z.boolean().default(false),
  clearedStarsAndExtraLines: z.boolean().default(false),
  oneHeroine: z.boolean().default(false),
  oneHero: z.boolean().default(false),
  hasVillain: z.boolean().default(false),
  extrasOk: z.boolean().default(false),
});
export type ShortSubmitGate = z.infer<typeof ShortSubmitGateSchema>;

export const CharacterPitfallsThreeSchema = z.object({
  noPerfect: z.boolean().default(false),
  contrastNeedsBeat: z.boolean().default(false),
  noLabelOnly: z.boolean().default(false),
});
export type CharacterPitfallsThree = z.infer<typeof CharacterPitfallsThreeSchema>;

export const BIG5_PRESIDENT_TEMPLATE: BigFiveBlend = {
  openness: { level: 3, fitBehavior: "年会公开吃醋护短", unfitBehavior: "对秘书温柔絮叨" },
  conscientiousness: { level: 5, fitBehavior: "丢文件后深夜复盘追责", unfitBehavior: "随手甩锅" },
  extraversion: { level: 2, fitBehavior: "少言短句下令", unfitBehavior: "热闹寒暄" },
  agreeableness: { level: 2, fitBehavior: "谈判寸步不让", unfitBehavior: "无条件让利" },
  neuroticism: { level: 4, fitBehavior: "失控前先冷脸", unfitBehavior: "当众崩溃哭诉" },
  templateId: "cold_ceo",
  blendNote: "高冷总裁模板",
};

export const BIG5_SWEET_REPORTER_TEMPLATE: BigFiveBlend = {
  openness: { level: 4, fitBehavior: "追问倔老艺术家真意", unfitBehavior: "抄通稿交差" },
  conscientiousness: { level: 4, fitBehavior: "核对引语出处", unfitBehavior: "断章取义爆款" },
  extraversion: { level: 4, fitBehavior: "主动破冰寒暄", unfitBehavior: "全程冷场" },
  agreeableness: { level: 5, fitBehavior: "共情对方底线", unfitBehavior: "羞辱受访者" },
  neuroticism: { level: 3, fitBehavior: "采访前紧张仍上", unfitBehavior: "爽约逃避" },
  templateId: "sweet_reporter",
  blendNote: "甜妹记者模板",
};

export const CharacterDepthWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-10.md/1").default("nines-10.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  purpose: CreationPurposeGateSchema.default({}),
  big5: BigFiveBlendSchema.default({}),
  desireFearSecret: DesireFearSecretSchema.default({}),
  cp: DiffCpComboSchema.default({}),
  sheet: CharacterSheetSevenSchema.default({}),
  soul: SoulProbeThreeSchema.default({}),
  foreshadow: z.array(ForeshadowRecoverItemSchema).default([]),
  handEdit: ShortFictionHandEdit12Schema.default({}),
  submitGate: ShortSubmitGateSchema.default({}),
  pitfalls: CharacterPitfallsThreeSchema.default({}),
  sceneBehaviorChecked: z.boolean().default(false),
  notes: z.string().default(""),
});
export type CharacterDepthWorkflow = z.infer<typeof CharacterDepthWorkflowSchema>;

export const CHARACTER_DEPTH_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "cd_purpose",
    level: "inspiration",
    label: "1.目的闸",
    done: false,
    userAction: "商业/文艺择一为重",
    aiAction: "无",
    displayFields: ["purpose"],
  },
  {
    id: "cd_big5",
    level: "framework",
    label: "2.Big5底色",
    done: false,
    userAction: "五维档位+符合/不符合行为",
    aiAction: "可载入模板",
    displayFields: ["big5"],
  },
  {
    id: "cd_dfs",
    level: "framework",
    label: "3.欲惧秘",
    done: false,
    userAction: "欲望表层/深层+恐惧+终极秘密",
    aiAction: "char.bible_big5",
    displayFields: ["desireFearSecret"],
  },
  {
    id: "cd_sheet",
    level: "framework",
    label: "4.清单七栏",
    done: false,
    userAction: "基本/外貌/MBTI/动机/标志物/关系/边界",
    aiAction: "嵌七步法",
    displayFields: ["sheet"],
  },
  {
    id: "cd_scene",
    level: "framework",
    label: "5.场景行为校验",
    done: false,
    userAction: "勾场景符合/不符合已核对",
    aiAction: "无",
    displayFields: ["sceneBehaviorChecked"],
  },
  {
    id: "cd_cp",
    level: "master",
    label: "6.CP/推剧情",
    done: false,
    userAction: "选差异化CP+开端高潮清单",
    aiAction: "可扩 checklist",
    displayFields: ["cp"],
  },
  {
    id: "cd_soul",
    level: "chapter",
    label: "7.灵魂三问",
    done: false,
    userAction: "逐beat三问pass",
    aiAction: "char.soul_check",
    displayFields: ["soul"],
  },
  {
    id: "cd_pit",
    level: "framework",
    label: "8.避坑三则",
    done: false,
    userAction: "勿完美/反差需暴击/勿标签化",
    aiAction: "无",
    displayFields: ["pitfalls"],
  },
  {
    id: "cd_hand",
    level: "revise",
    label: "9.手搓12",
    done: false,
    userAction: "短篇十二步全勾",
    aiAction: "链DeAi",
    displayFields: ["handEdit"],
  },
  {
    id: "cd_submit",
    level: "revise",
    label: "10.投稿闸/回写",
    done: false,
    userAction: "字数/卡司/清痕迹+伏笔回收",
    aiAction: "薄摘要",
    displayFields: ["submitGate", "foreshadow"],
  },
];

export function validatePurposeExclusive(p: CreationPurposeGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!p.purpose || !p.exclusiveConfirmed) {
    return { ok: false, level: "warn", message: "须择一创作目的并确认" };
  }
  return { ok: true, level: "pass", message: `目的:${p.purpose}` };
}

export function validateSoulProbe(soul: SoulProbeThree): {
  ok: boolean;
  level: "pass" | "fail";
  message: string;
} {
  if (soul.rows.length === 0) {
    return { ok: false, level: "fail", message: "灵魂三问无 beat 行" };
  }
  const bad = soul.rows.filter((r) => !(r.q1Pass && r.q2Pass && r.q3Pass));
  if (bad.length > 0) {
    return {
      ok: false,
      level: "fail",
      message: `${bad.length} 条 beat 三问未全过`,
    };
  }
  return { ok: true, level: "pass", message: "灵魂三问全过" };
}

export function validateForeshadowRecover(
  items: ForeshadowRecoverItem[],
): {
  ok: boolean;
  level: "pass" | "fail";
  message: string;
} {
  if (items.length === 0) {
    return { ok: false, level: "fail", message: "无伏笔账本条目" };
  }
  const unrecovered = items.filter((i) => i.plant.trim() && !i.recovered);
  if (unrecovered.length > 0) {
    return {
      ok: false,
      level: "fail",
      message: `${unrecovered.length} 条伏笔未回收`,
    };
  }
  return { ok: true, level: "pass", message: "伏笔已回收" };
}

export function validateShortSubmitGate(g: ShortSubmitGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const over = g.wordCount > g.targetWords && g.zhihuOverlongWarned;
  const undercast =
    !g.oneHeroine || !g.oneHero || !g.hasVillain || !g.extrasOk;
  if (undercast) {
    return { ok: false, level: "warn", message: "卡司闸：须1女主1男主+反派+龙套策略" };
  }
  if (!g.chapterTitlePlain || !g.clearedStarsAndExtraLines) {
    return { ok: false, level: "warn", message: "章标题/清***空行未完成" };
  }
  if (g.wordCount > g.targetWords && !g.zhihuOverlongWarned) {
    return {
      ok: false,
      level: "warn",
      message: `字数 ${g.wordCount}>${g.targetWords}，须确认知乎超长风险`,
    };
  }
  if (over) {
    /* warned and over is allowed with warn acknowledged */
  }
  return { ok: true, level: "pass", message: "投稿闸通过" };
}

export function handEdit12Completeness(h: ShortFictionHandEdit12): {
  filled: number;
  total: number;
  complete: boolean;
} {
  const filled = h.steps.filter((s) => s.done).length;
  return { filled, total: h.steps.length, complete: filled >= 12 && h.steps.length >= 12 };
}

export function syncRelationNetFromCharacterSheet(
  sheet: CharacterSheetSeven,
): RelationshipNetRow[] {
  if (!sheet.relationNetRef.trim()) return [];
  return [
    {
      id: "sync-from-sheet",
      name: sheet.basic.split(/[,，\s]/)[0] || "主角",
      role: "protagonist",
      goalPain: sheet.motiveThree,
      function: "人设清单同步",
      relationToHero: sheet.relationNetRef,
    },
  ];
}

export function summarizeCharacterDepthToMaster(
  wf: CharacterDepthWorkflow,
): Pick<MasterOutlineBody, "characterDepthSummary"> {
  const he = handEdit12Completeness(wf.handEdit);
  const parts = [
    wf.purpose.purpose ? `目的:${wf.purpose.purpose}` : "",
    wf.cp.preset !== "custom"
      ? `CP:${DIFF_CP_PRESET_LABELS[wf.cp.preset]}`
      : wf.cp.customLabel
        ? `CP:${wf.cp.customLabel}`
        : "",
    wf.desireFearSecret.desireDeep.trim()
      ? `欲:${wf.desireFearSecret.desireDeep.slice(0, 20)}`
      : "",
    he.complete ? "手搓12齐" : "",
    validateSoulProbe(wf.soul).ok ? "三问过" : "",
  ].filter(Boolean);
  return { characterDepthSummary: parts.join(" · ") };
}

export function characterDepthWorkflowCompleteness(wf: CharacterDepthWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  canMarkHandDone: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  const pur = validatePurposeExclusive(wf.purpose);
  stepDone[0] = pur.ok;
  if (!stepDone[0]) missing.push("目的闸");

  const traits = [
    wf.big5.openness,
    wf.big5.conscientiousness,
    wf.big5.extraversion,
    wf.big5.agreeableness,
    wf.big5.neuroticism,
  ];
  stepDone[1] = traits.every((t) => t.fitBehavior.trim() && t.unfitBehavior.trim());
  if (!stepDone[1]) missing.push("Big5底色");

  stepDone[2] =
    Boolean(wf.desireFearSecret.desireSurface.trim()) &&
    Boolean(wf.desireFearSecret.desireDeep.trim()) &&
    Boolean(wf.desireFearSecret.fearShadow.trim()) &&
    Boolean(wf.desireFearSecret.ultimateSecret.trim());
  if (!stepDone[2]) missing.push("欲惧秘");

  stepDone[3] =
    Boolean(wf.sheet.basic.trim()) &&
    Boolean(wf.sheet.appearance.trim()) &&
    Boolean(wf.sheet.mbtiProsCons.trim()) &&
    Boolean(wf.sheet.motiveThree.trim()) &&
    Boolean(wf.sheet.hallmarkProp.trim()) &&
    Boolean(wf.sheet.relationNetRef.trim()) &&
    Boolean(wf.sheet.behaviorBoundary.trim());
  if (!stepDone[3]) missing.push("清单七栏");

  stepDone[4] = wf.sceneBehaviorChecked;
  if (!stepDone[4]) missing.push("场景行为校验");

  stepDone[5] =
    (wf.cp.preset !== "custom" || Boolean(wf.cp.customLabel.trim())) &&
    wf.cp.openingChecklist.filter((x) => x.trim()).length >= 1 &&
    wf.cp.climaxChecklist.filter((x) => x.trim()).length >= 1;
  if (!stepDone[5]) missing.push("CP/推剧情");

  const soul = validateSoulProbe(wf.soul);
  stepDone[6] = soul.ok;
  if (!stepDone[6]) missing.push("灵魂三问");

  stepDone[7] =
    wf.pitfalls.noPerfect &&
    wf.pitfalls.contrastNeedsBeat &&
    wf.pitfalls.noLabelOnly;
  if (!stepDone[7]) missing.push("避坑三则");

  const he = handEdit12Completeness(wf.handEdit);
  const canMarkHandDone = he.complete;
  stepDone[8] = he.complete;
  if (!stepDone[8]) missing.push("手搓12");

  const fs = validateForeshadowRecover(wf.foreshadow);
  const sub = validateShortSubmitGate(wf.submitGate);
  stepDone[9] = fs.ok && sub.ok;
  if (!stepDone[9]) missing.push("投稿闸/回写");

  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
    canMarkHandDone,
  };
}
