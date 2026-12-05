/** adaptation-methods: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { AiCandidateScreenScoreSchema } from "./expectation-conflict.ts";


/* ───────────────────── 文风提取工作流 ───────────────────── */

export const StyleExtractElementsSchema = z.object({
  atmosphere: z.string().default(""),
  narrativeStructure: z.string().default(""),
  languageStyle: z.string().default(""),
  tone: z.string().default(""),
  lengthComplexity: z.string().default(""),
  pacing: z.string().default(""),
  characterization: z.string().default(""),
  detail: z.string().default(""),
  dialogue: z.string().default(""),
  emotionExpression: z.string().default(""),
});
export type StyleExtractElements = z.infer<typeof StyleExtractElementsSchema>;

export const StyleExtractWorkflowSchema = z.object({
  sourceExcerpt: z.string().default(""),
  aiExtract: StyleExtractElementsSchema.default({}),
  /** 你理解的文风 vs AI 理解的文风是否一致（人工判断） */
  humanAgreesWithAi: z.boolean().nullable().default(null),
  disagreementNotes: z.string().default(""),
  /** 整理成规则后的提示词片段 */
  styleRulesPrompt: z.string().default(""),
  /** 目的：仿写这一篇 / 只要文风相似（一般不直接丢原文，除非洗稿） */
  purpose: z.enum(["imitate_piece", "style_only", "wash"]).default("style_only"),
});
export type StyleExtractWorkflow = z.infer<typeof StyleExtractWorkflowSchema>;

/* ───────────────────── 3.md：方法谱系 ───────────────────── */

/** 行业方法谱系：洗稿 → 仿写 → 融梗 → 改编（难度递增；融梗/改编本课只标谱系） */
export const MethodSpectrumStepSchema = z.enum([
  "wash", // 洗稿 1V1/1VN
  "imitate_coarse", // 仿写粗纺 ≈ 一度
  "imitate_fine", // 仿写精纺
  "swap", // 换元法 1V1
  "merge_tropes", // 融梗 ≥2 本（更高课次）
  "adapt", // 改编 长篇→短篇→剧本（更高课次）
]);
export type MethodSpectrumStep = z.infer<typeof MethodSpectrumStepSchema>;

export const METHOD_SPECTRUM_META: Record<
  MethodSpectrumStep,
  { label: string; difficulty: number; relation: string; lesson3Deep: boolean }
> = {
  wash: {
    label: "洗稿",
    difficulty: 1,
    relation: "1V1 或 1VN；高相似度仿写",
    lesson3Deep: true,
  },
  imitate_coarse: {
    label: "仿写·粗纺",
    difficulty: 2,
    relation: "一度置换范畴",
    lesson3Deep: true,
  },
  imitate_fine: {
    label: "仿写·精纺",
    difficulty: 3,
    relation: "二级置换范畴",
    lesson3Deep: true,
  },
  swap: {
    label: "换元法",
    difficulty: 3,
    relation: "1V1；换背景/人物/道具或核心事件",
    lesson3Deep: true,
  },
  merge_tropes: {
    label: "融梗",
    difficulty: 5,
    relation: "≥2 本融合（本课仅展示谱系）",
    lesson3Deep: false,
  },
  adapt: {
    label: "改编",
    difficulty: 4,
    relation: "长篇→短篇→剧本（本课仅展示谱系）",
    lesson3Deep: false,
  },
};

export const MethodSpectrumStateSchema = z.object({
  selected: MethodSpectrumStepSchema.default("swap"),
  /** 新人默认一度；留级可二度 */
  preferredDegree: z.enum(["once", "twice"]).default("once"),
  /** 入门题材建议：爽文/甜文；不建议虐文 */
  genrePreference: z
    .enum(["爽文", "甜文", "世情", "悬疑", "追妻", "末日", "其他"])
    .default("爽文"),
  avoidSciFi: z.boolean().default(true),
  avoidAbuse: z.boolean().default(true),
  notes: z.string().default(""),
});
export type MethodSpectrumState = z.infer<typeof MethodSpectrumStateSchema>;

/* ───────────────────── 3.md：六大元素 ───────────────────── */

export const SixElementKeySchema = z.enum([
  "event", // 事件/故事
  "structure", // 结构（视角、时间线、节奏）
  "subject", // 主体/价值观
  "background", // 背景
  "character", // 人物
  "prop", // 道具（含路人甲/气氛组）
]);
export type SixElementKey = z.infer<typeof SixElementKeySchema>;

export const SIX_ELEMENT_LABELS: Record<SixElementKey, string> = {
  event: "事件（故事）",
  structure: "结构",
  subject: "主体（价值观）",
  background: "背景",
  character: "人物",
  prop: "道具",
};

export const SIX_ELEMENT_KEYS: SixElementKey[] = [
  "event",
  "structure",
  "subject",
  "background",
  "character",
  "prop",
];

export const SixElementRowSchema = z.object({
  key: SixElementKeySchema,
  source: z.string().default(""),
  target: z.string().default(""),
  /** 一度通常不换 event；二度必须换 event */
  swappable: z.boolean().default(true),
  note: z.string().default(""),
});
export type SixElementRow = z.infer<typeof SixElementRowSchema>;

export const SixElementsMappingSchema = z.object({
  degree: z.enum(["once", "twice"]).default("once"),
  rows: z
    .array(SixElementRowSchema)
    .default(
      SIX_ELEMENT_KEYS.map((key) => ({
        key,
        source: "",
        target: "",
        swappable: key !== "subject",
        note: "",
      })),
    ),
  /** 换皮不换骨风险提示（如只换道具不换结构） */
  skinOnlyRisk: z.boolean().default(false),
});
export type SixElementsMapping = z.infer<typeof SixElementsMappingSchema>;

export function defaultSixElementsMapping(
  degree: "once" | "twice" = "once",
): SixElementsMapping {
  return SixElementsMappingSchema.parse({
    degree,
    rows: SIX_ELEMENT_KEYS.map((key) => ({
      key,
      source: "",
      target: "",
      // 一度：不换核心事件；主体通常少换
      swappable:
        degree === "once" ? key !== "event" && key !== "subject" : key !== "subject",
      note:
        degree === "once" && key === "event"
          ? "一度置换：核心事件保持不变"
          : degree === "twice" && key === "event"
            ? "二度置换：必须替换核心事件"
            : "",
    })),
  });
}

/* ───────────────────── 3.md：洗稿分段迭代（定基调） ───────────────────── */

export const WashSegmentSchema = z.object({
  index: z.number().int().min(0),
  sourceExcerpt: z.string().default(""),
  output: z.string().default(""),
  /** 第一步锁定后，后续段继承 */
  inheritsBaseTone: z.boolean().default(true),
  done: z.boolean().default(false),
});
export type WashSegment = z.infer<typeof WashSegmentSchema>;

export const WashSegmentWorkflowSchema = z.object({
  /** 第一步定基调：字数、节奏、风格一致；人物可换名/职业 */
  baseTonePrompt: z
    .string()
    .default("核心点：字数、节奏、风格保持一致。人物可以换（换名字或换职业）。"),
  baseToneLocked: z.boolean().default(false),
  baseToneOutput: z.string().default(""),
  /** 人设仅作 AI 校验，洗稿通常不改正设定 */
  characterCheckNames: z.array(z.string()).default([]),
  /** 原文预处理：建议 ≤2 万字；每段 1500～3000 */
  sourceWordCap: z.number().int().default(20000),
  segmentMaxChars: z.number().int().default(3000),
  segments: z.array(WashSegmentSchema).default([]),
  /** 查看 AI 思考过程（人工勾选确认） */
  reviewedThinking: z.boolean().default(false),
  /** 关联 StyleExtract purpose=wash，不重复文风字段 */
  notes: z.string().default(""),
});
export type WashSegmentWorkflow = z.infer<typeof WashSegmentWorkflowSchema>;

/* ───────────────────── 3.md：节奏量化（与 GenerationPolicy 并存） ───────────────────── */

/**
 * 短篇通用节奏目标（3.md）。
 * 注意：GenerationPolicy 管「单次 AI 输出带宽」；RhythmQuant 管「整篇故事节奏目标」。
 */
export const RhythmQuantSchema = z.object({
  targetChapters: z.number().int().default(12),
  charsPerChapter: z.number().int().default(800),
  plotPointsPerChapterMin: z.number().int().default(6),
  plotPointsPerChapterMax: z.number().int().default(8),
  charsPerPlotPointMin: z.number().int().default(50),
  charsPerPlotPointMax: z.number().int().default(200),
  /** 实际统计（拆书/成稿后填） */
  actualChapters: z.number().int().optional(),
  actualPlotPointsPerChapter: z.array(z.number().int()).default([]),
  notes: z.string().default(""),
});
export type RhythmQuant = z.infer<typeof RhythmQuantSchema>;

export const DEFAULT_RHYTHM_QUANT: RhythmQuant = {
  targetChapters: 12,
  charsPerChapter: 800,
  plotPointsPerChapterMin: 6,
  plotPointsPerChapterMax: 8,
  charsPerPlotPointMin: 50,
  charsPerPlotPointMax: 200,
  actualPlotPointsPerChapter: [],
  notes: "",
};

/* ───────────────────── 3.md：情绪上下行对照 ───────────────────── */

export const EmotionSlopeSchema = z.enum(["up", "down", "flat"]);
export type EmotionSlope = z.infer<typeof EmotionSlopeSchema>;

export const EMOTION_SLOPE_LABELS: Record<EmotionSlope, string> = {
  up: "上行（正向）",
  down: "下行（负向）",
  flat: "平",
};

export const EmotionSlopeCompareItemSchema = z.object({
  chapterNo: z.number().int(),
  sourceSlope: EmotionSlopeSchema.default("flat"),
  sourceNote: z.string().default(""),
  newSlope: EmotionSlopeSchema.default("flat"),
  newNote: z.string().default(""),
  /** 斜率不一致则偏离 */
  aligned: z.boolean().default(true),
  regenerated: z.boolean().default(false),
});
export type EmotionSlopeCompareItem = z.infer<typeof EmotionSlopeCompareItemSchema>;

export const EmotionSlopeCompareSchema = z.object({
  items: z.array(EmotionSlopeCompareItemSchema).default([]),
  /** 仿的重点是情绪，不要偏 */
  principleNote: z
    .string()
    .default("仿写重点是情绪起伏方式与原文对应（上行/下行），偏离则重新生成该节点。"),
});
export type EmotionSlopeCompare = z.infer<typeof EmotionSlopeCompareSchema>;

/* ───────────────────── 3.md：拆书四层 + 有效情节点互校 ───────────────────── */

/** 叠在 DissectParamsBody 之上的四层目的，不重复 11 项字段 */
export const DissectFourLayersSchema = z.object({
  comprehensiveDone: z.boolean().default(false), // 综合→故事梗概
  chapterOutlineDone: z.boolean().default(false), // 章纲→故事线
  beatAndRhythmDone: z.boolean().default(false), // 细纲+节奏→有效情节点
  characterDone: z.boolean().default(false), // 人设按需
  /** 有效情节点：删了故事就断 */
  effectivePlotPoints: z
    .array(
      z.object({
        chapterNo: z.number().int(),
        beatNo: z.number().int().optional(),
        text: z.string().default(""),
        whyCritical: z.string().default(""), // 推动主线/改变人物/引爆或解决冲突
      }),
    )
    .default([]),
  /** 细纲与节奏两遍互校 */
  crossCheckNote: z.string().default(""),
  crossCheckPassed: z.boolean().nullable().default(null),
});
export type DissectFourLayers = z.infer<typeof DissectFourLayersSchema>;

/* ───────────────────── 3.md：人物三位一体 + 三字经 ───────────────────── */

export const CharacterTrinitySchema = z.object({
  name: z.string().default(""),
  role: z.enum(["protagonist", "supporting", "extra"]).default("protagonist"),
  background: z.string().default(""),
  personality: z.string().default(""),
  behavior: z.string().default(""),
  /** 反差记忆点 */
  contrast: z.string().default(""),
  /** 背景→性格→行为是否自洽 */
  trinityOk: z.boolean().nullable().default(null),
});
export type CharacterTrinity = z.infer<typeof CharacterTrinitySchema>;

export const CharacterSanzijingSchema = z.object({
  /** 人物皮加缺点 */
  skinPlusFlaw: z.string().default(""),
  /** 配角弱加特征 */
  supportingTrait: z.string().default(""),
  /** 显身份，服饰定 */
  identityViaCostume: z.string().default(""),
  /** 微起伏，写成长 */
  microGrowth: z.string().default(""),
  /** 记忆点口头禅 */
  catchphrase: z.string().default(""),
});
export type CharacterSanzijing = z.infer<typeof CharacterSanzijingSchema>;

/* ───────────────────── 3.md：质检优先级 ───────────────────── */

export const QcPriorityItemSchema = z.object({
  id: z.string(),
  label: z.string(),
  done: z.boolean().default(false),
  note: z.string().default(""),
});
export type QcPriorityItem = z.infer<typeof QcPriorityItemSchema>;

export const QcPriorityChecklistSchema = z.object({
  /** P1 致命：逻辑/人设/核心矛盾——AI 可辅约 90%；4.md 挂载期待感+矛盾子项 */
  p1Framework: z
    .array(QcPriorityItemSchema)
    .default([
      { id: "logic", label: "逻辑自洽", done: false, note: "" },
      { id: "character_break", label: "人设未崩", done: false, note: "" },
      { id: "core_conflict", label: "核心矛盾/设定成立", done: false, note: "" },
      { id: "mainline", label: "主线目标清晰且贯穿", done: false, note: "" },
      { id: "world_consistent", label: "世界观自洽（如有）", done: false, note: "" },
      { id: "foreshadow_p1", label: "关键伏笔可回收", done: false, note: "" },
      { id: "expect_1plus3", label: "期待感 1+3 成立（4.md）", done: false, note: "" },
      { id: "conflict_six", label: "冲突六要素齐（4.md）", done: false, note: "" },
      { id: "opening_reveal", label: "开篇亮核心期待（4.md）", done: false, note: "" },
      { id: "anti_deus_ex", label: "无机械降神（4.md）", done: false, note: "" },
    ]),
  /** P2 重点：情绪/节奏/伏笔——必须人工（含 5.md 子项，不另建质检体系） */
  p2EmotionRhythm: z
    .array(QcPriorityItemSchema)
    .default([
      { id: "emotion", label: "情绪走向对（上下行）", done: false, note: "" },
      { id: "rhythm", label: "节奏不拖（章数/情节点密度）", done: false, note: "" },
      { id: "foreshadow", label: "伏笔已收回", done: false, note: "" },
      { id: "show_dont_tell", label: "展示而非告知（无「他感到/他觉得」堆砌）·5.md", done: false, note: "" },
      { id: "three_round", label: "三轮拉扯成立（阻碍递进）·5.md", done: false, note: "" },
      { id: "control_group", label: "以事见人有对照/气氛强化·5.md", done: false, note: "" },
      { id: "pace_zhangchi", label: "张弛交替（禁单调递增/属性飘忽）·5.md", done: false, note: "" },
      { id: "pace_jinhuan", label: "紧缓元素匹配情绪（六要素）·5.md", done: false, note: "" },
      { id: "cool12_stack", label: "cool12 多梗叠加≥2·6.md", done: false, note: "" },
      { id: "face_slap_premise", label: "打脸四前提齐全·6.md", done: false, note: "" },
      { id: "info_gap", label: "信息差矩阵与阶段一致·6.md", done: false, note: "" },
      { id: "immersion_five", label: "代入感五维已诊断·6.md", done: false, note: "" },
      { id: "structure_level_done", label: "结构四层级已判层·8.md", done: false, note: "" },
      { id: "scene_four_render", label: "细纲四描写齐全·8.md", done: false, note: "" },
      { id: "early_forgive", label: "追妻未过早原谅·8.md", done: false, note: "" },
      { id: "intro_200", label: "知乎导语~200字未过塞·9.md", done: false, note: "" },
      { id: "master_beats_11_13", label: "全书故事情节11–13·9.md", done: false, note: "" },
      { id: "visual_sense_check", label: "画面感/五觉处刑验收·9.md", done: false, note: "" },
      { id: "soul_probe", label: "灵魂三问已过·10.md", done: false, note: "" },
      { id: "hand_edit_12", label: "短篇手搓十二步·10.md", done: false, note: "" },
      { id: "foreshadow_recovered", label: "伏笔已回收·10.md", done: false, note: "" },
      { id: "coarse_outline", label: "粗纲已排序·11.md", done: false, note: "" },
      { id: "ep_rhythm", label: "集纲节奏已对齐·11.md", done: false, note: "" },
      { id: "reject_three", label: "拒稿三检·11.md", done: false, note: "" },
      { id: "genre_track", label: "升级/反套路/后悔轨·12.md", done: false, note: "" },
      { id: "benchmark_50k", label: "对标收藏>5万·12.md", done: false, note: "" },
      { id: "adapt_anchor", label: "IP锚定四要素·13.md", done: false, note: "" },
      { id: "unit_cut_tight", label: "单元紧段已筛·13.md", done: false, note: "" },
      { id: "av_verify", label: "视听验证·13.md", done: false, note: "" },
      { id: "female_topic_hazards", label: "女频选题六雷区·14.md", done: false, note: "" },
      { id: "retention_nodes", label: "留存四节点·14.md", done: false, note: "" },
      { id: "eight_reports", label: "八类写前报告·14.md", done: false, note: "" },
      { id: "pace_curve", label: "节奏曲线报告·15.md", done: false, note: "" },
      { id: "female_monetize", label: "女频变现方案·15.md", done: false, note: "" },
      { id: "serial_monitor", label: "连载监控·15.md", done: false, note: "" },
      { id: "koala_rolling", label: "考拉滚动交稿·16.md", done: false, note: "" },
      { id: "act100_tasks", label: "百集四幕任务·17.md", done: false, note: "" },
      { id: "episode_hooks", label: "开场/集尾钩子·17.md", done: false, note: "" },
      { id: "handbook_ep10_verdict", label: "前十能不能用·手册SOP", done: false, note: "" },
      { id: "handbook_script_format", label: "剧本规格闸·手册SOP", done: false, note: "" },
      { id: "handbook_pitch_pack", label: "投稿三块·手册SOP", done: false, note: "" },
      { id: "charlie_beat20_names", label: "查理20拍名对齐·短剧", done: false, note: "" },
      { id: "charlie_revise20", label: "修改20法则·短剧", done: false, note: "" },
      { id: "charlie_product_lock", label: "产品锁三原则·短剧", done: false, note: "" },
    ]),
  /** P3：用词/AI 味/语言——挂 DeAiWorkbench */
  p3Language: z
    .array(QcPriorityItemSchema)
    .default([
      { id: "wording", label: "用词与台词", done: false, note: "" },
      { id: "ai_taste", label: "去 AI 味（见五维精修）", done: false, note: "" },
      { id: "punctuation", label: "标点等细节（影响检测）", done: false, note: "" },
    ]),
  selfReviseRounds: z.number().int().min(0).default(0),
  editorReviseRounds: z.number().int().min(0).default(0),
  /** 改太多=框架有问题 */
  frameworkSuspect: z.boolean().default(false),
  /** 禁止 AI 直出交稿 */
  humanReviewed: z.boolean().default(false),
  selfDissectCompareNote: z.string().default(""),
});
export type QcPriorityChecklist = z.infer<typeof QcPriorityChecklistSchema>;

/* ───────────────────── 换元法七步工作流（3.md 深化；兼容 2.md 薄字段） ───────────────────── */

export const SwapCandidateSchema = z.object({
  id: z.string(),
  summary: z.string(),
  degree: z.enum(["once", "twice"]).default("once"),
  selected: z.boolean().default(false),
  /** 方案级六元素摘要 */
  sixElementsBrief: z.string().default(""),
  background: z.string().default(""),
  event: z.string().default(""),
  prop: z.string().default(""),
  characterRelations: z.string().default(""),
  /** AI 核心事件是否偏老套（人判） */
  eventFeelsStale: z.boolean().nullable().default(null),
  /** 4.md：期待感+矛盾筛选分（人仍选定；低分告警） */
  screenScore: AiCandidateScreenScoreSchema.optional(),
});
export type SwapCandidate = z.infer<typeof SwapCandidateSchema>;

export const BeatSwapBatchItemSchema = z.object({
  chapterNo: z.number().int(),
  done: z.boolean().default(false),
  note: z.string().default(""),
  batchIndex: z.number().int().optional(),
});
export type BeatSwapBatchItem = z.infer<typeof BeatSwapBatchItemSchema>;
