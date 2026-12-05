/** topic-selection: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";



/* ───────────────────── 9.md：短篇选题 TopicSelectionWorkflow ───────────────────── */

export const AudienceBucketSchema = z.enum(["young_18_35", "mature_40plus"]);
export type AudienceBucket = z.infer<typeof AudienceBucketSchema>;

export const AUDIENCE_BUCKET_LABELS: Record<AudienceBucket, string> = {
  young_18_35: "18–35 年轻向",
  mature_40plus: "40+ 中老年向",
};

export const AudienceSegmentSchema = z.object({
  bucket: AudienceBucketSchema.optional(),
  /** 年轻向方向 */
  antiTrope: z.boolean().default(false),
  womenMutual: z.boolean().default(false),
  softScifiGrounded: z.boolean().default(false),
  antiFloatingSweet: z.boolean().default(false),
  /** 中老年向方向 */
  realistSmoke: z.boolean().default(false),
  slowPace: z.boolean().default(false),
  audioOriented: z.boolean().default(false),
  exclusiveConfirmed: z.boolean().default(false),
});
export type AudienceSegment = z.infer<typeof AudienceSegmentSchema>;

export const ChartMiningBoardSchema = z.object({
  platform: z.string().default(""),
  chartType: z.string().default(""),
  topKeywords: z.array(z.string()).default([]),
  repeatWords: z.array(z.string()).default([]),
  diffNote: z.string().default(""),
  onlySettingKeywordCoreHint: z
    .string()
    .default("只扒核心设定+关键词+扫内核，勿抄全文"),
});
export type ChartMiningBoard = z.infer<typeof ChartMiningBoardSchema>;

export const TopicFormulaCardSchema = z.object({
  oldTropeOrHot: z.string().default(""),
  strengthDomain: z.string().default(""),
  emotionPoint: z.string().default(""),
  diffOneLiner: z.string().default(""),
  multiEndingNote: z.string().default(""),
});
export type TopicFormulaCard = z.infer<typeof TopicFormulaCardSchema>;

export const ContrastSeamSchema = z.object({
  baseTrope: z.string().default(""),
  alienElement: z.string().default(""),
  logicSelfCheck: z.boolean().default(false),
  note: z.string().default(""),
});
export type ContrastSeam = z.infer<typeof ContrastSeamSchema>;

export const HotspotLandingSchema = z.object({
  canLand: z.boolean().default(false),
  hasEmotion: z.boolean().default(false),
  hasDepth: z.boolean().default(false),
  positiveReviewOk: z.boolean().default(false),
  note: z.string().default(""),
});
export type HotspotLanding = z.infer<typeof HotspotLandingSchema>;

export const ForeshadowTwistLedgerSchema = z.object({
  openingTwist: z.string().default(""),
  midTwist: z.string().default(""),
  endingTwist: z.string().default(""),
  foreshadowPreDesigned: z.boolean().default(false),
  note: z.string().default(""),
});
export type ForeshadowTwistLedger = z.infer<typeof ForeshadowTwistLedgerSchema>;

export const SENSE_TAG_OPTIONS = ["视", "听", "触", "嗅", "味"] as const;

export const IntroLeadDraftSchema = z.object({
  text: z.string().default(""),
  targetChars: z.number().int().positive().default(200),
  senseTags: z.array(z.string()).default([]),
  coolSentenceMarked: z.boolean().default(false),
  overstuffWarned: z.boolean().default(false),
  trackNote: z.string().default("知乎导语轨~200字；与 L5 导语四轴分轨互标"),
});
export type IntroLeadDraft = z.infer<typeof IntroLeadDraftSchema>;

export const MasterStoryBeatSlotSchema = z.object({
  id: z.string(),
  qi: z.string().default(""),
  cheng: z.string().default(""),
  zhuan: z.string().default(""),
  he: z.string().default(""),
  done: z.boolean().default(false),
});
export type MasterStoryBeatSlot = z.infer<typeof MasterStoryBeatSlotSchema>;

export const MasterStoryBeatRailSchema = z.object({
  slots: z.array(MasterStoryBeatSlotSchema).default([]),
  minSlots: z.number().int().default(11),
  maxSlots: z.number().int().default(13),
  note: z.string().default("全书故事情节 11–13；≠ L8 章内情节点 3–10"),
});
export type MasterStoryBeatRail = z.infer<typeof MasterStoryBeatRailSchema>;

export const TopicFivePitfallsSchema = z.object({
  noFloating: z.boolean().default(false),
  noMelodrama: z.boolean().default(false),
  noAuthorOpinionInText: z.boolean().default(false),
  noCopycat: z.boolean().default(false),
  audienceClear: z.boolean().default(false),
});
export type TopicFivePitfalls = z.infer<typeof TopicFivePitfallsSchema>;

export const ExecutionQcLiteSchema = z.object({
  coreConflictTaughtToAi: z.boolean().default(false),
  visualSenseOk: z.boolean().default(false),
  fiveSensesOk: z.boolean().default(false),
  coolEscalationLinkedL6: z.boolean().default(false),
  punctDeAiLinked: z.boolean().default(false),
  pronounStrict: z.boolean().default(false),
  climaxNotAbrupt: z.boolean().default(false),
  note: z.string().default("处刑轻台：勾选验收，爽点/画面链 L6，标点链 DeAi/p3"),
});
export type ExecutionQcLite = z.infer<typeof ExecutionQcLiteSchema>;

export const PostSubmitPolicySchema = z.object({
  restHours: z.number().min(0).default(2),
  readToOther: z.boolean().default(false),
  logicVsEditorTasteNote: z.string().default(""),
  submitted: z.boolean().default(false),
});
export type PostSubmitPolicy = z.infer<typeof PostSubmitPolicySchema>;

export const GOLDEN_THREE_SECONDS =
  "黄金三秒 = 反常识 + 强冲突 + 高悬念";

export const EXECUTION_QC_TAGS = [
  "核心矛盾",
  "导语",
  "画面",
  "五觉",
  "爽点递进",
  "标点",
  "代词",
] as const;

export const TopicSelectionWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-9.md/1").default("nines-9.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  audience: AudienceSegmentSchema.default({}),
  chart: ChartMiningBoardSchema.default({}),
  formula: TopicFormulaCardSchema.default({}),
  contrast: ContrastSeamSchema.default({}),
  hotspot: HotspotLandingSchema.default({}),
  twists: ForeshadowTwistLedgerSchema.default({}),
  intro: IntroLeadDraftSchema.default({}),
  beatRail: MasterStoryBeatRailSchema.default({}),
  pitfalls: TopicFivePitfallsSchema.default({}),
  executionQc: ExecutionQcLiteSchema.default({}),
  postSubmit: PostSubmitPolicySchema.default({}),
  handedOffToL8: z.boolean().default(false),
  notes: z.string().default(""),
});
export type TopicSelectionWorkflow = z.infer<typeof TopicSelectionWorkflowSchema>;

export const TOPIC_SELECTION_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "ts_audience",
    level: "inspiration",
    label: "1.定受众",
    done: false,
    userAction: "年轻/中老年二选一并勾方向",
    aiAction: "可建议方向组合",
    displayFields: ["audience"],
  },
  {
    id: "ts_chart",
    level: "inspiration",
    label: "2.扒榜前20",
    done: false,
    userAction: "填平台/榜类型/关键词/重复词/差异化",
    aiAction: "可助提炼重复词",
    displayFields: ["chart"],
  },
  {
    id: "ts_formula",
    level: "inspiration",
    label: "3.选题加法",
    done: false,
    userAction: "老梗/热点+擅长+情绪→差异化一句话",
    aiAction: "可扩多结局备注",
    displayFields: ["formula"],
  },
  {
    id: "ts_contrast",
    level: "inspiration",
    label: "4.反差验逻辑",
    done: false,
    userAction: "基底梗+异质元素+逻辑自检",
    aiAction: "提示自洽风险",
    displayFields: ["contrast"],
  },
  {
    id: "ts_twist",
    level: "master",
    label: "5.伏笔反转",
    done: false,
    userAction: "开篇/中段/结尾反转+伏笔预先设计",
    aiAction: "可建议反转密度",
    displayFields: ["twists"],
  },
  {
    id: "ts_intro",
    level: "draft",
    label: "6.写导语",
    done: false,
    userAction: "知乎导语~200字+五觉+爽点句",
    aiAction: "可润色导语（人定）",
    displayFields: ["intro"],
  },
  {
    id: "ts_beats",
    level: "chapter",
    label: "7.情节轨+爽点验收",
    done: false,
    userAction: "全书11–13故事情节；处刑勾爽点递进链L6",
    aiAction: "可建议槽位标题",
    displayFields: ["beatRail", "executionQc"],
  },
  {
    id: "ts_hand",
    level: "revise",
    label: "8.手搓/标点链",
    done: false,
    userAction: "标点去AI/代词/高潮勿戛然",
    aiAction: "链 DeAi/p3",
    displayFields: ["executionQc"],
  },
  {
    id: "ts_rest",
    level: "revise",
    label: "9.静置自检",
    done: false,
    userAction: "静置2–5h或读给旁人",
    aiAction: "无",
    displayFields: ["postSubmit"],
  },
  {
    id: "ts_submit",
    level: "revise",
    label: "10.投稿/回写总纲",
    done: false,
    userAction: "五坑齐+投稿勾选+回写Master",
    aiAction: "薄摘要",
    displayFields: ["pitfalls", "postSubmit"],
  },
];

export function validateAudienceExclusive(a: AudienceSegment): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!a.bucket) {
    return { ok: false, level: "warn", message: "未选定受众边" };
  }
  if (!a.exclusiveConfirmed) {
    return { ok: false, level: "warn", message: "须确认只选一边受众" };
  }
  if (a.bucket === "young_18_35") {
    const any =
      a.antiTrope || a.womenMutual || a.softScifiGrounded || a.antiFloatingSweet;
    if (!any) return { ok: false, level: "warn", message: "年轻向须至少勾一方向" };
    if (a.realistSmoke || a.slowPace || a.audioOriented) {
      return { ok: false, level: "warn", message: "受众互斥：勿同时勾中老年方向" };
    }
  } else {
    const any = a.realistSmoke || a.slowPace || a.audioOriented;
    if (!any) return { ok: false, level: "warn", message: "中老年向须至少勾一方向" };
    if (a.antiTrope || a.womenMutual || a.softScifiGrounded || a.antiFloatingSweet) {
      return { ok: false, level: "warn", message: "受众互斥：勿同时勾年轻向方向" };
    }
  }
  return { ok: true, level: "pass", message: "受众边清晰" };
}

export function validateIntroOverstuff(intro: IntroLeadDraft): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
  charCount: number;
} {
  const charCount = intro.text.trim().length;
  const over =
    intro.overstuffWarned ||
    charCount > intro.targetChars * 1.5 ||
    (charCount > 0 && intro.senseTags.length === 0 && charCount > intro.targetChars);
  if (over) {
    return {
      ok: false,
      level: "warn",
      message: `导语过塞或超标（${charCount}/${intro.targetChars}）`,
      charCount,
    };
  }
  if (!intro.text.trim()) {
    return { ok: false, level: "warn", message: "导语未填", charCount: 0 };
  }
  return { ok: true, level: "pass", message: "导语长度可接受", charCount };
}

export function validateMasterBeatCount(rail: MasterStoryBeatRail): {
  ok: boolean;
  level: "pass" | "fail";
  message: string;
  filled: number;
} {
  const filled = rail.slots.filter(
    (s) => s.done || (s.qi.trim() && s.cheng.trim() && s.zhuan.trim() && s.he.trim()),
  ).length;
  if (filled < rail.minSlots || filled > rail.maxSlots) {
    return {
      ok: false,
      level: "fail",
      message: `全书故事情节须 ${rail.minSlots}–${rail.maxSlots}，当前有效 ${filled}`,
      filled,
    };
  }
  return { ok: true, level: "pass", message: `情节轨 ${filled} 槽合格`, filled };
}

export function validateFivePitfalls(p: TopicFivePitfalls): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
  missing: string[];
} {
  const checks: [string, boolean][] = [
    ["禁悬浮", p.noFloating],
    ["禁狗血", p.noMelodrama],
    ["禁作者观点入文", p.noAuthorOpinionInText],
    ["禁跟风抄袭", p.noCopycat],
    ["受众清晰", p.audienceClear],
  ];
  const missing = checks.filter(([, v]) => !v).map(([k]) => k);
  return {
    ok: missing.length === 0,
    level: missing.length === 0 ? "pass" : "warn",
    message: missing.length === 0 ? "五坑已自检" : `五坑未齐：${missing.join(",")}`,
    missing,
  };
}

export function summarizeTopicSelectionToMaster(
  wf: TopicSelectionWorkflow,
): Pick<MasterOutlineBody, "topicSelectionSummary" | "logline" | "genre"> {
  const parts = [
    wf.audience.bucket ? `受众:${AUDIENCE_BUCKET_LABELS[wf.audience.bucket]}` : "",
    wf.formula.diffOneLiner.trim() ? `差:${wf.formula.diffOneLiner.slice(0, 36)}` : "",
    wf.chart.platform ? `榜:${wf.chart.platform}` : "",
    validateMasterBeatCount(wf.beatRail).ok ? "情节轨齐" : "",
    wf.handedOffToL8 ? "已汇入L8" : "",
  ].filter(Boolean);
  return {
    topicSelectionSummary: parts.join(" · "),
    logline: wf.formula.diffOneLiner.trim(),
    genre: wf.formula.strengthDomain.trim(),
  };
}

export function topicSelectionWorkflowCompleteness(wf: TopicSelectionWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  const aud = validateAudienceExclusive(wf.audience);
  stepDone[0] = aud.ok;
  if (!stepDone[0]) missing.push("定受众");

  stepDone[1] =
    Boolean(wf.chart.platform.trim()) &&
    wf.chart.topKeywords.filter((k) => k.trim()).length >= 3 &&
    Boolean(wf.chart.diffNote.trim());
  if (!stepDone[1]) missing.push("扒榜前20");

  stepDone[2] =
    Boolean(wf.formula.oldTropeOrHot.trim()) &&
    Boolean(wf.formula.strengthDomain.trim()) &&
    Boolean(wf.formula.emotionPoint.trim()) &&
    Boolean(wf.formula.diffOneLiner.trim());
  if (!stepDone[2]) missing.push("选题加法");

  stepDone[3] =
    Boolean(wf.contrast.baseTrope.trim()) &&
    Boolean(wf.contrast.alienElement.trim()) &&
    wf.contrast.logicSelfCheck;
  if (!stepDone[3]) missing.push("反差验逻辑");

  stepDone[4] =
    Boolean(wf.twists.openingTwist.trim()) &&
    Boolean(wf.twists.midTwist.trim()) &&
    Boolean(wf.twists.endingTwist.trim()) &&
    wf.twists.foreshadowPreDesigned;
  if (!stepDone[4]) missing.push("伏笔反转");

  const introV = validateIntroOverstuff(wf.intro);
  stepDone[5] =
    introV.ok &&
    wf.intro.senseTags.length >= 1 &&
    wf.intro.coolSentenceMarked &&
    !wf.intro.overstuffWarned;
  if (!stepDone[5]) missing.push("写导语");

  const beats = validateMasterBeatCount(wf.beatRail);
  stepDone[6] = beats.ok && wf.executionQc.coolEscalationLinkedL6;
  if (!stepDone[6]) missing.push("情节轨+爽点验收");

  stepDone[7] =
    wf.executionQc.punctDeAiLinked &&
    wf.executionQc.pronounStrict &&
    wf.executionQc.climaxNotAbrupt;
  if (!stepDone[7]) missing.push("手搓/标点链");

  stepDone[8] = wf.postSubmit.restHours >= 2 || wf.postSubmit.readToOther;
  if (!stepDone[8]) missing.push("静置自检");

  const pits = validateFivePitfalls(wf.pitfalls);
  stepDone[9] = pits.ok && (wf.postSubmit.submitted || wf.handedOffToL8);
  if (!stepDone[9]) missing.push("投稿/回写总纲");

  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
  };
}
