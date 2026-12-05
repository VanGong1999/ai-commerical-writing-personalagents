/** API response and input DTOs; no transport or view dependencies. */


export type FleetCreateInput = {
  projectId: string;
  mode?: "synthesis" | "ordered" | "union";
  mergePolicy?: "semantic_repair" | "human" | "refuse";
  synthesisAgentId?: string;
  members: Array<{
    name: string;
    task: string;
    agentId?: string;
    workdir?: string;
    securityMode?: "readonly" | "safe" | "yolo";
  }>;
};

export type FleetReport = {
  name: string;
  agentId?: string;
  task?: string;
  workdir?: string;
  status: string;
  index?: number;
  runId?: string | null;
  jobId?: string | null;
  summary?: string;
};

export type FleetState = {
  planId: string;
  projectId: string;
  mode: string;
  mergePolicy: string;
  format?: string;
  synthesisAgentId?: string;
  reports: FleetReport[];
  artifactId?: string;
  mergeMarkdown?: string;
  awaitingHumanMerge?: boolean;
  synthesisJobId?: string;
  mergedArtifactId?: string;
  enqueuedIndexes?: number[];
  humanMerge?: { accepted: boolean; note?: string; at?: string };
};

export type FleetCreateResult = {
  ok: boolean;
  fleetId: string;
  jobs: Array<{ jobId: string; runId: string; name: string }>;
  state: FleetState;
};

export type FleetListItem = {
  planId: string;
  mode?: string;
  mergePolicy?: string;
  projectId: string;
  format?: string;
  awaitingHumanMerge?: boolean;
  mergedArtifactId?: string;
  artifactId?: string;
  enqueuedIndexes?: number[];
  reports?: FleetReport[];
  updatedAt?: string | null;
};
