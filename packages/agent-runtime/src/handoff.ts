import type { CompactionConfig } from "./context.ts";

export type HandoffInput = {
  runId: string;
  agentId: string;
  /** 本次 run 的原始目标（首条 user 内容） */
  goal: string;
  /** Done Contract 评估的未通过条款提示 */
  doneGap?: string;
  /** 已产出的 artifact id */
  artifactIds?: string[];
  /** 最近一次压缩摘要或确定性摘要 */
  summary?: string;
  /** 最近若干条 assistant 结论（已截断） */
  recentConclusions?: string[];
  compactions: number;
};

/**
 * Handoff 包：只含「目标 + 差距 + 已产出 + 近期结论」，用于开全新上下文续跑。
 * 不是压缩摘要：不携带工具调用历史、不携带中间推理。
 */
export function buildHandoffPack(h: HandoffInput): string {
  const lines = [
    "## Handoff（全新上下文续跑）",
    `- run: ${h.runId} / agent: ${h.agentId} / 已压缩 ${h.compactions} 次后重置`,
    "### 目标",
    h.goal || "（无）",
    "### Done Contract 差距",
    h.doneGap || "（未知，先调用 done_check）",
    "### 已产出 artifact",
    h.artifactIds?.length ? h.artifactIds.map((id) => `- ${id}`).join("\n") : "（无）",
    "### 近期结论",
    h.recentConclusions?.length ? h.recentConclusions.slice(-5).map((c) => `- ${c.slice(0, 300)}`).join("\n") : "（无）",
  ];
  if (h.summary) {
    lines.push("### 压缩摘要", h.summary);
  }
  lines.push(
    "### 指令",
    "- 沿用已读技能和产物证据，继续补齐 Done Contract 差距。仅在缺少所需内容、版本可能已变或证据冲突时定向复查。",
    "- 完成后调用 done_check。",
  );
  return lines.join("\n");
}

export type HandoffDecisionInput = {
  compactionsSoFar: number;
  estimatedAfter: number;
  cfg: CompactionConfig;
};

/** 是否应改走 Handoff/Reset：累计压缩次数达标，或压缩后仍高于 resetRatio × 有效窗口 */
export function shouldHandoff(i: HandoffDecisionInput): { handoff: boolean; reason?: string } {
  const after = i.cfg.handoffAfterCompactions;
  if (after && i.compactionsSoFar >= after) {
    return { handoff: true, reason: `compactions>=${after}` };
  }
  if (i.cfg.effectiveWindowTokens && i.cfg.resetRatio) {
    const limit = Math.floor(i.cfg.effectiveWindowTokens * i.cfg.resetRatio);
    if (i.estimatedAfter >= limit) {
      return { handoff: true, reason: `after>=${limit}` };
    }
  }
  return { handoff: false };
}
