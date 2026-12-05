/** manju-advanced: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 17.md：漫剧进阶二 ManjuAdvancedWorkflow ───────────────────── */

export const MANJU_RENDER_FORMATS = ["仿真人", "2D", "3D", "IP改编"] as const;

export const ElementComboBoardSchema = z.object({
  worldview: z.string().default(""),
  identityContrast: z.string().default(""),
  limitedGoldFinger: z.string().default(""),
  coreAction: z.string().default(""),
  renderFormat: z.enum(["仿真人", "2D", "3D", "IP改编", ""]).default(""),
  seedNote: z.string().default(""),
});
export type ElementComboBoard = z.infer<typeof ElementComboBoardSchema>;

export const Act100SegmentSchema = z.object({
  id: z.string(),
  act: z.number().int().min(1).max(4),
  epFrom: z.number().int().positive(),
  epTo: z.number().int().positive(),
  task: z.string().default(""),
  done: z.boolean().default(false),
});
export type Act100Segment = z.infer<typeof Act100SegmentSchema>;

export const DEFAULT_ACT100_SEGMENTS: Act100Segment[] = [
  { id: "a1s1", act: 1, epFrom: 1, epTo: 10, task: "开局建期待/金手指亮相", done: false },
  { id: "a1s2", act: 1, epFrom: 11, epTo: 25, task: "压制→反杀；幕末新危机", done: false },
  { id: "a2s1", act: 2, epFrom: 26, epTo: 40, task: "升级循环/新对手", done: false },
  { id: "a2s2", act: 2, epFrom: 41, epTo: 50, task: "中点大事件", done: false },
  { id: "a3s1", act: 3, epFrom: 51, epTo: 70, task: "低谷+绝地反击", done: false },
  { id: "a3s2", act: 3, epFrom: 71, epTo: 75, task: "幕末危机抬升", done: false },
  { id: "a4s1", act: 4, epFrom: 76, epTo: 90, task: "决战铺垫/填坑", done: false },
  { id: "a4s2", act: 4, epFrom: 91, epTo: 100, task: "终局兑现+余韵钩", done: false },
];

export const Act100TaskTableSchema = z.object({
  segments: z.array(Act100SegmentSchema).default(DEFAULT_ACT100_SEGMENTS),
  importedFromAgent: z.boolean().default(false),
});
export type Act100TaskTable = z.infer<typeof Act100TaskTableSchema>;

export const OPENING_NINE_TYPES = [
  "冲突开场",
  "反差开场",
  "危机开场",
  "金手指开场",
  "悬念开场",
  "日常破局",
  "群像切入",
  "倒叙钩子",
  "规则展示",
] as const;

export const ENDING_HOOK_FIVE = [
  "信息差揭示",
  "危机降临",
  "反转预告",
  "人物抉择",
  "未解谜题",
] as const;

export const EpisodeCraftRowSchema = z.object({
  id: z.string(),
  episodeNo: z.number().int().positive(),
  openingType: z.string().default(""),
  endingHook: z.string().default(""),
  note: z.string().default(""),
});
export type EpisodeCraftRow = z.infer<typeof EpisodeCraftRowSchema>;

export const TropeDrillLiteSchema = z.object({
  infoGapIntrigue: z.boolean().default(false),
  sweetSpotlight: z.boolean().default(false),
  coolBeat: z.boolean().default(false),
  tearBeat: z.boolean().default(false),
  comedyBeat: z.boolean().default(false),
  note: z.string().default("≠ Charlie bridge8"),
});
export type TropeDrillLite = z.infer<typeof TropeDrillLiteSchema>;

export const ManjuTrendPitchAckSchema = z.object({
  followHot: z.boolean().default(false),
  pitchFastStudio: z.boolean().default(false),
  formatMatch: z.boolean().default(false),
});
export type ManjuTrendPitchAck = z.infer<typeof ManjuTrendPitchAckSchema>;

export const ManjuAdvancedWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-17.md/1").default("nines-17.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  combo: ElementComboBoardSchema.default({}),
  act100: Act100TaskTableSchema.default({}),
  episodeCraft: z.array(EpisodeCraftRowSchema).default([]),
  tropeDrill: TropeDrillLiteSchema.default({}),
  trendAck: ManjuTrendPitchAckSchema.default({}),
  notes: z.string().default(""),
});
export type ManjuAdvancedWorkflow = z.infer<typeof ManjuAdvancedWorkflowSchema>;

export const MANJU_ADVANCED_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "ma_combo",
    level: "inspiration",
    label: "1.元素叠加",
    done: false,
    userAction: "四维+形式",
    aiAction: "topic.core_hook_batch",
    displayFields: ["combo"],
  },
  {
    id: "ma_trend",
    level: "inspiration",
    label: "2.趋势投稿",
    done: false,
    userAction: "热点/快公司/形式",
    aiAction: "无",
    displayFields: ["trendAck"],
  },
  {
    id: "ma_act100",
    level: "master",
    label: "3.百集四幕",
    done: false,
    userAction: "四幕任务表",
    aiAction: "struct.act100_manju",
    displayFields: ["act100"],
  },
  {
    id: "ma_craft",
    level: "chapter",
    label: "4.开场/钩子",
    done: false,
    userAction: "≥3集填开场+钩子",
    aiAction: "无",
    displayFields: ["episodeCraft"],
  },
  {
    id: "ma_trope",
    level: "draft",
    label: "5.桥段练习",
    done: false,
    userAction: "≥2类勾选",
    aiAction: "无",
    displayFields: ["tropeDrill"],
  },
  {
    id: "ma_sync",
    level: "revise",
    label: "6.回写摘要",
    done: false,
    userAction: "摘要非空",
    aiAction: "薄回写",
    displayFields: ["notes"],
  },
];

export function validateElementCombo(c: ElementComboBoard): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (
    !c.worldview.trim() ||
    !c.identityContrast.trim() ||
    !c.limitedGoldFinger.trim() ||
    !c.coreAction.trim()
  ) {
    return { ok: false, level: "warn", message: "四维组合未齐" };
  }
  if (!c.renderFormat) {
    return { ok: false, level: "warn", message: "未选表现形式" };
  }
  return { ok: true, level: "pass", message: "元素叠加齐" };
}

export function validateAct100Tasks(t: Act100TaskTable): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const acts = new Set(t.segments.map((s) => s.act));
  if (acts.size < 4) {
    return { ok: false, level: "warn", message: "须覆盖四幕" };
  }
  const filled = t.segments.filter((s) => s.task.trim()).length;
  if (filled < 4) {
    return { ok: false, level: "warn", message: "至少4段任务有文案" };
  }
  return { ok: true, level: "pass", message: "百集任务表可" };
}

export function validateEpisodeCraft(rows: EpisodeCraftRow[]): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const okRows = rows.filter((r) => r.openingType.trim() && r.endingHook.trim());
  if (okRows.length < 3) {
    return { ok: false, level: "warn", message: `开场/钩子齐备 ${okRows.length}/3` };
  }
  return { ok: true, level: "pass", message: "开场钩子练习通过" };
}

export function summarizeManjuAdvancedToMaster(
  wf: ManjuAdvancedWorkflow,
): Pick<MasterOutlineBody, "manjuAdvancedSummary"> {
  const parts = [
    validateElementCombo(wf.combo).ok ? "四步组合" : "",
    validateAct100Tasks(wf.act100).ok ? "百集四幕" : "",
    validateEpisodeCraft(wf.episodeCraft).ok ? "钩子练" : "",
    wf.trendAck.followHot && wf.trendAck.pitchFastStudio && wf.trendAck.formatMatch
      ? "趋势ack"
      : "",
  ].filter(Boolean);
  return { manjuAdvancedSummary: parts.join(" · ") };
}

export function manjuAdvancedCompleteness(wf: ManjuAdvancedWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = validateElementCombo(wf.combo).ok;
  if (!stepDone[0]) missing.push("元素叠加");
  stepDone[1] =
    wf.trendAck.followHot && wf.trendAck.pitchFastStudio && wf.trendAck.formatMatch;
  if (!stepDone[1]) missing.push("趋势投稿");
  stepDone[2] = validateAct100Tasks(wf.act100).ok;
  if (!stepDone[2]) missing.push("百集四幕");
  stepDone[3] = validateEpisodeCraft(wf.episodeCraft).ok;
  if (!stepDone[3]) missing.push("开场/钩子");
  const tropeN = [
    wf.tropeDrill.infoGapIntrigue,
    wf.tropeDrill.sweetSpotlight,
    wf.tropeDrill.coolBeat,
    wf.tropeDrill.tearBeat,
    wf.tropeDrill.comedyBeat,
  ].filter(Boolean).length;
  stepDone[4] = tropeN >= 2;
  if (!stepDone[4]) missing.push("桥段练习");
  stepDone[5] = Boolean(summarizeManjuAdvancedToMaster(wf).manjuAdvancedSummary.trim());
  if (!stepDone[5]) missing.push("回写摘要");
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 6,
    missing,
  };
}
