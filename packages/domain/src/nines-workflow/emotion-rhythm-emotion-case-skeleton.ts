/** emotion-rhythm-emotion-case-skeleton: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { BlindWriteDrillSchema, DEFAULT_EMOTION_RENDER_ITEMS, EditorRejectDiagnoseSchema, EmotionAnchorSchema, EmotionRenderCheckItemSchema, HookLeadFourAxesSchema, PlatformEmotionPolicySchema, RhythmFourDimSchema, SeePersonThroughEventSchema, ShowDontTellScanSchema, ThreeRoundPullFormulaSchema, classifyWorkGenreByHarm, validateObstacleEscalation, validateRanBoundToShuang, validateTightLooseMatch, validateZhangChiSequence } from "./emotion-rhythm.ts";
import type { RhythmFourDim, SeePersonThroughEvent, ThreeRoundPullFormula } from "./emotion-rhythm.ts";
import type { MasterOutlineBody } from "./foundations.ts";
import { rhythmQuantCompleteness } from "./workflow-checks.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


export type EmotionCaseSkeleton = {
  id: string;
  title: string;
  kind: "虐三轮" | "爽三轮" | "以事见人" | "节奏范本" | "追妻映射";
  steps: string[];
};

export const EMOTION_CASE_SKELETONS: EmotionCaseSkeleton[] = [
  {
    id: "qingshenshen",
    title: "《情深深雨蒙蒙》虐文三轮",
    kind: "虐三轮",
    steps: [
      "锚定：不配被爱",
      "缺口：何书桓温暖",
      "轮1：部分满足→家人反对",
      "轮2：和好后发现赌约假温暖",
      "轮3：假破局→预期落空",
      "复盘放大；主角不认命",
    ],
  },
  {
    id: "workplace",
    title: "职场逆袭爽文三轮",
    kind: "爽三轮",
    steps: [
      "锚定：打压/房贷/被嘲笑",
      "缺口：玉佩读心术",
      "轮1：小项目搞定",
      "轮2：解决危机发现黑手",
      "轮3：深层能力反击身败名裂",
      "复盘放大+反派下场",
    ],
  },
  {
    id: "gender_bias",
    title: "重男轻女·以事见人",
    kind: "以事见人",
    steps: [
      "女主求礼物勉强得便宜货（反应）",
      "弟弟要贵鞋妈妈卖首饰（对照）",
      "奶奶/邻居正负评论（气氛）",
    ],
  },
  {
    id: "dafeng",
    title: "《大奉打更人》节奏范本",
    kind: "节奏范本",
    steps: ["危机睁眼流开篇", "高信息密度", "单元间一张一弛"],
  },
  {
    id: "taohua",
    title: "《桃花马上请长缨》短篇节奏写长篇",
    kind: "节奏范本",
    steps: ["单章约 1000 字提速", "框架好→IP 可多次改编", "改编是重构"],
  },
  {
    id: "chase_wife",
    title: "追妻虐→毁→追→和 ≡ 三轮公式",
    kind: "追妻映射",
    steps: ["虐", "毁", "追", "和"],
  },
];

export const EmotionRhythmWorkflowSchema = z.object({
  schemaVersion: z.string().default("nines-5.md/1"),
  anchor: EmotionAnchorSchema.default({}),
  platform: PlatformEmotionPolicySchema.default({}),
  pull: ThreeRoundPullFormulaSchema.default({}),
  seePerson: SeePersonThroughEventSchema.default({}),
  showDontTell: ShowDontTellScanSchema.default({}),
  renderChecklist: z
    .array(EmotionRenderCheckItemSchema)
    .default(DEFAULT_EMOTION_RENDER_ITEMS),
  rhythm: RhythmFourDimSchema.default({}),
  hookLead: HookLeadFourAxesSchema.default({}),
  blindWrite: BlindWriteDrillSchema.default({}),
  diagnose: EditorRejectDiagnoseSchema.default({}),
  crisisOpenEye: z.boolean().default(false), // 危机睁眼流开篇
  shortPaceLongForm: z.boolean().default(false), // 短篇节奏写长篇
  currentStep: z.number().int().min(1).max(10).default(1),
  notes: z.string().default(""),
});
export type EmotionRhythmWorkflow = z.infer<typeof EmotionRhythmWorkflowSchema>;

/** 5.md 十步检查点（与 SHORT_NOVEL / SWAP / EXPECTATION_CONFLICT 并存） */
export const EMOTION_RHYTHM_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "er_anchor",
    level: "master",
    label: "1.锚定核心情绪",
    done: false,
    userAction: "选爽/虐/甜等；填伤害程度与主角状态；看平台提示；新手锁单一",
    aiAction: "可建议类型，人不改锚点不推进",
    displayFields: ["anchor", "harmLevel", "genreLabel", "platformHints"],
  },
  {
    id: "er_gap",
    level: "master",
    label: "2.制造缺口/预期",
    done: false,
    userAction: "写目标或金手指/温暖/希望；可填 L4 期待 id",
    aiAction: "可从梗概建议缺口，人确认",
    displayFields: ["gapExpectation", "linkedExpectationId"],
  },
  {
    id: "er_three_round",
    level: "chapter",
    label: "3.三轮拉扯",
    done: false,
    userAction: "填轮1–3；阻碍强度递增；虐勾不认命",
    aiAction: "可扩拉扯草案；校验递减告警",
    displayFields: ["rounds", "obstacleLevels", "refuseFate"],
  },
  {
    id: "er_see_person",
    level: "beat",
    label: "4.以事见人",
    done: false,
    userAction: "每场填主角反应；尽量加对照+气氛（非 4.md 三类情绪链）",
    aiAction: "可建议对照组",
    displayFields: ["scenes", "protagonistReaction", "controlGroup", "atmosphere"],
  },
  {
    id: "er_show_tell",
    level: "draft",
    label: "5.展示非告知",
    done: false,
    userAction: "扫描告知句；改写；双层拆解台词/非语言",
    aiAction: "可跑 qc.show_dont_tell",
    displayFields: ["tellHits", "rewriteStatus", "payloads"],
  },
  {
    id: "er_render",
    level: "draft",
    label: "6.渲染细则",
    done: false,
    userAction: "勾潜台词/动作目的/先因后果/倒计时等",
    aiAction: "可列缺项",
    displayFields: ["renderChecklist"],
  },
  {
    id: "er_pace_kuaiman",
    level: "framework",
    label: "7.节奏·快慢",
    done: false,
    userAction: "填卷/单元/章目标；高潮章数与间距",
    aiAction: "可对照注意力 2–3k 章长建议",
    displayFields: ["paceStructure"],
  },
  {
    id: "er_pace_shumi",
    level: "chapter",
    label: "8.节奏·疏密",
    done: false,
    userAction: "确认 RhythmQuant（3.md 并存）；填仿写量化结构",
    aiAction: "可统计情节点密度偏离",
    displayFields: ["rhythmQuant", "imitateQuantBrief"],
  },
  {
    id: "er_pace_zhangchi",
    level: "beat",
    label: "9.张弛+紧缓",
    done: false,
    userAction: "排单元松紧；选六要素；禁错配与属性飘忽",
    aiAction: "可检单调递增/错配",
    displayFields: ["zhangChi", "sceneElements", "fightPipeline"],
  },
  {
    id: "er_ending",
    level: "revise",
    label: "10.复盘放大+导语+诊断",
    done: false,
    userAction: "填升华/留白；导语四轴；退稿诊断；回勾 QC P2",
    aiAction: "可建议结尾与导语轴（不伪造 Prompt 原文）",
    displayFields: ["replayAmplify", "hookLead", "diagnose", "qcP2"],
  },
];

export function threeRoundPullCompleteness(pull: ThreeRoundPullFormula): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
  escalationOk: boolean;
  refuseFateOk: boolean;
} {
  const missing: string[] = [];
  if (!pull.gapExpectation.trim()) missing.push("制造缺口/预期");
  for (const r of pull.rounds) {
    if (!r.partialSatisfy.trim() && !r.obstacle.trim()) {
      missing.push(`第${r.index}轮内容`);
    }
  }
  if (!pull.replayAmplify.trim() && pull.replayMode === "未定") {
    missing.push("复盘放大");
  }
  const esc = validateObstacleEscalation(pull);
  const refuseFateOk = pull.outcome === "fallthrough" ? pull.refuseFate : true;
  if (!esc.ok) missing.push("阻碍递进");
  if (!refuseFateOk) missing.push("虐文须不认命");
  const total = 2 + pull.rounds.length; // gap + rounds + replay roughly
  const filled = Math.max(0, total - missing.length);
  return {
    filled,
    total,
    missing,
    pct: Math.round((filled / total) * 100),
    escalationOk: esc.ok,
    refuseFateOk,
  };
}

export function seePersonCompleteness(see: SeePersonThroughEvent): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
  intensityWarnings: string[];
  canMarkDone: boolean;
} {
  const missing: string[] = [];
  const intensityWarnings: string[] = [];
  if (see.scenes.length === 0) missing.push("至少一场戏");
  let reactionOk = 0;
  for (const s of see.scenes) {
    if (!s.protagonistReaction.trim()) {
      missing.push(`场景「${s.sceneLabel || s.id || "?"}」缺主角反应`);
    } else {
      reactionOk += 1;
      if (!s.controlGroup.trim() || !s.atmosphereGroup.trim()) {
        intensityWarnings.push(
          `「${s.sceneLabel || s.id}」缺对照或气氛 → 情绪强度可能不足`,
        );
      }
    }
  }
  const total = Math.max(1, see.scenes.length);
  const filled = reactionOk;
  return {
    filled,
    total,
    missing,
    pct: Math.round((filled / total) * 100),
    intensityWarnings,
    canMarkDone: see.scenes.length > 0 && reactionOk === see.scenes.length,
  };
}

export function rhythmFourDimCompleteness(r: RhythmFourDim): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
  zhangChiOk: boolean;
  jinhuanWarnings: string[];
} {
  const missing: string[] = [];
  const k = r.kuaiman;
  if (!(k.chapterCharsMin >= 2000 && k.chapterCharsMax <= 3000)) {
    // still count as filled if defaults present — check notes or structure touched
  }
  const structureTouched =
    k.volumeCharsMin > 0 && k.unitCharsMin > 0 && k.chapterCharsMin > 0;
  if (!structureTouched) missing.push("快慢结构");
  const shumi = rhythmQuantCompleteness(r.shumi);
  if (!shumi.ok) missing.push("疏密/RhythmQuant");
  if (r.zhangChi.length === 0) missing.push("张弛序列");
  const zc = validateZhangChiSequence(r.zhangChi);
  const jinhuanWarnings: string[] = [];
  for (const b of r.jinhuan) {
    const v = validateTightLooseMatch(b);
    if (!v.ok) jinhuanWarnings.push(v.warning);
  }
  if (r.jinhuan.length === 0) missing.push("紧缓情节点");
  const total = 4;
  const filled = total - missing.length;
  return {
    filled: Math.max(0, filled),
    total,
    missing,
    pct: Math.round((Math.max(0, filled) / total) * 100),
    zhangChiOk: zc.ok,
    jinhuanWarnings,
  };
}

export function summarizeEmotionRhythmToMaster(
  wf: EmotionRhythmWorkflow,
): Pick<MasterOutlineBody, "emotionRhythmSummary" | "genre"> {
  const genre = classifyWorkGenreByHarm(wf.anchor.harmLevel, wf.anchor.core);
  const pull = threeRoundPullCompleteness(wf.pull);
  const see = seePersonCompleteness(wf.seePerson);
  const parts = [
    `核心情绪:${wf.anchor.core}`,
    `类型:${genre}`,
    `三轮:${pull.escalationOk ? "阻碍递进OK" : "阻碍递进待修"}`,
    `以事见人:${see.canMarkDone ? "反应齐全" : "待补反应"}`,
    wf.pull.replayMode !== "未定" ? `结尾:${wf.pull.replayMode}` : "",
  ].filter(Boolean);
  return {
    emotionRhythmSummary: parts.join(" · "),
    genre: genre === "未判定" ? wf.anchor.core : genre,
  };
}

/** 5.md 十步工作流完成度 */
export function emotionRhythmWorkflowCompleteness(wf: EmotionRhythmWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  canMarkSeePersonDone: boolean;
  canMarkPullDone: boolean;
  ranOk: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  // 1 锚定
  const ran = validateRanBoundToShuang(wf.anchor);
  const genreResolved =
    wf.anchor.genreLabel !== "未判定"
      ? wf.anchor.genreLabel
      : classifyWorkGenreByHarm(wf.anchor.harmLevel, wf.anchor.core);
  stepDone[0] = Boolean(wf.anchor.protagonistState.trim()) && genreResolved !== "未判定" && ran.ok;
  if (!stepDone[0]) missing.push("锚定核心情绪");

  // 2 缺口
  stepDone[1] = Boolean(wf.pull.gapExpectation.trim());
  if (!stepDone[1]) missing.push("制造缺口/预期");

  // 3 三轮
  const pullC = threeRoundPullCompleteness(wf.pull);
  const canMarkPullDone = pullC.escalationOk && pullC.refuseFateOk && pullC.missing.length === 0;
  stepDone[2] = canMarkPullDone;
  if (!stepDone[2]) missing.push("三轮拉扯");

  // 4 以事见人
  const seeC = seePersonCompleteness(wf.seePerson);
  stepDone[3] = seeC.canMarkDone;
  if (!stepDone[3]) missing.push("以事见人");

  // 5 Show don't tell
  // 可选自查，不计入必做步骤。

  // 6 渲染细则
  const renderDone = wf.renderChecklist.filter((i) => i.done).length;
  stepDone[5] = renderDone >= Math.ceil(wf.renderChecklist.length / 2);
  if (!stepDone[5]) missing.push("渲染细则");

  // 7 快慢
  stepDone[6] =
    wf.rhythm.kuaiman.chapterCharsMin >= 2000 &&
    wf.rhythm.kuaiman.chapterCharsMax <= 3000;
  if (!stepDone[6]) missing.push("节奏·快慢");

  // 8 疏密
  const rq = rhythmQuantCompleteness(wf.rhythm.shumi);
  stepDone[7] = rq.ok && Boolean(wf.rhythm.imitateQuantBrief.trim());
  if (!stepDone[7]) missing.push("节奏·疏密");

  // 9 张弛+紧缓
  const r4 = rhythmFourDimCompleteness(wf.rhythm);
  stepDone[8] =
    wf.rhythm.zhangChi.length >= 2 &&
    r4.zhangChiOk &&
    wf.rhythm.jinhuan.length >= 1 &&
    r4.jinhuanWarnings.length === 0;
  if (!stepDone[8]) missing.push("张弛+紧缓");

  // 10 结尾+导语+诊断
  const hookFilled =
    Boolean(wf.hookLead.antiCommonSense.trim()) ||
    Boolean(wf.hookLead.suspense.trim()) ||
    Boolean(wf.hookLead.draft.trim());
  stepDone[9] =
    (Boolean(wf.pull.replayAmplify.trim()) || wf.pull.replayMode !== "未定") &&
    hookFilled;
  if (!stepDone[9]) missing.push("复盘放大/导语");

  // auto genre if still 未判定 but harm set
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 9,
    missing,
    canMarkSeePersonDone: seeC.canMarkDone,
    canMarkPullDone,
    ranOk: ran.ok,
  };
}
