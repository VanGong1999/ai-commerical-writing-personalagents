/** ip-adaptation: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 13.md：IP 改编 IpAdaptWorkflow ───────────────────── */

export const IP_UNSUITABLE_TYPES = [
  "纯古装大历史",
  "漫人文大世界",
  "多线叙事",
  "群像",
  "双主角",
  "心理流",
] as const;

/** 番茄选书参考尺（人工填；不接实时 API） */
export const IP_TOMATO_REF = {
  reads: 100_000,
  comments: 5_000,
  rating: 4.8,
} as const;

export const IP_STRUCTURE_CHECK_LABELS = [
  "5–10章一爆点",
  "强冲突",
  "动作多",
  "画面强",
  "节奏快",
] as const;

export const IpStructureChecksSchema = z.object({
  burstEvery5to10: z.boolean().default(false),
  strongConflict: z.boolean().default(false),
  actionHeavy: z.boolean().default(false),
  visualStrong: z.boolean().default(false),
  paceFast: z.boolean().default(false),
});
export type IpStructureChecks = z.infer<typeof IpStructureChecksSchema>;

export const IpSelectScorecardSchema = z.object({
  dataOk: z.boolean().default(false),
  genreOk: z.boolean().default(false),
  structureFriendly: z.boolean().default(false),
  characterOk: z.boolean().default(false),
  structureChecks: IpStructureChecksSchema.default({}),
  readsApprox: z.number().int().nonnegative().default(0),
  commentsApprox: z.number().int().nonnegative().default(0),
  ratingApprox: z.number().min(0).max(5).default(0),
  finishRateOk: z.boolean().default(false),
  unsuitableHits: z.array(z.string()).default([]),
  copyrightConfirmed: z.boolean().default(false),
  platformAcceptsAdapt: z.boolean().default(false),
  note: z.string().default("四指标重点：结构友好+人物；番茄参考阈值仅人工填"),
});
export type IpSelectScorecard = z.infer<typeof IpSelectScorecardSchema>;

export const AdaptBudgetLiteSchema = z.object({
  sourceWords: z.number().int().nonnegative().default(0),
  chapterCount: z.number().int().nonnegative().default(0),
  targetEpisodes: z.number().int().positive().default(60),
  batchFrom: z.number().int().nonnegative().default(1),
  batchTo: z.number().int().nonnegative().default(20),
});
export type AdaptBudgetLite = z.infer<typeof AdaptBudgetLiteSchema>;

export const AdaptAnchorTableSchema = z.object({
  mainGoal: z.string().default(""),
  corePersona: z.string().default(""),
  goldFinger: z.string().default(""),
  worldRules: z.string().default(""),
  canCutSide: z.boolean().default(true),
  canMergeSupport: z.boolean().default(true),
  canReorder: z.boolean().default(true),
  canFrontloadCool: z.boolean().default(true),
});
export type AdaptAnchorTable = z.infer<typeof AdaptAnchorTableSchema>;

export const AdaptLoglinePackSchema = z.object({
  identity: z.string().default(""),
  coreConflict: z.string().default(""),
  turnChance: z.string().default(""),
  goldFinger: z.string().default(""),
  openConflict: z.string().default(""),
  dilemma: z.string().default(""),
  coreContradict: z.string().default(""),
  turnHook: z.string().default(""),
  powerGap: z.string().default(""),
});
export type AdaptLoglinePack = z.infer<typeof AdaptLoglinePackSchema>;

export const UnitCutRowSchema = z.object({
  id: z.string(),
  chapterFrom: z.number().int().positive().default(1),
  chapterTo: z.number().int().positive().default(3),
  conflict: z.string().default(""),
  emotionScore: z.number().min(-10).max(10).default(-6),
  /** 2–5 点情绪轨迹；缺省时以 emotionScore 单点表示 */
  emotionTrail: z.array(z.number().min(-10).max(10)).default([]),
  tight: z.boolean().default(true),
  keep: z.boolean().default(true),
});
export type UnitCutRow = z.infer<typeof UnitCutRowSchema>;

export const RebuildBlocksPlanSchema = z.object({
  mergeConflict: z.boolean().default(false),
  timeSkip: z.boolean().default(false),
  coolFront: z.boolean().default(false),
  cutPsychology: z.boolean().default(false),
  mergeChars: z.boolean().default(false),
  ironTriangle: z.boolean().default(false),
  cutEnv: z.boolean().default(false),
  cutRepeat: z.boolean().default(false),
  keepImportantSide: z.boolean().default(false),
  epOpen: z.string().default(""),
  epCarry: z.string().default(""),
  epSlap: z.string().default(""),
});
export type RebuildBlocksPlan = z.infer<typeof RebuildBlocksPlanSchema>;

export const EpisodeRhythmLiteSchema = z.object({
  minutesPerEp: z.number().min(1).max(3).default(2),
  conflictIn3s: z.boolean().default(false),
  pushEvery30s: z.boolean().default(false),
  first5sAction: z.string().default(""),
  sameBeatMax30s: z.boolean().default(false),
  paywallEp10: z.boolean().default(false),
  paywallEp20: z.boolean().default(false),
  cutAtEmotionLow: z.boolean().default(false),
  cutBeforeTwist: z.boolean().default(false),
  note: z.string().default("断章优先情绪峰值；≠查理短剧主线卡点"),
});
export type EpisodeRhythmLite = z.infer<typeof EpisodeRhythmLiteSchema>;

export const AvVerifyChecklistSchema = z.object({
  policyOk: z.boolean().default(false),
  performanceOk: z.boolean().default(false),
  aiGeneratable: z.boolean().default(false),
  costSceneOk: z.boolean().default(false),
  platformPrefOk: z.boolean().default(false),
});
export type AvVerifyChecklist = z.infer<typeof AvVerifyChecklistSchema>;

export const AdaptPitchPackGateSchema = z.object({
  anchorDone: z.boolean().default(false),
  unitCount: z.number().int().nonnegative().default(0),
  emotionPoints: z.number().int().nonnegative().default(0),
  scriptCount: z.number().int().nonnegative().default(0),
});
export type AdaptPitchPackGate = z.infer<typeof AdaptPitchPackGateSchema>;

export const IpAdaptWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-13.md/1").default("nines-13.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  select: IpSelectScorecardSchema.default({}),
  budget: AdaptBudgetLiteSchema.default({}),
  anchor: AdaptAnchorTableSchema.default({}),
  logline: AdaptLoglinePackSchema.default({}),
  units: z.array(UnitCutRowSchema).default([]),
  rebuild: RebuildBlocksPlanSchema.default({}),
  rhythm: EpisodeRhythmLiteSchema.default({}),
  av: AvVerifyChecklistSchema.default({}),
  pitchPack: AdaptPitchPackGateSchema.default({}),
  notes: z.string().default(""),
});
export type IpAdaptWorkflow = z.infer<typeof IpAdaptWorkflowSchema>;

export const IP_ADAPT_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "ip_select",
    level: "inspiration",
    label: "1.选书四指标",
    done: false,
    userAction: "四指标+不适类型+版权/收改编",
    aiAction: "ip.select_score",
    displayFields: ["select"],
  },
  {
    id: "ip_anchor",
    level: "framework",
    label: "2.锚定表",
    done: false,
    userAction: "不能动四要素",
    aiAction: "无",
    displayFields: ["anchor"],
  },
  {
    id: "ip_logline",
    level: "master",
    label: "3.梗概/导语",
    done: false,
    userAction: "四要素梗概+五要素导语",
    aiAction: "topic.logline_title",
    displayFields: ["logline"],
  },
  {
    id: "ip_units",
    level: "chapter",
    label: "4.单元拆解",
    done: false,
    userAction: "3–6章/单元；标紧松keep",
    aiAction: "ip.unit_cut",
    displayFields: ["units"],
  },
  {
    id: "ip_emotion",
    level: "chapter",
    label: "5.情绪量化",
    done: false,
    userAction: "单元情绪分；开篇宜≤-6",
    aiAction: "ip.emotion_quant",
    displayFields: ["units"],
  },
  {
    id: "ip_rebuild",
    level: "master",
    label: "6.压缩重构",
    done: false,
    userAction: "策略勾选+分集地图",
    aiAction: "ip.rebuild",
    displayFields: ["rebuild"],
  },
  {
    id: "ip_rhythm",
    level: "beat",
    label: "7.节奏/卡点",
    done: false,
    userAction: "前三秒/30秒/10·20付费/情绪断章",
    aiAction: "无",
    displayFields: ["rhythm"],
  },
  {
    id: "ip_av",
    level: "revise",
    label: "8.视听验证",
    done: false,
    userAction: "政策/表演/AI/成本/平台",
    aiAction: "无",
    displayFields: ["av"],
  },
  {
    id: "ip_pack",
    level: "revise",
    label: "9.交稿包闸",
    done: false,
    userAction: "锚定+单元+情绪+剧本",
    aiAction: "deliver.pitch_pack format-aware",
    displayFields: ["pitchPack"],
  },
  {
    id: "ip_sync",
    level: "revise",
    label: "10.回写总纲",
    done: false,
    userAction: "摘要非空",
    aiAction: "薄回写",
    displayFields: ["notes"],
  },
];

export function structureChecksAll(c: IpStructureChecks): boolean {
  return (
    c.burstEvery5to10 &&
    c.strongConflict &&
    c.actionHeavy &&
    c.visualStrong &&
    c.paceFast
  );
}

export function tomatoRefWarn(s: IpSelectScorecard): string | null {
  const misses: string[] = [];
  if (s.readsApprox > 0 && s.readsApprox < IP_TOMATO_REF.reads) {
    misses.push(`在读<${IP_TOMATO_REF.reads}`);
  }
  if (s.commentsApprox > 0 && s.commentsApprox < IP_TOMATO_REF.comments) {
    misses.push(`评论<${IP_TOMATO_REF.comments}`);
  }
  if (s.ratingApprox > 0 && s.ratingApprox < IP_TOMATO_REF.rating) {
    misses.push(`评分<${IP_TOMATO_REF.rating}`);
  }
  return misses.length ? `番茄参考尺偏低：${misses.join("、")}` : null;
}

export function deriveAdaptBudget(b: AdaptBudgetLite): {
  compressHint: string;
  unitQuotaHint: string;
} {
  const low = b.sourceWords > 0 ? Math.round(b.sourceWords / 5) : 0;
  const high = b.sourceWords > 0 ? Math.round(b.sourceWords / 4) : 0;
  const compressHint =
    b.sourceWords > 0
      ? `压缩目标约 ${low.toLocaleString()}–${high.toLocaleString()} 字（1/5–1/4）`
      : "填原文字数可派生压缩区间";
  const unitQuotaHint = `目标约 ${b.targetEpisodes} 集 → 紧单元建议 10–20（一单元≈2–3集）`;
  return { compressHint, unitQuotaHint };
}

export function unitEmotionTrail(u: UnitCutRow): number[] {
  if (u.emotionTrail.length >= 2) return u.emotionTrail.slice(0, 5);
  if (u.emotionTrail.length === 1) return u.emotionTrail;
  return [u.emotionScore];
}

export function validateUnitEmotionTrail(u: UnitCutRow): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const trail = unitEmotionTrail(u);
  const start = trail[0] ?? u.emotionScore;
  const end = trail[trail.length - 1] ?? start;
  if (start > -6) {
    return { ok: false, level: "warn", message: "开篇情绪宜≤-6" };
  }
  if (trail.length >= 2 && end < start) {
    return { ok: false, level: "warn", message: "末点宜不低于起点（上升趋势）" };
  }
  return { ok: true, level: "pass", message: "情绪轨迹可" };
}

export function deriveAdaptPitchPack(wf: IpAdaptWorkflow): AdaptPitchPackGate {
  return {
    anchorDone: wf.pitchPack.anchorDone || validateAdaptAnchor(wf.anchor).ok,
    unitCount: Math.max(
      wf.pitchPack.unitCount,
      wf.units.filter((u) => u.keep).length,
    ),
    emotionPoints: Math.max(wf.pitchPack.emotionPoints, wf.units.length),
    scriptCount: wf.pitchPack.scriptCount,
  };
}

export function validateIpSelectGoNoGo(s: IpSelectScorecard): {
  ok: boolean;
  level: "pass" | "fail" | "warn";
  message: string;
} {
  if (s.unsuitableHits.length > 0) {
    return {
      ok: false,
      level: "fail",
      message: `不适改编：${s.unsuitableHits.join(",")}`,
    };
  }
  const structureOk = s.structureFriendly || structureChecksAll(s.structureChecks);
  if (!s.dataOk || !s.genreOk || !structureOk || !s.characterOk) {
    return { ok: false, level: "warn", message: "四指标未齐" };
  }
  if (!s.copyrightConfirmed || !s.platformAcceptsAdapt) {
    return { ok: false, level: "warn", message: "版权/收改编未确认" };
  }
  const tomato = tomatoRefWarn(s);
  if (tomato) {
    return { ok: true, level: "warn", message: `选书 go（${tomato}）` };
  }
  if (!structureChecksAll(s.structureChecks) && s.structureFriendly) {
    return { ok: true, level: "warn", message: "选书 go（结构细项未全勾）" };
  }
  return { ok: true, level: "pass", message: "选书 go" };
}

export function validateAdaptAnchor(a: AdaptAnchorTable): {
  ok: boolean;
  level: "pass" | "fail";
  message: string;
} {
  if (
    !a.mainGoal.trim() ||
    !a.corePersona.trim() ||
    !a.goldFinger.trim() ||
    !a.worldRules.trim()
  ) {
    return { ok: false, level: "fail", message: "锚定缺不能动四要素" };
  }
  return { ok: true, level: "pass", message: "锚定齐" };
}

export function validateAdaptPitchPack(p: AdaptPitchPackGate): {
  ok: boolean;
  level: "pass" | "fail";
  message: string;
} {
  if (!p.anchorDone || p.unitCount < 1 || p.emotionPoints < 1 || p.scriptCount < 1) {
    return {
      ok: false,
      level: "fail",
      message: "交稿包须：锚定+单元≥1+情绪点≥1+剧本≥1",
    };
  }
  return { ok: true, level: "pass", message: "AdaptPitchPack 通过" };
}

export function validatePaywallEmotionCut(r: EpisodeRhythmLite): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!r.conflictIn3s || !r.pushEvery30s) {
    return { ok: false, level: "warn", message: "单集节奏未齐" };
  }
  if (!(r.paywallEp10 || r.paywallEp20)) {
    return { ok: false, level: "warn", message: "须标10或20集付费点" };
  }
  if (!r.cutAtEmotionLow && !r.cutBeforeTwist) {
    return { ok: false, level: "warn", message: "断章须情绪最低或即将反转" };
  }
  return { ok: true, level: "pass", message: "节奏/卡点对齐" };
}

export function summarizeIpAdaptToMaster(
  wf: IpAdaptWorkflow,
): Pick<MasterOutlineBody, "ipAdaptSummary" | "logline"> {
  const pack = deriveAdaptPitchPack(wf);
  const parts = [
    validateIpSelectGoNoGo(wf.select).ok ? "选书go" : "",
    validateAdaptAnchor(wf.anchor).ok ? "锚定齐" : "",
    wf.units.filter((u) => u.keep && u.tight).length
      ? `紧单元×${wf.units.filter((u) => u.keep && u.tight).length}`
      : "",
    validateAdaptPitchPack(pack).ok ? "交稿包" : "",
  ].filter(Boolean);
  const logline = [
    wf.logline.identity,
    wf.logline.coreConflict,
    wf.logline.turnChance,
    wf.logline.goldFinger,
    wf.logline.powerGap,
  ]
    .filter((x) => x.trim())
    .join(" · ");
  return { ipAdaptSummary: parts.join(" · "), logline };
}

export function ipAdaptWorkflowCompleteness(wf: IpAdaptWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = validateIpSelectGoNoGo(wf.select).ok;
  if (!stepDone[0]) missing.push("选书四指标");
  stepDone[1] = validateAdaptAnchor(wf.anchor).ok;
  if (!stepDone[1]) missing.push("锚定表");
  stepDone[2] =
    Boolean(wf.logline.identity.trim()) &&
    Boolean(wf.logline.coreConflict.trim()) &&
    Boolean(wf.logline.turnChance.trim()) &&
    Boolean(wf.logline.goldFinger.trim()) &&
    Boolean(wf.logline.powerGap.trim()) &&
    Boolean(wf.logline.openConflict.trim());
  if (!stepDone[2]) missing.push("梗概/导语");
  stepDone[3] = wf.units.filter((u) => u.keep).length >= 1;
  if (!stepDone[3]) missing.push("单元拆解");
  stepDone[4] = wf.units.some((u) => {
    const trail = unitEmotionTrail(u);
    return (trail[0] ?? u.emotionScore) <= -6;
  });
  if (!stepDone[4]) missing.push("情绪量化");
  stepDone[5] =
    (wf.rebuild.mergeConflict ||
      wf.rebuild.timeSkip ||
      wf.rebuild.coolFront ||
      wf.rebuild.cutPsychology ||
      wf.rebuild.mergeChars ||
      wf.rebuild.ironTriangle ||
      wf.rebuild.cutEnv ||
      wf.rebuild.cutRepeat) &&
    Boolean(wf.rebuild.epOpen.trim()) &&
    Boolean(wf.rebuild.epSlap.trim());
  if (!stepDone[5]) missing.push("压缩重构");
  stepDone[6] = validatePaywallEmotionCut(wf.rhythm).ok;
  if (!stepDone[6]) missing.push("节奏/卡点");
  stepDone[7] =
    wf.av.policyOk &&
    wf.av.performanceOk &&
    wf.av.aiGeneratable &&
    wf.av.costSceneOk &&
    wf.av.platformPrefOk;
  if (!stepDone[7]) missing.push("视听验证");
  const pack = deriveAdaptPitchPack(wf);
  stepDone[8] = validateAdaptPitchPack(pack).ok && pack.scriptCount >= 1;
  if (!stepDone[8]) missing.push("交稿包闸");
  stepDone[9] = Boolean(summarizeIpAdaptToMaster(wf).ipAdaptSummary.trim());
  if (!stepDone[9]) missing.push("回写总纲");
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
  };
}
