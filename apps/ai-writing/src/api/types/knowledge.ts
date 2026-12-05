/** API response and input DTOs; no transport or view dependencies. */
import type { KnowledgeDoc, TropeClip } from "@xiezuomanju/domain";


export type KbReindexSourcesResult = { jobId: string; total: number; offset: number; nextOffset: number | null;
  sources: Array<{docId: string; title: string; status: string; error: string | null}> };

export type KbBindingItem = {
  id: string;
  docId: string;
  projectId: string;
  targetType: string;
  targetId: string;
  mode: string;
  createdAt: string;
};

export type WebSearchHit = {
  title: string;
  url: string;
  snippet: string;
};

export type KbSearchResult = {
  docs: KnowledgeDoc[];
  tropes: TropeClip[];
  answer: string;
  /** Present when API returns partitioned local/web results. */
  local?: {
    docs?: KnowledgeDoc[];
    tropes?: TropeClip[];
    answer?: string;
  };
  web?: {
    results?: WebSearchHit[];
    summary?: string;
    source?: string;
    fetchedAt?: string;
    enabled?: boolean;
  };
};

export type TropeCount = {
  tag: string;
  count: number;
};

export type TropeStats = {
  tropeCounts: TropeCount[];
  genreCounts: Array<{ genre: string; count: number }>;
  hookCategoryCounts: Array<{ category: string; count: number }>;
  totalTropes: number;
  totalDocs: number;
};

export type TropeSearchBook = {
  docId: string;
  title: string;
  matchedTags: string[];
  genre: string;
};

export type TropeSearchResult = {
  tropes: TropeClip[];
  books: TropeSearchBook[];
};

export type CreateKbDocInput = {
  title: string;
  content?: string;
  docType?: string;
  tags?: string[];
};
