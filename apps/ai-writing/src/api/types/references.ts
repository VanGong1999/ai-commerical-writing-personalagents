/** Browser offsets are UTF-16 code units; the API uses the same explicit convention. */
export type ContextRef = {
  id?: string;
  kind: "artifact" | "kb_doc" | "report" | "draft" | "file";
  sourceId: string;
  projectId?: string;
  version?: number;
  start?: number;
  end?: number;
  quote?: string;
  title?: string;
  draftText?: string;
  snapshotId?: string;
  contentHash?: string;
  contextBefore?: string;
  contextAfter?: string;
};
