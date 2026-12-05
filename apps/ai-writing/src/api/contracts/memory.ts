import type { DreamChange, DreamJob, MemoryMeta, MemoryStore, MemoryVersion } from "@xiezuomanju/domain";

export type MemoryApi = {
  memoryTree: (opts?: { storeId?: string; projectId?: string }) => Promise<MemoryMeta[]>;
  getMemory: (path: string) => Promise<MemoryMeta>;
  putMemory: (
    path: string,
    content: string,
    opts?: { expectedHash?: string | null; checkCas?: boolean; projectId?: string; changeSummary?: string },
  ) => Promise<MemoryMeta>;
  freezeMemory: (path: string) => Promise<MemoryMeta>;
  deleteMemory: (path: string) => Promise<{ status: string }>;
  searchMemory: (q: string, opts?: { storeId?: string; projectId?: string }) => Promise<MemoryMeta[]>;
  memoryVersions: (path: string) => Promise<MemoryVersion[]>;
  snapshotMemory: (path: string, note?: string) => Promise<MemoryVersion>;
  rollbackMemory: (versionId: string) => Promise<MemoryMeta>;
  listMemoryStores: (projectId?: string) => Promise<MemoryStore[]>;
  listDreams: (opts?: { projectId?: string; storeId?: string }) => Promise<DreamJob[]>;
  createDream: (body: {
    projectId?: string;
    storeId?: string;
    title?: string;
    windowHours?: number;
    sessionIds?: string[];
    runIds?: string[];
    instructions?: string;
  }) => Promise<DreamJob>;
  getDream: (id: string) => Promise<DreamJob>;
  patchDreamChange: (
    dreamId: string,
    changeId: string,
    body: { status?: string; editedContent?: string },
  ) => Promise<DreamChange>;
  acceptAllDreamChanges: (dreamId: string) => Promise<DreamJob>;
  mergeDream: (dreamId: string) => Promise<{
    jobId: string;
    status: string;
    merged: number;
    conflicts: number;
    rejected: number;
  }>;
  rejectDream: (dreamId: string) => Promise<DreamJob>;
};
