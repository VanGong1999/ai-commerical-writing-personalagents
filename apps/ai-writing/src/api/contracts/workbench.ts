import type { DashboardSummary } from "../types/settings.ts";
import type { CreateInspirationInput, CreateSwapPlanInput, Inspiration, SwapPlan } from "../types/workbench.ts";

export type WorkbenchApi = {
  listInspirations: () => Promise<Inspiration[]>;
  createInspiration: (input: CreateInspirationInput) => Promise<Inspiration>;
  expandInspiration: (id: string) => Promise<Inspiration>;
  listSwapPlans: (projectId?: string) => Promise<SwapPlan[]>;
  createSwapPlan: (input: CreateSwapPlanInput) => Promise<SwapPlan>;
  dashboardSummary: (days?: number) => Promise<DashboardSummary>;
  getAnalytics: (projectId: string) => Promise<{
    id: string;
    projectId: string;
    views: number;
    favorites: number;
    retention: Record<string, unknown>;
    meta: Record<string, unknown>;
  }>;
  putAnalytics: (
    projectId: string,
    body: {
      views: number;
      favorites: number;
      retention?: Record<string, unknown>;
      meta?: Record<string, unknown>;
    },
  ) => Promise<unknown>;
};
