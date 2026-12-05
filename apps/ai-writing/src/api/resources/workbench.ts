import type { WorkbenchApi } from "../contracts/workbench.ts";
import { http } from "../transport.ts";
import type { DashboardSummary } from "../types/settings.ts";
import type { Inspiration, SwapPlan } from "../types/workbench.ts";

export const workbenchApi: WorkbenchApi = {
  listInspirations: () => http<Inspiration[]>("/inspirations"),
  createInspiration: (input) =>
    http<Inspiration>("/inspirations", { method: "POST", body: JSON.stringify(input) }),
  expandInspiration: (id) =>
    http<Inspiration>(`/inspirations/${id}/expand`, { method: "POST" }),
  listSwapPlans: (projectId) =>
    http<SwapPlan[]>(
      `/swap-plans${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`,
    ),
  createSwapPlan: (input) =>
    http<SwapPlan>("/swap-plans", { method: "POST", body: JSON.stringify(input) }),
  dashboardSummary: (days = 14) =>
    http<DashboardSummary>(`/dashboard/summary?days=${encodeURIComponent(String(days))}`),
  getAnalytics: (projectId) => http(`/analytics/projects/${projectId}`),
  putAnalytics: (projectId, body) =>
    http(`/analytics/projects/${projectId}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
