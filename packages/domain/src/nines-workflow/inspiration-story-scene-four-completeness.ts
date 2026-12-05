/** inspiration-story-scene-four-completeness: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import type { ChaseWifeTemplate, MasterOutlineBody } from "./foundations.ts";
import { CHASE_WIFE_FIVE_ACT_LABELS, STORY_STRUCTURE_LEVEL_META, fiveActCompleteness, inspirationClassifyCompleteness } from "./inspiration-story.ts";
import type { AiReviseFlow, ChaseWifeFiveAct, ChaseWifeFiveActBeat, ChaseWifeFiveActPhase, CoreEventIntensityLadder, InspirationToStoryWorkflow, LengthPacePolicy, SceneFourRender, StorylineCard } from "./inspiration-story.ts";


export function sceneFourCompleteness(s: SceneFourRender): {
  filled: number;
  total: number;
  pct: number;
  complete: boolean;
  dryFail: boolean;
} {
  const fields = [s.dialogue, s.action, s.expression, s.environment, s.cause, s.process, s.emotionStretch];
  const filled = fields.filter((f) => f.trim()).length;
  const dryFail = s.onlyWhatHappened || (filled > 0 && !s.dialogue.trim() && !s.expression.trim() && !s.environment.trim());
  return {
    filled,
    total: 7,
    pct: Math.round((filled / 7) * 100),
    complete: filled >= 7 && !dryFail,
    dryFail,
  };
}

export function aiReviseCompleteness(a: AiReviseFlow): {
  filled: number;
  total: number;
  pct: number;
  complete: boolean;
  canMarkDone: boolean;
} {
  const hasDraft = a.drafts.some((d) => d.text.trim());
  const checks = [
    a.hasChapterOutline,
    hasDraft,
    a.compared,
  ];
  const filled = checks.filter(Boolean).length;
  const canMarkDone =
    a.hasChapterOutline &&
    a.compared &&
    hasDraft;
  return {
    filled,
    total: checks.length,
    pct: Math.round((filled / checks.length) * 100),
    complete: canMarkDone && a.done,
    canMarkDone,
  };
}

export function validateThemeAlignment(card: StorylineCard): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (!card.oneLiner.trim() && !card.setting.trim()) {
    return { ok: false, level: "warn", message: "故事线未填" };
  }
  if (!card.themeAligned) {
    return { ok: false, level: "warn", message: "主题对齐未确认" };
  }
  return { ok: true, level: "pass", message: "主题已对齐" };
}

export function validateEarlyForgive(fa: ChaseWifeFiveAct): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const breakup = fa.beats.find((b) => b.phase === "breakup");
  const chase = fa.beats.find((b) => b.phase === "chase");
  const ending = fa.beats.find((b) => b.phase === "ending");
  const early =
    fa.earlyForgiveWarned ||
    (Boolean(breakup?.done) &&
      Boolean(ending?.done) &&
      !(chase?.events.some((e) => e.trim()) || chase?.done) &&
      Boolean(fa.forgiveTooEarlyNote.trim() || ending?.heroineGoal.includes("原谅")));
  if (early) {
    return { ok: false, level: "warn", message: "过早原谅：决裂后应经转折/觉醒/追妻再合" };
  }
  return { ok: true, level: "pass", message: "五部曲节奏未见过早原谅" };
}

export function validateCoreEventDump(ladder: CoreEventIntensityLadder): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
  monoOk: boolean;
} {
  const intensities = ladder.events.map((e) => e.intensity);
  let monoOk = true;
  for (let i = 1; i < intensities.length; i++) {
    if (intensities[i]! < intensities[i - 1]!) {
      monoOk = false;
      break;
    }
  }
  const byChapter = new Map<number, number>();
  for (const e of ladder.events) {
    if (e.chapterNo == null) continue;
    byChapter.set(e.chapterNo, (byChapter.get(e.chapterNo) ?? 0) + 1);
  }
  let dump = false;
  for (const [, n] of byChapter) {
    if (n > ladder.dumpWarnThreshold) {
      dump = true;
      break;
    }
  }
  if (dump) {
    return {
      ok: false,
      level: "warn",
      message: `同章核心事件超阈(>${ladder.dumpWarnThreshold})，勿一章倾泻`,
      monoOk,
    };
  }
  if (!monoOk) {
    return { ok: false, level: "warn", message: "强度阶梯应单调不减", monoOk };
  }
  return { ok: true, level: "pass", message: "强度阶梯与倾泻闸通过", monoOk };
}

export function validateSceneFourDry(s: SceneFourRender): {
  ok: boolean;
  level: "pass" | "fail";
  message: string;
} {
  const c = sceneFourCompleteness(s);
  if (c.dryFail) {
    return { ok: false, level: "fail", message: "干货闸：禁止只写「发生了什么」，需四描写" };
  }
  if (!c.complete) {
    return { ok: false, level: "fail", message: `细纲四描写不完整：${c.filled}/7` };
  }
  return { ok: true, level: "pass", message: "四描写齐全" };
}

export function validateLengthPace(p: LengthPacePolicy): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (p.form === "short" && p.slowPushOk && !p.densePull) {
    return { ok: false, level: "warn", message: "短篇宜密拉扯，不宜慢推" };
  }
  if (p.form === "long" && p.densePull && p.mismatchWarned) {
    return { ok: false, level: "warn", message: "长篇可慢推：已标记错配" };
  }
  if (p.mismatchWarned) {
    return { ok: false, level: "warn", message: p.note || "篇幅节奏错配" };
  }
  return { ok: true, level: "pass", message: "篇幅节奏策略匹配" };
}

/** 可选：五部曲摘要同步回 ChaseWife 四段薄字段 */
export function syncFiveActToChaseWifeFour(
  fa: ChaseWifeFiveAct,
): Pick<ChaseWifeTemplate, "destroyHow" | "notes"> & {
  abuseHint: string;
  chaseHint: string;
  unionHint: string;
} {
  const by = (ph: ChaseWifeFiveActPhase) => fa.beats.find((b) => b.phase === ph);
  const join = (b?: ChaseWifeFiveActBeat) =>
    b ? [b.heroineGoal, b.heroState, ...b.events].filter((x) => x.trim()).join("；") : "";
  return {
    destroyHow: join(by("breakup")),
    abuseHint: [join(by("turning")), join(by("awakening"))].filter(Boolean).join(" / "),
    chaseHint: join(by("chase")),
    unionHint: join(by("ending")),
    notes: `五部曲映射四段：毁=${CHASE_WIFE_FIVE_ACT_LABELS.breakup}；虐=${CHASE_WIFE_FIVE_ACT_LABELS.turning}+${CHASE_WIFE_FIVE_ACT_LABELS.awakening}；追=${CHASE_WIFE_FIVE_ACT_LABELS.chase}；合=${CHASE_WIFE_FIVE_ACT_LABELS.ending}`,
  };
}

export function summarizeInspirationToStoryToMaster(
  wf: InspirationToStoryWorkflow,
): Pick<MasterOutlineBody, "inspirationToStorySummary" | "logline" | "genre"> {
  const level =
    wf.classify.find((c) => c.level)?.level ??
    (wf.activePath === "A"
      ? "storyline"
      : wf.activePath === "B"
        ? "core_event"
        : wf.activePath === "C"
          ? "plot"
          : undefined);
  const parts = [
    level ? `层:${STORY_STRUCTURE_LEVEL_META[level].label}` : "",
    wf.activePath ? `径:${wf.activePath}` : "",
    wf.storyline.oneLiner.trim() ? `线:${wf.storyline.oneLiner.slice(0, 40)}` : "",
    fiveActCompleteness(wf.fiveAct).complete ? "五部曲齐" : "",
    wf.scenes.length ? `细纲×${wf.scenes.length}` : "",
    wf.handedOffToShortNovel ? "已汇入短篇" : "",
  ].filter(Boolean);
  return {
    inspirationToStorySummary: parts.join(" · "),
    logline: wf.storyline.oneLiner.trim(),
    genre: wf.storyline.structureTag.trim(),
  };
}

export function inspirationToStoryWorkflowCompleteness(wf: InspirationToStoryWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  canMarkAiDone: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  const cls = inspirationClassifyCompleteness(wf.classify);
  stepDone[0] = cls.complete;
  if (!stepDone[0]) missing.push("采集与结构判层");

  const hasSceneEvent = wf.classify.some((c) => c.level === "scene_event");
  stepDone[1] = hasSceneEvent
    ? wf.activePath === "nest"
    : Boolean(wf.activePath);
  if (!stepDone[1]) missing.push("路由路径 A/B/C");

  const theme = validateThemeAlignment(wf.storyline);
  stepDone[2] =
    Boolean(wf.storyline.oneLiner.trim() || (wf.storyline.setting.trim() && wf.storyline.process.trim() && wf.storyline.result.trim())) &&
    theme.ok;
  if (!stepDone[2]) missing.push("故事线卡+微创新/主题");

  stepDone[3] = wf.sevenStepsDone;
  if (!stepDone[3]) missing.push("七步法人设");

  stepDone[4] =
    wf.relationNet.length >= 2 &&
    wf.relationNet.every((r) => r.name.trim() && r.goalPain.trim() && r.function.trim());
  if (!stepDone[4]) missing.push("人物关系网");

  const five = fiveActCompleteness(wf.fiveAct);
  const expandOk =
    Boolean(wf.coreExpand.rawCore.trim()) &&
    Boolean(wf.coreExpand.headTail.trim()) &&
    wf.coreExpand.causalBranches.filter((x) => x.trim()).length >= 2 &&
    Boolean(wf.coreExpand.characterConflict.trim()) &&
    wf.coreExpand.coolPoints.filter((x) => x.trim()).length >= 2;
  const early = validateEarlyForgive(wf.fiveAct);
  const dump = validateCoreEventDump(wf.intensityLadder);
  stepDone[5] = (five.complete || expandOk) && early.ok && dump.ok;
  if (!stepDone[5]) missing.push("核心事件/五部曲/强度");

  stepDone[6] =
    wf.chapterTree.length > 0 &&
    wf.chapterTree.every(
      (n) => n.plotPoints.filter((p) => p.trim()).length >= 3 && n.aroundCoreEvent !== undefined,
    );
  if (!stepDone[6]) missing.push("章纲树");

  const scenesOk =
    wf.scenes.length > 0 && wf.scenes.every((s) => sceneFourCompleteness(s).complete);
  stepDone[7] = scenesOk;
  if (!stepDone[7]) missing.push("细纲四描写");

  stepDone[8] = wf.handedOffToShortNovel;
  if (!stepDone[8]) missing.push("汇入短篇/回写总纲");

  const ai = aiReviseCompleteness(wf.aiRevise);
  stepDone[9] = ai.complete;
  if (!stepDone[9]) missing.push("AI 抽卡·朗读·质检");

  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
    canMarkAiDone: ai.canMarkDone,
  };
}
