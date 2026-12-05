/** manju-pipeline-validate-logline-social: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import type { MasterOutlineBody } from "./foundations.ts";
import { summarizeManjuHandbookToMaster } from "./handbook-checks.ts";
import { ManjuHandbookOpsSchema } from "./manju-pipeline.ts";
import type { CoarseOutline, EpisodeRhythmPlan, LoglineSocialConfirm, ManjuPipelineWorkflow, OutlinePerEpReview, PitchEthicsGate, PromptTrimAck, RejectThreeCheck } from "./manju-pipeline.ts";


export function validateLoglineSocial(l: LoglineSocialConfirm): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!l.text.trim()) return { ok: false, level: "warn", message: "100字文案未填" };
  if (!l.toldFriend || !l.friendAudienceMatch || !l.passed) {
    return { ok: false, level: "warn", message: "须讲给朋友听并确认通过" };
  }
  return { ok: true, level: "pass", message: "100字社交确认通过" };
}

export function validateCoarseOutline(c: CoarseOutline): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const selected = c.events.filter((e) => e.selected);
  if (selected.length < 3) {
    return { ok: false, level: "warn", message: "粗纲至少选3个事件" };
  }
  if (!c.sorted) return { ok: false, level: "warn", message: "粗纲未确认排序" };
  return { ok: true, level: "pass", message: `粗纲 ${selected.length} 事件已排序` };
}

export function validateEpisodeRhythm(r: EpisodeRhythmPlan): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const done = r.slots.filter((s) => s.done || s.plan.trim()).length;
  if (done < 4 || !r.naturalLanguageOutline || !r.noQiChengZhuanHePrompt) {
    return { ok: false, level: "warn", message: "集纲节奏四段+自然语言声明未齐" };
  }
  return { ok: true, level: "pass", message: "集纲节奏对齐" };
}

export function validateRejectThree(r: RejectThreeCheck): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!r.noNovelization || !r.noLiveActionThinking || !r.noHomogenization) {
    return { ok: false, level: "warn", message: "拒稿三检未齐" };
  }
  return { ok: true, level: "pass", message: "拒稿三检通过" };
}

export function validatePitchEthics(e: PitchEthicsGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!e.onePitchOneOutlet || !e.confidentialityNoted) {
    return { ok: false, level: "warn", message: "一稿一投/保密未确认" };
  }
  return { ok: true, level: "pass", message: "投稿伦理通过" };
}

export function validatePromptTrimAck(p: PromptTrimAck): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!p.genderTrim || !p.subGenreTrim || !p.platformTrim) {
    return { ok: false, level: "warn", message: "三层删减未齐" };
  }
  return { ok: true, level: "pass", message: "提示词三层删减齐" };
}

export function validateOutlinePerEpReview(
  rows: OutlinePerEpReview[],
): { ok: boolean; level: "pass" | "warn"; message: string } {
  const done = rows.filter((r) => r.done && r.coolOk && r.crisisOk).length;
  if (done < 10) {
    return { ok: false, level: "warn", message: `十集校正 ${done}/10` };
  }
  return { ok: true, level: "pass", message: "十集大纲逐集校正齐" };
}

export function summarizeManjuKoalaToMaster(
  wf: ManjuPipelineWorkflow,
): Pick<MasterOutlineBody, "manjuKoalaSummary"> {
  const parts = [
    validatePromptTrimAck(wf.promptTrimAck).ok ? "三层删减" : "",
    validateOutlinePerEpReview(wf.outlinePerEpReview).ok ? "十集校正" : "",
    `滚动:${wf.rollingMilestone}`,
    wf.toolPairNoted ? "一主一辅" : "",
    wf.syncOutlineOnBodyEdit ? "正文改纲" : "",
  ].filter(Boolean);
  return { manjuKoalaSummary: parts.join(" · ") };
}

export function manjuKoalaCompleteness(wf: ManjuPipelineWorkflow): {
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = validatePromptTrimAck(wf.promptTrimAck).ok;
  if (!stepDone[0]) missing.push("三层删减");
  stepDone[1] = wf.toolPairNoted;
  if (!stepDone[1]) missing.push("一主一辅");
  stepDone[2] = validateOutlinePerEpReview(wf.outlinePerEpReview).ok;
  if (!stepDone[2]) missing.push("十集校正");
  stepDone[3] = wf.syncOutlineOnBodyEdit;
  if (!stepDone[3]) missing.push("正文改纲同步");
  stepDone[4] =
    wf.rollingMilestone === "post_10_30" || wf.rollingMilestone === "outline_60";
  if (!stepDone[4]) missing.push("滚动里程碑");
  stepDone[5] = Boolean(summarizeManjuKoalaToMaster(wf).manjuKoalaSummary.trim());
  if (!stepDone[5]) missing.push("考拉摘要");
  return {
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 6,
    missing,
  };
}

export function summarizeManjuPipelineToMaster(
  wf: ManjuPipelineWorkflow,
): Pick<
  MasterOutlineBody,
  "manjuPipelineSummary" | "manjuKoalaSummary" | "manjuHandbookSummary"
> {
  const parts = [
    validateLoglineSocial(wf.loglineSocial).ok ? "100字社交OK" : "",
    validateCoarseOutline(wf.coarse).ok ? "粗纲齐" : "",
    validateEpisodeRhythm(wf.rhythm).ok ? "节奏齐" : "",
    wf.fourPackReady ? "四件套" : "",
    wf.ethics.onePitchOneOutlet ? "一稿一投" : "",
  ].filter(Boolean);
  return {
    manjuPipelineSummary: parts.join(" · "),
    ...summarizeManjuKoalaToMaster(wf),
    ...summarizeManjuHandbookToMaster(wf.handbookOps ?? ManjuHandbookOpsSchema.parse({})),
  };
}

export function manjuPipelineWorkflowCompleteness(wf: ManjuPipelineWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = validateLoglineSocial(wf.loglineSocial).ok;
  if (!stepDone[0]) missing.push("100字社交确认");
  stepDone[1] = validateCoarseOutline(wf.coarse).ok;
  if (!stepDone[1]) missing.push("粗纲排序");
  stepDone[2] = validateEpisodeRhythm(wf.rhythm).ok;
  if (!stepDone[2]) missing.push("集纲节奏");
  stepDone[3] = wf.bioBeforeOutlineNoted;
  if (!stepDone[3]) missing.push("人设先于大纲声明");
  stepDone[4] = validateRejectThree(wf.rejectThree).ok;
  if (!stepDone[4]) missing.push("拒稿三检");
  const d13 = wf.dialogue13.checks.filter((c) => c.done).length;
  stepDone[5] = d13 >= 8;
  if (!stepDone[5]) missing.push("台词13条");
  stepDone[6] = validatePitchEthics(wf.ethics).ok;
  if (!stepDone[6]) missing.push("投稿伦理");
  stepDone[7] = wf.fourPackReady;
  if (!stepDone[7]) missing.push("四件套齐套");
  stepDone[8] = Boolean(summarizeManjuPipelineToMaster(wf).manjuPipelineSummary.trim());
  if (!stepDone[8]) missing.push("回写总纲");
  stepDone[9] = stepDone.slice(0, 9).every(Boolean);
  if (!stepDone[9]) missing.push("管线完成");
  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
  };
}
