/** manju-genres: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


/* ───────────────────── 12.md：漫剧题材轨 ManjuGenreTrackWorkflow ───────────────────── */

export const ManjuGenreTrackKindSchema = z.enum([
  "upgrade",
  "anti_trope",
  "regret",
]);
export type ManjuGenreTrackKind = z.infer<typeof ManjuGenreTrackKindSchema>;

export const MANJU_GENRE_TRACK_LABELS: Record<ManjuGenreTrackKind, string> = {
  upgrade: "升级流（新人友好）",
  anti_trope: "反套路",
  regret: "后悔流",
};

export const UpgradeSevenBeatSchema = z.object({
  buffStack: z.string().default(""),
  strike: z.string().default(""),
  goldFingerOn: z.string().default(""),
  revengeMain: z.string().default(""),
  growSameTier: z.string().default(""),
  developCross: z.string().default(""),
  climax: z.string().default(""),
});
export type UpgradeSevenBeat = z.infer<typeof UpgradeSevenBeatSchema>;

export const AntiTropeThreeLayerSchema = z.object({
  characterLayer: z.string().default(""),
  plotLayer: z.string().default(""),
  worldLayer: z.string().default(""),
  writeToPlotLayer: z.boolean().default(true),
  tropeStockNoted: z.boolean().default(false),
});
export type AntiTropeThreeLayer = z.infer<typeof AntiTropeThreeLayerSchema>;

export const RegretTrackSchema = z.object({
  passiveWaitRegret: z.string().default(""),
  payHistoryFull: z.string().default(""),
  openingBuffStack: z.string().default(""),
  contrastWithUpgrade: z.string().default(""),
});
export type RegretTrack = z.infer<typeof RegretTrackSchema>;

export const EpisodeQuotaPlanSchema = z.object({
  openingEps: z.number().int().default(4),
  growEps: z.number().int().default(10),
  developEps: z.number().int().default(10),
  climaxEps: z.number().int().default(1),
  note: z.string().default("开场3–5 / 成长10 / 发展10 / 高潮1"),
});
export type EpisodeQuotaPlan = z.infer<typeof EpisodeQuotaPlanSchema>;

export const MANJU_DISCOURAGED_TOPICS = [
  "诡异",
  "国运/气运擂台",
  "斩仙台",
  "双主角/双穿越",
  "多世界堆砌",
  "无敌流灌水",
  "末世温馨无冲突",
] as const;

export const DiscouragedTopicCheckSchema = z.object({
  avoided: z.array(z.string()).default([]),
  allChecked: z.boolean().default(false),
});
export type DiscouragedTopicCheck = z.infer<typeof DiscouragedTopicCheckSchema>;

export const BenchmarkCollectionGateSchema = z.object({
  title: z.string().default(""),
  collectionCount: z.number().int().nonnegative().default(0),
  threshold: z.number().int().default(50000),
  deepDissectOk: z.boolean().default(false),
  note: z.string().default("收藏>5万才深拆；点击/评论辅看"),
});
export type BenchmarkCollectionGate = z.infer<typeof BenchmarkCollectionGateSchema>;

export const KernelExtractDrillSchema = z.object({
  humanFive: z
    .object({
      who: z.string().default(""),
      world: z.string().default(""),
      power: z.string().default(""),
      conflict: z.string().default(""),
      reward: z.string().default(""),
    })
    .default({}),
  aiFiveBrief: z.string().default(""),
  compared: z.boolean().default(false),
  note: z.string().default("先人手填五要素再 AI；链 SettingWorkbench"),
});
export type KernelExtractDrill = z.infer<typeof KernelExtractDrillSchema>;

export const GenderFreqHintSchema = z.object({
  female: z.string().default("女频：重制作/讨喜/情感线"),
  male: z.string().default("男频：事业线；主角可不那么讨喜"),
  acknowledged: z.boolean().default(false),
});
export type GenderFreqHint = z.infer<typeof GenderFreqHintSchema>;

export const ManjuGenreTrackWorkflowSchema = z.object({
  schemaVersion: z.literal("nines-12.md/1").default("nines-12.md/1"),
  currentStep: z.number().int().min(0).max(9).default(0),
  track: ManjuGenreTrackKindSchema.optional(),
  upgrade: UpgradeSevenBeatSchema.default({}),
  antiTrope: AntiTropeThreeLayerSchema.default({}),
  regret: RegretTrackSchema.default({}),
  quota: EpisodeQuotaPlanSchema.default({}),
  discouraged: DiscouragedTopicCheckSchema.default({}),
  benchmark: BenchmarkCollectionGateSchema.default({}),
  kernel: KernelExtractDrillSchema.default({}),
  genderHint: GenderFreqHintSchema.default({}),
  settingPackLinked: z.boolean().default(false),
  notes: z.string().default(""),
});
export type ManjuGenreTrackWorkflow = z.infer<typeof ManjuGenreTrackWorkflowSchema>;

export const MANJU_GENRE_TRACK_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "gt_pick",
    level: "inspiration",
    label: "1.选题材轨",
    done: false,
    userAction: "升级/反套路/后悔三选一",
    aiAction: "无",
    displayFields: ["track"],
  },
  {
    id: "gt_discourage",
    level: "inspiration",
    label: "2.不推荐自检",
    done: false,
    userAction: "勾避坑清单",
    aiAction: "链 genre_trim",
    displayFields: ["discouraged"],
  },
  {
    id: "gt_trackfill",
    level: "master",
    label: "3.题材框架填",
    done: false,
    userAction: "按轨填七段/三层/后悔对照",
    aiAction: "可扩写",
    displayFields: ["upgrade", "antiTrope", "regret"],
  },
  {
    id: "gt_quota",
    level: "chapter",
    label: "4.集数配额",
    done: false,
    userAction: "开场/成长/发展/高潮",
    aiAction: "无",
    displayFields: ["quota"],
  },
  {
    id: "gt_bench",
    level: "inspiration",
    label: "5.对标收藏闸",
    done: false,
    userAction: "收藏>阈值才深拆",
    aiAction: "analytics",
    displayFields: ["benchmark"],
  },
  {
    id: "gt_kernel",
    level: "master",
    label: "6.提炼内核",
    done: false,
    userAction: "人手五要素+对照AI",
    aiAction: "topic.world_setting",
    displayFields: ["kernel"],
  },
  {
    id: "gt_gender",
    level: "framework",
    label: "7.男女频提示",
    done: false,
    userAction: "确认差异提示",
    aiAction: "无",
    displayFields: ["genderHint"],
  },
  {
    id: "gt_setting",
    level: "framework",
    label: "8.链设定包",
    done: false,
    userAction: "勾已链 SettingWorkbench",
    aiAction: "topic.world_setting",
    displayFields: ["settingPackLinked"],
  },
  {
    id: "gt_sync",
    level: "revise",
    label: "9.回写摘要",
    done: false,
    userAction: "摘要非空",
    aiAction: "薄回写",
    displayFields: ["notes"],
  },
  {
    id: "gt_done",
    level: "revise",
    label: "10.题材轨完成",
    done: false,
    userAction: "前步齐",
    aiAction: "无",
    displayFields: [],
  },
];

export function validateBenchmarkCollection(b: BenchmarkCollectionGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!b.title.trim()) return { ok: false, level: "warn", message: "对标剧未填" };
  if (b.collectionCount < b.threshold) {
    return {
      ok: false,
      level: "warn",
      message: `收藏 ${b.collectionCount}<${b.threshold}，勿深拆`,
    };
  }
  if (!b.deepDissectOk) {
    return { ok: false, level: "warn", message: "未确认可深拆" };
  }
  return { ok: true, level: "pass", message: "对标收藏闸通过" };
}

export function validateGenreTrackFill(wf: ManjuGenreTrackWorkflow): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!wf.track) return { ok: false, level: "warn", message: "未选题材轨" };
  if (wf.track === "upgrade") {
    const u = wf.upgrade;
    const ok = [
      u.buffStack,
      u.strike,
      u.goldFingerOn,
      u.revengeMain,
      u.growSameTier,
      u.developCross,
      u.climax,
    ].every((x) => x.trim());
    return ok
      ? { ok: true, level: "pass", message: "升级流七段齐" }
      : { ok: false, level: "warn", message: "升级流七段未齐" };
  }
  if (wf.track === "anti_trope") {
    const a = wf.antiTrope;
    const ok =
      Boolean(a.characterLayer.trim()) &&
      Boolean(a.plotLayer.trim()) &&
      a.writeToPlotLayer &&
      a.tropeStockNoted;
    return ok
      ? { ok: true, level: "pass", message: "反套路至剧情层" }
      : { ok: false, level: "warn", message: "反套路三层未齐" };
  }
  const r = wf.regret;
  const ok =
    Boolean(r.passiveWaitRegret.trim()) &&
    Boolean(r.payHistoryFull.trim()) &&
    Boolean(r.openingBuffStack.trim());
  return ok
    ? { ok: true, level: "pass", message: "后悔流齐" }
    : { ok: false, level: "warn", message: "后悔流未齐" };
}

export function validateKernelExtract(k: KernelExtractDrill): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const fiveOk = Object.values(k.humanFive).every((v) => v.trim());
  if (!fiveOk) return { ok: false, level: "warn", message: "人手五要素未齐" };
  if (!k.compared) return { ok: false, level: "warn", message: "未与AI对照" };
  return { ok: true, level: "pass", message: "提炼内核对照完成" };
}

export function summarizeManjuGenreTrackToMaster(
  wf: ManjuGenreTrackWorkflow,
): Pick<MasterOutlineBody, "manjuGenreTrackSummary"> {
  const parts = [
    wf.track ? `轨:${MANJU_GENRE_TRACK_LABELS[wf.track]}` : "",
    validateBenchmarkCollection(wf.benchmark).ok ? "对标>5万" : "",
    wf.settingPackLinked ? "已链设定包" : "",
    wf.discouraged.allChecked ? "避坑齐" : "",
  ].filter(Boolean);
  return { manjuGenreTrackSummary: parts.join(" · ") };
}

export function manjuGenreTrackWorkflowCompleteness(wf: ManjuGenreTrackWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = Boolean(wf.track);
  if (!stepDone[0]) missing.push("选题材轨");
  stepDone[1] =
    wf.discouraged.allChecked &&
    wf.discouraged.avoided.length >= MANJU_DISCOURAGED_TOPICS.length;
  if (!stepDone[1]) missing.push("不推荐自检");
  stepDone[2] = validateGenreTrackFill(wf).ok;
  if (!stepDone[2]) missing.push("题材框架填");
  stepDone[3] =
    wf.quota.openingEps >= 3 &&
    wf.quota.openingEps <= 5 &&
    wf.quota.growEps === 10 &&
    wf.quota.developEps === 10 &&
    wf.quota.climaxEps === 1;
  if (!stepDone[3]) missing.push("集数配额");
  stepDone[4] = validateBenchmarkCollection(wf.benchmark).ok;
  if (!stepDone[4]) missing.push("对标收藏闸");
  stepDone[5] = validateKernelExtract(wf.kernel).ok;
  if (!stepDone[5]) missing.push("提炼内核");
  stepDone[6] = wf.genderHint.acknowledged;
  if (!stepDone[6]) missing.push("男女频提示");
  stepDone[7] = wf.settingPackLinked;
  if (!stepDone[7]) missing.push("链设定包");
  stepDone[8] = Boolean(summarizeManjuGenreTrackToMaster(wf).manjuGenreTrackSummary.trim());
  if (!stepDone[8]) missing.push("回写摘要");
  stepDone[9] = stepDone.slice(0, 9).every(Boolean);
  if (!stepDone[9]) missing.push("题材轨完成");
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
  };
}
