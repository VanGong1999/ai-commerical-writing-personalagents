import type { ProjectReplay } from "../types/execution.ts";
import type { AnalyticsCharts, ArtifactVersionItem, ProjectSnapshotItem } from "../types/projects.ts";
import type { Artifact, CreateProjectInput, Project } from "@xiezuomanju/domain";

export type ProjectsApi = {
  signPipelineQa: (projectId: string, qaRunId: string, expectedVersions: Record<string,number>) => Promise<{ok:boolean}>;
  listProjects: (params?: {
    format?: string;
    status?: string;
    q?: string;
    trash?: boolean;
  }) => Promise<Project[]>;
  getProject: (id: string) => Promise<Project>;
  createProject: (input: CreateProjectInput) => Promise<Project>;
  patchProject: (id: string, patch: Partial<Project> & { expectedLogline?: string }) => Promise<Project>;
  restoreProject: (id: string) => Promise<Project>;
  purgeProject: (id: string) => Promise<{status:string}>;
  listTrashedArtifacts: (projectId: string) => Promise<Artifact[]>;
  restoreArtifact: (projectId: string, artifactId: string) => Promise<Artifact>;
  purgeArtifact: (projectId: string, artifactId: string) => Promise<{status:string}>;
  deleteProject: (id: string) => Promise<{ status: string }>;
  listArtifacts: (projectId: string, type?: string) => Promise<Artifact[]>;
  updateArtifact: (
    projectId: string,
    artifactId: string,
    patch: {
      title?: string;
      bodyMarkdown?: string;
      expectedVersion?: number;
      bodyJson?: Record<string, unknown> | null;
      status?: string;
    },
  ) => Promise<Artifact>;
  translateArtifact: (
    projectId: string,
    artifactId: string,
    input?: { text?: string; target?: "en"; expectedVersion?: number },
  ) => Promise<Artifact>;
  adoptArtifact: (
    projectId: string,
    artifactId: string,
    mode: "draft" | "strong",
    expectedVersion?: number,
  ) => Promise<Artifact>;
  createArtifact: (
    projectId: string,
    input: {
      type: string;
      title: string;
      bodyMarkdown?: string;
      bodyJson?: Record<string, unknown> | null;
      status?: string;
    },
  ) => Promise<Artifact>;
  deleteArtifact: (projectId: string, artifactId: string) => Promise<{ status: string }>;
  getProjectReplay: (projectId: string, limit?: number) => Promise<ProjectReplay>;
  getAnalyticsCharts: (projectId: string) => Promise<AnalyticsCharts>;
  listArtifactVersions: (projectId: string, artifactId: string) => Promise<ArtifactVersionItem[]>;
  rollbackArtifact: (
    projectId: string,
    artifactId: string,
    versionId: string,
    expectedVersion: number,
  ) => Promise<{ ok: boolean; version: number; artifactId: string }>;
  listProjectSnapshots: (projectId: string) => Promise<ProjectSnapshotItem[]>;
  createProjectSnapshot: (
    projectId: string,
    input: { name: string; note?: string },
  ) => Promise<ProjectSnapshotItem>;
  restoreProjectSnapshot: (projectId: string, snapshotId: string) => Promise<Project>;
  duplicateProject: (projectId: string, includeFullText?: boolean) => Promise<Project>;
};
