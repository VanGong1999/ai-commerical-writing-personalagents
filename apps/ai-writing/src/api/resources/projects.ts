import type { ProjectsApi } from "../contracts/projects.ts";
import { http } from "../transport.ts";
import type { ProjectReplay } from "../types/execution.ts";
import type { AnalyticsCharts } from "../types/projects.ts";
import type { Artifact, Project } from "@xiezuomanju/domain";

export const projectsApi: ProjectsApi = {
  signPipelineQa: (projectId,qaRunId,expectedVersions) => http(`/projects/${encodeURIComponent(projectId)}/logic-ack`, {
    method:"POST",body:JSON.stringify({qaRunId,expectedVersions}),
  }),
  listProjects: (params) => {
    const qs = new URLSearchParams();
    if (params?.format) qs.set("format", params.format);
    if (params?.status) qs.set("status", params.status);
    if (params?.q) qs.set("q", params.q);
    if (params?.trash) qs.set("trash", "true");
    const s = qs.toString();
    return http<Project[]>(`/projects${s ? `?${s}` : ""}`);
  },
  getProject: (id) => http<Project>(`/projects/${id}`),
  createProject: (input) =>
    http<Project>("/projects", { method: "POST", body: JSON.stringify(input) }),
  patchProject: (id, patch) =>
    http<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  restoreProject: (id) => http<Project>(`/projects/${id}/restore`, {method:"POST"}),
  purgeProject: (id) => http(`/projects/${id}/purge`, {method:"DELETE"}),
  listTrashedArtifacts: (id) => http<Artifact[]>(`/projects/${id}/artifacts?trash=true`),
  restoreArtifact: (id, aid) => http<Artifact>(`/projects/${id}/artifacts/${aid}/restore`, {method:"POST"}),
  purgeArtifact: (id, aid) => http(`/projects/${id}/artifacts/${aid}/purge`, {method:"DELETE"}),
  deleteProject: (id) => http<{ status: string }>(`/projects/${id}`, { method: "DELETE" }),
  listArtifacts: (projectId, type) =>
    http<Artifact[]>(
      `/projects/${projectId}/artifacts${type ? `?type=${encodeURIComponent(type)}` : ""}`,
    ),
  updateArtifact: (projectId, artifactId, patch) =>
    http<Artifact>(`/projects/${projectId}/artifacts/${artifactId}`, {
      method: "PATCH",
      body: JSON.stringify({ ...patch, viaOntologyAction: true }),
    }),
  translateArtifact: (projectId, artifactId, input) =>
    http<Artifact>(`/projects/${projectId}/artifacts/${artifactId}/translate`, {
      method: "POST",
      body: JSON.stringify(input ?? {}),
    }),
  adoptArtifact: (projectId, artifactId, adoptMode, expectedVersion) =>
    http<Artifact>(`/projects/${projectId}/artifacts/${artifactId}/adopt`, {
      method: "POST",
      body: JSON.stringify({ mode: adoptMode, expectedVersion }),
    }),
  createArtifact: (projectId, input) =>
    http<Artifact>(`/projects/${projectId}/artifacts`, {
      method: "POST",
      // Writing Ontology：已映射类型须经 Action 物化通道
      body: JSON.stringify({ ...input, viaOntologyAction: true }),
    }),
  deleteArtifact: (projectId, artifactId) =>
    http(`/projects/${encodeURIComponent(projectId)}/artifacts/${encodeURIComponent(artifactId)}`, {
      method: "DELETE",
    }),
  getProjectReplay: (projectId, limit = 200) =>
    http<ProjectReplay>(
      `/projects/${encodeURIComponent(projectId)}/replay?limit=${encodeURIComponent(String(limit))}`,
    ),
  getAnalyticsCharts: (projectId) =>
    http<AnalyticsCharts>(`/projects/${encodeURIComponent(projectId)}/analytics-charts`),
  listArtifactVersions: (projectId, artifactId) =>
    http(`/projects/${encodeURIComponent(projectId)}/artifacts/${encodeURIComponent(artifactId)}/versions`),
  rollbackArtifact: (projectId, artifactId, versionId, expectedVersion) =>
    http(
      `/projects/${encodeURIComponent(projectId)}/artifacts/${encodeURIComponent(artifactId)}/versions/${encodeURIComponent(versionId)}/rollback`,
      { method: "POST", body: JSON.stringify({ expectedVersion }) },
    ),
  listProjectSnapshots: (projectId) =>
    http(`/projects/${encodeURIComponent(projectId)}/snapshots`),
  createProjectSnapshot: (projectId, input) =>
    http(`/projects/${encodeURIComponent(projectId)}/snapshots`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  restoreProjectSnapshot: (projectId, snapshotId) =>
    http(`/projects/${encodeURIComponent(projectId)}/snapshots/${encodeURIComponent(snapshotId)}/restore`, {
      method: "POST",
    }),
  duplicateProject: (projectId, includeFullText = true) =>
    http(
      `/projects/${encodeURIComponent(projectId)}/duplicate?includeFullText=${includeFullText}`,
      { method: "POST" },
    ),
};
