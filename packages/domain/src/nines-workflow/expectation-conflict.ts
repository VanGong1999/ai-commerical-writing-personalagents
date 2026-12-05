/** expectation-conflict: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { CoreHookFullBodySchema, DissectPurposeSchema, EmotionCurvePointSchema, QiChengZhuanHeSchema, TextEncodingCheckSchema, UnitSevenStepsSchema, UnitStoryBodySchema } from "./foundations.ts";


/* ───────────────────── 4.md：期待感 Hook 单元 ───────────────────── */

export const ExpectationLayerSchema = z.enum(["core", "small"]);
export type ExpectationLayer = z.infer<typeof ExpectationLayerSchema>;

export const ExpectationSpanSchema = z.enum(["near", "far"]);
export type ExpectationSpan = z.infer<typeof ExpectationSpanSchema>;

export const ExpectationSizeSchema = z.enum(["big", "small"]);
export type ExpectationSize = z.infer<typeof ExpectationSizeSchema>;

export const ExpectationHorizonSchema = z.enum(["short", "long"]);
export type ExpectationHorizon = z.infer<typeof ExpectationHorizonSchema>;

export const ExpectationDecayRiskSchema = z.enum(["none", "forget", "delay", "fatigue"]);
export type ExpectationDecayRisk = z.infer<typeof ExpectationDecayRiskSchema>;

export const ExpectationHookStatusSchema = z.enum(["open", "paid"]);
export type ExpectationHookStatus = z.infer<typeof ExpectationHookStatusSchema>;

export const ExpectationHookUnitSchema = z.object({
  id: z.string().default(""),
  content: z.string().default(""),
  layer: ExpectationLayerSchema.default("small"),
  span: ExpectationSpanSchema.default("near"),
  size: ExpectationSizeSchema.default("small"),
  horizon: ExpectationHorizonSchema.default("short"),
  /** 抛钩位置（章/集/字数区间） */
  castAt: z.string().default(""),
  /** 收钩位置 */
  payoffAt: z.string().default(""),
  /** 小期待默认 ≤1000 字 */
  maxCharsHint: z.number().int().default(1000),
  urgency: z.string().default(""),
  timeCrisis: z.string().default(""),
  decayRisk: ExpectationDecayRiskSchema.default("none"),
  decayRemedy: z.string().default(""),
  status: ExpectationHookStatusSchema.default("open"),
});
export type ExpectationHookUnit = z.infer<typeof ExpectationHookUnitSchema>;

export const ExpectationDesign1Plus3Schema = z.object({
  core: ExpectationHookUnitSchema.default({
    layer: "core",
    size: "big",
    span: "far",
    horizon: "long",
    maxCharsHint: 3000,
  }),
  /** 强制三槽；不足则完成度缺项 */
  small: z
    .array(ExpectationHookUnitSchema)
    .default([
      { layer: "small", size: "small", span: "near", horizon: "short", maxCharsHint: 1000 },
      { layer: "small", size: "small", span: "near", horizon: "short", maxCharsHint: 1000 },
      { layer: "small", size: "small", span: "near", horizon: "short", maxCharsHint: 1000 },
    ]),
  /** 开篇前多少字内必须亮核心期待 */
  openingRevealByChars: z.number().int().default(3000),
  /** 黄金一章：导语+开篇定生死 */
  goldChapterChars: z.number().int().default(500),
  /** 远期待打底、近期待拉满 */
  farNearStrategy: z
    .string()
    .default("远期待打底、近期待拉满：大目标分解为子目标（升级/装备/队友）再落到具体获得。"),
  subGoals: z.array(z.string()).default([]),
  concreteGains: z.array(z.string()).default([]),
  /** 短篇基本无支线 */
  noSidePlot: z.boolean().default(true),
  midImmersionNote: z.string().default(""),
});
export type ExpectationDesign1Plus3 = z.infer<typeof ExpectationDesign1Plus3Schema>;

/** 爽点四步附属：三类情绪链（非 5.md 情绪曲线） */
export const EmotionChain3Schema = z.object({
  protagonist: z.string().default(""),
  antagonist: z.string().default(""),
  atmosphere: z.string().default(""),
});
export type EmotionChain3 = z.infer<typeof EmotionChain3Schema>;

export const CoolPointFourStepSchema = z.object({
  pull: z.string().default(""),
  intensify: z.string().default(""),
  feint: z.string().default(""),
  overpay: z.string().default(""),
  emotionChain: EmotionChain3Schema.default({}),
});
export type CoolPointFourStep = z.infer<typeof CoolPointFourStepSchema>;

export const CoolPointReversePlanSchema = z.object({
  coolPointFirst: z.string().default(""),
  fourStep: CoolPointFourStepSchema.default({}),
  reverseHooks: z
    .array(
      z.object({
        hook: z.string().default(""),
        buryAt: z.string().default(""),
        payoffAt: z.string().default(""),
        linkedExpectationId: z.string().default(""),
      }),
    )
    .default([]),
  /** 未填爽点不可标完成 */
  reverseDone: z.boolean().default(false),
  appendedToForeshadow: z.boolean().default(false),
});
export type CoolPointReversePlan = z.infer<typeof CoolPointReversePlanSchema>;

/* ───────────────────── 4.md：矛盾冲突 ───────────────────── */

export const ConflictKindSchema = z.enum(["compete", "hostile"]);
export type ConflictKind = z.infer<typeof ConflictKindSchema>;

export const ConflictLocusSchema = z.enum(["internal", "external"]);
export type ConflictLocus = z.infer<typeof ConflictLocusSchema>;

export const ConflictTargetPrioritySchema = z.enum(["protagonist", "importantOther"]);
export type ConflictTargetPriority = z.infer<typeof ConflictTargetPrioritySchema>;

export const ConflictUpgradeModeSchema = z.enum(["singleEvent", "multiEvent"]);
export type ConflictUpgradeMode = z.infer<typeof ConflictUpgradeModeSchema>;

export const VillainEndingSchema = z.enum(["yield", "dead", "prison", "undecided"]);
export type VillainEnding = z.infer<typeof VillainEndingSchema>;

export const ConflictSixElementIdSchema = z.enum([
  "hitProtagonist",
  "fierce",
  "upgrade",
  "believable",
  "coolThenValues",
  "noForcedNovelty",
]);
export type ConflictSixElementId = z.infer<typeof ConflictSixElementIdSchema>;

export const CONFLICT_SIX_ELEMENT_LABELS: Record<ConflictSixElementId, string> = {
  hitProtagonist: "冲主角（或重要的人）",
  fierce: "激烈凶险（对手强/后果重/目标强）",
  upgrade: "能升级（2～3 次）",
  believable: "合理（反机械降神）",
  coolThenValues: "先爽再正三观",
  noForcedNovelty: "不强行创新（老套路可用）",
};

export const CONFLICT_SIX_ELEMENT_IDS: ConflictSixElementId[] = [
  "hitProtagonist",
  "fierce",
  "upgrade",
  "believable",
  "coolThenValues",
  "noForcedNovelty",
];

export const ConflictSixElementsChecklistSchema = z.object({
  items: z
    .array(
      z.object({
        id: ConflictSixElementIdSchema,
        done: z.boolean().default(false),
        evidence: z.string().default(""),
      }),
    )
    .default(
      CONFLICT_SIX_ELEMENT_IDS.map((id) => ({ id, done: false, evidence: "" })),
    ),
});
export type ConflictSixElementsChecklist = z.infer<typeof ConflictSixElementsChecklistSchema>;

export const ConflictDesignSchema = z.object({
  id: z.string().default(""),
  oneLiner: z.string().default(""),
  kind: ConflictKindSchema.default("hostile"),
  locus: ConflictLocusSchema.default("external"),
  targetPriority: ConflictTargetPrioritySchema.default("protagonist"),
  opponentStrong: z.boolean().default(false),
  consequenceSevere: z.boolean().default(false),
  goalStrong: z.boolean().default(false),
  upgradeMode: ConflictUpgradeModeSchema.default("singleEvent"),
  upgradeSteps: z.array(z.string()).default([]),
  chainUnbroken: z.boolean().default(true),
  antiDeusEx: z.boolean().default(false),
  resolutionStyle: z.string().default(""),
  villainEnding: VillainEndingSchema.default("undecided"),
  noWinWin: z.boolean().default(true),
  passiveHive: z.boolean().default(true),
  six: ConflictSixElementsChecklistSchema.default({}),
  linkedExpectationId: z.string().default(""),
});
export type ConflictDesign = z.infer<typeof ConflictDesignSchema>;

export const ExpectationConflictPairingSchema = z.object({
  coreExpectationId: z.string().default(""),
  coreConflictId: z.string().default(""),
  smallPairs: z
    .array(
      z.object({
        expectationId: z.string().default(""),
        conflictId: z.string().default(""),
        ok: z.boolean().default(false),
      }),
    )
    .default([]),
  note: z.string().default(""),
});
export type ExpectationConflictPairing = z.infer<typeof ExpectationConflictPairingSchema>;

export const GenericArcPhaseSchema = z.enum(["opening", "mid", "late", "ending"]);
export type GenericArcPhase = z.infer<typeof GenericArcPhaseSchema>;

export const GENERIC_ARC_PHASE_LABELS: Record<GenericArcPhase, string> = {
  opening: "开篇：抛核心期待 + 第一钩",
  mid: "中期：收钩，抛第二钩",
  late: "后期：收第二钩，抛第三小钩",
  ending: "结尾：收第三小钩，收束",
};

export const GenericArcTemplateSchema = z.object({
  enabled: z.boolean().default(true),
  isReferenceNotStandard: z.boolean().default(true),
  phases: z
    .array(
      z.object({
        phase: GenericArcPhaseSchema,
        action: z.string().default(""),
        done: z.boolean().default(false),
      }),
    )
    .default([
      { phase: "opening", action: "抛核心期待 + 第一个钩子；解决紧急问题并产生第一期待", done: false },
      { phase: "mid", action: "收钩，抛第二个钩", done: false },
      { phase: "late", action: "收第二个钩，抛第三个小钩", done: false },
      { phase: "ending", action: "收第三个小钩，收束", done: false },
    ]),
});
export type GenericArcTemplate = z.infer<typeof GenericArcTemplateSchema>;

/** 换元候选：期待感 + 矛盾筛选分（人仍选定，低分告警） */
export const AiCandidateScreenScoreSchema = z.object({
  expectClear: z.boolean().default(false),
  expect1Plus3: z.boolean().default(false),
  expectUrgency: z.boolean().default(false),
  expectEnding: z.boolean().default(false),
  conflictHitsProtagonist: z.boolean().default(false),
  conflictDeadEnd: z.boolean().default(false),
  conflictEscalates: z.boolean().default(false),
  note: z.string().default(""),
  /** 0～7；建议 ≥5 再选定 */
  total: z.number().int().min(0).max(7).default(0),
  lowScoreWarned: z.boolean().default(false),
});
export type AiCandidateScreenScore = z.infer<typeof AiCandidateScreenScoreSchema>;

export const SCREEN_SCORE_THRESHOLD = 5;

export function computeAiCandidateScreenScore(
  partial: Omit<AiCandidateScreenScore, "total" | "lowScoreWarned"> & {
    total?: number;
    lowScoreWarned?: boolean;
  },
): AiCandidateScreenScore {
  const flags = [
    partial.expectClear,
    partial.expect1Plus3,
    partial.expectUrgency,
    partial.expectEnding,
    partial.conflictHitsProtagonist,
    partial.conflictDeadEnd,
    partial.conflictEscalates,
  ];
  const total = flags.filter(Boolean).length;
  return AiCandidateScreenScoreSchema.parse({
    ...partial,
    total,
    lowScoreWarned: total < SCREEN_SCORE_THRESHOLD,
  });
}

/** 人设反差→期待感（引用三位一体，不重建表单） */
export const CharacterExpectationContrastSchema = z.object({
  characterName: z.string().default(""),
  contrast: z.string().default(""),
  expectationBoost: z.string().default(""),
  trinityRefOk: z.boolean().nullable().default(null),
});
export type CharacterExpectationContrast = z.infer<typeof CharacterExpectationContrastSchema>;

export const ExpectationReviseItemSchema = z.object({
  id: z.string(),
  label: z.string(),
  done: z.boolean().default(false),
  note: z.string().default(""),
});
export type ExpectationReviseItem = z.infer<typeof ExpectationReviseItemSchema>;

export const DEFAULT_EXPECTATION_REVISE_ITEMS: ExpectationReviseItem[] = [
  { id: "opening_core", label: "开篇 2000～3000 字内亮出核心期待", done: false, note: "" },
  { id: "gold_chapter", label: "导语+开篇 300～500 字定生死", done: false, note: "" },
  { id: "small_len", label: "小期待 ≤1000 字快抛快收", done: false, note: "" },
  { id: "no_side", label: "短篇无支线；情节围绕核心期待", done: false, note: "" },
  { id: "far_remind", label: "远期待有反复拉紧（防遗忘）", done: false, note: "" },
  { id: "deus_ex", label: "无机械降神；冲突爆发/升级合理", done: false, note: "" },
  { id: "no_winwin", label: "反派彻底服软/悲惨收尾；无合作共赢憋屈", done: false, note: "" },
  { id: "routine_vary", label: "核心循环有变化（感情/友情线等）", done: false, note: "" },
  { id: "char_align", label: "人设与期待未脱节", done: false, note: "" },
  { id: "mid_immersion", label: "中期有代入期待（具体获得）", done: false, note: "" },
];

/** 4.md 九步工作流（故事梗概阶段） */
export const ExpectationConflictWorkflowSchema = z.object({
  schemaVersion: z.string().default("nines-4.md/1"),
  synopsis: z.string().default(""),
  logline: z.string().default(""),
  design: ExpectationDesign1Plus3Schema.default({}),
  conflicts: z.array(ConflictDesignSchema).default([]),
  pairing: ExpectationConflictPairingSchema.default({}),
  coolReverse: CoolPointReversePlanSchema.default({}),
  arc: GenericArcTemplateSchema.default({}),
  characterContrast: z.array(CharacterExpectationContrastSchema).default([]),
  reviseChecklist: z
    .array(ExpectationReviseItemSchema)
    .default(DEFAULT_EXPECTATION_REVISE_ITEMS),
  currentStep: z.number().int().min(1).max(9).default(1),
  notes: z.string().default(""),
});
export type ExpectationConflictWorkflow = z.infer<typeof ExpectationConflictWorkflowSchema>;

/** 拆书结果完整结构（参数模板 11 模块）——与课程知识点 13 一一对应 */
export const DissectParamsBodySchema = z.object({
  schemaVersion: z.string().default("nines-2.md/1"),
  purpose: DissectPurposeSchema.default("full_params"),
  sourceDocId: z.string().optional(),
  sourceTitle: z.string().optional(),
  textCheck: TextEncodingCheckSchema.default({}),

  /** 1. 基本信息/选题 */
  basic: z
    .object({
      synopsis: z.string().default(""),
      genre: z.string().default(""),
      typeLabel: z.string().default(""), // 长篇/短篇/短剧/漫剧…
      approxWords: z.number().int().nonnegative().optional(),
    })
    .default({}),

  /** 2. 期待感：大期待 + 小期待（4.md 可选 design 深化） */
  expectations: z
    .object({
      big: z.string().default(""),
      small: z.array(z.string()).default([]),
      design: ExpectationDesign1Plus3Schema.optional(),
    })
    .default({}),

  /** 3. 故事设定 */
  setting: z
    .object({
      background: z.string().default(""),
      protagonist: z.string().default(""),
      supporting: z.array(z.string()).default([]),
    })
    .default({}),

  /** 4. 故事脉络/核心内容（≠ 核心梗） */
  storyline: z
    .object({
      coreContent: z.string().default(""),
      note: z.string().default("此处「核心内容」不是核心梗定义"),
    })
    .default({}),

  /** 5. 核心冲突（可多个；4.md 可选 designs 深化） */
  conflicts: z.array(z.string()).default([]),
  conflictDesigns: z.array(ConflictDesignSchema).default([]),

  /** 6. 情绪曲线 */
  emotionCurve: z.array(EmotionCurvePointSchema).default([]),

  /** 7. 人物关系 */
  relationships: z
    .array(
      z.object({
        from: z.string(),
        to: z.string(),
        bond: z.string(),
      }),
    )
    .default([]),

  /** 8. 故事反转（可二次/多次） */
  twists: z.array(z.string()).default([]),

  /** 9. 起承转合 */
  qiChengZhuanHe: QiChengZhuanHeSchema.default({}),

  /** 10. 七步法 */
  sevenSteps: UnitSevenStepsSchema.default({}),

  /** 11. 整体节奏/风格 */
  rhythmStyle: z
    .object({
      rhythm: z.string().default(""),
      style: z.string().default(""),
    })
    .default({}),

  /** 单元故事列表（按单元拆，不盲目拆全书） */
  unitStories: z.array(UnitStoryBodySchema).default([]),

  /** 提取出的核心梗（可多条） */
  extractedHooks: z.array(CoreHookFullBodySchema).default([]),

  /** 人工校对状态：AI 拆得不准要校对多遍 */
  proofread: z
    .object({
      comparedWithSource: z.boolean().default(false),
      rounds: z.number().int().default(0),
      issues: z.array(z.string()).default([]),
    })
    .default({}),

  favoriteWorthDeep: z.array(z.string()).default([]), // 写得好、值得深拆的单元 id/标题
});
export type DissectParamsBody = z.infer<typeof DissectParamsBodySchema>;
