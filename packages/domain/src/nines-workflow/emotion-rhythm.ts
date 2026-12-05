/** emotion-rhythm: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { RhythmQuantSchema } from "./adaptation-methods.ts";
import { VillainEndingSchema } from "./expectation-conflict.ts";


/* ───────────────────── 5.md：情绪与节奏 ───────────────────── */

/** 六大核心情绪（爽虐甜约占 80%–90%） */
export const CoreEmotionTypeSchema = z.enum(["爽", "虐", "甜", "燃", "猜", "恐"]);
export type CoreEmotionType = z.infer<typeof CoreEmotionTypeSchema>;

export const CORE_EMOTION_LABELS: Record<CoreEmotionType, string> = {
  爽: "爽（期待被满足；力量/智力/身份）",
  虐: "虐（痛苦压抑遗憾；外虐/内虐）",
  甜: "甜（情感/陪伴/治愈；纯糖/半糖）",
  燃: "燃（须绑定爽；不可单独成核）",
  猜: "猜·悬疑（新手劝阻；难写高稿费）",
  恐: "恐·恐怖（平台限制多；灵异禁鬼神）",
};

export const ShuangSubtypeSchema = z.enum(["力量型", "智力型", "身份型"]);
export type ShuangSubtype = z.infer<typeof ShuangSubtypeSchema>;

export const NueSubtypeSchema = z.enum(["外虐", "内虐"]);
export type NueSubtype = z.infer<typeof NueSubtypeSchema>;

export const TianSubtypeSchema = z.enum(["情感向", "陪伴向", "治愈向"]);
export type TianSubtype = z.infer<typeof TianSubtypeSchema>;

export const TianSugarModeSchema = z.enum(["纯糖", "半糖"]);
export type TianSugarMode = z.infer<typeof TianSugarModeSchema>;

/** 对主角伤害程度 → 判定爽/虐/甜（比结局更准） */
export const ProtagonistHarmLevelSchema = z.enum([
  "none_irreversible", // 无不可逆 → 偏爽
  "possible_irreversible", // 可能不可逆 → 偏虐
  "almost_none", // 几乎无伤害 → 偏甜
  "mixed", // 交织 → 爽虐结合
]);
export type ProtagonistHarmLevel = z.infer<typeof ProtagonistHarmLevelSchema>;

export const PROTAGONIST_HARM_LABELS: Record<ProtagonistHarmLevel, string> = {
  none_irreversible: "不产生不可逆后果（顶多嘴炮）→ 偏爽",
  possible_irreversible: "可能不可逆（断肢/抑郁等）→ 偏虐",
  almost_none: "几乎无伤害 → 偏甜",
  mixed: "爽虐交织无明显单一特征 → 爽虐结合",
};

export const WorkGenreLabelSchema = z.enum([
  "纯爽",
  "纯虐",
  "纯甜",
  "爽虐结合",
  "爽燃",
  "甜虐",
  "未判定",
]);
export type WorkGenreLabel = z.infer<typeof WorkGenreLabelSchema>;

export function classifyWorkGenreByHarm(
  harm: ProtagonistHarmLevel,
  core?: CoreEmotionType | null,
): WorkGenreLabel {
  if (core === "燃") return "爽燃";
  if (harm === "mixed") return "爽虐结合";
  if (harm === "none_irreversible") return "纯爽";
  if (harm === "possible_irreversible") return "纯虐";
  if (harm === "almost_none") return "纯甜";
  return "未判定";
}

export const EmotionAnchorSchema = z.object({
  core: CoreEmotionTypeSchema.default("爽"),
  shuangSubtype: ShuangSubtypeSchema.optional(),
  nueSubtype: NueSubtypeSchema.optional(),
  tianSubtype: TianSubtypeSchema.optional(),
  tianSugarMode: TianSugarModeSchema.optional(),
  /** 主角当前情绪状态（锚定说明） */
  protagonistState: z.string().default(""),
  harmLevel: ProtagonistHarmLevelSchema.default("none_irreversible"),
  genreLabel: WorkGenreLabelSchema.default("未判定"),
  /** 新手默认锁单一核心；组合类型需显式解锁 */
  noviceSingleCoreLocked: z.boolean().default(true),
  /** 燃必须绑定爽 */
  ranBoundToShuang: z.boolean().default(false),
  secondaryEmotions: z.array(CoreEmotionTypeSchema).default([]),
  note: z.string().default(""),
});
export type EmotionAnchor = z.infer<typeof EmotionAnchorSchema>;

/** 燃单独成核 → 拦截 */
export function validateRanBoundToShuang(anchor: EmotionAnchor): {
  ok: boolean;
  warning: string;
} {
  if (anchor.core === "燃" && !anchor.ranBoundToShuang) {
    return { ok: false, warning: "燃不能单独成核，须绑定爽（勾选 ranBoundToShuang）" };
  }
  if (
    anchor.noviceSingleCoreLocked &&
    anchor.secondaryEmotions.length > 0 &&
    !(anchor.core === "燃" && anchor.ranBoundToShuang)
  ) {
    return {
      ok: false,
      warning: "新手路径锁定单一核心；组合类型请先关闭 noviceSingleCoreLocked",
    };
  }
  return { ok: true, warning: "" };
}

export const EmotionPayloadSchema = z.object({
  verbal: z.string().default(""), // 台词 / 描述性文字
  nonverbalAction: z.string().default(""), // 肢体动作
  nonverbalReaction: z.string().default(""), // 精神反应
  nonverbalOs: z.string().default(""), // 内部感觉 / OS
  inferredEmotion: z.string().default(""),
});
export type EmotionPayload = z.infer<typeof EmotionPayloadSchema>;

export const ShowDontTellHitSchema = z.object({
  excerpt: z.string().default(""),
  pattern: z.string().default(""), // 他感到 / 他觉得 …
  rewrite: z.string().default(""),
  fixed: z.boolean().default(false),
});
export type ShowDontTellHit = z.infer<typeof ShowDontTellHitSchema>;

export const ShowDontTellScanSchema = z.object({
  hits: z.array(ShowDontTellHitSchema).default([]),
  scanned: z.boolean().default(false),
  note: z
    .string()
    .default("审稿时专门搜索「他感到」「他觉得」；出现则重点检查是否告知。"),
});
export type ShowDontTellScan = z.infer<typeof ShowDontTellScanSchema>;

export const SentenceTensionSchema = z.enum(["short_tense", "long_calm", "mixed"]);
export type SentenceTension = z.infer<typeof SentenceTensionSchema>;

export const AtmospherePolaritySchema = z.enum(["positive", "negative", "mixed"]);
export type AtmospherePolarity = z.infer<typeof AtmospherePolaritySchema>;

/** 单场以事见人（≠ 4.md EmotionChain3） */
export const EmotionSceneBeatSchema = z.object({
  id: z.string().default(""),
  sceneLabel: z.string().default(""),
  /** 主角反应：动作/神态/语言/心理——必须有 */
  protagonistReaction: z.string().default(""),
  controlGroup: z.string().default(""), // 对照组/参照物
  atmosphereGroup: z.string().default(""), // 气氛组旁观评论
  atmospherePolarity: AtmospherePolaritySchema.default("mixed"),
  environmentCue: z.string().default(""),
  causeBeforeEffect: z.string().default(""), // 前因
  subtext: z.string().default(""),
  actionMemoryPoint: z.string().default(""),
  actionPurpose: z.string().default(""),
  appearanceAsMood: z.string().default(""),
  sensoryRecall: z.string().default(""),
  countdownTimer: z.string().default(""),
  sentenceTension: SentenceTensionSchema.default("mixed"),
  payload: EmotionPayloadSchema.default({}),
  intensityWarn: z.boolean().default(false), // 缺对照/气氛时强度可能不足
});
export type EmotionSceneBeat = z.infer<typeof EmotionSceneBeatSchema>;

export const SeePersonThroughEventSchema = z.object({
  scenes: z.array(EmotionSceneBeatSchema).default([]),
  principleNote: z
    .string()
    .default(
      "以事见人：主角反应必须有；对照组与气氛组强化情绪强度。本结构是场景写法，非 4.md 三类情绪链。",
    ),
});
export type SeePersonThroughEvent = z.infer<typeof SeePersonThroughEventSchema>;

export const PullRoundSchema = z.object({
  index: z.number().int().min(1).max(3),
  partialSatisfy: z.string().default(""),
  obstacle: z.string().default(""),
  /** 阻碍强度 1–10，须相对前一轮单调不减 */
  obstacleLevel: z.number().int().min(1).max(10).default(1),
  resolveOrFake: z.string().default(""),
  escalate: z.string().default(""),
  expectationNote: z.string().default(""),
  emotionNote: z.string().default(""),
});
export type PullRound = z.infer<typeof PullRoundSchema>;

export const PullOutcomeSchema = z.enum(["overpay", "fallthrough"]);
export type PullOutcome = z.infer<typeof PullOutcomeSchema>;

export const ReplayAmplifyModeSchema = z.enum(["升华", "留白", "未定"]);
export type ReplayAmplifyMode = z.infer<typeof ReplayAmplifyModeSchema>;

/** 铺垫 → 引爆 → 宣泄（与 1+3 / 七步法同构，不另造期待系统） */
export const ThreeRoundPullFormulaSchema = z.object({
  isomorphicNote: z
    .string()
    .default("与 4.md 的 1+3、七步法、三幕式同构：铺垫建预期 → 引爆 → 宣泄满足或落空。"),
  gapExpectation: z.string().default(""), // 制造缺口
  linkedExpectationId: z.string().default(""), // 可链 L4
  rounds: z
    .array(PullRoundSchema)
    .default([
      { index: 1, partialSatisfy: "", obstacle: "", obstacleLevel: 3, resolveOrFake: "", escalate: "", expectationNote: "", emotionNote: "" },
      { index: 2, partialSatisfy: "", obstacle: "", obstacleLevel: 6, resolveOrFake: "", escalate: "", expectationNote: "", emotionNote: "" },
      { index: 3, partialSatisfy: "", obstacle: "", obstacleLevel: 9, resolveOrFake: "", escalate: "", expectationNote: "", emotionNote: "" },
    ]),
  outcome: PullOutcomeSchema.default("overpay"),
  /** 虐文核心：主角不认命 */
  refuseFate: z.boolean().default(true),
  villainEnding: VillainEndingSchema.default("undecided"),
  replayAmplify: z.string().default(""),
  replayMode: ReplayAmplifyModeSchema.default("未定"),
  surpriseGain: z.string().default(""), // 爽文意外收获
});
export type ThreeRoundPullFormula = z.infer<typeof ThreeRoundPullFormulaSchema>;

export function validateObstacleEscalation(pull: ThreeRoundPullFormula): {
  ok: boolean;
  warnings: string[];
} {
  const warnings: string[] = [];
  const levels = pull.rounds
    .slice()
    .sort((a, b) => a.index - b.index)
    .map((r) => r.obstacleLevel);
  for (let i = 1; i < levels.length; i++) {
    if (levels[i]! < levels[i - 1]!) {
      warnings.push(`第 ${i + 1} 轮阻碍强度 ${levels[i]} < 第 ${i} 轮 ${levels[i - 1]}（须单调不减）`);
    }
  }
  return { ok: warnings.length === 0, warnings };
}

export const SceneSixElementSchema = z.enum([
  "环境",
  "人物",
  "心理",
  "语言",
  "动作",
  "感受",
]);
export type SceneSixElement = z.infer<typeof SceneSixElementSchema>;

/** 缓 → 紧 排序 */
export const SCENE_SIX_ELEMENTS_ORDER: SceneSixElement[] = [
  "环境",
  "人物",
  "心理",
  "语言",
  "动作",
  "感受",
];

export const SCENE_SIX_ELEMENT_PACE: Record<SceneSixElement, "缓" | "稍快" | "快"> = {
  环境: "缓",
  人物: "缓",
  心理: "稍快",
  语言: "稍快",
  动作: "快",
  感受: "快",
};

export const ZhangChiKindSchema = z.enum(["tense", "relax"]);
export type ZhangChiKind = z.infer<typeof ZhangChiKindSchema>;

export const ZhangChiUnitSchema = z.object({
  unitLabel: z.string().default(""),
  kind: ZhangChiKindSchema.default("tense"),
  note: z.string().default(""),
});
export type ZhangChiUnit = z.infer<typeof ZhangChiUnitSchema>;

export const PaceStructureSchema = z.object({
  volumeCharsMin: z.number().int().default(100_000),
  volumeCharsMax: z.number().int().default(150_000),
  unitCharsMin: z.number().int().default(10_000),
  unitCharsMax: z.number().int().default(15_000),
  chapterCharsMin: z.number().int().default(2000),
  chapterCharsMax: z.number().int().default(3000),
  normalEventChapters: z.string().default("1-2"),
  climaxEventChapters: z.string().default("3-4"),
  climaxGapChapters: z.string().default("10-15 或 2-3 小节"),
  scriptThreePhases: z.string().default(""), // 剧本可选
  attentionNote: z
    .string()
    .default("章 2000–3000 字约对应阅读 4–5 分钟注意力节奏；开篇/结尾算特殊事件。"),
});
export type PaceStructure = z.infer<typeof PaceStructureSchema>;

export const TightLooseBeatSchema = z.object({
  beatLabel: z.string().default(""),
  targetEmotion: z.string().default(""), // 放松 / 紧张
  selectedElements: z.array(SceneSixElementSchema).default([]),
  mismatchWarned: z.boolean().default(false),
  note: z.string().default(""),
});
export type TightLooseBeat = z.infer<typeof TightLooseBeatSchema>;

export const RhythmFourDimSchema = z.object({
  /** 快慢：结构篇幅 */
  kuaiman: PaceStructureSchema.default({}),
  /** 疏密：嵌入 3.md RhythmQuant，不替换 */
  shumi: RhythmQuantSchema.default({}),
  imitateQuantBrief: z
    .string()
    .default("仿写量化：多少章 × 每章多少字 × 每章多少情节点 × 每节点多少字"),
  /** 张弛：单元之间 */
  zhangChi: z.array(ZhangChiUnitSchema).default([]),
  tenseOverRelax: z.boolean().default(true),
  attributeDriftWarned: z.boolean().default(false),
  monotoneEscalateWarned: z.boolean().default(false),
  /** 紧缓：情节点内部 */
  jinhuan: z.array(TightLooseBeatSchema).default([]),
  fightPipeline: z
    .string()
    .default("环境 → 嘴炮(语言) → 心理 → 开打(动作+感受) → 打完写伤势状态"),
  notes: z.string().default(""),
});
export type RhythmFourDim = z.infer<typeof RhythmFourDimSchema>;

/** 紧张段插入慢元素 → 错配 */
export function validateTightLooseMatch(beat: TightLooseBeat): {
  ok: boolean;
  warning: string;
} {
  const slow: SceneSixElement[] = ["环境", "人物"];
  const isTense = /紧张|激烈|危机|打戏|追杀/.test(beat.targetEmotion);
  const hasSlow = beat.selectedElements.some((e) => slow.includes(e));
  if (isTense && hasSlow) {
    return {
      ok: false,
      warning: "紧张段插入环境/人物细描等慢元素 → 情绪断裂风险",
    };
  }
  return { ok: true, warning: "" };
}

/** 张弛序列：单调递增（全程 tense）→ 情绪透支 */
export function validateZhangChiSequence(units: ZhangChiUnit[]): {
  ok: boolean;
  warnings: string[];
  tenseCount: number;
  relaxCount: number;
} {
  const warnings: string[] = [];
  const tenseCount = units.filter((u) => u.kind === "tense").length;
  const relaxCount = units.filter((u) => u.kind === "relax").length;
  if (units.length >= 3 && relaxCount === 0) {
    warnings.push("单元间全为紧张、无松弛 → 情绪提前透支风险（须正—负—正交替）");
  }
  let streak = 0;
  for (const u of units) {
    if (u.kind === "tense") {
      streak += 1;
      if (streak >= 4) {
        warnings.push("连续 4+ 紧张单元：建议插入日常/温馨松弛");
        break;
      }
    } else {
      streak = 0;
    }
  }
  return {
    ok: warnings.length === 0,
    warnings,
    tenseCount,
    relaxCount,
  };
}

export const HookLeadFourAxesSchema = z.object({
  purposeNote: z
    .string()
    .default("导语目的是吸引往下看，不是堆「最激烈冲突」（无前因则激烈表现不出）。"),
  antiCommonSense: z.string().default(""),
  deepMeaning: z.string().default(""),
  emotionWave: z.string().default(""),
  suspense: z.string().default(""),
  draft: z.string().default(""),
  /** 课上未展示 Prompt 原文，禁止伪造 */
  noFabricatedPrompt: z.boolean().default(true),
});
export type HookLeadFourAxes = z.infer<typeof HookLeadFourAxesSchema>;

export const PlatformEmotionPolicySchema = z.object({
  manjuShuangMain: z.boolean().default(true),
  heiyanShuangNueOnly: z.boolean().default(true),
  fanqieTianScarce: z.boolean().default(true),
  duanjuShuangTianMix: z.boolean().default(true),
  discourageNewbieSuspenseHorrorHeal: z.boolean().default(true),
  danmeiDomesticClosed: z.boolean().default(true),
  lingyiNoGhostGod: z.boolean().default(true),
  hints: z
    .array(z.string())
    .default([
      "漫剧基本以爽文为主",
      "黑岩基本只收爽/虐，不收甜",
      "番茄长篇甜文少；短剧又爽又甜反而多",
      "新手勿先写悬疑/恐/治愈（难、正反馈慢）",
      "耽美向国内不要写；灵异可写但不能出鬼/神",
    ]),
});
export type PlatformEmotionPolicy = z.infer<typeof PlatformEmotionPolicySchema>;

export const BlindWriteDrillSchema = z.object({
  sourceBeat: z.string().default(""),
  verbalDissect: z.string().default(""),
  nonverbalDissect: z.string().default(""),
  environmentDissect: z.string().default(""),
  twistPoint: z.string().default(""),
  blindWrite: z.string().default(""),
  compareNote: z.string().default(""),
  retries: z.number().int().min(0).default(0),
});
export type BlindWriteDrill = z.infer<typeof BlindWriteDrillSchema>;

export const EditorRejectReasonSchema = z.enum([
  "contradiction_weak",
  "expectation_weak",
  "emotion_pull_weak",
  "rhythm_slow",
  "immersion_visual_weak",
]);
export type EditorRejectReason = z.infer<typeof EditorRejectReasonSchema>;

export const EDITOR_REJECT_ROUTE: Record<
  EditorRejectReason,
  { label: string; route: string }
> = {
  contradiction_weak: { label: "矛盾不剧烈", route: "4.md 冲突六要素 / 升级路径" },
  expectation_weak: { label: "期待感不足", route: "4.md 1+3 / 开篇门禁" },
  emotion_pull_weak: { label: "情绪拉扯不行", route: "5.md 三轮拉扯 + 以事见人" },
  rhythm_slow: { label: "节奏太慢", route: "5.md 节奏四维 + 3.md RhythmQuant" },
  immersion_visual_weak: {
    label: "代入弱≈画面不够",
    route: "9.md 五觉/画面感处刑 + 6.md 代入感五维",
  },
};

export const EditorRejectDiagnoseSchema = z.object({
  reasons: z.array(EditorRejectReasonSchema).default([]),
  notes: z.string().default(""),
  fixPlan: z.string().default(""),
});
export type EditorRejectDiagnose = z.infer<typeof EditorRejectDiagnoseSchema>;

export const EmotionRenderCheckItemSchema = z.object({
  id: z.string(),
  label: z.string(),
  done: z.boolean().default(false),
  note: z.string().default(""),
});
export type EmotionRenderCheckItem = z.infer<typeof EmotionRenderCheckItemSchema>;

export const DEFAULT_EMOTION_RENDER_ITEMS: EmotionRenderCheckItem[] = [
  { id: "no_direct", label: "不直白说出情绪；台词有潜台词", done: false, note: "" },
  { id: "action_memory", label: "动作有记忆点、不拖拉、有目的", done: false, note: "" },
  { id: "appearance", label: "外貌可体现情绪（可选）", done: false, note: "" },
  { id: "control_group", label: "尽量有对照组", done: false, note: "" },
  { id: "cause_effect", label: "重要反应前有前因", done: false, note: "" },
  { id: "sensory", label: "感官唤起回忆（可选）", done: false, note: "" },
  { id: "countdown", label: "倒计时危机（可选）", done: false, note: "" },
  { id: "gender_diff", label: "考虑性别/性格差异", done: false, note: "" },
];
