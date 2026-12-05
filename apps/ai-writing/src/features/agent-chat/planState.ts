import type { RunStepItem } from "../../api/client";

export type PlanStep = {
  stage?: string;
  name?: string;
  agents?: string[];
  requiresAck?: boolean;
  [key: string]: unknown;
};
export type PlanState = {goal: string; steps: PlanStep[]; executionStatus: "planned"};
const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const label = (value: unknown, max: number): value is string =>
  typeof value === "string" && /[^\s\u0085\u001c-\u001f]/u.test(value) && Array.from(value).length <= max;

/** Accept platform plan events, including valid historical versions. */
export function parsePlan(value: unknown): PlanState | null {
  if (!object(value) || value.event !== "plan" || (value.ok !== undefined && value.ok !== true) || value.error ||
      (value.executionStatus !== undefined && value.executionStatus !== "planned") ||
      (value.executionStatus !== undefined && (value.ok !== true || !label(value.goal,2000))) ||
      typeof value.goal !== "string" || Array.from(value.goal).length > 2000 ||
      !Array.isArray(value.steps) || value.steps.length > 64) return null;
  for (const step of value.steps) {
    if (!object(step) || !(label(step.stage, 200) || label(step.name, 500)) ||
        (step.stage !== undefined && !label(step.stage, 200)) ||
        (step.name !== undefined && !label(step.name, 500)) ||
        (step.requiresAck !== undefined && typeof step.requiresAck !== "boolean") ||
        (step.agents !== undefined && (!Array.isArray(step.agents) || step.agents.length > 32 ||
          !step.agents.every(agent => label(agent, 200)) || new Set(step.agents).size !== step.agents.length))) return null;
  }
  return {goal:value.goal,steps:value.steps as PlanStep[],executionStatus:"planned"};
}

/** Never reconstruct plans from requested tool arguments or model prose. */
export function planFromSteps(steps: RunStepItem[]): PlanState | null {
  let result: PlanState | null = null;
  let seq = -1;
  for (const step of steps) {
    if (step.kind !== "dispatch" || !Number.isSafeInteger(step.seq) || step.seq < seq) continue;
    const parsed = parsePlan(step.payload);
    if (parsed) {result = parsed; seq = step.seq;}
  }
  return result;
}
