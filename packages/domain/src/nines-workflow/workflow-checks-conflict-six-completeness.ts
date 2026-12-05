/** workflow-checks-conflict-six-completeness: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { CONFLICT_SIX_ELEMENT_IDS, CONFLICT_SIX_ELEMENT_LABELS } from "./expectation-conflict.ts";
import type { ConflictDesign, ConflictSixElementId, ConflictSixElementsChecklist, ExpectationConflictPairing, ExpectationConflictWorkflow } from "./expectation-conflict.ts";
import type { MasterOutlineBody } from "./foundations.ts";
import { expectation1Plus3Completeness } from "./workflow-checks.ts";


/** 4.md：冲突六要素完成度 */
export function conflictSixCompleteness(c: ConflictDesign | ConflictSixElementsChecklist): {
  filled: number;
  total: number;
  missing: string[];
  complete: boolean;
} {
  const checklist =
    "six" in c && c.six
      ? c.six
      : (c as ConflictSixElementsChecklist);
  const items = checklist.items?.length
    ? checklist.items
    : CONFLICT_SIX_ELEMENT_IDS.map((id) => ({ id, done: false, evidence: "" }));
  const missing = items
    .filter((i) => !i.done)
    .map((i) => CONFLICT_SIX_ELEMENT_LABELS[i.id as ConflictSixElementId] ?? i.id);
  const filled = items.length - missing.length;
  return {
    filled,
    total: items.length,
    missing,
    complete: missing.length === 0,
  };
}

/** 4.md：期待↔矛盾配对 */
export function pairingCompleteness(
  pairing: ExpectationConflictPairing,
  opts?: { smallExpectCount?: number },
): {
  coreOk: boolean;
  smallOk: boolean;
  missing: string[];
  complete: boolean;
} {
  const missing: string[] = [];
  const coreOk = Boolean(pairing.coreExpectationId.trim() && pairing.coreConflictId.trim());
  if (!coreOk) missing.push("核心期待↔核心矛盾");
  const need = opts?.smallExpectCount ?? 3;
  const okPairs = pairing.smallPairs.filter((p) => p.expectationId.trim() && p.conflictId.trim());
  const smallOk = okPairs.length >= need;
  if (!smallOk) missing.push(`小期待配对 ${okPairs.length}/${need}`);
  return { coreOk, smallOk, missing, complete: coreOk && smallOk };
}

/** 从工作流摘要回写总纲薄字段 */
export function summarizeExpectationConflictToMaster(
  wf: ExpectationConflictWorkflow,
): Pick<
  MasterOutlineBody,
  "logline" | "bigExpectation" | "smallExpectations" | "coreConflictOneLiner" | "pairingSummary" | "screenScoreSummary"
> {
  const coreConflict = wf.conflicts[0];
  const pair = pairingCompleteness(wf.pairing);
  return {
    logline: wf.logline || wf.synopsis.slice(0, 120),
    bigExpectation: wf.design.core.content,
    smallExpectations: wf.design.small.map((s) => s.content).filter(Boolean),
    coreConflictOneLiner: coreConflict?.oneLiner ?? "",
    pairingSummary: pair.complete ? "期待↔矛盾已配对" : `未完成：${pair.missing.join("；")}`,
    screenScoreSummary: "",
  };
}

/** 4.md 九步工作流完成度 */
export function expectationConflictWorkflowCompleteness(wf: ExpectationConflictWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  canMarkConflictDone: boolean;
  canMarkReverseDone: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  // 1 梗概
  stepDone[0] = Boolean(wf.synopsis.trim() || wf.logline.trim());
  if (!stepDone[0]) missing.push("故事梗概");

  // 2 核心期待
  stepDone[1] = Boolean(wf.design.core.content.trim());
  if (!stepDone[1]) missing.push("核心期待");

  // 3 核心矛盾 + 六要素
  const mainConflict = wf.conflicts[0];
  const six = mainConflict ? conflictSixCompleteness(mainConflict) : { complete: false, missing: ["核心矛盾"] };
  stepDone[2] = Boolean(mainConflict?.oneLiner.trim()) && six.complete;
  if (!stepDone[2]) missing.push("核心矛盾/六要素");

  // 4 1+3
  const onePlus3 = expectation1Plus3Completeness(wf.design);
  stepDone[3] = onePlus3.smallSlotCount >= 3 && Boolean(wf.design.core.content.trim());
  if (!stepDone[3]) missing.push("1+3");

  // 5 配对
  const pair = pairingCompleteness(wf.pairing);
  stepDone[4] = pair.complete;
  if (!stepDone[4]) missing.push("期待↔矛盾配对");

  // 6 升级
  const steps = mainConflict?.upgradeSteps.filter((s) => s.trim()) ?? [];
  stepDone[5] =
    Boolean(mainConflict) &&
    steps.length >= 2 &&
    steps.length <= 3 &&
    mainConflict!.chainUnbroken;
  if (!stepDone[5]) missing.push("冲突升级 2～3 级");

  // 7 爽点反推：必须先有爽点才能标 reverseDone
  const cool = wf.coolReverse.coolPointFirst.trim();
  const canMarkReverseDone = Boolean(cool);
  stepDone[6] =
    canMarkReverseDone &&
    wf.coolReverse.reverseDone &&
    Boolean(wf.coolReverse.fourStep.pull.trim());
  if (!stepDone[6]) missing.push("爽点反推钩子");

  // 8 开篇门禁
  stepDone[7] =
    wf.design.openingRevealByChars >= 2000 &&
    wf.design.openingRevealByChars <= 3000 &&
    wf.design.goldChapterChars >= 300 &&
    wf.design.goldChapterChars <= 500;
  if (!stepDone[7]) missing.push("开篇字数门禁");

  // 9 改稿清单至少勾一半或全部
  const reviseDone = wf.reviseChecklist.filter((i) => i.done).length;
  stepDone[8] = reviseDone >= Math.ceil(wf.reviseChecklist.length / 2);
  if (!stepDone[8]) missing.push("改稿清单");

  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 9,
    missing,
    canMarkConflictDone: six.complete,
    canMarkReverseDone,
  };
}
