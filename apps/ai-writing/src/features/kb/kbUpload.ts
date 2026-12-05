export const MAX_KB_SOURCE_BYTES = 50 * 1024 * 1024;

export function validateKbSource(file: { size: number } | null, content: string, maxBytes = MAX_KB_SOURCE_BYTES): string | null {
  if (file && content.trim()) return "请选择文件或粘贴原文，不要同时提交";
  if (file ? file.size === 0 : !content.trim()) return "请选择非空文件或粘贴原文";
  const bytes = file ? file.size : new TextEncoder().encode(content).length;
  return bytes > maxBytes ? "单篇原文最多 50MB，请拆分后上传" : null;
}

// Saving and analysis are separate durable operations. A lost analysis response
// must never send the user back to uploading the same source again.
export async function saveKbSource<T extends { id: string }, A>(save: () => Promise<T>, analyze: (id: string) => Promise<A>) {
  const doc = await save();
  try {
    return { doc, analyze: await analyze(doc.id) };
  } catch {
    return { doc, analyze: null };
  }
}
export { kbTextBody } from "../../api/transport.ts";
