import type { ContextRef } from "../types/references.ts";

export type ReferencesApi = {
  getContextArtifactText: (artifactId: string) => Promise<{text:string;title:string;version:number;projectId:string}>;
  resolveContextRefs: (refs: ContextRef[]) => Promise<{ refs: ContextRef[]; manifest: Record<string, unknown> }>;
};
