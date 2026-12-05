/** manju-pipeline: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 11.md：漫剧管线深化 ManjuPipelineWorkflow ───────────────────── */

export const CoolAbuseEventSchema = z.object({
  id: z.string(),
  label: z.string().default(""),
  kind: z.enum(["abuse", "cool", "twist"]).default("cool"),
  selected: z.boolean().default(false),
  order: z.number().int().nonnegative().default(0),
  bridgeNote: z.string().default(""),
});
export type CoolAbuseEvent = z.infer<typeof CoolAbuseEventSchema>;

export const CoarseOutlineSchema = z.object({
  events: z.array(CoolAbuseEventSchema).default([]),
  sorted: z.boolean().default(false),
  note: z.string().default("选剧情排序后补衔接；链 S2_COOL_BATCH / struct.cool_expand 灌池"),
  /** 最近一次批量扩写条数偏好 */
  lastExpandCount: z.number().int().default(10),
});
export type CoarseOutline = z.infer<typeof CoarseOutlineSchema>;

export const COOL_EXPAND_COUNTS = [10, 20, 50, 100] as const;
export type CoolExpandCount = (typeof COOL_EXPAND_COUNTS)[number];

export const HOOK_BATCH_COUNTS = [10, 50, 100] as const;
export type HookBatchCount = (typeof HOOK_BATCH_COUNTS)[number];

/** 从 Agent 表格/列表文本解析爽虐事件（人确认后导入粗纲） */
export function parseCoolExpandToEvents(
  text: string,
  opts?: { startOrder?: number },
): CoolAbuseEvent[] {
  const start = opts?.startOrder ?? 0;
  const out: CoolAbuseEvent[] = [];
  const seen = new Set<string>();
  const kindOf = (raw: string): CoolAbuseEvent["kind"] => {
    const s = raw.toLowerCase();
    if (/虐|abuse|痛/.test(s)) return "abuse";
    if (/转|twist|反转/.test(s)) return "twist";
    return "cool";
  };
  const push = (kind: CoolAbuseEvent["kind"], label: string) => {
    const t = label.replace(/^["']|["']$/g, "").trim();
    if (!t || t === "label" || t === "—" || seen.has(t)) return;
    seen.add(t);
    out.push({
      id: `ce-${Date.now()}-${out.length}`,
      label: t,
      kind,
      selected: true,
      order: start + out.length,
      bridgeNote: "",
    });
  };

  for (const m of text.matchAll(
    /-\s*kind:\s*(abuse|cool|twist)\s*\n\s*label:\s*["']?([^\n"']+)/gi,
  )) {
    push(kindOf(m[1]), m[2]);
  }

  for (const line of text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)) {
    const table = line.match(
      /^\|\s*\d+\s*\|\s*(abuse|cool|twist|虐|爽|转)\s*\|\s*([^|]+)\|/i,
    );
    if (table) {
      push(kindOf(table[1]), table[2]);
      continue;
    }
    if (/^\|/.test(line) || /^#+/.test(line) || /^##\s/.test(line)) continue;
    const numbered = line.match(
      /^(?:\d+[\.\)、]\s*|[-*]\s*)(?:\[?(虐|爽|转|abuse|cool|twist)\]?[:：\s]+)?(.+)$/i,
    );
    if (
      numbered?.[2] &&
      numbered[2].length > 2 &&
      !/^(kind:|model:|bridge|label:)/i.test(numbered[2])
    ) {
      push(numbered[1] ? kindOf(numbered[1]) : "cool", numbered[2]);
    }
  }
  return out;
}

export const EpisodeRhythmBandSchema = z.enum([
  "ep1_heaviest",
  "ep2_3",
  "ep3_10_big",
  "ep10_paywall",
]);
export type EpisodeRhythmBand = z.infer<typeof EpisodeRhythmBandSchema>;

export const EPISODE_RHYTHM_LABELS: Record<EpisodeRhythmBand, string> = {
  ep1_heaviest: "第1集最重（黄金钩）",
  ep2_3: "第2–3集承压/反转",
  ep3_10_big: "第3–10集大事件推进",
  ep10_paywall: "第10集一卡付费点",
};

export const EpisodeRhythmSlotSchema = z.object({
  band: EpisodeRhythmBandSchema,
  plan: z.string().default(""),
  done: z.boolean().default(false),
});
export type EpisodeRhythmSlot = z.infer<typeof EpisodeRhythmSlotSchema>;

export const EpisodeRhythmPlanSchema = z.object({
  slots: z
    .array(EpisodeRhythmSlotSchema)
    .default([
      { band: "ep1_heaviest", plan: "", done: false },
      { band: "ep2_3", plan: "", done: false },
      { band: "ep3_10_big", plan: "", done: false },
      { band: "ep10_paywall", plan: "", done: false },
    ]),
  naturalLanguageOutline: z.boolean().default(false),
  noQiChengZhuanHePrompt: z.boolean().default(false),
  note: z.string().default("集纲自然语言200–600字/集；删起承转合提示词"),
});
export type EpisodeRhythmPlan = z.infer<typeof EpisodeRhythmPlanSchema>;

export const RejectThreeCheckSchema = z.object({
  noNovelization: z.boolean().default(false),
  noLiveActionThinking: z.boolean().default(false),
  noHomogenization: z.boolean().default(false),
  note: z.string().default("三类拒稿：小说化/实拍思维/同质化"),
});
export type RejectThreeCheck = z.infer<typeof RejectThreeCheckSchema>;

export const DIALOGUE_13_RULES = [
  "短句为主",
  "禁长段独白",
  "态度先于信息",
  "潜台词可留白",
  "身份用词差",
  "冲突对撞",
  "禁解说剧情",
  "OS克制",
  "闪回服务钩子",
  "场次≤3",
  "动作△可视",
  "禁小说化心理堆砌",
  "结尾钩子可台词落地",
] as const;

export const Dialogue13LiteSchema = z.object({
  checks: z
    .array(z.object({ id: z.string(), label: z.string(), done: z.boolean().default(false) }))
    .default(
      DIALOGUE_13_RULES.map((label, i) => ({
        id: `d13-${i + 1}`,
        label,
        done: false,
      })),
    ),
  note: z.string().default("轻清单；完整三层见 dialogue 台"),
});
export type Dialogue13Lite = z.infer<typeof Dialogue13LiteSchema>;

export const PitchEthicsGateSchema = z.object({
  onePitchOneOutlet: z.boolean().default(false),
  confidentialityNoted: z.boolean().default(false),
  homeworkSeparatedFromPitch: z.boolean().default(false),
  revenueMode: z.enum(["guarantee", "share", "buyout", "unknown"]).default("unknown"),
  note: z.string().default("一稿一投·保密·作业与已投稿分离"),
});
export type PitchEthicsGate = z.infer<typeof PitchEthicsGateSchema>;

export const LoglineSocialConfirmSchema = z.object({
  text: z.string().default(""),
  toldFriend: z.boolean().default(false),
  friendAudienceMatch: z.boolean().default(false),
  passed: z.boolean().default(false),
  note: z.string().default("讲给目标受众朋友听；不过关弃梗。加深 Logline100Ack"),
});
export type LoglineSocialConfirm = z.infer<typeof LoglineSocialConfirmSchema>;

/** 16.md：提示词三层删减 */
export const PromptTrimAckSchema = z.object({
  genderTrim: z.boolean().default(false),
  subGenreTrim: z.boolean().default(false),
  platformTrim: z.boolean().default(false),
});
export type PromptTrimAck = z.infer<typeof PromptTrimAckSchema>;

export const OutlinePerEpReviewSchema = z.object({
  ep: z.number().int().min(1).max(10),
  coolOk: z.boolean().default(false),
  crisisOk: z.boolean().default(false),
  done: z.boolean().default(false),
});
export type OutlinePerEpReview = z.infer<typeof OutlinePerEpReviewSchema>;

export const RollingMilestoneSchema = z.enum(["pitch", "post_10_30", "outline_60"]);
export type RollingMilestone = z.infer<typeof RollingMilestoneSchema>;

export const EpisodeFunctionCardSchema = z.object({
  id: z.string(),
  episodeNo: z.number().int().positive().default(1),
  segment: z.number().int().positive().default(1),
  functionLabel: z.string().default(""),
  note: z.string().default(""),
});
export type EpisodeFunctionCard = z.infer<typeof EpisodeFunctionCardSchema>;

/* ─── 实操手册：十八爽点 + 卡点三类（单一真相源；≠ L6 cool12） ─── */

export const MANJU_COOL18_MODELS = [
  { id: "绝对惩戒", dim: "力量与征服", tip: "先拉仇恨→过程羞辱→终极惩罚→名正言顺接收" },
  { id: "扮猪吃虎", dim: "力量与征服", tip: "铺垫轻视→雷霆爆发→嘲讽回旋镖" },
  { id: "装逼打脸", dim: "力量与征服", tip: "身份隐藏与第三方点破，氛围瞬间逆转" },
  { id: "掠夺与暴富", dim: "力量与征服", tip: "正当性+稀缺性+暴富瞬间可视化" },
  { id: "绝境反杀", dim: "成长与逆袭", tip: "观众信没救了再反杀，结果须震撼" },
  { id: "永不屈服", dim: "成长与逆袭", tip: "信念+惨状反衬+配角共鸣" },
  { id: "力挽狂澜", dim: "成长与逆袭", tip: "群体绝望峰值时主角如神兵天降" },
  { id: "持之以恒", dim: "成长与逆袭", tip: "量化努力+即时反馈展示成果" },
  { id: "智商碾压", dim: "智慧与谋略", tip: "见招拆招/局中有局/后手揭秘" },
  { id: "幕后黑手", dim: "智慧与谋略", tip: "身份反差+操控局势+终局揭晓" },
  { id: "慧眼识珠", dim: "智慧与谋略", tip: "众人皆醉我独醒+立刻验证价值" },
  { id: "偷听秘闻", dim: "智慧与谋略", tip: "关键时机听到关键秘密" },
  { id: "报仇雪恨", dim: "情感与关系", tip: "刻骨仇恨+延时满足+完美闭环" },
  { id: "被偏爱", dim: "情感与关系", tip: "高冷对象当众表态偏袒" },
  { id: "英雄救美", dim: "情感与关系", tip: "最绝望时刻出手并推进关系" },
  { id: "寻宝奇遇", dim: "机遇与命运", tip: "我得到你们没有的优越感" },
  { id: "意外之喜", dim: "机遇与命运", tip: "无心善举后期破局" },
  { id: "俄罗斯套娃", dim: "机遇与命运", tip: "上面还有天，永不终结期待" },
] as const;

export const MANJU_COOL18_NAMES = MANJU_COOL18_MODELS.map((m) => m.id);

export const MANJU_KARTIAN_TYPES = [
  {
    category: "悬念勾子",
    goal: "然后呢？",
    types: ["危机降临", "未解之谜", "惊人宣言", "关键转折"],
  },
  {
    category: "爽点爆点",
    goal: "太牛了！",
    types: ["实力打脸", "认知反差", "势力反应", "收获时刻"],
  },
  {
    category: "情感钩",
    goal: "有温度、愿共情",
    types: ["守护宣言", "情感联结"],
  },
] as const;

export const MANJU_KARTIAN_TYPE_NAMES = MANJU_KARTIAN_TYPES.flatMap((c) => [...c.types]);

export const MANJU_MALE_GENRE_POOL = [
  "脑洞异能",
  "末世",
  "玄幻修仙",
  "灵气复苏",
  "全球高武",
  "系统",
  "灵兽",
  "游戏",
  "异兽",
  "高武",
  "架空历史",
  "求生",
  "全民",
  "西游洪荒",
  "诡异",
  "悬疑",
] as const;

export const MANJU_FEMALE_GENRE_POOL = [
  "婚恋",
  "甜宠",
  "重生复仇",
  "大女主爽文",
  "萌宝",
  "马甲团宠",
  "宫斗宅斗",
  "打脸虐渣",
] as const;

export const MarketGenreAckSchema = z.object({
  maleGenres: z.array(z.string()).default([]),
  femaleGenres: z.array(z.string()).default([]),
  brainHole: z.boolean().default(false),
  strongConflict: z.boolean().default(false),
  coolTrope: z.boolean().default(false),
  fastPace: z.boolean().default(false),
  payoffEarly: z.boolean().default(false),
  sinkAudience: z.boolean().default(false),
});
export type MarketGenreAck = z.infer<typeof MarketGenreAckSchema>;

export const HookBatchRoundSchema = z.object({
  round: z.number().int().positive(),
  count: z.number().int().nonnegative().default(10),
  keepIds: z.array(z.string()).default([]),
  note: z.string().default(""),
});
export type HookBatchRound = z.infer<typeof HookBatchRoundSchema>;

export const Ep10TableAcceptRoundSchema = z.object({
  round: z.number().int().positive(),
  accepted: z.boolean().default(false),
  note: z.string().default(""),
});
export type Ep10TableAcceptRound = z.infer<typeof Ep10TableAcceptRoundSchema>;

export const ScriptFormatGateSchema = z.object({
  wordBand800_1200: z.boolean().default(false),
  scenesMax3: z.boolean().default(false),
  dialogueMax500: z.boolean().default(false),
  sceneHeaderFormat: z.boolean().default(false),
  deNovelizeAck: z.boolean().default(false),
});
export type ScriptFormatGate = z.infer<typeof ScriptFormatGateSchema>;

export const DialogueHarshChecklistSchema = z.object({
  shortHarsh: z.boolean().default(false),
  barbedHook: z.boolean().default(false),
  contrastShock: z.boolean().default(false),
  evidenceSlap: z.boolean().default(false),
  crowdReaction: z.boolean().default(false),
  pacePingPong: z.boolean().default(false),
  note: z.string().default("旁挂 DialogueTriple，不替换三层公式"),
});
export type DialogueHarshChecklist = z.infer<typeof DialogueHarshChecklistSchema>;

export const ExtendFormSchema = z.object({
  blockFrom: z.number().int().positive().default(11),
  blockTo: z.number().int().positive().default(20),
  conflictUpgrade: z.string().default(""),
  foreshadowSync: z.boolean().default(false),
  humanVerdict: z.enum(["pending", "reject", "accept"]).default("pending"),
});
export type ExtendForm = z.infer<typeof ExtendFormSchema>;

export const ManjuHandbookOpsSchema = z.object({
  marketGenreAck: MarketGenreAckSchema.default({}),
  hookBatchRounds: z.array(HookBatchRoundSchema).default([]),
  ep10TableAccept: z.array(Ep10TableAcceptRoundSchema).default([]),
  scriptFormatGate: ScriptFormatGateSchema.default({}),
  dialogueHarshChecklist: DialogueHarshChecklistSchema.default({}),
  extendForm: ExtendFormSchema.default({}),
  /** 弱联动：选中的 cool18 写入草稿 */
  pickedCool18Draft: z.array(z.string()).default([]),
});
export type ManjuHandbookOps = z.infer<typeof ManjuHandbookOpsSchema>;

export const ManjuPipelineWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-11.md/1").default("nines-11.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  loglineSocial: LoglineSocialConfirmSchema.default({}),
  coarse: CoarseOutlineSchema.default({}),
  rhythm: EpisodeRhythmPlanSchema.default({}),
  rejectThree: RejectThreeCheckSchema.default({}),
  dialogue13: Dialogue13LiteSchema.default({}),
  ethics: PitchEthicsGateSchema.default({}),
  bioBeforeOutlineNoted: z.boolean().default(false),
  fourPackReady: z.boolean().default(false),
  /** 16.md 考拉深化 */
  promptTrimAck: PromptTrimAckSchema.default({}),
  outlinePerEpReview: z
    .array(OutlinePerEpReviewSchema)
    .default(
      Array.from({ length: 10 }, (_, i) => ({
        ep: i + 1,
        coolOk: false,
        crisisOk: false,
        done: false,
      })),
    ),
  rollingMilestone: RollingMilestoneSchema.default("pitch"),
  syncOutlineOnBodyEdit: z.boolean().default(false),
  toolPairNoted: z.boolean().default(false),
  episodeFunctionCards: z.array(EpisodeFunctionCardSchema).default([]),
  /** 实操手册 SOP 中间态（嵌本管线，不另建 Workflow） */
  handbookOps: ManjuHandbookOpsSchema.default({}),
  notes: z.string().default(""),
});
export type ManjuPipelineWorkflow = z.infer<typeof ManjuPipelineWorkflowSchema>;

export const MANJU_PIPELINE_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "mp_logline",
    level: "inspiration",
    label: "1.100字社交确认",
    done: false,
    userAction: "讲给朋友听并勾通过",
    aiAction: "链 Logline100Ack",
    displayFields: ["loglineSocial"],
  },
  {
    id: "mp_coarse",
    level: "master",
    label: "2.粗纲排序",
    done: false,
    userAction: "选爽虐事件排序+衔接",
    aiAction: "链 S2_COOL_BATCH",
    displayFields: ["coarse"],
  },
  {
    id: "mp_rhythm",
    level: "chapter",
    label: "3.集纲节奏",
    done: false,
    userAction: "填四段节奏+自然语言声明",
    aiAction: "可建议钩子",
    displayFields: ["rhythm"],
  },
  {
    id: "mp_bio",
    level: "framework",
    label: "4.人设先于大纲声明",
    done: false,
    userAction: "确认考拉权威：BioAck 先于 Outline",
    aiAction: "无",
    displayFields: ["bioBeforeOutlineNoted"],
  },
  {
    id: "mp_reject",
    level: "revise",
    label: "5.拒稿三检",
    done: false,
    userAction: "小说化/实拍/同质化",
    aiAction: "链去AI",
    displayFields: ["rejectThree"],
  },
  {
    id: "mp_d13",
    level: "draft",
    label: "6.台词13条",
    done: false,
    userAction: "轻勾≥8条",
    aiAction: "链 dialogue",
    displayFields: ["dialogue13"],
  },
  {
    id: "mp_ethics",
    level: "revise",
    label: "7.投稿伦理",
    done: false,
    userAction: "一稿一投+保密",
    aiAction: "无",
    displayFields: ["ethics"],
  },
  {
    id: "mp_pack",
    level: "revise",
    label: "8.四件套齐套",
    done: false,
    userAction: "勾四件套就绪（链 Pitch）",
    aiAction: "deliver.pitch_pack",
    displayFields: ["fourPackReady"],
  },
  {
    id: "mp_sync",
    level: "revise",
    label: "9.回写总纲",
    done: false,
    userAction: "摘要非空",
    aiAction: "薄回写",
    displayFields: ["notes"],
  },
  {
    id: "mp_done",
    level: "revise",
    label: "10.管线完成",
    done: false,
    userAction: "前步齐",
    aiAction: "无",
    displayFields: [],
  },
];
