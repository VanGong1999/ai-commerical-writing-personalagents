import type { CreateKbDocInput, KbBindingItem, KbSearchResult, TropeSearchResult, TropeStats } from "../types/knowledge.ts";
import type { ComposeSwapResult } from "../types/workbench.ts";
import type { AnalysisReport, GraphSnapshot, Hotspot, KnowledgeDoc, TropeClip } from "@xiezuomanju/domain";

export type KnowledgeApi = {
  documentOptions: () => Promise<Array<{id:string;title:string}>>;
  listDocs: () => Promise<KnowledgeDoc[]>;
  getDoc: (id: string) => Promise<KnowledgeDoc>;
  getDocText: (id: string) => Promise<{ doc_id: string; title: string; text: string }>;
  listFolders: () => Promise<Array<{ id: string; name: string; createdAt: string }>>;
  createFolder: (name: string) => Promise<{ id: string; name: string; createdAt: string }>;
  moveDoc: (
    docId: string,
    folderId: string | null,
  ) => Promise<{ ok: boolean; doc_id: string; folder_id: string | null }>;
  createKbDoc: (input: CreateKbDocInput) => Promise<KnowledgeDoc>;
  uploadKbDoc: (file: File, input?: Partial<CreateKbDocInput>) => Promise<KnowledgeDoc>;
  deleteKbDoc: (id: string) => Promise<{ status: string }>;
  analyzeKbDoc: (id: string, analysisScope?: "sample" | "full") => Promise<{ jobId: string; status: string; analysisScope?:string; sourceChars?:number; estimatedChunks?:number; estimatedCalls?:number }>;
  listReports: (docId: string) => Promise<AnalysisReport[]>;
  getGraph: (docId: string) => Promise<GraphSnapshot>;
  listTropes: () => Promise<TropeClip[]>;
  toggleTropeFavorite: (id: string, favorited: boolean) => Promise<TropeClip>;
  tropeStats: () => Promise<TropeStats>;
  searchTropes: (q: string) => Promise<TropeSearchResult>;
  similarDocs: (docId: string) => Promise<{
    doc_id: string;
    title: string;
    hint?: string;
    items: Array<{
      doc_id: string;
      title: string;
      score: number;
      shared_tags: string[];
      same_genre: boolean;
      same_hook: boolean;
      reasons?: string[];
    }>;
  }>;
  listHotspots: () => Promise<Hotspot[]>;
  bindHotspot: (
    hotspotId: string,
    projectId: string,
  ) => Promise<{ ok: boolean; hotspot_id: string; project_id: string }>;
  createHotspot: (input: {
    title: string;
    genre?: string;
    source?: string;
    summary?: string;
  }) => Promise<Hotspot>;
  updateHotspot: (
    id: string,
    input: { title: string; genre?: string; source?: string; summary?: string },
  ) => Promise<Hotspot>;
  deleteHotspot: (id: string) => Promise<{ status: string }>;
  searchKb: (q: string, opts?: { includeWeb?: boolean }) => Promise<KbSearchResult>;
  webSearch: (q: string) => Promise<KbSearchResult>;
  pushToProject: (
    docId: string,
    projectId: string,
    mode: string,
  ) => Promise<{ ok: boolean; projectId: string; stage: string }>;
  composeSwap: (
    docId: string,
    input: { comboDocIds: string[]; degree?: "one" | "two"; projectId?: string },
  ) => Promise<ComposeSwapResult>;
  reindexUploadedDocuments: () => Promise<{ ok: boolean; jobId: string }>;
  searchKnowledge: (
    q: string,
    opts?: { category?: string; limit?: number; format?: string },
  ) => Promise<{ query: string; hits: Array<Record<string, unknown>>; count: number }>;
  patchReport: (
    docId: string,
    reportId: string,
    patch: { favorited?: boolean; sourceFragments?: Array<Record<string, unknown>> },
  ) => Promise<AnalysisReport>;
  listKbBindings: (docId: string) => Promise<KbBindingItem[]>;
  revokeKbBinding: (docId: string, bindingId: string) => Promise<{ status: string }>;
};
