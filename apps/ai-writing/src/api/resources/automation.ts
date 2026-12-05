import type { AutomationApi } from "../contracts/automation.ts";
import { http } from "../transport.ts";
import type { ScheduledTask, TaskProposal } from "@xiezuomanju/domain";

export const automationApi: AutomationApi = {
  listProposals: () => http<TaskProposal[]>("/task-proposals"),
  approveProposal: (id) =>
    http<TaskProposal>(`/task-proposals/${id}/approve`, { method: "POST" }),
  dismissProposal: (id) =>
    http<TaskProposal>(`/task-proposals/${id}/dismiss`, { method: "POST" }),
  listScheduled: () => http<ScheduledTask[]>("/scheduled-tasks"),
  patchScheduled: (id, enabled) =>
    http<ScheduledTask>(`/scheduled-tasks/${id}?enabled=${enabled}`, { method: "PATCH" }),
  deleteScheduled: (id) =>
    http<{ status: string }>(`/scheduled-tasks/${id}`, { method: "DELETE" }),
  patchScheduledPrompt: (id, patch) =>
    http<ScheduledTask>(`/scheduled-tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  createScheduled: (input) =>
    http("/scheduled-tasks", {
      method: "POST",
      body: JSON.stringify(input),
    }),
};
