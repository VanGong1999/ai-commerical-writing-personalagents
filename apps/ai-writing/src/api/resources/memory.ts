import type { MemoryApi } from "../contracts/memory.ts";
import { http } from "../transport.ts";
import type { DreamChange, DreamJob, MemoryMeta, MemoryStore, MemoryVersion } from "@xiezuomanju/domain";

export const memoryApi: MemoryApi = {
  memoryTree: (opts = {}) => {
    const qs = new URLSearchParams();
    if (opts.storeId) qs.set("store_id", opts.storeId);
    if (opts.projectId) qs.set("project_id", opts.projectId);
    const q = qs.toString();
    return http<MemoryMeta[]>(`/memory/tree${q ? `?${q}` : ""}`);
  },
  getMemory: (path) => http<MemoryMeta>(`/memory/file?path=${encodeURIComponent(path)}`),
  putMemory: (path, content, opts = {}) =>
    http<MemoryMeta>("/memory/file", {
      method: "PUT",
      body: JSON.stringify({
        path,
        content,
        projectId: opts.projectId,
        expectedHash: opts.expectedHash,
        checkCas: opts.checkCas,
        changeSummary: opts.changeSummary,
        actor: "user",
      }),
    }),
  freezeMemory: (path) =>
    http<MemoryMeta>(`/memory/freeze?path=${encodeURIComponent(path)}`, { method: "POST" }),
  deleteMemory: (path) =>
    http<{ status: string }>(`/memory/file?path=${encodeURIComponent(path)}`, {
      method: "DELETE",
    }),
  searchMemory: (q, opts = {}) => {
    const qs = new URLSearchParams({ q });
    if (opts.storeId) qs.set("store_id", opts.storeId);
    if (opts.projectId) qs.set("project_id", opts.projectId);
    return http<MemoryMeta[]>(`/memory/search?${qs}`, { method: "POST" });
  },
  memoryVersions: (path) =>
    http<MemoryVersion[]>(`/memory/versions?path=${encodeURIComponent(path)}`),
  snapshotMemory: (path, note) =>
    http<MemoryVersion>("/memory/versions", {
      method: "POST",
      body: JSON.stringify({ path, note }),
    }),
  rollbackMemory: (versionId) =>
    http<MemoryMeta>("/memory/rollback", {
      method: "POST",
      body: JSON.stringify({ versionId }),
    }),
  listMemoryStores: (projectId) =>
    http<MemoryStore[]>(
      `/memory/stores${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`,
    ),
  listDreams: (opts = {}) => {
    const qs = new URLSearchParams();
    if (opts.projectId) qs.set("project_id", opts.projectId);
    if (opts.storeId) qs.set("store_id", opts.storeId);
    const q = qs.toString();
    return http<DreamJob[]>(`/memory/dreams${q ? `?${q}` : ""}`);
  },
  createDream: (body) =>
    http<DreamJob>("/memory/dreams", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getDream: (id) => http<DreamJob>(`/memory/dreams/${encodeURIComponent(id)}`),
  patchDreamChange: (dreamId, changeId, body) =>
    http<DreamChange>(
      `/memory/dreams/${encodeURIComponent(dreamId)}/changes/${encodeURIComponent(changeId)}`,
      { method: "PATCH", body: JSON.stringify(body) },
    ),
  acceptAllDreamChanges: (dreamId) =>
    http<DreamJob>(`/memory/dreams/${encodeURIComponent(dreamId)}/accept-all`, {
      method: "POST",
    }),
  mergeDream: (dreamId) =>
    http(`/memory/dreams/${encodeURIComponent(dreamId)}/merge`, { method: "POST" }),
  rejectDream: (dreamId) =>
    http<DreamJob>(`/memory/dreams/${encodeURIComponent(dreamId)}/reject`, {
      method: "POST",
    }),
};
