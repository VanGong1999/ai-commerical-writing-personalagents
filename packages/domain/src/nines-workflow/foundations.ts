/** foundations: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";


/* ───────────────────── 提示词：规则 + 指令 ───────────────────── */

/** 人与 AI 认知差四象限（决定沟通策略） */
export const CognitiveGapQuadrantSchema = z.enum([
  "both_know", // 直接沟通
  "human_knows", // 用角色提示词/规则告诉 AI
  "ai_knows", // 提问让 AI 解释
  "neither_knows", // 先提问学习，再建规则
]);
export type CognitiveGapQuadrant = z.infer<typeof CognitiveGapQuadrantSchema>;

export const COGNITIVE_GAP_LABELS: Record<CognitiveGapQuadrant, string> = {
  both_know: "你知道 · AI 也知道 → 直接沟通",
  human_knows: "你知道 · AI 不知道 → 写规则告诉它",
  ai_knows: "你不知道 · AI 知道 → 先提问",
  neither_knows: "双方都不知道 → 先学再建规则",
};

/** 7W 指令补全（避免「去买个西瓜」式含糊指令） */
export const Instruction7WSchema = z.object({
  why: z.string().default(""),
  what: z.string().default(""),
  who: z.string().default(""),
  when: z.string().default(""),
  where: z.string().default(""),
  which: z.string().default(""),
  how: z.string().default(""),
});
export type Instruction7W = z.infer<typeof Instruction7WSchema>;

/** 一次 AI 交互 = 规则（角色提示词）+ 指令（具体命令）+ 双重限定 */
export const PromptComposeSchema = z.object({
  cognitiveGap: CognitiveGapQuadrantSchema.default("both_know"),
  /** 规则：你是谁、按什么方式工作（角色提示词） */
  rules: z.string().default(""),
  /** 指令：本次具体要做什么（由人提意见，不让 AI 乱选） */
  instruction: z.string().default(""),
  sevenW: Instruction7WSchema.default({}),
  /** 示例：仿节奏、仿情绪；必须能代表用户自己的想法 */
  examples: z.array(z.string()).default([]),
  /** 双重限定：要什么 */
  want: z.array(z.string()).default([]),
  /** 双重限定：不要什么（如「不要科幻」） */
  avoid: z.array(z.string()).default([]),
  /** 是否用 Markdown + 引用符包裹大批量原文 */
  wrapSourceInBlockquote: z.boolean().default(true),
  sourceExcerpt: z.string().optional(),
  notes: z.string().optional(),
});
export type PromptCompose = z.infer<typeof PromptComposeSchema>;

/* ───────────────────── 生成控长策略 ───────────────────── */

/** AI 单次优质输出约 2000～3000 汉字；用情节点个数控长，不用精确字数 */
export const GenerationPolicySchema = z.object({
  /** 建议单次汉字带宽下限 */
  minChars: z.number().int().default(2000),
  /** 建议单次汉字带宽上限 */
  maxChars: z.number().int().default(3000),
  /** 本次要覆盖的情节点个数（主控手段） */
  plotPointCount: z.number().int().min(1).max(12).default(3),
  /** 禁止：一次性全书 / 整篇万字 */
  forbidWholeBook: z.boolean().default(true),
  /** 分段：章 / 集 / 情节点批次 */
  chunkMode: z.enum(["chapter", "episode", "beat_batch"]).default("beat_batch"),
  /** 窗口策略：一类问题一个窗口，混乱/失忆则换窗 */
  windowPolicy: z
    .enum(["one_topic_per_window", "carry_full_context"])
    .default("one_topic_per_window"),
});
export type GenerationPolicy = z.infer<typeof GenerationPolicySchema>;

export const DEFAULT_GENERATION_POLICY: GenerationPolicy = {
  minChars: 2000,
  maxChars: 3000,
  plotPointCount: 3,
  forbidWholeBook: true,
  chunkMode: "beat_batch",
  windowPolicy: "one_topic_per_window",
};

/* ───────────────────── 大纲术语（禁止含糊「大纲」） ───────────────────── */

export const OutlineLevelSchema = z.enum([
  "inspiration", // 灵感 / 故事梗概入口
  "master", // 总纲 = 故事梗概
  "framework", // 框架 = 人设、世界观、文风、金手指等
  "volume", // 卷纲（长篇有；短篇无；中篇有）
  "chapter", // 章纲 = 章节层故事线
  "beat", // 细纲 = 最小单元情节设计
  "draft", // 正文初稿
  "revise", // 修改（节奏、情绪）
]);
export type OutlineLevel = z.infer<typeof OutlineLevelSchema>;

export const OUTLINE_LEVEL_LABELS: Record<OutlineLevel, string> = {
  inspiration: "灵感 / 故事梗概",
  master: "总纲（故事梗概）",
  framework: "框架（人设·世界观·文风）",
  volume: "卷纲",
  chapter: "章纲（故事线·章节安排）",
  beat: "细纲（每章情节设计）",
  draft: "正文初稿",
  revise: "修改（节奏·情绪）",
};

/** 商业文章标准工作流顺序 */
export const COMMERCIAL_WORKFLOW_ORDER: OutlineLevel[] = [
  "inspiration",
  "master",
  "framework",
  "volume",
  "chapter",
  "beat",
  "draft",
  "revise",
];

export const FrameworkOmitFlagsSchema = z.object({
  /** 短篇可省略 */
  omitWorldview: z.boolean().default(false),
  omitPowerSystem: z.boolean().default(false),
  omitFactions: z.boolean().default(false),
  omitGoldFinger: z.boolean().default(false),
  /** 文风和角色通常需要 */
  requireStyle: z.boolean().default(true),
  requireCharacters: z.boolean().default(true),
});
export type FrameworkOmitFlags = z.infer<typeof FrameworkOmitFlagsSchema>;

export const MasterOutlineBodySchema = z.object({
  logline: z.string().default(""),
  genre: z.string().default(""),
  formatHint: z.string().default(""),
  approxWords: z.number().int().nonnegative().optional(),
  coreConflictOneLiner: z.string().default(""),
  bigExpectation: z.string().default(""),
  smallExpectations: z.array(z.string()).default([]),
  /** 4.md：配对/筛选摘要（薄字段回写，完整设计见 ExpectationConflictWorkflow） */
  pairingSummary: z.string().default(""),
  screenScoreSummary: z.string().default(""),
  /** 5.md：情绪节奏摘要（完整设计见 EmotionRhythmWorkflow） */
  emotionRhythmSummary: z.string().default(""),
  /** 6.md：爽点打脸摘要（完整设计见 CoolFaceSlapWorkflow） */
  coolFaceSlapSummary: z.string().default(""),
  /** 8.md：灵感成故事摘要（完整设计见 InspirationToStoryWorkflow） */
  inspirationToStorySummary: z.string().default(""),
  /** 9.md：短篇选题摘要（完整设计见 TopicSelectionWorkflow） */
  topicSelectionSummary: z.string().default(""),
  /** 10.md：人设深度摘要（完整设计见 CharacterDepthWorkflow） */
  characterDepthSummary: z.string().default(""),
  /** 11.md：漫剧管线摘要（完整设计见 ManjuPipelineWorkflow） */
  manjuPipelineSummary: z.string().default(""),
  /** 12.md：漫剧题材轨摘要（完整设计见 ManjuGenreTrackWorkflow） */
  manjuGenreTrackSummary: z.string().default(""),
  /** 13.md：IP 改编摘要（完整设计见 IpAdaptWorkflow） */
  ipAdaptSummary: z.string().default(""),
  /** 14.md：女频长篇深度摘要（完整设计见 FemaleLongDepthWorkflow） */
  femaleLongDepthSummary: z.string().default(""),
  /** 15.md：女频节奏下半摘要 */
  femalePaceDepthSummary: z.string().default(""),
  /** 16.md：考拉流水线摘要 */
  manjuKoalaSummary: z.string().default(""),
  /** 17.md：漫剧进阶二摘要 */
  manjuAdvancedSummary: z.string().default(""),
  /** 实操手册 SOP 摘要 */
  manjuHandbookSummary: z.string().default(""),
  /** 投稿三块摘要 */
  manjuPitchPackSummary: z.string().default(""),
  /** 查理短剧课 Ops 摘要 */
  duanjuCharlieSummary: z.string().default(""),
  /** 狂更猫男频长篇引擎摘要 */
  maleLongEngineSummary: z.string().default(""),
});
export type MasterOutlineBody = z.infer<typeof MasterOutlineBodySchema>;

export const FrameworkBodySchema = z.object({
  charactersBrief: z.string().default(""),
  worldview: z.string().default(""),
  powerSystem: z.string().default(""),
  factions: z.string().default(""),
  goldFinger: z.string().default(""),
  styleRules: z.string().default(""),
  omit: FrameworkOmitFlagsSchema.default({}),
});
export type FrameworkBody = z.infer<typeof FrameworkBodySchema>;

export const ChapterOutlineItemSchema = z.object({
  chapterNo: z.number().int(),
  title: z.string().default(""),
  summary: z.string().default(""),
  unitStoryId: z.string().optional(),
  storylineRole: z.string().default(""), // 主线推进 / 日常缓冲 / 付费卡点…
  hookAtEnd: z.boolean().default(false),
});
export type ChapterOutlineItem = z.infer<typeof ChapterOutlineItemSchema>;

export const BeatSheetItemSchema = z.object({
  chapterNo: z.number().int(),
  beatNo: z.number().int(),
  event: z.string().default(""),
  cause: z.string().default(""),
  change: z.string().default(""),
  emotionDelta: z.string().default(""),
  plotPointIndex: z.number().int().optional(),
});
export type BeatSheetItem = z.infer<typeof BeatSheetItemSchema>;

/* ───────────────────── 单元故事层级 ───────────────────── */

export const StoryScaleSchema = z.enum(["macro", "volume", "unit"]);
export type StoryScale = z.infer<typeof StoryScaleSchema>;

export const STORY_SCALE_LABELS: Record<StoryScale, { label: string; scale: string }> = {
  macro: { label: "大故事（全篇）", scale: "整本书" },
  volume: { label: "中故事（一卷）", scale: "一卷" },
  unit: { label: "小故事（单元）", scale: "约 1 万字 / 1～5 章" },
};

export const UnitStoryBodySchema = z.object({
  id: z.string().default(""),
  title: z.string().default(""),
  scale: StoryScaleSchema.default("unit"),
  chapterRange: z.string().default(""), // 如 1～5 章
  purpose: z.string().default(""), // 拆书目的：故事线 / 细纲 / 人物
  worthDeepDissect: z.boolean().default(false),
  summary: z.string().default(""),
  parentId: z.string().nullable().optional(),
});
export type UnitStoryBody = z.infer<typeof UnitStoryBodySchema>;

/* ───────────────────── 故事七步法（≠ 人设七步） ───────────────────── */

/** 单元故事七步：目标→阻碍→行动→结果→意外→转折→结局 */
export const UNIT_SEVEN_STEP_IDS = [
  "goal",
  "obstacle",
  "action",
  "result",
  "accident",
  "twist",
  "ending",
] as const;

export const UNIT_SEVEN_STEP_LABELS: Record<(typeof UNIT_SEVEN_STEP_IDS)[number], string> = {
  goal: "目标",
  obstacle: "阻碍",
  action: "行动",
  result: "结果（通常先失败）",
  accident: "意外",
  twist: "转折",
  ending: "结局",
};

export const UnitSevenStepsSchema = z.object({
  goal: z.string().default(""),
  obstacle: z.string().default(""),
  action: z.string().default(""),
  /** 前四步通常失败——一下成功就没有爽点 */
  result: z.string().default(""),
  accident: z.string().default(""),
  twist: z.string().default(""),
  ending: z.string().default(""),
  /** 是否为反向拆书验证（读文时） */
  reverseValidate: z.boolean().default(false),
  /** 是否嵌套在更大故事内 */
  nestedUnder: z.string().optional(),
  notes: z.string().optional(),
});
export type UnitSevenSteps = z.infer<typeof UnitSevenStepsSchema>;

export const QiChengZhuanHeSchema = z.object({
  qi: z.string().default(""), // 起
  cheng: z.string().default(""), // 承
  zhuan: z.string().default(""), // 转
  he: z.string().default(""), // 合
  chapterRange: z.string().optional(),
});
export type QiChengZhuanHe = z.infer<typeof QiChengZhuanHeSchema>;

/* ───────────────────── 核心梗 vs 情节卡 ───────────────────── */

export const CoreHookKindSchema = z.enum(["core_hook", "plot_card"]);
export type CoreHookKind = z.infer<typeof CoreHookKindSchema>;

export const CORE_HOOK_KIND_HINTS: Record<CoreHookKind, string> = {
  core_hook: "抽象、可跨题材；只保情绪链条，不锁步骤/人物/场景",
  plot_card: "固定流程菜谱；起因经过结果与人物类型基本写死",
};

export const CoreHookCategorySchema = z.enum(["thrill", "emotion", "twist"]);
export type CoreHookCategory = z.infer<typeof CoreHookCategorySchema>;

export const CORE_HOOK_CATEGORY_LABELS: Record<CoreHookCategory, string> = {
  thrill: "爽点型（扮猪吃老虎 / 临危受命 / 贵族相遇…）",
  emotion: "情感型（英雄救美 / 误会解除 / 共同经历…）",
  twist: "转折型（因祸得福 / 掉悬崖必有奇遇…）",
};

export const CoreHookSizeSchema = z.enum(["L1", "L2", "unit"]);
export type CoreHookSize = z.infer<typeof CoreHookSizeSchema>;

export const CORE_HOOK_SIZE_LABELS: Record<CoreHookSize, string> = {
  L1: "一级梗（整本书，如打败魔王）",
  L2: "二级梗（一级内部：练级/技能/装备/队友）",
  unit: "单元内部梗组合（虐时用其他梗虐，追时用其他梗追）",
};

/** 情绪链条节点 */
export const EmotionChainNodeSchema = z.object({
  label: z.string(),
  side: z.enum(["hurt", "hurter", "shared", "reader"]).default("shared"),
  intensity: z.number().min(-10).max(10).optional(),
});
export type EmotionChainNode = z.infer<typeof EmotionChainNodeSchema>;

/**
 * 扩展核心梗 body（在 entities.CoreHookBody 之上的完整业务字段）。
 * 写入 artifact.bodyJson 时可与旧字段并存。
 */
export const CoreHookFullBodySchema = z.object({
  kind: CoreHookKindSchema.default("core_hook"),
  category: CoreHookCategorySchema.optional(),
  size: CoreHookSizeSchema.default("unit"),
  titleHook: z.string().default(""),
  coreHook: z.string().default(""),
  /** 情绪链条——核心梗真正要跨题材保持的东西 */
  emotionChain: z.array(EmotionChainNodeSchema).default([]),
  tags: z.array(z.string()).default([]),
  motivation: z.string().optional(),
  crisis: z.string().optional(),
  openingStructure: z.string().optional(),
  openingBeats: z.array(z.string()).default([]),
  /** 抽象化痕迹：客栈→公共空间；结伴而行→关系加深 */
  abstractions: z
    .array(z.object({ concrete: z.string(), abstract: z.string() }))
    .default([]),
  conflicts: z.array(z.string()).default([]), // 内部/外部；敌对/竞争
  scores: z
    .object({
      empathy: z.number().optional(),
      thrill: z.number().optional(),
      diff: z.number().optional(),
      motivation: z.number().optional(),
      mainline: z.number().optional(),
    })
    .optional(),
  favorited: z.boolean().default(false),
  note: z.string().optional(),
  riskFlags: z.array(z.string()).default([]),
  /** 若被标为情节卡：固定步骤 */
  plotCardSteps: z.array(z.string()).default([]),
});
export type CoreHookFullBody = z.infer<typeof CoreHookFullBodySchema>;

/* ───────────────────── 追妻火葬场模板 ───────────────────── */

export const ChaseWifePhaseSchema = z.enum(["abuse", "destroy", "chase", "union"]);
export type ChaseWifePhase = z.infer<typeof ChaseWifePhaseSchema>;

export const CHASE_WIFE_PHASE_LABELS: Record<ChaseWifePhase, string> = {
  abuse: "虐（三轮递进：一而再、再而三、三而竭）",
  destroy: "毁（决裂方式）",
  chase: "追（同样三轮：第一轮不行→第二轮不行→第三轮）",
  union: "合（HE / BE；反派含白月光一律无好下场）",
};

export const ChaseWifeRoundSchema = z.object({
  round: z.number().int().min(1).max(3),
  event: z.string().default(""),
  location: z.string().default(""), // 医院/家里/监狱/酒吧/墓地…
  emotionHurt: z.string().default(""),
  emotionHurter: z.string().default(""),
});
export type ChaseWifeRound = z.infer<typeof ChaseWifeRoundSchema>;

export const ChaseWifeTemplateSchema = z.object({
  /** 被伤害方情绪链 */
  hurtChain: z
    .array(z.string())
    .default(["受挫", "期待", "委屈", "积累失望", "决裂"]),
  /** 伤害方情绪链 */
  hurterChain: z
    .array(z.string())
    .default(["忽视/过错", "后知后觉", "幡然醒悟", "悔恨", "付出"]),
  abuseRounds: z.array(ChaseWifeRoundSchema).default([]),
  destroyHow: z.string().default(""),
  chaseRounds: z.array(ChaseWifeRoundSchema).default([]),
  unionEnding: z.enum(["HE", "BE", "open"]).default("HE"),
  villainFate: z.string().default("反派（含白月光）无好下场：被抓或死，无中间态"),
  hasDigBoard: z.boolean().optional(), // 有挖板 / 无挖板变体
  relatedTropes: z.array(z.string()).default(["破镜重圆（相近但有别，需自己看文体会）"]),
  notes: z.string().optional(),
});
export type ChaseWifeTemplate = z.infer<typeof ChaseWifeTemplateSchema>;

/* ───────────────────── 拆书参数模板（11 项完整结构） ───────────────────── */

export const DissectPurposeSchema = z.enum([
  "storyline", // 拆故事线 / 章纲
  "beats", // 拆细纲
  "characters", // 拆人物
  "core_hook", // 提取核心梗
  "style", // 拆文风
  "full_params", // 完整参数
]);
export type DissectPurpose = z.infer<typeof DissectPurposeSchema>;

export const DISSECT_PURPOSE_LABELS: Record<DissectPurpose, string> = {
  storyline: "拆故事线（先看章纲）",
  beats: "拆细纲（选写得好的单元）",
  characters: "拆人物",
  core_hook: "提取核心梗",
  style: "拆文风要素",
  full_params: "完整参数模板（11 项）",
};

export const TextEncodingCheckSchema = z.object({
  encoding: z.enum(["utf8_windows", "utf8_unix", "other", "unknown"]).default("unknown"),
  lineEnding: z.enum(["crlf", "lf", "mixed", "unknown"]).default("unknown"),
  cleanedHierarchyNoise: z.boolean().default(false),
  notes: z.string().optional(),
});
export type TextEncodingCheck = z.infer<typeof TextEncodingCheckSchema>;

export const EmotionCurvePointSchema = z.object({
  beatLabel: z.string().default(""),
  value: z.number().min(-10).max(10),
  note: z.string().optional(),
  /** 5.md：可选标注核心情绪 / 三轮序号 / 展示或告知 */
  coreEmotion: z.string().optional(),
  roundIndex: z.number().int().min(0).max(3).optional(),
  showOrTell: z.enum(["show", "tell", "unknown"]).optional(),
});
export type EmotionCurvePoint = z.infer<typeof EmotionCurvePointSchema>;
