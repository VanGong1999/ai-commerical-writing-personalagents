/** female-long: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 14.md：女频长篇深度 FemaleLongDepthWorkflow ───────────────────── */

export const FemaleTrackTierSchema = z.enum(["core", "potential", "cold"]);
export type FemaleTrackTier = z.infer<typeof FemaleTrackTierSchema>;

/** 讲义女主四技巧 */
export const FEMALE_HEROINE_CRAFT = ["反差感", "成长线", "特长", "小缺点"] as const;
/** 讲义男主四技巧 */
export const FEMALE_HERO_CRAFT = ["双强", "细节偏爱", "疏而不油", "软肋"] as const;

/** 子赛道占比提示（写死常量，源自知识库文案） */
export const FEMALE_SUBTRACK_HINTS: Record<string, string> = {
  现言: "约45%·核心赛道",
  古言: "约38%·核心赛道",
  年代: "约12%·潜力",
  仙侠: "约3%·偏冷需差异化",
  其他: "自填差异化理由",
};

export const FemaleTrackPickSchema = z.object({
  tier: FemaleTrackTierSchema.optional(),
  subTrack: z.string().default(""),
  marketHot: z.string().default(""),
  strength: z.string().default(""),
  differentiation: z.string().default(""),
  dreamHook: z.string().default(""),
  healHook: z.string().default(""),
  mixElements: z.boolean().default(false),
  charDiff: z.boolean().default(false),
  plotDiff: z.boolean().default(false),
  dualPov: z.boolean().default(false),
});
export type FemaleTrackPick = z.infer<typeof FemaleTrackPickSchema>;

export const TopicSixHazardsSchema = z.object({
  noCold: z.boolean().default(false),
  noHomogen: z.boolean().default(false),
  noTooBig: z.boolean().default(false),
  noTooSmall: z.boolean().default(false),
  capabilityMatch: z.boolean().default(false),
  noHardHotword: z.boolean().default(false),
});
export type TopicSixHazards = z.infer<typeof TopicSixHazardsSchema>;

export const FemaleCharCardSchema = z.object({
  id: z.string(),
  role: z.enum(["heroine", "hero", "support_pos", "support_neg"]),
  name: z.string().default(""),
  craftNote: z.string().default(""),
  bio: z.string().default(""),
});
export type FemaleCharCard = z.infer<typeof FemaleCharCardSchema>;

export const FemaleCharCraftSchema = z.object({
  heroineCraft: z.array(z.string()).default([]),
  heroCraft: z.array(z.string()).default([]),
  cards: z.array(FemaleCharCardSchema).default([]),
  minBioChars: z.number().int().default(300),
});
export type FemaleCharCraft = z.infer<typeof FemaleCharCraftSchema>;

export const CharFiveHazardsSchema = z.object({
  noCollapse: z.boolean().default(false),
  noHeroTool: z.boolean().default(false),
  noSaint: z.boolean().default(false),
  noHomogen: z.boolean().default(false),
  noFloating: z.boolean().default(false),
  gold500Hint: z.string().default("黄金500字开篇：背景+冲突+目标+特质"),
});
export type CharFiveHazards = z.infer<typeof CharFiveHazardsSchema>;

export const SubPlotRowSchema = z.object({
  id: z.string(),
  label: z.string().default(""),
  volumeShare: z.number().min(0).max(1).default(0.2),
  closedLoop: z.boolean().default(false),
});
export type SubPlotRow = z.infer<typeof SubPlotRowSchema>;

export const FEMALE_MID_NODE_LABELS = [
  "5–10章",
  "30–50章",
  "60–70章",
  "80–90章",
  "90–100章",
  "101–150章",
] as const;

export const MainSubPlotArchSchema = z.object({
  mainline: z.string().default(""),
  stageGoals: z.array(z.string()).default([]),
  subPlots: z.array(SubPlotRowSchema).default([]),
  nodeCh1: z.string().default(""),
  nodeCh10: z.string().default(""),
  nodeCh50: z.string().default(""),
  nodeCh100: z.string().default(""),
  /** 中期节点勾选（不强制全文） */
  nodeMid: z.array(z.string()).default([]),
  archOutline: z.string().default(""),
  minOutlineChars: z.number().int().default(800),
});
export type MainSubPlotArch = z.infer<typeof MainSubPlotArchSchema>;

export const RetentionGateSchema = z.object({
  ch1: z.number().min(0).max(100).default(70),
  ch10: z.number().min(0).max(100).default(55),
  ch50: z.number().min(0).max(100).default(40),
  ch100: z.number().min(0).max(100).default(35),
  targetsLocked: z.boolean().default(false),
});
export type RetentionGate = z.infer<typeof RetentionGateSchema>;

export const EIGHT_PREWRITE_LABELS = [
  "人物关系递进",
  "情绪节奏曲线",
  "架构报告",
  "大纲",
  "总纲",
  "集纲",
  "伏笔填埋",
  "复现递进",
] as const;

export const EightPrewriteReportsSchema = z.object({
  items: z
    .array(
      z.object({
        id: z.string(),
        label: z.string(),
        done: z.boolean().default(false),
        note: z.string().default(""),
        linkedKey: z.string().default(""),
      }),
    )
    .default(
      EIGHT_PREWRITE_LABELS.map((label, i) => ({
        id: `er${i + 1}`,
        label,
        done: false,
        note: "",
        linkedKey: "",
      })),
    ),
});
export type EightPrewriteReports = z.infer<typeof EightPrewriteReportsSchema>;

export const ArchSixHazardsSchema = z.object({
  mainFocused: z.boolean().default(false),
  subClosed: z.boolean().default(false),
  emotionDriven: z.boolean().default(false),
  logicSupport: z.boolean().default(false),
  noBranchFlood: z.boolean().default(false),
  nodePlanned: z.boolean().default(false),
});
export type ArchSixHazards = z.infer<typeof ArchSixHazardsSchema>;

/**
 * 架构六雷区标签对齐讲义 §5.7（字段 id 保留）
 * mainFocused=非主线模糊 / subClosed=非副线抢戏 / emotionDriven=非拖沓
 * logicSupport=冲突有逻辑 / noBranchFlood=伏笔可回收 / nodePlanned=结局不烂尾
 */
export const ARCH_SIX_HAZARD_LABELS: Record<keyof ArchSixHazards, string> = {
  mainFocused: "非主线模糊",
  subClosed: "非副线抢戏",
  emotionDriven: "非拖沓",
  logicSupport: "冲突有逻辑",
  noBranchFlood: "伏笔可回收",
  nodePlanned: "结局不烂尾",
};

export const IndustrySelfChecklistSchema = z.object({
  boutiqueTrend: z.boolean().default(false),
  auditTighten: z.boolean().default(false),
  conflictCoolDown: z.boolean().default(false),
  aiManjuTrend: z.boolean().default(false),
});
export type IndustrySelfChecklist = z.infer<typeof IndustrySelfChecklistSchema>;

/* ─── 15.md：节奏下半 paceDepth（嵌 Depth） ─── */

export const PACE_NODE_KINDS = [
  "small",
  "big",
  "buffer",
  "heal",
  "hook",
  "pay_core",
  "pay_minor",
  "foreshadow_plant",
  "foreshadow_pay",
] as const;

export const FemalePaceNodeSchema = z.object({
  id: z.string(),
  chapter: z.number().int().positive().default(1),
  kind: z.enum(PACE_NODE_KINDS).default("small"),
  note: z.string().default(""),
});
export type FemalePaceNode = z.infer<typeof FemalePaceNodeSchema>;

export const FemalePacePhaseSchema = z.object({
  name: z.enum(["early", "mid", "late"]),
  chapterRange: z.string().default(""),
  smallCoolEvery: z.string().default(""),
  bigCoolAt: z.array(z.number().int()).default([]),
  bufferEvery: z.number().int().positive().default(20),
});
export type FemalePacePhase = z.infer<typeof FemalePacePhaseSchema>;

export const FemalePaceSixHazardsSchema = z.object({
  noVacuum15: z.boolean().default(false),
  noStackCool: z.boolean().default(false),
  noMidSoft: z.boolean().default(false),
  noRushEnd: z.boolean().default(false),
  noSlowOpen: z.boolean().default(false),
  genreMatch: z.boolean().default(false),
});
export type FemalePaceSixHazards = z.infer<typeof FemalePaceSixHazardsSchema>;

export const FemalePaceCurveReportSchema = z.object({
  totalWordsPlan: z.number().int().nonnegative().default(500000),
  genreSub: z.string().default(""),
  phases: z
    .array(FemalePacePhaseSchema)
    .default([
      {
        name: "early",
        chapterRange: "1–50",
        smallCoolEvery: "8–10",
        bigCoolAt: [50],
        bufferEvery: 20,
      },
      {
        name: "mid",
        chapterRange: "51–100",
        smallCoolEvery: "10–12",
        bigCoolAt: [100],
        bufferEvery: 15,
      },
      {
        name: "late",
        chapterRange: "101+",
        smallCoolEvery: "12",
        bigCoolAt: [],
        bufferEvery: 10,
      },
    ]),
  nodes: z.array(FemalePaceNodeSchema).default([]),
  paceOutlineText: z.string().default(""),
  minOutlineChars: z.number().int().default(600),
  hazards: FemalePaceSixHazardsSchema.default({}),
});
export type FemalePaceCurveReport = z.infer<typeof FemalePaceCurveReportSchema>;

export const FEMALE_EMOTION_KINDS = ["爽感", "共情", "治愈", "遗憾弥补"] as const;

export const FemaleEmotionSampleSchema = z.object({
  emotion: z.enum(FEMALE_EMOTION_KINDS),
  methods: z.array(z.string()).default([]),
  text: z.string().default(""),
  minChars: z.number().int().default(300),
});
export type FemaleEmotionSample = z.infer<typeof FemaleEmotionSampleSchema>;

export const FemaleEmotionLabSchema = z.object({
  samples: z
    .array(FemaleEmotionSampleSchema)
    .default(
      FEMALE_EMOTION_KINDS.map((emotion) => ({
        emotion,
        methods: [],
        text: "",
        minChars: 300,
      })),
    ),
});
export type FemaleEmotionLab = z.infer<typeof FemaleEmotionLabSchema>;

export const FemaleDetailLabSchema = z.object({
  personaDetail: z.string().default(""),
  sceneSensory: z.string().default(""),
  microReaction: z.string().default(""),
  minChars: z.number().int().default(150),
});
export type FemaleDetailLab = z.infer<typeof FemaleDetailLabSchema>;

export const FemaleRiskAvoidListSchema = z.object({
  items: z
    .array(z.object({ id: z.string(), text: z.string(), category: z.string().default("") }))
    .default([]),
  minCount: z.number().int().default(10),
  selfReviewHours: z.union([z.literal(24), z.literal(48)]).default(24),
});
export type FemaleRiskAvoidList = z.infer<typeof FemaleRiskAvoidListSchema>;

export const FemaleMonetizePlanSchema = z.object({
  platform: z.enum(["阅文", "番茄", "晋江", ""]).default(""),
  stockChapters: z.number().int().nonnegative().default(0),
  dailyWordsMin: z.number().int().nonnegative().default(0),
  payCoreEvery: z.string().default("10–20"),
  payMinorEvery: z.string().default("5–8"),
  chaptersPerEpisode: z.string().default("10–15"),
  adaptFragment: z.string().default(""),
  planItems: z.array(z.string()).default([]),
  minPlanItems: z.number().int().default(8),
  minAdaptChars: z.number().int().default(300),
});
export type FemaleMonetizePlan = z.infer<typeof FemaleMonetizePlanSchema>;

export const FemaleSerialMonitorSchema = z.object({
  actualCh1: z.number().min(0).max(100).optional(),
  actualCh10: z.number().min(0).max(100).optional(),
  actualCh50: z.number().min(0).max(100).optional(),
  actualCh100: z.number().min(0).max(100).optional(),
  backupPlanFast: z.string().default(""),
  backupPlanSlow: z.string().default(""),
  weeklyReviewNoted: z.boolean().default(false),
});
export type FemaleSerialMonitor = z.infer<typeof FemaleSerialMonitorSchema>;

export const FemalePaceDepthSchema = z.object({
  curve: FemalePaceCurveReportSchema.default({}),
  emotionLab: FemaleEmotionLabSchema.default({}),
  detailLab: FemaleDetailLabSchema.default({}),
  riskList: FemaleRiskAvoidListSchema.default({}),
  monetize: FemaleMonetizePlanSchema.default({}),
  serial: FemaleSerialMonitorSchema.default({}),
});
export type FemalePaceDepth = z.infer<typeof FemalePaceDepthSchema>;

/** 狂更猫女频四换三（挂 Depth，链 swap；不另起换元） */
export const FemaleFourSwapThreeSchema = z.object({
  /** 对标四要素 */
  baseBackground: z.string().default(""),
  baseCharacter: z.string().default(""),
  baseGoldFinger: z.string().default(""),
  baseMainline: z.string().default(""),
  /** 换三勾选（主线默认保留/只读锁） */
  swapBackground: z.boolean().default(true),
  swapCharacter: z.boolean().default(true),
  swapGoldFinger: z.boolean().default(true),
  /** 主线只读锁：优先保留主线本质 */
  mainlineLocked: z.boolean().default(true),
  swappedBackground: z.string().default(""),
  swappedCharacter: z.string().default(""),
  swappedGoldFinger: z.string().default(""),
  note: z.string().default("四换三：背景/人设/金手指/主线，优先保留主线本质"),
});
export type FemaleFourSwapThree = z.infer<typeof FemaleFourSwapThreeSchema>;

export const FemaleLongDepthWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-14.md/1").default("nines-14.md/1"),
  currentStep: z.number().int().min(0).max(10).default(0),
  industrySelf: z.string().default(""),
  industryChecks: IndustrySelfChecklistSchema.default({}),
  track: FemaleTrackPickSchema.default({}),
  topicHazards: TopicSixHazardsSchema.default({}),
  chars: FemaleCharCraftSchema.default({}),
  charHazards: CharFiveHazardsSchema.default({}),
  arch: MainSubPlotArchSchema.default({}),
  archHazards: ArchSixHazardsSchema.default({}),
  retention: RetentionGateSchema.default({}),
  eightReports: EightPrewriteReportsSchema.default({}),
  adaptPotential: z.string().default(""),
  /** 狂更猫：四换三 */
  fourSwapThree: FemaleFourSwapThreeSchema.default({}),
  paceDepth: FemalePaceDepthSchema.default({}),
  notes: z.string().default(""),
});
export type FemaleLongDepthWorkflow = z.infer<typeof FemaleLongDepthWorkflowSchema>;

export const FEMALE_LONG_DEPTH_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "fl_industry",
    level: "inspiration",
    label: "1.行业自评",
    done: false,
    userAction: "市场记录+能力清单",
    aiAction: "无",
    displayFields: ["industrySelf"],
  },
  {
    id: "fl_formula",
    level: "inspiration",
    label: "2.选题公式",
    done: false,
    userAction: "市场+擅长+差异化",
    aiAction: "无",
    displayFields: ["track"],
  },
  {
    id: "fl_topic6",
    level: "inspiration",
    label: "3.六雷区",
    done: false,
    userAction: "选题六雷区全勾",
    aiAction: "无",
    displayFields: ["topicHazards"],
  },
  {
    id: "fl_char1",
    level: "framework",
    label: "4.人设练习1",
    done: false,
    userAction: "女主男主正反配≥300字",
    aiAction: "char.bible_big5",
    displayFields: ["chars"],
  },
  {
    id: "fl_char5",
    level: "framework",
    label: "5.人设五雷区",
    done: false,
    userAction: "五雷区自检",
    aiAction: "无",
    displayFields: ["charHazards"],
  },
  {
    id: "fl_arch",
    level: "master",
    label: "6.主副线架构",
    done: false,
    userAction: "主线+副线2–3+节点",
    aiAction: "无",
    displayFields: ["arch"],
  },
  {
    id: "fl_ret",
    level: "chapter",
    label: "7.留存节点",
    done: false,
    userAction: "70/55/40/35锁定",
    aiAction: "female.pace",
    displayFields: ["retention"],
  },
  {
    id: "fl_eight",
    level: "master",
    label: "8.八报告",
    done: false,
    userAction: "八类写前报告勾齐",
    aiAction: "无",
    displayFields: ["eightReports"],
  },
  {
    id: "fl_practice2",
    level: "master",
    label: "9.练习2/回写",
    done: false,
    userAction: "架构大纲≥800+摘要",
    aiAction: "薄回写",
    displayFields: ["arch"],
  },
  {
    id: "fl_four_swap",
    level: "inspiration",
    label: "10.四换三",
    done: false,
    userAction: "对标四要素+换三勾选+主线锁",
    aiAction: "swap.master / swap.plan",
    displayFields: ["fourSwapThree"],
  },
  {
    id: "fl_done",
    level: "revise",
    label: "11.完成",
    done: false,
    userAction: "前步齐",
    aiAction: "无",
    displayFields: [],
  },
];
