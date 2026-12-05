import type { TasksApi } from "../contracts/tasks.ts";
import { http } from "../transport.ts";
import type { TaskGroup, TaskGroupDetail, TasksSummary } from "../types/execution.ts";

export const tasksApi: TasksApi = {
  listTaskGroups: (conversationId) =>
    http(
      `/tasks/groups${conversationId ? `?conversationId=${encodeURIComponent(conversationId)}` : ""}`,
    ),
  getTaskGroup: (groupId) =>
    http<TaskGroupDetail>(`/tasks/groups/${encodeURIComponent(groupId)}`),
  getTasksSummary: () => http<TasksSummary>("/tasks/summary"),
  patchTaskGroup: (groupId, body) =>
    http<TaskGroup>(`/tasks/groups/${encodeURIComponent(groupId)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  cancelTaskGroup: (groupId) =>
    http<TaskGroup>(`/tasks/groups/${encodeURIComponent(groupId)}/cancel`, { method: "POST" }),
  approveTaskRun: (runId, body) =>
    http(`/tasks/runs/${encodeURIComponent(runId)}/approve`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateTaskRun: (runId, body) =>
    http(`/tasks/runs/${encodeURIComponent(runId)}/update`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  cancelTaskRun: (runId) =>
    http(`/tasks/runs/${encodeURIComponent(runId)}/cancel`, { method: "POST" }),
  pauseTaskRun: (runId) =>
    http(`/tasks/runs/${encodeURIComponent(runId)}/pause`, { method: "POST" }),
  resumeTaskRun: (runId) =>
    http(`/tasks/runs/${encodeURIComponent(runId)}/resume`, { method: "POST" }),
  listInstances: (opts) =>
    http(`/tasks/instances${opts?.includeFinished ? "?includeFinished=true" : ""}`),
  getInstanceMetrics: () => http("/tasks/metrics"),
  listAuditActions: (opts) => {
    const q = new URLSearchParams();
    if (opts?.onBehalfOnly) q.set("onBehalfOnly", "true");
    if (opts?.limit) q.set("limit", String(opts.limit));
    const qs = q.toString();
    return http(`/tasks/audit${qs ? `?${qs}` : ""}`);
  },
};
