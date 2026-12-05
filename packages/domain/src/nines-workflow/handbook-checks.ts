/** handbook-checks: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import type { MasterOutlineBody } from "./foundations.ts";
import type { DialogueHarshChecklist, ExtendForm, ManjuHandbookOps, MarketGenreAck, ScriptFormatGate } from "./manju-pipeline.ts";


/* ───────────────────── 实操手册 SOP：handbookOps 校验/摘要 ───────────────────── */

export function validateMarketGenreAck(a: MarketGenreAck): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const genres = a.maleGenres.length + a.femaleGenres.length;
  const notes =
    a.brainHole &&
    a.strongConflict &&
    a.coolTrope &&
    a.fastPace &&
    a.payoffEarly &&
    a.sinkAudience;
  if (genres < 1 || !notes) {
    return { ok: false, level: "warn", message: "题材池或注意事项六勾未齐" };
  }
  return { ok: true, level: "pass", message: `题材ack ${genres}项` };
}

export function validateScriptFormatGate(g: ScriptFormatGate): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (
    !g.wordBand800_1200 ||
    !g.scenesMax3 ||
    !g.dialogueMax500 ||
    !g.sceneHeaderFormat ||
    !g.deNovelizeAck
  ) {
    return { ok: false, level: "warn", message: "剧本规格闸未齐" };
  }
  return { ok: true, level: "pass", message: "剧本规格闸通过" };
}

export function validateDialogueHarshChecklist(c: DialogueHarshChecklist): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  const n = [
    c.shortHarsh,
    c.barbedHook,
    c.contrastShock,
    c.evidenceSlap,
    c.crowdReaction,
    c.pacePingPong,
  ].filter(Boolean).length;
  if (n < 4) {
    return { ok: false, level: "warn", message: `台词狠清单 ${n}/6（≥4）` };
  }
  return { ok: true, level: "pass", message: "台词狠清单可" };
}

export function validateExtendForm(f: ExtendForm): {
  ok: boolean;
  level: "pass" | "warn";
  message: string;
} {
  if (f.blockTo < f.blockFrom) {
    return { ok: false, level: "warn", message: "扩纲区间非法" };
  }
  if (!f.conflictUpgrade.trim() || !f.foreshadowSync) {
    return { ok: false, level: "warn", message: "冲突升级/伏笔同步未齐" };
  }
  return { ok: true, level: "pass", message: `扩纲 EP${f.blockFrom}-${f.blockTo}` };
}

export function summarizeManjuHandbookToMaster(
  ops: ManjuHandbookOps,
): Pick<MasterOutlineBody, "manjuHandbookSummary"> {
  const parts = [
    validateMarketGenreAck(ops.marketGenreAck).ok ? "题材ack" : "",
    ops.hookBatchRounds.length > 0 ? `梗轮${ops.hookBatchRounds.length}` : "",
    ops.ep10TableAccept.some((r) => r.accepted) ? "前十可用" : "",
    validateScriptFormatGate(ops.scriptFormatGate).ok ? "规格闸" : "",
    validateDialogueHarshChecklist(ops.dialogueHarshChecklist).ok ? "台词狠" : "",
    ops.extendForm.humanVerdict === "accept" ? "扩纲accept" : "",
  ].filter(Boolean);
  return { manjuHandbookSummary: parts.join(" · ") };
}

export function manjuHandbookOpsCompleteness(ops: ManjuHandbookOps): {
  filledSteps: number;
  totalSteps: number;
  missing: string[];
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];
  stepDone[0] = validateMarketGenreAck(ops.marketGenreAck).ok;
  if (!stepDone[0]) missing.push("题材注意事项");
  stepDone[1] = ops.hookBatchRounds.length >= 1;
  if (!stepDone[1]) missing.push("核心梗多轮");
  stepDone[2] = ops.ep10TableAccept.some((r) => r.accepted);
  if (!stepDone[2]) missing.push("前十能不能用");
  stepDone[3] = validateScriptFormatGate(ops.scriptFormatGate).ok;
  if (!stepDone[3]) missing.push("剧本规格");
  stepDone[4] = validateDialogueHarshChecklist(ops.dialogueHarshChecklist).ok;
  if (!stepDone[4]) missing.push("台词狠清单");
  stepDone[5] = validateExtendForm(ops.extendForm).ok;
  if (!stepDone[5]) missing.push("扩纲表单");
  stepDone[6] = Boolean(summarizeManjuHandbookToMaster(ops).manjuHandbookSummary.trim());
  if (!stepDone[6]) missing.push("手册摘要");
  return {
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 7,
    missing,
  };
}
