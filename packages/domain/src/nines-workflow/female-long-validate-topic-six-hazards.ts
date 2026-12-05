/** female-long-validate-topic-six-hazards: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import type { EightPrewriteReports, FemaleCharCraft, FemaleDetailLab, FemaleEmotionLab, FemaleFourSwapThree, FemaleLongDepthWorkflow, FemaleMonetizePlan, FemalePaceCurveReport, FemalePaceDepth, FemaleRiskAvoidList, FemaleSerialMonitor, MainSubPlotArch, RetentionGate, TopicSixHazards } from "./female-long.ts";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


export function validateTopicSixHazards(h: TopicSixHazards): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const ok =
    h.noCold &&
    h.noHomogen &&
    h.noTooBig &&
    h.noTooSmall &&
    h.capabilityMatch &&
    h.noHardHotword;
  return ok
    ? { ok: true, level: "pass", message: "六雷区已过" }
    : { ok: false, level: "warn", message: "选题六雷区未齐" };
}

export function validateCharPractice(c: FemaleCharCraft): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (c.heroineCraft.length < 4) {
    return { ok: false, level: "warn", message: "女主四技巧未齐" };
  }
  if (c.heroCraft.length < 4) {
    return { ok: false, level: "warn", message: "男主四技巧未齐" };
  }
  const roles = new Set(c.cards.map((x) => x.role));
  const need = ["heroine", "hero", "support_pos", "support_neg"] as const;
  if (!need.every((r) => roles.has(r))) {
    return { ok: false, level: "warn", message: "须含女主/男主/正配/反配" };
  }
  const short = c.cards.filter((x) => x.bio.trim().length < c.minBioChars);
  if (short.length) {
    return {
      ok: false,
      level: "warn",
      message: `${short.length} 人未达 ${c.minBioChars} 字`,
    };
  }
  return { ok: true, level: "pass", message: "人设练习1通过" };
}

export function validateArchPractice(a: MainSubPlotArch): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!a.mainline.trim()) return { ok: false, level: "warn", message: "主线未填" };
  if (a.stageGoals.length < 3 || a.stageGoals.length > 4) {
    return { ok: false, level: "warn", message: "阶段性目标须 3–4 个" };
  }
  if (a.subPlots.length < 2 || a.subPlots.length > 3) {
    return { ok: false, level: "warn", message: "副线须 2–3 条" };
  }
  const share = a.subPlots.reduce((s, p) => s + p.volumeShare, 0);
  if (share > 1 / 3 + 0.001) {
    return { ok: false, level: "warn", message: "副线体量合计应≤主线1/3" };
  }
  if (a.archOutline.trim().length < a.minOutlineChars) {
    return {
      ok: false,
      level: "warn",
      message: `架构大纲须≥${a.minOutlineChars}字`,
    };
  }
  if (!a.nodeCh1.trim() || !a.nodeCh10.trim() || !a.nodeCh50.trim() || !a.nodeCh100.trim()) {
    return { ok: false, level: "warn", message: "1/10/50/100 节点未齐" };
  }
  return { ok: true, level: "pass", message: "架构练习2通过" };
}

export function validateRetentionTargets(r: RetentionGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!r.targetsLocked) {
    return { ok: false, level: "warn", message: "留存目标未锁定" };
  }
  if (r.ch1 < 70 || r.ch10 < 55 || r.ch50 < 40 || r.ch100 < 35) {
    return { ok: false, level: "warn", message: "留存目标低于课标 70/55/40/35" };
  }
  return { ok: true, level: "pass", message: "留存四节点达标" };
}

export function validateEightReports(e: EightPrewriteReports): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const done = e.items.filter((i) => i.done).length;
  if (done < 8) {
    return { ok: false, level: "warn", message: `八报告 ${done}/8` };
  }
  const noted = e.items.filter((i) => i.note.trim().length >= 20).length;
  if (noted < 4) {
    return {
      ok: false,
      level: "warn",
      message: `八报告已勾；薄备注≥20字仅 ${noted}/4`,
    };
  }
  return { ok: true, level: "pass", message: "八报告齐" };
}

export function summarizeFemaleLongDepthToMaster(
  wf: FemaleLongDepthWorkflow,
): Pick<MasterOutlineBody, "femaleLongDepthSummary"> {
  const parts = [
    wf.track.tier ? `赛道:${wf.track.tier}` : "",
    wf.track.subTrack ? wf.track.subTrack : "",
    wf.track.dreamHook.trim() ? "梦" : "",
    wf.track.healHook.trim() ? "补" : "",
    validateCharPractice(wf.chars).ok ? "人设练习OK" : "",
    validateEightReports(wf.eightReports).ok ? "八报告" : "",
    validateRetentionTargets(wf.retention).ok ? "留存锁" : "",
  ].filter(Boolean);
  return { femaleLongDepthSummary: parts.join(" · ") };
}

export function femaleLongDepthWorkflowCompleteness(wf: FemaleLongDepthWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  const industryOk =
    Boolean(wf.industrySelf.trim()) ||
    wf.industryChecks.boutiqueTrend ||
    wf.industryChecks.auditTighten ||
    wf.industryChecks.conflictCoolDown ||
    wf.industryChecks.aiManjuTrend;
  stepDone[0] = industryOk;
  if (!stepDone[0]) missing.push("行业自评");
  stepDone[1] =
    Boolean(wf.track.tier) &&
    Boolean(wf.track.marketHot.trim()) &&
    Boolean(wf.track.strength.trim()) &&
    Boolean(wf.track.differentiation.trim()) &&
    Boolean(wf.track.dreamHook.trim()) &&
    Boolean(wf.track.healHook.trim()) &&
    (wf.track.mixElements || wf.track.charDiff || wf.track.plotDiff || wf.track.dualPov);
  if (!stepDone[1]) missing.push("选题公式");
  stepDone[2] = validateTopicSixHazards(wf.topicHazards).ok;
  if (!stepDone[2]) missing.push("六雷区");
  stepDone[3] = validateCharPractice(wf.chars).ok;
  if (!stepDone[3]) missing.push("人设练习1");
  stepDone[4] =
    wf.charHazards.noCollapse &&
    wf.charHazards.noHeroTool &&
    wf.charHazards.noSaint &&
    wf.charHazards.noHomogen &&
    wf.charHazards.noFloating;
  if (!stepDone[4]) missing.push("人设五雷区");
  const archStructOk =
    Boolean(wf.arch.mainline.trim()) &&
    wf.arch.stageGoals.length >= 3 &&
    wf.arch.stageGoals.length <= 4 &&
    wf.arch.subPlots.length >= 2 &&
    wf.arch.subPlots.length <= 3 &&
    wf.arch.subPlots.reduce((s, p) => s + p.volumeShare, 0) <= 1 / 3 + 0.001 &&
    Boolean(wf.arch.nodeCh1.trim()) &&
    Boolean(wf.arch.nodeCh10.trim()) &&
    Boolean(wf.arch.nodeCh50.trim()) &&
    Boolean(wf.arch.nodeCh100.trim());
  stepDone[5] =
    archStructOk &&
    wf.archHazards.mainFocused &&
    wf.archHazards.subClosed &&
    wf.archHazards.emotionDriven &&
    wf.archHazards.logicSupport &&
    wf.archHazards.noBranchFlood &&
    wf.archHazards.nodePlanned;
  if (!stepDone[5]) missing.push("主副线架构");
  stepDone[6] = validateRetentionTargets(wf.retention).ok;
  if (!stepDone[6]) missing.push("留存节点");
  stepDone[7] = validateEightReports(wf.eightReports).ok;
  if (!stepDone[7]) missing.push("八报告");
  stepDone[8] =
    validateArchPractice(wf.arch).ok &&
    Boolean(summarizeFemaleLongDepthToMaster(wf).femaleLongDepthSummary.trim());
  if (!stepDone[8]) missing.push("练习2/回写");
  stepDone[9] = validateFemaleFourSwapThree(wf.fourSwapThree).ok;
  if (!stepDone[9]) missing.push("四换三");
  stepDone[10] = stepDone.slice(0, 10).every(Boolean);
  if (!stepDone[10]) missing.push("完成");
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 11,
    missing,
  };
}

export function validateFemaleFourSwapThree(f: FemaleFourSwapThree): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const baseOk =
    Boolean(f.baseBackground.trim()) &&
    Boolean(f.baseCharacter.trim()) &&
    Boolean(f.baseGoldFinger.trim()) &&
    Boolean(f.baseMainline.trim());
  if (!baseOk) {
    return { ok: false, level: "warn", message: "对标四要素未齐" };
  }
  if (!f.mainlineLocked) {
    return { ok: false, level: "warn", message: "主线应只读锁（四换三优先保留主线）" };
  }
  const swaps = [f.swapBackground, f.swapCharacter, f.swapGoldFinger].filter(Boolean).length;
  if (swaps < 3) {
    return { ok: false, level: "warn", message: `换三勾选 ${swaps}/3` };
  }
  if (
    !f.swappedBackground.trim() ||
    !f.swappedCharacter.trim() ||
    !f.swappedGoldFinger.trim()
  ) {
    return { ok: false, level: "warn", message: "换后背景/人设/金手指未填" };
  }
  return { ok: true, level: "pass", message: "四换三可链 swap" };
}

export const FEMALE_PACE_DEPTH_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "fp_curve",
    level: "master",
    label: "1.节奏曲线",
    done: false,
    userAction: "大纲≥600+六雷区+节点",
    aiAction: "female.pace",
    displayFields: ["paceDepth.curve"],
  },
  {
    id: "fp_emotion",
    level: "draft",
    label: "2.情绪练习",
    done: false,
    userAction: "至少3情绪×≥300",
    aiAction: "female.tension",
    displayFields: ["paceDepth.emotionLab"],
  },
  {
    id: "fp_detail",
    level: "draft",
    label: "3.细节打磨",
    done: false,
    userAction: "人设/场景/微反应≥150",
    aiAction: "无",
    displayFields: ["paceDepth.detailLab"],
  },
  {
    id: "fp_risk",
    level: "revise",
    label: "4.避坑清单",
    done: false,
    userAction: "≥10条",
    aiAction: "female.risk",
    displayFields: ["paceDepth.riskList"],
  },
  {
    id: "fp_monetize",
    level: "revise",
    label: "5.变现/改编",
    done: false,
    userAction: "方案≥8+改编≥300",
    aiAction: "无",
    displayFields: ["paceDepth.monetize"],
  },
  {
    id: "fp_serial",
    level: "revise",
    label: "6.连载监控",
    done: false,
    userAction: "双备案+周复盘",
    aiAction: "无",
    displayFields: ["paceDepth.serial"],
  },
];

export function validatePaceOutline(c: FemalePaceCurveReport): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (c.paceOutlineText.trim().length < c.minOutlineChars) {
    return {
      ok: false,
      level: "warn",
      message: `节奏大纲须≥${c.minOutlineChars}字`,
    };
  }
  const h = c.hazards;
  if (
    !h.noVacuum15 ||
    !h.noStackCool ||
    !h.noMidSoft ||
    !h.noRushEnd ||
    !h.noSlowOpen ||
    !h.genreMatch
  ) {
    return { ok: false, level: "warn", message: "六节奏雷区未齐" };
  }
  if (c.nodes.length < 3) {
    return { ok: false, level: "warn", message: "至少标3个节奏节点" };
  }
  return { ok: true, level: "pass", message: "节奏曲线齐" };
}

export function validateEmotionLab(e: FemaleEmotionLab): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const filled = e.samples.filter((s) => s.text.trim().length >= s.minChars);
  if (filled.length < 3) {
    return { ok: false, level: "warn", message: `情绪样章达标 ${filled.length}/3` };
  }
  return { ok: true, level: "pass", message: "情绪练习通过" };
}

export function validateDetailLab(d: FemaleDetailLab): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const ok =
    d.personaDetail.trim().length >= d.minChars &&
    d.sceneSensory.trim().length >= d.minChars &&
    d.microReaction.trim().length >= d.minChars;
  return ok
    ? { ok: true, level: "pass", message: "细节练习通过" }
    : { ok: false, level: "warn", message: `细节各须≥${d.minChars}字` };
}

export function validateRiskAvoidList(r: FemaleRiskAvoidList): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const n = r.items.filter((i) => i.text.trim()).length;
  if (n < r.minCount) {
    return { ok: false, level: "warn", message: `避坑清单 ${n}/${r.minCount}` };
  }
  return { ok: true, level: "pass", message: "避坑清单齐" };
}

export function validateMonetizePlan(m: FemaleMonetizePlan): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!m.platform) return { ok: false, level: "warn", message: "未选平台" };
  const items = m.planItems.filter((x) => x.trim()).length;
  if (items < m.minPlanItems) {
    return { ok: false, level: "warn", message: `变现方案 ${items}/${m.minPlanItems}` };
  }
  if (m.adaptFragment.trim().length < m.minAdaptChars) {
    return {
      ok: false,
      level: "warn",
      message: `改编片段须≥${m.minAdaptChars}字`,
    };
  }
  return { ok: true, level: "pass", message: "变现方案通过" };
}

export function validateSerialMonitor(s: FemaleSerialMonitor): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!s.backupPlanFast.trim() || !s.backupPlanSlow.trim()) {
    return { ok: false, level: "warn", message: "须填快/慢双备案" };
  }
  if (!s.weeklyReviewNoted) {
    return { ok: false, level: "warn", message: "须确认7日复盘" };
  }
  return { ok: true, level: "pass", message: "连载监控齐" };
}

export function summarizeFemalePaceDepthToMaster(
  pd: FemalePaceDepth,
): Pick<MasterOutlineBody, "femalePaceDepthSummary"> {
  const parts = [
    validatePaceOutline(pd.curve).ok ? "节奏曲线" : "",
    validateEmotionLab(pd.emotionLab).ok ? "情绪练" : "",
    validateMonetizePlan(pd.monetize).ok ? "变现" : "",
    validateSerialMonitor(pd.serial).ok ? "连载监控" : "",
  ].filter(Boolean);
  return { femalePaceDepthSummary: parts.join(" · ") };
}

export function femalePaceDepthCompleteness(pd: FemalePaceDepth): {
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = validatePaceOutline(pd.curve).ok;
  if (!stepDone[0]) missing.push("节奏曲线");
  stepDone[1] = validateEmotionLab(pd.emotionLab).ok;
  if (!stepDone[1]) missing.push("情绪练习");
  stepDone[2] = validateDetailLab(pd.detailLab).ok;
  if (!stepDone[2]) missing.push("细节打磨");
  stepDone[3] = validateRiskAvoidList(pd.riskList).ok;
  if (!stepDone[3]) missing.push("避坑清单");
  stepDone[4] = validateMonetizePlan(pd.monetize).ok;
  if (!stepDone[4]) missing.push("变现/改编");
  stepDone[5] = validateSerialMonitor(pd.serial).ok;
  if (!stepDone[5]) missing.push("连载监控");
  return {
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 6,
    missing,
  };
}
