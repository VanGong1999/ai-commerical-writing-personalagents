import { createHash } from "node:crypto";

export const invalidDelegation = () => new Error("invalid_delegated_context");

export function resolveDelegatedReferences(refs, projectId, rows) {
  if (!Array.isArray(refs) || refs.length > 8) throw invalidDelegation();
  let total = 0;
  return refs.map(ref => {
    if (!ref || ref.kind !== "artifact" || ref.projectId !== projectId || typeof ref.sourceId !== "string" ||
        !ref.sourceId || !Number.isSafeInteger(ref.version) || ref.version < 1 ||
        Object.hasOwn(ref, "snapshotId") || Object.hasOwn(ref, "id")) throw invalidDelegation();
    const row = rows.find(item => item.id === ref.sourceId && item.projectId === projectId && item.version === ref.version);
    if (!row || (ref.title !== undefined && row.title !== ref.title)) throw invalidDelegation();
    const text = typeof row.bodyJson?.script_body === "string" ? row.bodyJson.script_body : row.bodyMarkdown;
    const {start, end, quote} = ref;
    // UTF-16 positions inside a valid pair point to its trailing surrogate.
    if (typeof text !== "string" || !text.isWellFormed() || !Number.isSafeInteger(start) || !Number.isSafeInteger(end) ||
        start < 0 || end <= start || end > text.length || /[\uDC00-\uDFFF]/.test(text.charAt(start)) ||
        /[\uDC00-\uDFFF]/.test(text.charAt(end)) || typeof quote !== "string" || text.slice(start, end) !== quote)
      throw invalidDelegation();
    const chars = [...quote].length;
    total += chars;
    if (chars > 4000 || total > 12000) throw invalidDelegation();
    const contentHash = createHash("sha256").update(text).digest("hex");
    if (ref.contentHash !== undefined && ref.contentHash !== contentHash) throw invalidDelegation();
    return {kind:"artifact", projectId, sourceId:row.id, version:row.version, start, end, quote, contentHash,
      ...(ref.title !== undefined ? {title:row.title} : {})};
  });
}
