/** male-long: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 狂更猫：MaleLongEngineWorkflow ───────────────────── */

export const TopicOrderGateSchema = z.object({
  scanRank: z.boolean().default(false),
  titleDone: z.boolean().default(false),
  blurbDone: z.boolean().default(false),
  openingDone: z.boolean().default(false),
  firstShowDone: z.boolean().default(false),
  note: z.string().default("顺序：扫榜→书名→简介→开头→首秀"),
  // 扫榜带入的对标书（用于回流选题，供 male.opening / 换元参考）
  benchmarkTitle: z.string().default(""),
  benchmarkSummary: z.string().default(""),
  benchmarkSource: z.string().default(""),
  benchmarkGenre: z.string().default(""),
});
export type TopicOrderGate = z.infer<typeof TopicOrderGateSchema>;

export const TitleFourQSchema = z.object({
  q1Identity: z.string().default(""),
  q2Conflict: z.string().default(""),
  q3Promise: z.string().default(""),
  q4Diff: z.string().default(""),
  candidateTitle: z.string().default(""),
});
export type TitleFourQ = z.infer<typeof TitleFourQSchema>;

export const BlurbFivePartsSchema = z.object({
  situation: z.string().default(""),
  piePromise: z.string().default(""),
  path: z.string().default(""),
  coolPreview: z.array(z.string()).default([]),
  close: z.string().default(""),
});
export type BlurbFiveParts = z.infer<typeof BlurbFivePartsSchema>;

export const FourArcCheckSchema = z.tuple([
  z.boolean(),
  z.boolean(),
  z.boolean(),
  z.boolean(),
]).default([false, false, false, false]);
export type FourArcCheck = z.infer<typeof FourArcCheckSchema>;

export const ANTI_STUCK_TEN_LABELS = [
  "1.金手指边界清不清？",
  "2.当前目标够不够具体？",
  "3.阻碍是否逻辑自洽？",
  "4.压抑段写足了吗？",
  "5.爆发是否用金手指？",
  "6.打脸对比场在哪？",
  "7.奖励是否快速展示？",
  "8.新目标是否已拉出？",
  "9.是否服务总主线？",
  "10.下一循环是否加强？",
] as const;

export const AntiStuckTenStepSchema = z.object({
  currentStep: z.number().int().min(1).max(10).default(1),
  notes: z.array(z.string()).default([]),
  lastResolvedAt: z.string().default(""),
});
export type AntiStuckTenStep = z.infer<typeof AntiStuckTenStepSchema>;

export const LoopChapterFunctionSchema = z.object({
  chapterNo: z.number().int().positive(),
  function: z.string().default(""),
});
export type LoopChapterFunction = z.infer<typeof LoopChapterFunctionSchema>;

export const LoopPlanSchema = z.object({
  loopIndex: z.number().int().positive().default(1),
  endShock: z.string().default(""),
  chapters: z.array(LoopChapterFunctionSchema).default([]),
  feedUpgradeLoop: z.boolean().default(true),
});
export type LoopPlan = z.infer<typeof LoopPlanSchema>;

export const StageSetupBeatSchema = z.object({
  chapterHint: z.string().default(""),
  heroGoal: z.string().default(""),
  foeGoals: z.array(z.string()).default([]),
  povFirst: z.string().default(""),
  scenePurpose: z.string().default(""),
});
export type StageSetupBeat = z.infer<typeof StageSetupBeatSchema>;

export const PlatformMilestoneChecklistSchema = z.object({
  daily4k: z.boolean().default(false),
  signed: z.boolean().default(false),
  firstShow: z.boolean().default(false),
  bookVolume: z.boolean().default(false),
  chaseRatioOk: z.boolean().default(false),
  finishReadOk: z.boolean().default(false),
  note: z.string().default("课内口径人工勾选；不接番茄 API"),
});
export type PlatformMilestoneChecklist = z.infer<typeof PlatformMilestoneChecklistSchema>;

export const MingAnCardSchema = z.object({
  mingIdentity: z.string().default(""),
  anIdentity: z.string().default(""),
  payoffBeat: z.string().default(""),
});
export type MingAnCard = z.infer<typeof MingAnCardSchema>;

export const MaleLongEngineWorkflowSchema = z.object({
  schemaVersion: z.literal("kgm-male-long/1").default("kgm-male-long/1"),
  currentStep: z.number().int().min(0).max(10).default(0),
  topicOrderGate: TopicOrderGateSchema.default({}),
  titleFourQ: TitleFourQSchema.default({}),
  blurbFiveParts: BlurbFivePartsSchema.default({}),
  mainlineOneLiner: z.string().default(""),
  coreHighlightOneLiner: z.string().default(""),
  fourArcCheck: FourArcCheckSchema,
  antiStuck: AntiStuckTenStepSchema.default({}),
  loopPlan: LoopPlanSchema.default({}),
  stageSetups: z.array(StageSetupBeatSchema).default([]),
  platformMilestones: PlatformMilestoneChecklistSchema.default({}),
  mingAn: MingAnCardSchema.default({}),
  goldFingerBrief: z.string().default(""),
  notes: z.string().default(""),
});
export type MaleLongEngineWorkflow = z.infer<typeof MaleLongEngineWorkflowSchema>;

export const MALE_LONG_KGM_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "ml_topic_gate",
    level: "inspiration",
    label: "1.选题顺序闸",
    done: false,
    userAction: "扫榜→书名→简介→开头→首秀",
    aiAction: "软阻 male.opening",
    displayFields: ["topicOrderGate"],
  },
  {
    id: "ml_title_blurb",
    level: "inspiration",
    label: "2.书名四问+五段简介",
    done: false,
    userAction: "四问+处境/画饼/路径/爽点/收束",
    aiAction: "无",
    displayFields: ["titleFourQ", "blurbFiveParts"],
  },
  {
    id: "ml_main_core",
    level: "master",
    label: "3.主线≠核心",
    done: false,
    userAction: "主线句+核心亮点+四弧勾选",
    aiAction: "薄回写 MasterOutline",
    displayFields: ["mainlineOneLiner", "coreHighlightOneLiner"],
  },
  {
    id: "ml_gold",
    level: "framework",
    label: "4.金手指",
    done: false,
    userAction: "金手指简述",
    aiAction: "male.gold_finger",
    displayFields: ["goldFingerBrief"],
  },
  {
    id: "ml_loop",
    level: "master",
    label: "5.循环倒推",
    done: false,
    userAction: "endShock+≈15章功能",
    aiAction: "male.upgrade_loop",
    displayFields: ["loopPlan"],
  },
  {
    id: "ml_stage",
    level: "chapter",
    label: "6.搭台子",
    done: false,
    userAction: "hero/foe/POV/目的",
    aiAction: "scene.solution_fanout",
    displayFields: ["stageSetups"],
  },
  {
    id: "ml_antistuck",
    level: "chapter",
    label: "7.不卡文十条",
    done: false,
    userAction: "currentStep 1–10",
    aiAction: "stuck_at_step→upgrade_loop",
    displayFields: ["antiStuck"],
  },
  {
    id: "ml_mingan",
    level: "framework",
    label: "8.明暗牌",
    done: false,
    userAction: "明/暗身份+兑现节拍",
    aiAction: "无",
    displayFields: ["mingAn"],
  },
  {
    id: "ml_platform",
    level: "revise",
    label: "9.平台里程碑",
    done: false,
    userAction: "日更/签约/首秀等人工勾",
    aiAction: "male.risk 软提示",
    displayFields: ["platformMilestones"],
  },
  {
    id: "ml_done",
    level: "revise",
    label: "10.完成",
    done: false,
    userAction: "前步齐",
    aiAction: "无",
    displayFields: [],
  },
];

export function validateTopicOrderGate(g: TopicOrderGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
  softBlockOpening: boolean;
} {
  const flags = [g.scanRank, g.titleDone, g.blurbDone, g.openingDone, g.firstShowDone];
  const n = flags.filter(Boolean).length;
  const softBlockOpening = !(g.scanRank && g.titleDone && g.blurbDone);
  if (n < 5) {
    return {
      ok: false,
      level: "warn",
      message: `选题顺序闸 ${n}/5${softBlockOpening ? "（opening 软阻）" : ""}`,
      softBlockOpening,
    };
  }
  return { ok: true, level: "pass", message: "选题顺序闸齐", softBlockOpening: false };
}

export function validateTitleFourQ(t: TitleFourQ): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const filled = [t.q1Identity, t.q2Conflict, t.q3Promise, t.q4Diff, t.candidateTitle].filter(
    (s) => s.trim(),
  ).length;
  if (filled < 5) {
    return { ok: false, level: "warn", message: `书名四问 ${filled}/5` };
  }
  return { ok: true, level: "pass", message: "书名四问齐" };
}

export function validateBlurbFiveParts(b: BlurbFiveParts): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const coolN = b.coolPreview.filter((x) => x.trim()).length;
  if (
    !b.situation.trim() ||
    !b.piePromise.trim() ||
    !b.path.trim() ||
    coolN < 1 ||
    !b.close.trim()
  ) {
    return {
      ok: false,
      level: "warn",
      message: `五段简介未齐（爽点预知 ${coolN}，建议1–3）`,
    };
  }
  return { ok: true, level: "pass", message: "五段简介齐" };
}

export function validateMainlineCoreGate(
  mainline: string,
  core: string,
  arcs: FourArcCheck,
): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!mainline.trim() || !core.trim()) {
    return { ok: false, level: "warn", message: "主线/核心亮点双句缺一" };
  }
  if (mainline.trim() === core.trim()) {
    return { ok: false, level: "warn", message: "主线≠核心：两句不可相同" };
  }
  const arcN = arcs.filter(Boolean).length;
  if (arcN < 4) {
    return { ok: false, level: "warn", message: `四弧勾选 ${arcN}/4` };
  }
  return { ok: true, level: "pass", message: "主线≠核心闸过" };
}

export function validateLoopPlan(p: LoopPlan): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!p.endShock.trim()) {
    return { ok: false, level: "warn", message: "循环终点震惊点未填" };
  }
  if (p.chapters.length < 10) {
    return {
      ok: false,
      level: "warn",
      message: `循环章功能 ${p.chapters.length}/≈15（至少10）`,
    };
  }
  const empty = p.chapters.filter((c) => !c.function.trim()).length;
  if (empty > 0) {
    return { ok: false, level: "warn", message: `${empty} 章功能空` };
  }
  return { ok: true, level: "pass", message: `循环#${p.loopIndex} 可喂 upgrade_loop` };
}

export function summarizeMaleLongEngineToMaster(
  wf: MaleLongEngineWorkflow,
): Pick<MasterOutlineBody, "maleLongEngineSummary"> {
  const parts = [
    validateTopicOrderGate(wf.topicOrderGate).ok ? "顺序闸" : "",
    wf.mainlineOneLiner.trim() ? "主线" : "",
    wf.coreHighlightOneLiner.trim() ? "核心" : "",
    validateLoopPlan(wf.loopPlan).ok ? `循环#${wf.loopPlan.loopIndex}` : "",
    wf.antiStuck.currentStep ? `卡文步${wf.antiStuck.currentStep}` : "",
  ].filter(Boolean);
  return { maleLongEngineSummary: parts.join(" · ") };
}

/** 薄回写：仅有内容时覆盖 logline / coreConflict */
export function patchMasterFromMaleLongEngine(
  wf: MaleLongEngineWorkflow,
  prev: MasterOutlineBody,
): MasterOutlineBody {
  const thin = summarizeMaleLongEngineToMaster(wf);
  return {
    ...prev,
    maleLongEngineSummary: thin.maleLongEngineSummary,
    ...(wf.mainlineOneLiner.trim() ? { logline: wf.mainlineOneLiner.trim() } : {}),
    ...(wf.coreHighlightOneLiner.trim()
      ? { coreConflictOneLiner: wf.coreHighlightOneLiner.trim() }
      : {}),
  };
}

export function maleLongEngineCompleteness(wf: MaleLongEngineWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  softBlockOpening: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  const gate = validateTopicOrderGate(wf.topicOrderGate);
  stepDone[0] = gate.ok;
  if (!stepDone[0]) missing.push("选题顺序闸");
  stepDone[1] =
    validateTitleFourQ(wf.titleFourQ).ok && validateBlurbFiveParts(wf.blurbFiveParts).ok;
  if (!stepDone[1]) missing.push("书名四问+五段简介");
  stepDone[2] = validateMainlineCoreGate(
    wf.mainlineOneLiner,
    wf.coreHighlightOneLiner,
    wf.fourArcCheck,
  ).ok;
  if (!stepDone[2]) missing.push("主线≠核心");
  stepDone[3] = Boolean(wf.goldFingerBrief.trim());
  if (!stepDone[3]) missing.push("金手指");
  stepDone[4] = validateLoopPlan(wf.loopPlan).ok;
  if (!stepDone[4]) missing.push("循环倒推");
  stepDone[5] =
    wf.stageSetups.length >= 1 &&
    wf.stageSetups.some(
      (s) =>
        Boolean(s.heroGoal.trim()) &&
        Boolean(s.scenePurpose.trim()) &&
        Boolean(s.povFirst.trim()),
    );
  if (!stepDone[5]) missing.push("搭台子");
  stepDone[6] = wf.antiStuck.currentStep >= 1 && wf.antiStuck.notes.length > 0;
  if (!stepDone[6]) missing.push("不卡文十条");
  stepDone[7] =
    Boolean(wf.mingAn.mingIdentity.trim()) &&
    Boolean(wf.mingAn.anIdentity.trim()) &&
    Boolean(wf.mingAn.payoffBeat.trim());
  if (!stepDone[7]) missing.push("明暗牌");
  const pm = wf.platformMilestones;
  stepDone[8] =
    [pm.daily4k, pm.signed, pm.firstShow, pm.bookVolume, pm.chaseRatioOk, pm.finishReadOk].filter(
      Boolean,
    ).length >= 3;
  if (!stepDone[8]) missing.push("平台里程碑");
  stepDone[9] = stepDone.slice(0, 9).every(Boolean);
  if (!stepDone[9]) missing.push("完成");
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
    softBlockOpening: gate.softBlockOpening,
  };
}
