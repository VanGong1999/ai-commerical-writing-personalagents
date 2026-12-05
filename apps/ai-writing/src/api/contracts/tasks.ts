import type { AgentInstance, AuditAction, InstanceMetrics, TaskGroup, TaskGroupDetail, TasksSummary } from "../types/execution.ts";

export type TasksApi = {
  listTaskGroups: (conversationId?: string) => Promise<{
    groups: TaskGroup[];
    summary: TasksSummary & { groups?: number };
  }>;
  getTaskGroup: (groupId: string) => Promise<TaskGroupDetail>;
  getTasksSummary: () => Promise<TasksSummary>;
  patchTaskGroup: (
    groupId: string,
    body: { approvalMode?: string; status?: string; maxConcurrency?: number },
  ) => Promise<TaskGroup>;
  cancelTaskGroup: (groupId: string) => Promise<TaskGroup>;
  approveTaskRun: (runId: string, body: { approve: boolean; note?: string }) => Promise<{ ok: boolean }>;
  updateTaskRun: (
    runId: string,
    body: { message: string; updateStrategy?: "enqueue" | "interrupt" },
  ) => Promise<{ ok: boolean }>;
  cancelTaskRun: (runId: string) => Promise<{ ok: boolean }>;
  pauseTaskRun: (runId: string) => Promise<{ ok: boolean }>;
  resumeTaskRun: (runId: string) => Promise<{ ok: boolean }>;
  listInstances: (opts?: { includeFinished?: boolean }) => Promise<{ instances: AgentInstance[]; count: number }>;
  getInstanceMetrics: () => Promise<InstanceMetrics>;
  listAuditActions: (opts?: { onBehalfOnly?: boolean; limit?: number }) => Promise<{ actions: AuditAction[]; count: number }>;
};
