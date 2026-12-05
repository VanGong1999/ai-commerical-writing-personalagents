import type { ActivityItem } from "../types/projects.ts";

export type SystemApi = {
  listActivity: (projectId?: string, limit?: number) => Promise<ActivityItem[]>;
  fsLs: (path?: string) => Promise<{ path: string; entries: Array<Record<string, unknown>> }>;
  reset: () => void;
};
