/** workflow-checks: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { SIX_ELEMENT_LABELS } from "./adaptation-methods.ts";
import type { EmotionSlopeCompare, QcPriorityChecklist, QcPriorityItem, RhythmQuant, SixElementsMapping } from "./adaptation-methods.ts";
import type { SwapImitateWorkflow } from "./adaptation-methods-swap-imitate-workflow.ts";
import type { DissectParamsBody, ExpectationDesign1Plus3 } from "./expectation-conflict.ts";
import { OutlineLevelSchema, UNIT_SEVEN_STEP_IDS, UNIT_SEVEN_STEP_LABELS } from "./foundations.ts";
import type { UnitSevenSteps } from "./foundations.ts";


/* ───────────────────── 创作会话检查清单（用户操作全覆盖） ───────────────────── */

export const WorkflowCheckpointSchema = z.object({
  id: z.string(),
  level: OutlineLevelSchema,
  label: z.string(),
  done: z.boolean().default(false),
  blockedReason: z.string().optional(),
  userAction: z.string().default(""), // 用户本步必须做的事
  aiAction: z.string().default(""), // AI 本步可做的事
  displayFields: z.array(z.string()).default([]), // 本步应展示的信息字段
});
export type WorkflowCheckpoint = z.infer<typeof WorkflowCheckpointSchema>;

/** 短篇标准检查点（灵感→总纲→框架→章纲→细纲→初稿→修改） */
export const SHORT_NOVEL_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "cp_inspiration",
    level: "inspiration",
    label: "灵感 / 故事梗概入口",
    done: false,
    userAction: "明确写什么类型（短篇）、一句话方向；可从热点/拆书/对标进入",
    aiAction: "可扩写灵感候选，但由人筛选",
    displayFields: ["format", "genreTags", "logline", "source"],
  },
  {
    id: "cp_dissect",
    level: "inspiration",
    label: "拆书（参数）",
    done: false,
    userAction: "明确拆书目的→按单元故事拆→校对 AI 结果→提取核心梗",
    aiAction: "按 11 项参数模板输出；七步法反向验证稿",
    displayFields: [
      "purpose",
      "basic",
      "expectations",
      "setting",
      "storyline",
      "conflicts",
      "emotionCurve",
      "relationships",
      "twists",
      "qiChengZhuanHe",
      "sevenSteps",
      "rhythmStyle",
      "unitStories",
      "extractedHooks",
      "proofread",
    ],
  },
  {
    id: "cp_swap",
    level: "inspiration",
    label: "换元（可选）",
    done: false,
    userAction: "从多个换元方案中人工选定一个，不让 AI 乱选",
    aiAction: "出多个换元方案供人选择",
    displayFields: ["swapCandidates", "newSynopsis", "degree"],
  },
  {
    id: "cp_master",
    level: "master",
    label: "总纲（故事梗概）",
    done: false,
    userAction: "确认故事梗概可读、有因果；大期待/小期待写清；挂载 4.md 期待感+矛盾九步",
    aiAction: "在规则+指令约束下生成梗概候选",
    displayFields: [
      "logline",
      "bigExpectation",
      "smallExpectations",
      "coreConflictOneLiner",
      "pairingSummary",
      "screenScoreSummary",
    ],
  },
  {
    id: "cp_framework",
    level: "framework",
    label: "框架（人设·文风）",
    done: false,
    userAction: "短篇可省世界观/力量体系/势力/金手指；文风与角色通常必填",
    aiAction: "按省略标记生成设定包",
    displayFields: ["charactersBrief", "styleRules", "omit", "worldview", "goldFinger"],
  },
  {
    id: "cp_chapter",
    level: "chapter",
    label: "章纲",
    done: false,
    userAction: "按单元故事排列故事线；短篇无卷纲",
    aiAction: "输出章节故事线与集/章尾钩",
    displayFields: ["chapters", "unitStories", "hooks"],
  },
  {
    id: "cp_beat",
    level: "beat",
    label: "细纲",
    done: false,
    userAction: "最小单元情节：事件→因果→变化；用情节点个数控长",
    aiAction: "按情节点个数展开细纲，禁止一次全书",
    displayFields: ["beats", "plotPointCount", "emotionDelta"],
  },
  {
    id: "cp_draft",
    level: "draft",
    label: "正文初稿",
    done: false,
    userAction: "分段生成，每次约 2000～3000 字；验收情节点是否写全",
    aiAction: "按细纲与控长策略生成",
    displayFields: ["chunkMode", "plotPointCount", "minChars", "maxChars", "manuscript"],
  },
  {
    id: "cp_revise",
    level: "revise",
    label: "修改（节奏·情绪）",
    done: false,
    userAction: "仿写仿的是节奏和情绪；人工判断输出好坏",
    aiAction: "按情绪曲线/节奏报告提示修改点",
    displayFields: ["emotionCurve", "rhythm", "qc"],
  },
];

/** 3.md 换元七步检查点（与 SHORT_NOVEL_CHECKPOINTS 并存） */
export const SWAP_SEVEN_STEP_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "swap_goal",
    level: "inspiration",
    label: "1.定目标（类型+一度/二度）",
    done: false,
    userAction: "选类型、一度或二度、入门题材（爽文/甜文优先）；新人默认一度",
    aiAction: "可给题材偏好提示，不替人选定置换度",
    displayFields: ["methodSpectrum", "degree", "genrePreference", "avoidSciFi"],
  },
  {
    id: "swap_dissect",
    level: "inspiration",
    label: "2.拆模板（四层+有效情节点）",
    done: false,
    userAction: "确认综合/章纲/细纲+节奏/人设四层；互校有效情节点（复用 11 项产物）",
    aiAction: "细纲与节奏同步拆两遍供人比对",
    displayFields: ["fourLayers", "effectivePlotPoints", "crossCheck"],
  },
  {
    id: "swap_layer",
    level: "inspiration",
    label: "3.分层置换（方案人选）",
    done: false,
    userAction: "从多方案中 radio 选定；审核核心事件是否老套；填六元素映射",
    aiAction: "出 ≥3 方案（可强制不要科幻）；选定后出新梗概",
    displayFields: ["sixElements", "candidates", "selectedSwapId", "newSynopsis"],
  },
  {
    id: "swap_structure",
    level: "chapter",
    label: "4.搭结构（章纲→细纲批次）",
    done: false,
    userAction: "改章纲后每批 3～5 章改细纲；逐章标上下行；偏离则重生",
    aiAction: "按方案改章纲/细纲，禁止一次全书细纲",
    displayFields: ["chapterOutline", "beatBatches", "emotionSlopeCompare", "beatBatchSize"],
  },
  {
    id: "swap_details",
    level: "framework",
    label: "5.填细节（格式·角色）",
    done: false,
    userAction: "选对格式；短篇省略世界观等；配 2～6 人；三位一体+三字经自查",
    aiAction: "按 omit 与角色表填框架",
    displayFields: ["formatLock", "omitFlags", "castSize", "characterTrinity", "sanzijing"],
  },
  {
    id: "swap_body",
    level: "draft",
    label: "6.写正文（写一章改一章）",
    done: false,
    userAction: "逐章生成→润色→改好再下一章；字数偏多做减法",
    aiAction: "按细纲生成；可附润色与短篇通用要求",
    displayFields: ["chapterReviseBeforeNext", "chaptersRevised", "polishNotes"],
  },
  {
    id: "swap_qc",
    level: "revise",
    label: "7.修稿质检（P1→P2→P3）",
    done: false,
    userAction: "按优先级修；控制次数；人工确认非 AI 直出；可选自拆对照",
    aiAction: "框架性问题可检约 90%；情绪节奏交人；P3 去 AI 味",
    displayFields: ["qcPriority", "reviseRoundCount", "selfDissectCompare"],
  },
];

/** 4.md 期待感+矛盾九步检查点（与 SHORT_NOVEL / SWAP 检查点并存） */
export const EXPECTATION_CONFLICT_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "ec_synopsis",
    level: "master",
    label: "1.故事梗概",
    done: false,
    userAction: "确认一句话/梗概可读；可先筛换元方案再定「有没有得写」",
    aiAction: "出梗概候选；不替人判定好坏",
    displayFields: ["logline", "synopsis", "screenScore"],
  },
  {
    id: "ec_core_expect",
    level: "master",
    label: "2.核心期待",
    done: false,
    userAction: "写清主角目标；远打底近拉满；分解子目标与具体获得",
    aiAction: "可建议近期待落地，人不改目标不推进",
    displayFields: ["core", "farNearStrategy", "subGoals", "concreteGains"],
  },
  {
    id: "ec_core_conflict",
    level: "master",
    label: "3.核心矛盾",
    done: false,
    userAction: "按六要素设计；标竞争/敌对、内/外；禁合作共赢",
    aiAction: "可检六要素缺项，不替人写绝路",
    displayFields: ["conflictDesign", "sixChecklist"],
  },
  {
    id: "ec_1plus3",
    level: "master",
    label: "4.拆1+3",
    done: false,
    userAction: "填满核心+三小钩；小钩≤1000；短篇禁支线",
    aiAction: "可从梗概拆三轮拉扯候选",
    displayFields: ["design1Plus3", "noSidePlot"],
  },
  {
    id: "ec_pairing",
    level: "master",
    label: "5.期待↔矛盾配对",
    done: false,
    userAction: "核对核心↔核心、小钩↔矛盾ABC 一一对应",
    aiAction: "标出未配对项",
    displayFields: ["pairing"],
  },
  {
    id: "ec_upgrade",
    level: "master",
    label: "6.冲突升级",
    done: false,
    userAction: "选单/多事件；填 2～3 级；勾链条不断；被动捅马蜂窝",
    aiAction: "可扩升级步骤草案",
    displayFields: ["upgradeMode", "upgradeSteps", "chainUnbroken"],
  },
  {
    id: "ec_cool_reverse",
    level: "chapter",
    label: "7.爽点反推钩子",
    done: false,
    userAction: "先写爽点再反推钩子；填四步+三类情绪链；可追加伏笔台账",
    aiAction: "可建议钩子，人确认后写入",
    displayFields: ["coolPoint", "fourStep", "emotionChain3", "reverseHooks"],
  },
  {
    id: "ec_opening",
    level: "draft",
    label: "8.开篇门禁",
    done: false,
    userAction: "勾 300～500 / 2000～3000；可加时间与危机",
    aiAction: "可检测开篇是否亮核心期待",
    displayFields: ["goldChapterChars", "openingRevealByChars", "timeCrisis"],
  },
  {
    id: "ec_revise",
    level: "revise",
    label: "9.改稿清单",
    done: false,
    userAction: "按期待感+矛盾 check 逐项勾；中期代入期待",
    aiAction: "可跑 struct.expectation 诊断",
    displayFields: ["reviseChecklist", "midImmersion"],
  },
];

/** 完成度：拆书参数 11 项哪些已填 */
export function dissectParamsCompleteness(body: DissectParamsBody): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
} {
  const checks: [string, boolean][] = [
    ["基本信息", Boolean(body.basic.synopsis.trim() || body.basic.genre.trim())],
    ["期待感", Boolean(body.expectations.big.trim() || body.expectations.small.length)],
    ["故事设定", Boolean(body.setting.background.trim() || body.setting.protagonist.trim())],
    ["故事脉络", Boolean(body.storyline.coreContent.trim())],
    ["核心冲突", body.conflicts.length > 0],
    ["情绪曲线", body.emotionCurve.length > 0],
    ["人物关系", body.relationships.length > 0],
    ["故事反转", body.twists.length > 0],
    [
      "起承转合",
      Boolean(
        body.qiChengZhuanHe.qi.trim() ||
          body.qiChengZhuanHe.cheng.trim() ||
          body.qiChengZhuanHe.zhuan.trim() ||
          body.qiChengZhuanHe.he.trim(),
      ),
    ],
    [
      "七步法",
      Boolean(
        body.sevenSteps.goal.trim() ||
          body.sevenSteps.obstacle.trim() ||
          body.sevenSteps.ending.trim(),
      ),
    ],
    [
      "整体节奏/风格",
      Boolean(body.rhythmStyle.rhythm.trim() || body.rhythmStyle.style.trim()),
    ],
  ];
  const missing = checks.filter(([, ok]) => !ok).map(([name]) => name);
  const filled = checks.length - missing.length;
  return {
    filled,
    total: checks.length,
    missing,
    pct: Math.round((filled / checks.length) * 100),
  };
}

/** 故事七步法完成度 */
export function unitSevenStepsCompleteness(steps: UnitSevenSteps): {
  filled: number;
  total: number;
  missing: string[];
  earlySuccessRisk: boolean;
} {
  const missing = UNIT_SEVEN_STEP_IDS.filter((id) => !steps[id].trim()).map(
    (id) => UNIT_SEVEN_STEP_LABELS[id],
  );
  const earlySuccessRisk =
    Boolean(steps.result.trim()) &&
    /成功|顺利|轻易|马上|立刻成功/.test(steps.result) &&
    !steps.accident.trim();
  return {
    filled: UNIT_SEVEN_STEP_IDS.length - missing.length,
    total: UNIT_SEVEN_STEP_IDS.length,
    missing,
    earlySuccessRisk,
  };
}

/** 六元素映射完成度 */
export function sixElementsCompleteness(m: SixElementsMapping): {
  filled: number;
  total: number;
  missing: string[];
  degreeConflict: boolean;
  pct: number;
} {
  const missing: string[] = [];
  for (const row of m.rows) {
    const label = SIX_ELEMENT_LABELS[row.key];
    if (!row.source.trim()) missing.push(`${label}·原文`);
    if (row.swappable && !row.target.trim()) missing.push(`${label}·置换`);
  }
  const eventRow = m.rows.find((r) => r.key === "event");
  /** 二度必须换事件；一度不应把事件标成可换且已填成不同 */
  const degreeConflict =
    (m.degree === "twice" && eventRow && !eventRow.target.trim()) ||
    (m.degree === "once" && eventRow?.swappable === true && Boolean(eventRow.target.trim()));
  const total = m.rows.length * 2;
  const filled = total - missing.length;
  return {
    filled: Math.max(0, filled),
    total,
    missing,
    degreeConflict: Boolean(degreeConflict),
    pct: Math.round((Math.max(0, filled) / total) * 100),
  };
}

/** 节奏量化：是否相对默认目标有偏离提示 */
export function rhythmQuantCompleteness(r: RhythmQuant): {
  ok: boolean;
  warnings: string[];
} {
  const warnings: string[] = [];
  if (r.actualChapters != null && Math.abs(r.actualChapters - r.targetChapters) > 3) {
    warnings.push(`章数 ${r.actualChapters} 偏离目标 ${r.targetChapters}`);
  }
  for (const n of r.actualPlotPointsPerChapter) {
    if (n < r.plotPointsPerChapterMin || n > r.plotPointsPerChapterMax) {
      warnings.push(`某章情节点 ${n} 不在 ${r.plotPointsPerChapterMin}～${r.plotPointsPerChapterMax}`);
      break;
    }
  }
  return { ok: warnings.length === 0, warnings };
}

/** 情绪上下行对照 */
export function emotionSlopeCompleteness(c: EmotionSlopeCompare): {
  total: number;
  aligned: number;
  misaligned: number;
  misalignedChapters: number[];
} {
  const misalignedChapters = c.items.filter((i) => !i.aligned).map((i) => i.chapterNo);
  return {
    total: c.items.length,
    aligned: c.items.filter((i) => i.aligned).length,
    misaligned: misalignedChapters.length,
    misalignedChapters,
  };
}

/** 质检优先级完成度 */
export function qcPriorityCompleteness(q: QcPriorityChecklist): {
  p1: { filled: number; total: number };
  p2: { filled: number; total: number };
  p3: { filled: number; total: number };
  frameworkSuspect: boolean;
  readyToSubmit: boolean;
} {
  const count = (items: QcPriorityItem[]) => ({
    filled: items.filter((i) => i.done).length,
    total: items.length,
  });
  const p1 = count(q.p1Framework);
  const p2 = count(q.p2EmotionRhythm);
  const p3 = count(q.p3Language);
  const tooManyRounds = q.selfReviseRounds >= 4 || q.editorReviseRounds >= 5;
  const frameworkSuspect = q.frameworkSuspect || tooManyRounds;
  const readyToSubmit =
    p1.filled === p1.total &&
    p2.filled === p2.total &&
    q.humanReviewed &&
    !frameworkSuspect;
  return { p1, p2, p3, frameworkSuspect, readyToSubmit };
}

/** 换元七步整体完成度 */
export function swapImitateCompleteness(wf: SwapImitateWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  canAdvance: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  // 1 定目标
  stepDone[0] = Boolean(wf.method.preferredDegree && wf.method.genrePreference);
  if (!stepDone[0]) missing.push("定目标");

  // 2 拆模板四层（至少综合+细纲节奏）
  stepDone[1] =
    wf.fourLayers.comprehensiveDone &&
    wf.fourLayers.beatAndRhythmDone &&
    wf.fourLayers.crossCheckPassed !== false;
  if (!stepDone[1]) missing.push("拆模板四层/互校");

  // 3 人选方案 + 新梗概
  stepDone[2] = Boolean(wf.selectedSwapId && wf.newSynopsis.trim());
  if (!stepDone[2]) missing.push("选定换元方案");

  // 4 章纲 + 细纲进度
  const beatsDone =
    wf.beatSwapProgress.length > 0 && wf.beatSwapProgress.every((b) => b.done);
  stepDone[3] = wf.chapterOutlineReady && beatsDone;
  if (!stepDone[3]) missing.push("章纲/细纲批次");

  // 5 格式与角色
  const castOk = wf.castCount >= wf.castMin && wf.castCount <= wf.castMax;
  stepDone[4] = wf.formatLock === "short_novel" ? castOk : castOk;
  if (!castOk) missing.push("角色人数 2～6");

  // 6 写一章改一章
  const chaptersOk =
    wf.chaptersRevised.length === 0 ||
    wf.chaptersRevised.every((c) => !c.generated || c.humanRevised);
  stepDone[5] = chaptersOk && wf.chapterReviseBeforeNext;
  if (!chaptersOk) missing.push("存在未改好的已生成章");

  // 7 质检
  const qc = qcPriorityCompleteness(wf.qc);
  stepDone[6] = qc.readyToSubmit;
  if (!stepDone[6]) missing.push("质检未达可交稿");

  const filledSteps = stepDone.filter(Boolean).length;
  return {
    step: wf.currentStep,
    filledSteps,
    totalSteps: 7,
    missing,
    canAdvance: filledSteps < 7,
  };
}

/** 4.md：1+3 完成度 */
export function expectation1Plus3Completeness(d: ExpectationDesign1Plus3): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
  smallSlotCount: number;
} {
  const missing: string[] = [];
  if (!d.core.content.trim()) missing.push("核心期待");
  if (!d.core.castAt.trim()) missing.push("核心抛钩位置");
  const smallFilled = d.small.filter((s) => s.content.trim()).length;
  if (smallFilled < 3) missing.push(`小期待槽位 ${smallFilled}/3`);
  d.small.forEach((s, i) => {
    if (s.content.trim() && !s.castAt.trim()) missing.push(`小期待${i + 1}抛钩`);
  });
  if (!d.farNearStrategy.trim()) missing.push("远近策略");
  const total = 5;
  const filled = total - missing.length;
  return {
    filled: Math.max(0, filled),
    total,
    missing,
    pct: Math.round((Math.max(0, filled) / total) * 100),
    smallSlotCount: smallFilled,
  };
}
