/** inspiration-story: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 8.md：灵感成故事总装（InspirationToStoryWorkflow） ───────────────────── */

/** 结构四层级（≠ Inspiration 采集层级一念/灵感/创意/选题） */
export const StoryStructureLevelSchema = z.enum([
  "storyline", // 故事线 → 简介形态
  "core_event", // 核心事件 → 大纲形态
  "plot", // 情节 → 章纲形态
  "scene_event", // 事件 → 细纲形态
]);
export type StoryStructureLevel = z.infer<typeof StoryStructureLevelSchema>;

export const STORY_STRUCTURE_LEVEL_META: Record<
  StoryStructureLevel,
  { label: string; textForm: string; example: string }
> = {
  storyline: {
    label: "故事线",
    textForm: "简介",
    example: "西游记：唐僧师徒西天取经降妖除魔",
  },
  core_event: {
    label: "核心事件",
    textForm: "大纲",
    example: "协和：出轨被抓→决裂→追妻→结局（一章级大事件）",
  },
  plot: {
    label: "情节",
    textForm: "章纲",
    example: "男主当众羞辱女主导致决裂（章内情节点）",
  },
  scene_event: {
    label: "事件",
    textForm: "细纲",
    example: "雨夜抢药材对话/动作/神态（场景级）",
  },
};

export const InspirationRoutePathSchema = z.enum([
  "A", // 故事线下行
  "B", // 核心事件口诀四步
  "C", // 情节三要素上行
  "nest", // 事件级归入情节或核心事件
]);
export type InspirationRoutePath = z.infer<typeof InspirationRoutePathSchema>;

export const InspirationClassifyItemSchema = z.object({
  id: z.string(),
  rawText: z.string().default(""),
  source: z.string().default(""), // 一念/灵感/创意/选题/外部
  level: StoryStructureLevelSchema.optional(),
  reason: z.string().default(""),
  recommendedPath: InspirationRoutePathSchema.optional(),
  nestTarget: z.enum(["plot", "core_event"]).optional(),
});
export type InspirationClassifyItem = z.infer<typeof InspirationClassifyItemSchema>;

export const StorylineCardSchema = z.object({
  oneLiner: z.string().default(""),
  setting: z.string().default(""), // 名字拆解：设定
  process: z.string().default(""), // 过程
  result: z.string().default(""), // 结果
  structureTag: z.string().default(""),
  emotionTag: z.string().default(""),
  relationTag: z.string().default(""),
  microInnovation: z.string().default(""),
  themeAligned: z.boolean().default(false),
  themeNote: z.string().default(""),
});
export type StorylineCard = z.infer<typeof StorylineCardSchema>;

/** 路径 B：核心事件扩展口诀四步 */
export const CoreEventExpandSchema = z.object({
  rawCore: z.string().default(""),
  headTail: z.string().default(""), // 上补头尾
  causalBranches: z.array(z.string()).default([]), // 下猜因果 ≥2
  characterConflict: z.string().default(""), // 人设驱动冲突
  coolPoints: z.array(z.string()).default([]), // 爽点 ≥2
  linkedCoolPoint: z.string().default(""), // 可链 L6
  done: z.boolean().default(false),
});
export type CoreEventExpand = z.infer<typeof CoreEventExpandSchema>;

/** 路径 C：情节三要素（人/事/冲突 + 场景氛围）— 修正旧「事件/因果/变化」 */
export const PlotThreeElementsSchema = z.object({
  person: z.string().default(""),
  matter: z.string().default(""),
  conflictPhysical: z.string().default(""),
  conflictEmotional: z.string().default(""),
  conflictGoalBlock: z.string().default(""),
  sceneAtmosphere: z.string().default(""),
});
export type PlotThreeElements = z.infer<typeof PlotThreeElementsSchema>;

export const ChaseWifeFiveActPhaseSchema = z.enum([
  "breakup", // 决裂期
  "turning", // 转折期
  "awakening", // 男主觉醒期
  "chase", // 追妻期
  "ending", // 结局
]);
export type ChaseWifeFiveActPhase = z.infer<typeof ChaseWifeFiveActPhaseSchema>;

export const CHASE_WIFE_FIVE_ACT_LABELS: Record<ChaseWifeFiveActPhase, string> = {
  breakup: "决裂期",
  turning: "转折期",
  awakening: "男主觉醒期",
  chase: "追妻期",
  ending: "结局",
};

/** 与既有四段映射：决裂≈毁、转折+觉醒≈虐递进、追妻≈追、结局≈合 */
export const FIVE_ACT_TO_FOUR_PHASE: Record<
  ChaseWifeFiveActPhase,
  "destroy" | "abuse" | "chase" | "union"
> = {
  breakup: "destroy",
  turning: "abuse",
  awakening: "abuse",
  chase: "chase",
  ending: "union",
};

export const ChaseWifeFiveActBeatSchema = z.object({
  phase: ChaseWifeFiveActPhaseSchema,
  heroineGoal: z.string().default(""),
  heroState: z.string().default(""),
  emotionIntensity: z.number().int().min(1).max(10).default(5),
  events: z.array(z.string()).default([]),
  done: z.boolean().default(false),
});
export type ChaseWifeFiveActBeat = z.infer<typeof ChaseWifeFiveActBeatSchema>;

export const ChaseWifeFiveActSchema = z.object({
  beats: z
    .array(ChaseWifeFiveActBeatSchema)
    .default([
      { phase: "breakup", heroineGoal: "", heroState: "", emotionIntensity: 8, events: [], done: false },
      { phase: "turning", heroineGoal: "", heroState: "", emotionIntensity: 6, events: [], done: false },
      { phase: "awakening", heroineGoal: "", heroState: "", emotionIntensity: 7, events: [], done: false },
      { phase: "chase", heroineGoal: "", heroState: "", emotionIntensity: 8, events: [], done: false },
      { phase: "ending", heroineGoal: "", heroState: "", emotionIntensity: 9, events: [], done: false },
    ]),
  /** 闸门：过早原谅警告（决裂后很快原谅） */
  earlyForgiveWarned: z.boolean().default(false),
  forgiveTooEarlyNote: z.string().default(""),
});
export type ChaseWifeFiveAct = z.infer<typeof ChaseWifeFiveActSchema>;

export const RelationshipRoleSchema = z.enum([
  "protagonist",
  "villain",
  "ally",
  "rival",
]);
export type RelationshipRole = z.infer<typeof RelationshipRoleSchema>;

export const RELATIONSHIP_ROLE_LABELS: Record<RelationshipRole, string> = {
  protagonist: "主角",
  villain: "反派",
  ally: "助攻",
  rival: "竞争对手",
};

export const RelationshipNetRowSchema = z.object({
  id: z.string(),
  name: z.string().default(""),
  role: RelationshipRoleSchema.default("ally"),
  goalPain: z.string().default(""),
  function: z.string().default(""),
  relationToHero: z.string().default(""),
});
export type RelationshipNetRow = z.infer<typeof RelationshipNetRowSchema>;

export const ChapterTreeNodeSchema = z.object({
  id: z.string(),
  coreEventId: z.string().default(""),
  chapterNo: z.number().int().positive().default(1),
  title: z.string().default(""),
  plotPoints: z.array(z.string()).default([]), // 3–10 启发式
  aroundCoreEvent: z.boolean().default(true),
});
export type ChapterTreeNode = z.infer<typeof ChapterTreeNodeSchema>;

export const SceneFourRenderSchema = z.object({
  id: z.string(),
  chapterNo: z.number().int().positive().default(1),
  title: z.string().default(""),
  dialogue: z.string().default(""),
  action: z.string().default(""),
  expression: z.string().default(""), // 神态
  environment: z.string().default(""),
  cause: z.string().default(""), // 一起因
  process: z.string().default(""), // 二过程
  emotionStretch: z.string().default(""), // 三情绪拉伸
  onlyWhatHappened: z.boolean().default(false), // 干货闸：只写发生了什么 → fail
});
export type SceneFourRender = z.infer<typeof SceneFourRenderSchema>;

export const CoreEventIntensityLadderSchema = z.object({
  events: z
    .array(
      z.object({
        id: z.string(),
        label: z.string().default(""),
        intensity: z.number().int().min(1).max(10).default(5),
        nestedUnderId: z.string().optional(),
        chapterNo: z.number().int().positive().optional(),
      }),
    )
    .default([]),
  dumpWarnThreshold: z.number().int().positive().default(2),
});
export type CoreEventIntensityLadder = z.infer<typeof CoreEventIntensityLadderSchema>;

export const AiReviseDraftSchema = z.object({
  version: z.enum(["v1", "v2", "v3", "v4"]),
  text: z.string().default(""),
  selected: z.boolean().default(false),
});
export type AiReviseDraft = z.infer<typeof AiReviseDraftSchema>;

export const AiReviseFlowSchema = z.object({
  drafts: z
    .array(AiReviseDraftSchema)
    .default([
      { version: "v1", text: "", selected: false },
      { version: "v2", text: "", selected: false },
      { version: "v3", text: "", selected: false },
      { version: "v4", text: "", selected: false },
    ]),
  compared: z.boolean().default(false),
  readAloudSmooth: z.boolean().default(false),
  readAloudGap: z.boolean().default(false), // 有无断层
  readAloudWeird: z.boolean().default(false), // 有无怪感
  qcEmotion: z.boolean().default(false),
  qcBenchmark: z.boolean().default(false),
  qcPace: z.boolean().default(false),
  qcHook: z.boolean().default(false),
  qcSuspense: z.boolean().default(false),
  hasChapterOutline: z.boolean().default(false), // 禁止无章纲直出
  done: z.boolean().default(false),
});
export type AiReviseFlow = z.infer<typeof AiReviseFlowSchema>;

export const LengthPacePolicySchema = z.object({
  form: z.enum(["short", "long"]).default("short"),
  densePull: z.boolean().default(true), // 短篇密拉扯
  slowPushOk: z.boolean().default(false), // 长篇可慢推
  mismatchWarned: z.boolean().default(false),
  note: z.string().default(""),
});
export type LengthPacePolicy = z.infer<typeof LengthPacePolicySchema>;

export const GenreGuardSchema = z.object({
  zhiguaiRedlineChecked: z.boolean().default(false),
  materialReserveOk: z.boolean().default(false), // 30–50 万素材储备
  commodityMindsetNoted: z.boolean().default(false),
  note: z.string().default(""),
});
export type GenreGuard = z.infer<typeof GenreGuardSchema>;

/** 案例/口诀常量 */
export const CORE_EVENT_EXPAND_MANTRA =
  "上补头尾 → 下猜因果（≥2 走向）→ 人设驱动冲突 → 爽点往里加（≥2）";

export const RELATIONSHIP_NET_CASE_TEMPLATE: RelationshipNetRow[] = [
  {
    id: "case-hero",
    name: "女主",
    role: "protagonist",
    goalPain: "求子/安全感",
    function: "情感主线",
    relationToHero: "本人",
  },
  {
    id: "case-villain",
    name: "小三/白月光",
    role: "villain",
    goalPain: "上位",
    function: "制造决裂",
    relationToHero: "情敌",
  },
  {
    id: "case-ally",
    name: "闺蜜/律师",
    role: "ally",
    goalPain: "帮女主站稳",
    function: "助攻信息/资源",
    relationToHero: "好友",
  },
];

export const SCENE_FOUR_RAIN_HERB_TEMPLATE: SceneFourRender = {
  id: "tpl-rain-herb",
  chapterNo: 1,
  title: "暴雨抢药材",
  dialogue: "「放下！那是我家救命的药！」",
  action: "扑上去夺药包，脚下一滑跪进泥水",
  expression: "眼神发红，咬破下唇",
  environment: "暴雨砸在瓦檐，药铺灯笼被风撕开",
  cause: "家中病危急需稀缺药材",
  process: "雨夜对峙→抢夺→被打落→仍死死护药",
  emotionStretch: "绝望→愤怒→不甘→一丝希望",
  onlyWhatHappened: false,
};

export const InspirationToStoryWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-8.md/1").default("nines-8.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  classify: z.array(InspirationClassifyItemSchema).default([]),
  activePath: InspirationRoutePathSchema.optional(),
  storyline: StorylineCardSchema.default({}),
  sevenStepsDone: z.boolean().default(false), // 复用 UnitSevenSteps UI，此处只记完成闸
  relationNet: z.array(RelationshipNetRowSchema).default([]),
  coreExpand: CoreEventExpandSchema.default({}),
  plotThree: PlotThreeElementsSchema.default({}),
  fiveAct: ChaseWifeFiveActSchema.default({}),
  intensityLadder: CoreEventIntensityLadderSchema.default({}),
  chapterTree: z.array(ChapterTreeNodeSchema).default([]),
  scenes: z.array(SceneFourRenderSchema).default([]),
  lengthPace: LengthPacePolicySchema.default({}),
  genreGuard: GenreGuardSchema.default({}),
  aiRevise: AiReviseFlowSchema.default({}),
  handedOffToShortNovel: z.boolean().default(false),
  notes: z.string().default(""),
});
export type InspirationToStoryWorkflow = z.infer<typeof InspirationToStoryWorkflowSchema>;

export const INSPIRATION_TO_STORY_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "its_classify",
    level: "inspiration",
    label: "1.采集与结构判层",
    done: false,
    userAction: "粘贴灵感原文，判定故事线/核心事件/情节/事件四层",
    aiAction: "可给判层建议，人最终确认",
    displayFields: ["classify"],
  },
  {
    id: "its_route",
    level: "inspiration",
    label: "2.路由路径 A/B/C",
    done: false,
    userAction: "按判层选 A 下行 / B 口诀 / C 三要素；事件级归巢",
    aiAction: "提示推荐路径",
    displayFields: ["activePath"],
  },
  {
    id: "its_storyline",
    level: "master",
    label: "3.故事线卡+微创新",
    done: false,
    userAction: "填设定/过程/结果 + 标签 + 微创新 + 主题对齐",
    aiAction: "可扩写一句话主线",
    displayFields: ["storyline"],
  },
  {
    id: "its_seven",
    level: "framework",
    label: "4.七步法人设",
    done: false,
    userAction: "在 DeepMethod 七步法台完成并勾完成",
    aiAction: "复用既有七步法生成",
    displayFields: ["sevenStepsDone"],
  },
  {
    id: "its_relation",
    level: "framework",
    label: "5.人物关系网",
    done: false,
    userAction: "填主角+主配：定位/目标痛点/功能/关系",
    aiAction: "可参考避孕药关系网模板",
    displayFields: ["relationNet"],
  },
  {
    id: "its_core",
    level: "master",
    label: "6.核心事件/五部曲/强度",
    done: false,
    userAction: "五部曲或口诀扩展 + 强度阶梯；禁过早原谅/同章倾泻",
    aiAction: "可扩爽点分支",
    displayFields: ["fiveAct", "coreExpand", "intensityLadder"],
  },
  {
    id: "its_chapter",
    level: "chapter",
    label: "7.章纲树",
    done: false,
    userAction: "核心事件→章→情节点（3–10）；勾是否围绕核心事件",
    aiAction: "可建议情节点列表",
    displayFields: ["chapterTree"],
  },
  {
    id: "its_scene",
    level: "beat",
    label: "8.细纲四描写",
    done: false,
    userAction: "对话/动作/神态/环境 + 起因/过程/情绪拉伸",
    aiAction: "可参考暴雨抢药材模板",
    displayFields: ["scenes"],
  },
  {
    id: "its_handoff",
    level: "draft",
    label: "9.汇入短篇/回写总纲",
    done: false,
    userAction: "勾汇入 short_novel；薄回写 MasterOutline",
    aiAction: "不另建 Stage",
    displayFields: ["handedOffToShortNovel"],
  },
  {
    id: "its_ai",
    level: "revise",
    label: "10.AI 抽卡·朗读·质检",
    done: false,
    userAction: "有章纲后抽卡对比+朗读三检+质检五问",
    aiAction: "复用既有 qc；禁止无章纲直出",
    displayFields: ["aiRevise"],
  },
];

export function recommendPathForLevel(
  level: StoryStructureLevel,
): InspirationRoutePath {
  if (level === "storyline") return "A";
  if (level === "core_event") return "B";
  if (level === "plot") return "C";
  return "nest";
}

export function inspirationClassifyCompleteness(
  items: InspirationClassifyItem[],
): { filled: number; total: number; pct: number; complete: boolean } {
  const total = Math.max(1, items.length);
  const filled = items.filter((i) => i.rawText.trim() && i.level && i.recommendedPath).length;
  const pct = items.length === 0 ? 0 : Math.round((filled / total) * 100);
  return { filled, total: items.length || 1, pct, complete: items.length > 0 && filled === items.length };
}

export function plotThreeCompleteness(p: PlotThreeElements): {
  filled: number;
  total: number;
  pct: number;
  complete: boolean;
  missing: string[];
} {
  const checks: [string, string][] = [
    ["人", p.person],
    ["事", p.matter],
    ["物理冲突", p.conflictPhysical],
    ["情感冲突", p.conflictEmotional],
    ["目标阻碍", p.conflictGoalBlock],
    ["场景氛围", p.sceneAtmosphere],
  ];
  const missing = checks.filter(([, v]) => !v.trim()).map(([k]) => k);
  const filled = checks.length - missing.length;
  return {
    filled,
    total: checks.length,
    pct: Math.round((filled / checks.length) * 100),
    complete: missing.length === 0,
    missing,
  };
}

export function fiveActCompleteness(fa: ChaseWifeFiveAct): {
  filled: number;
  total: number;
  pct: number;
  complete: boolean;
} {
  const total = fa.beats.length;
  const filled = fa.beats.filter(
    (b) =>
      b.done ||
      (Boolean(b.heroineGoal.trim()) &&
        Boolean(b.heroState.trim()) &&
        b.events.some((e) => e.trim())),
  ).length;
  return {
    filled,
    total,
    pct: Math.round((filled / Math.max(1, total)) * 100),
    complete: filled >= total,
  };
}
