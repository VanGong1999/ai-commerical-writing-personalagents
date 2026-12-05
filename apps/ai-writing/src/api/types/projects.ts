/** API response and input DTOs; no transport or view dependencies. */


export type AnalyticsCharts = {
  manuscriptTrend: Array<{ day: string; words: number }>;
  adoption: {
    adopted: number;
    candidates: number;
    discarded: number;
    total: number;
    rate: number;
  };
  stageDurations: Array<{ stage: string; hours: number }>;
  totalWords: number;
  targetWords: number | null;
};

export type ActivityItem = {
  id: string;
  actor: string;
  action: string;
  summary: string;
  projectId?: string | null;
  detail: Record<string, unknown>;
  createdAt: string;
};

export type ArtifactVersionItem = {
  id: string;
  artifactId: string;
  version: number;
  title: string;
  status: string;
  bodyMarkdown: string;
  bodyJson?: Record<string, unknown> | null;
  note?: string | null;
  actor: string;
  createdAt: string;
};

export type ProjectSnapshotItem = {
  id: string;
  projectId: string;
  name: string;
  note?: string | null;
  stage: string;
  status: string;
  progress: Record<string, unknown>;
  coverMeta: Record<string, unknown>;
  artifacts: Array<Record<string, unknown>>;
  createdAt: string;
};
