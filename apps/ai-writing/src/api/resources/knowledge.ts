import type { KnowledgeApi } from "../contracts/knowledge.ts";
import { http, kbTextBody } from "../transport.ts";
import type { KbSearchResult, TropeSearchResult, TropeStats } from "../types/knowledge.ts";
import type { ComposeSwapResult } from "../types/workbench.ts";
import type { AnalysisReport, GraphSnapshot, Hotspot, KnowledgeDoc, TropeClip } from "@xiezuomanju/domain";


function normalizeSearch(raw: Record<string, unknown>): KbSearchResult {
  const docs = (raw.docs as KnowledgeDoc[]) ?? [];
  const tropes = (raw.tropes as TropeClip[]) ?? [];
  const answer = typeof raw.answer === "string" ? raw.answer : "";
  const local = raw.local as KbSearchResult["local"] | undefined;
  const web = raw.web as KbSearchResult["web"] | undefined;
  return {
    docs: local?.docs ?? docs,
    tropes: local?.tropes ?? tropes,
    answer: local?.answer ?? answer,
    local: local ?? { docs, tropes, answer },
    web,
  };
}
export const knowledgeApi: KnowledgeApi = {
  documentOptions: () => http("/kb/document-options"),
  listDocs: () => http<KnowledgeDoc[]>("/kb/docs"),
  getDoc: (id) => http<KnowledgeDoc>(`/kb/docs/${id}`),
  getDocText: (id) => http(`/kb/docs/${encodeURIComponent(id)}/text`),
  listFolders: () => http("/kb/folders"),
  createFolder: (name) =>
    http("/kb/folders", { method: "POST", body: JSON.stringify({ name }) }),
  moveDoc: (docId, folderId) =>
    http(`/kb/docs/${encodeURIComponent(docId)}/move`, {
      method: "POST",
      body: JSON.stringify({ folder_id: folderId }),
    }),
  createKbDoc: (input) => {
    const qs = new URLSearchParams({
      title: input.title,
      doc_type: input.docType ?? "notes",
    });
    if (input.tags?.length) qs.set("tags", input.tags.join(","));
    return http<KnowledgeDoc>(`/kb/docs?${qs}`, {
      method: "POST", body: kbTextBody(input.content ?? ""),
      headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
    });
  },
  async uploadKbDoc(file, input) {
    const title = input?.title || file.name.replace(/\.[^.]+$/, "") || file.name;
    const docType = input?.docType ?? "notes";
    const tags = input?.tags?.length ? input.tags.join(",") : "";
    // Query matches current FastAPI create_doc; file body is forward-compat for ingest.
    const qs = new URLSearchParams({ title, doc_type: docType });
    if (tags) qs.set("tags", tags);
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    form.append("doc_type", docType);
    try {
      return await http<KnowledgeDoc>(`/kb/docs?${qs}`, { method: "POST", body: form });
    } catch (e) {
      // 禁止静默 createKbDoc（会丢掉文件正文）；上传失败必须上抛
      throw e instanceof Error ? e : new Error(String(e));
    }
  },
  deleteKbDoc: (id) => http<{ status: string }>(`/kb/docs/${id}`, { method: "DELETE" }),
  analyzeKbDoc: (id, analysisScope = "sample") =>
    http(`/kb/docs/${id}/analyze`, { method: "POST", body:JSON.stringify({analysisScope}) }),
  listReports: (docId) => http<AnalysisReport[]>(`/kb/docs/${docId}/reports`),
  getGraph: (docId) => http<GraphSnapshot>(`/kb/graph/${docId}`),
  listTropes: () => http<TropeClip[]>("/kb/tropes"),
  toggleTropeFavorite: (id, favorited) =>
    http<TropeClip>(
      `/kb/tropes/${encodeURIComponent(id)}/favorite?favorited=${favorited}`,
      { method: "PATCH" },
    ),
  tropeStats: () => http<TropeStats>("/kb/tropes/stats"),
  searchTropes: (q) => {
    const sp = new URLSearchParams({ q });
    return http<TropeSearchResult>(`/kb/search/tropes?${sp.toString()}`);
  },
  similarDocs: (docId) => http(`/kb/similar/${encodeURIComponent(docId)}`),
  async listHotspots() {
    const rows = await http<Array<Record<string, unknown>>>("/kb/hotspots");
    return rows.map((r) => ({
      id: String(r.id ?? ""),
      title: String(r.title ?? ""),
      genre: String(r.genre ?? ""),
      source: String(r.source ?? ""),
      summary: String(r.summary ?? ""),
      fetchedAt: String(r.fetched_at ?? r.fetchedAt ?? ""),
      status: (r.status as "ok" | "failed") ?? "ok",
      meta: (r.meta as Record<string, unknown>) ?? {},
      projectId: (r.project_id as string | null | undefined) ?? null,
    })) as Hotspot[];
  },
  bindHotspot: (hotspotId, projectId) =>
    http(`/kb/hotspots/${encodeURIComponent(hotspotId)}/bind`, {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    }),
  createHotspot: (input) =>
    http<Hotspot>("/kb/hotspots", { method: "POST", body: JSON.stringify(input) }),
  updateHotspot: (id, input) =>
    http<Hotspot>(`/kb/hotspots/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(input),
    }),
  deleteHotspot: (id) =>
    http<{ status: string }>(`/kb/hotspots/${encodeURIComponent(id)}`, { method: "DELETE" }),
  async searchKb(q, opts) {
    const sp = new URLSearchParams({ q });
    if (opts?.includeWeb) sp.set("includeWeb", "true");
    const raw = await http<Record<string, unknown>>(`/kb/search?${sp.toString()}`);
    return normalizeSearch(raw);
  },
  async webSearch(q) {
    return knowledgeApi.searchKb(q, { includeWeb: true });
  },
  pushToProject: (docId, projectId, pushMode) =>
    http(`/kb/docs/${docId}/push-to-project`, {
      method: "POST",
      body: JSON.stringify({ projectId, mode: pushMode }),
    }),
  composeSwap: (docId, input) =>
    http<ComposeSwapResult>(`/kb/docs/${encodeURIComponent(docId)}/compose`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  reindexUploadedDocuments: () =>
    http<{ ok: boolean; jobId: string }>("/kb/reindex", { method: "POST" }),
  searchKnowledge: (q, opts) => {
    const sp = new URLSearchParams({ q, mode: "hybrid" });
    const category =
      opts?.category ??
      (opts?.format
        ? {
            manju: "02-manju",
            duanju: "03-duanju",
            short_novel: "04-webnovel",
            male_long: "16-male-long",
            female_long: "12-female-long",
            ip_adapt: "11-ip-adapt",
          }[opts.format]
        : undefined);
    if (category) sp.set("category", category);
    if (opts?.format) sp.set("format", opts.format);
    if (opts?.limit) sp.set("limit", String(opts.limit));
    return http(`/kb/knowledge/search?${sp}`);
  },
  patchReport: (docId, reportId, patch) =>
    http(`/kb/docs/${encodeURIComponent(docId)}/reports/${encodeURIComponent(reportId)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  listKbBindings: (docId) =>
    http(`/kb/docs/${encodeURIComponent(docId)}/bindings`),
  revokeKbBinding: (docId, bindingId) =>
    http(`/kb/docs/${encodeURIComponent(docId)}/bindings/${encodeURIComponent(bindingId)}`, {
      method: "DELETE",
    }),
};
