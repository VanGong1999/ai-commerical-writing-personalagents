/** memory tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { resolveFleetMemoryPath } from "../resumeReplay.js";
import { memoryWriteReceipt } from '../memoryWriteReceipt.js';
import { memoryLookupRows, memoryLookupFailure } from '../memoryLookupResult.js';
import { api } from "../apiClient.js";
import { createHash } from "node:crypto";
import { lessonsPath, mergeLesson } from "../contextMemory.js";
import { casPutMemory, incompleteBiblePackFields, isMemoryFileMissing, readableMemoryPath } from '../writingToolSupport.js';

export function createMemoryTools(toolContext) {
  return [

    {
      name: "bible_read",
      label: "Read memory page",
      description: "读取项目记忆的有界页面（整份响应最多 8192 UTF-8 字节）。优先 query 精确定位大文件；后续用 charOffset=nextCharOffset 及 expectedHash=contentHash 续读，字符位置为 Unicode codepoint。offset/limit 兼容旧行号。相同版本已读区间返回前次调用引用；部分重叠时textSegments仅含新增正文，reusedRanges标明已读区间；正文已压缩时用 reread=true。hash 是写入 CAS 版本，只有 writeHashVerified=true 时可直接据此更新。",
      parameters: Type.Object({
        path:Type.String(),offset:Type.Optional(Type.Number()),limit:Type.Optional(Type.Number()),
        charOffset:Type.Optional(Type.Number({minimum:0})),query:Type.Optional(Type.String({maxLength:256})),
        expectedHash:Type.Optional(Type.String()),reread:Type.Optional(Type.Boolean()),
      }),
      async execute(id,params) { return toolContext.readMemoryPage(id,params); },
    },

    {
      name: "bible_write",
      label: "Write bible/memory",
      description:
        "Write project memory/bible file with optimistic concurrency. For an existing file, pass expectedHash from a prior bible_read or memory_get of the exact destination path and base the update on that version. Omit expectedHash only when creating a confirmed missing file. On conflict, read the current contents and merge your changes before retrying with the hash from that read. Never adopt the latest hash automatically. Prefer memory_write / memory_merge. path must be under /memories.",
      parameters: Type.Object({
        path: Type.String({
          description: "Must be under /memories/projects/... ; e.g. bible/premise.md",
        }),
        content: Type.String(),
        expectedHash: Type.Optional(Type.String({
          description: "Required for an existing file. Use the hash returned by a prior bible_read or memory_get of the exact destination path and write against that version. Omit only when creating a confirmed missing file. On conflict, reread and merge before using the newly read hash. Never adopt the latest hash automatically.",
        })),
      }),
      async execute(_toolCallId, params) {
        const path = resolveFleetMemoryPath(params.path, toolContext.fleetWorkdir, toolContext.projectId);
        const out = await casPutMemory({readScope:toolContext.pageScope,
          path,
          content: params.content,
          projectId: toolContext.projectId,
          expectedHash: params.expectedHash,
          actor: `agent:${toolContext.parentAgentId || "worker"}`,
        });
        if (out.ok === true) toolContext.successfulTools.add('bible_write');
        return { content: [{ type: "text", text: JSON.stringify({ ...memoryWriteReceipt(out), path }) }], details: out };
      },
    },

    {
      name: "memory_search",
      label: "Search memory files",
      description:
        "Search YOUR project memory/bible files by keyword (matches in path + content). Returns file paths + short previews. Use for fuzzy keyword recall of 'which file talks about X'. For exact line matches of a known phrase use memory_grep; for distilled methodology use kb_search.",
      parameters: Type.Object({
        query: Type.String(),
        limit: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const q = String(params.query || "");
        const limit = Math.min(30, Math.max(1, Number(params.limit) || 12));
        let rows = [];
        try {
          rows = memoryLookupRows(await api.searchMemory(q, {projectId: toolContext.projectId,limit:100,signal:toolContext.ctx.signal}));
        } catch(error) {
          return memoryLookupFailure("memory_search",error,toolContext.ctx.signal);
        }
        const prefix = `/memories/projects/${toolContext.projectId}/`;
        const filtered = (rows || [])
          .filter((r) => readableMemoryPath(r.path, toolContext.projectId, toolContext.memoryOwner))
          .slice(0, limit)
          .map((r) => ({
            path: r.path,
            preview: String(r.content || "").slice(0, 240),
            updatedAt: r.updated_at || r.updatedAt,
          }));
        return {
          content: [{ type: "text", text: JSON.stringify({ query: q, hits: filtered }) }],
          details: { count: filtered.length },
        };
      },
    },

    {
      name: "memory_get",
      label: "Read memory page",
      description: "读取项目记忆的有界页面（整份响应最多 8192 UTF-8 字节）。优先 query 精确定位大文件；后续用 charOffset=nextCharOffset 及 expectedHash=contentHash 续读，字符位置为 Unicode codepoint。offset/limit 兼容旧行号。相同版本已读区间返回前次调用引用；部分重叠时textSegments仅含新增正文，reusedRanges标明已读区间；正文已压缩时用 reread=true。hash 是写入 CAS 版本，只有 writeHashVerified=true 时可直接据此更新。",
      parameters: Type.Object({
        path:Type.String(),offset:Type.Optional(Type.Number()),limit:Type.Optional(Type.Number()),
        charOffset:Type.Optional(Type.Number({minimum:0})),query:Type.Optional(Type.String({maxLength:256})),
        expectedHash:Type.Optional(Type.String()),reread:Type.Optional(Type.Boolean()),
      }),
      async execute(id,params) { return toolContext.readMemoryPage(id,params); },
    },

    {
      name: "memory_list",
      label: "List memory files",
      description:
        "List all memory files (path + short preview + frozen flag). Use to discover what memory already exists before reading or writing.",
      parameters: Type.Object({}),
      async execute() {
        let rows = [];
        try {
          rows = memoryLookupRows(await api.memoryTree({projectId: toolContext.projectId,signal:toolContext.ctx.signal}));
        } catch(error) {
          return memoryLookupFailure("memory_list",error,toolContext.ctx.signal);
        }
        const prefix = `/memories/projects/${toolContext.projectId}/`;
        const files = (rows || [])
          .filter((r) => readableMemoryPath(r.path, toolContext.projectId, toolContext.memoryOwner))
          .slice(0,100)
          .map((r) => ({
            path: r.path,
            frozen: !!r.frozen,
            updatedAt: r.updatedAt || r.updated_at || null,
            preview: String(r.content || "").slice(0, 80),
          }));
        return {
          content: [
            { type: "text", text: JSON.stringify({ count: files.length, files }) },
          ],
          details: { count: files.length },
        };
      },
    },

    {
      name: "memory_write",
      label: "Write memory file",
      description:
        "Write memory file with content-hash CAS. Existing files require expectedHash from memory_get; omit only to create a missing file. On conflict, currentPreview may be incomplete: locate and verify current pages before an explicit merge; prefer memory_merge for exact patches. Never replay stale full content against a new hash. Set isHypothesis=true for unverified guesses.",
      parameters: Type.Object({
        path: Type.String(),
        content: Type.String(),
        isHypothesis: Type.Optional(Type.Boolean()),
        expectedHash: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const path = resolveFleetMemoryPath(params.path, toolContext.fleetWorkdir, toolContext.projectId);
        if (toolContext.parentAgentId === "qc.bible_guard") {
          const missing = incompleteBiblePackFields(params.content);
          if (path !== `/memories/projects/${toolContext.projectId}/bible_pack.md` || params.isHypothesis || missing.length) {
            const failure = {ok:false,error:"invalid_bible_pack",missing,message:"只允许保存当前项目完整 bible_pack.md"};
            return {content:[{type:"text",text:JSON.stringify(failure)}],details:failure};
          }
          if (toolContext.ctx.recoveringSetup && params.expectedHash === createHash("sha256").update(params.content).digest("hex")) {
            const refusal = {ok:false,error:"bible_pack_unchanged",sideEffect:false,
              message:"交接包内容没有变化。请按当前指令核对已保存版本和门禁，只提交实质修订。"};
            return {content:[{type:"text",text:JSON.stringify(refusal)}],details:refusal};
          }
        }
        const out = await casPutMemory({readScope:toolContext.pageScope,
          path,
          content: params.content,
          projectId: toolContext.projectId,
          expectedHash: params.expectedHash,
          isHypothesis: !!params.isHypothesis,
          actor: `agent:${toolContext.parentAgentId || "worker"}`,
        });
        let biblePackWrite;
        if (toolContext.parentAgentId === "qc.bible_guard" && out.ok === true &&
            path === `/memories/projects/${toolContext.projectId}/bible_pack.md` && params.content.trim() && !params.isHypothesis) {
          toolContext.invalidateContentGates();
          const row = out.row;
          if (row?.path === path && row.projectId === toolContext.projectId && row.isHypothesis === false &&
              row.content === params.content && row.updatedAt && row.hash !== params.expectedHash &&
              row.hash === createHash("sha256").update(params.content).digest("hex")) {
            biblePackWrite = true;
          }
          if (biblePackWrite || !toolContext.ctx.hasBibleWriteDependency?.()) toolContext.successfulTools.add("memory_write");
          else toolContext.successfulTools.delete("memory_write");
        }
        const display = memoryWriteReceipt(out);
        return {
          content: [{ type: "text", text: JSON.stringify(display) }],
          ...(biblePackWrite ? {biblePackWrite} : {}),
          details: out,
        };
      },
    },

    {
      name: "lesson_note",
      label: "Note a private lesson",
      description:
        "Append ONE reusable lesson (technique / pitfall / what worked) to YOUR OWN private lessons file. Only you (this agent) will see it in future runs; other agents cannot. Keep it to one short sentence. Do NOT use for project facts (use bible_write / memory_write for shared facts).",
      parameters: Type.Object({
        lesson: Type.String({ description: "一句话经验，≤200 字" }),
      }),
      async execute(_toolCallId, params) {
        const agentId = toolContext.memoryOwner || "worker";
        const path = lessonsPath(toolContext.projectId, agentId);
        let existing = "";
        let hash = null;
        try {
          const cur = await api.getMemoryFile(path);
          existing = String(cur?.content || "");
          hash = cur?.hash ?? null;
        } catch {
          /* 首次写入 */
        }
        const merged = mergeLesson(existing, String(params.lesson || "").slice(0, 200), { agentId });
        if (!merged.changed) {
          return {
            content: [
              { type: "text", text: JSON.stringify({ ok: true, path, changed: false, reason: merged.reason }) },
            ],
            details: { changed: false },
          };
        }
        const out = await casPutMemory({readScope:toolContext.pageScope,
          path,
          content: merged.content,
          projectId: toolContext.projectId,
          expectedHash: hash,
          actor: `agent:${agentId}`,
          changeSummary: "lesson_note",
        });
        return {
          content: [{ type: "text", text: JSON.stringify({ ...memoryWriteReceipt(out), path, changed: out.ok !== false }) }],
          details: out,
        };
      },
    },

    {
      name: "memory_merge",
      label: "Merge/patch memory file",
      description:
        "Exact string replace in a memory file under CAS (safer than full overwrite for foreshadow_ledger / semantic facts). Provide old→new; uses current hash automatically.",
      parameters: Type.Object({
        path: Type.String(),
        old: Type.String(),
        new: Type.String(),
        replaceAll: Type.Optional(Type.Boolean()),
        expectedHash: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        const path = resolveFleetMemoryPath(params.path, toolContext.fleetWorkdir, toolContext.projectId);
        let expectedHash = params.expectedHash;
        let raw = "";
        try {
          const cur = await api.getMemoryFile(path);
          raw = String(cur?.content || "");
          if (expectedHash === undefined) expectedHash = cur?.hash ?? null;
        } catch (error) {
          if (!isMemoryFileMissing(error)) throw error;
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "memory_not_found",
                  message: `文件不存在：${path}。请先 memory_write 创建。`,
                }),
              },
            ],
            details: {},
          };
        }
        const old = String(params.old || "");
        const neu = String(params.new || "");
        const count = old ? raw.split(old).length - 1 : 0;
        if (!old || count === 0) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "no_match",
                  message: "未找到匹配的 old 文本",
                  currentHash: expectedHash,
                }),
              },
            ],
            details: {},
          };
        }
        if (count > 1 && !params.replaceAll) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "ambiguous",
                  message: `old 出现 ${count} 次，请提供更唯一片段或 replaceAll=true`,
                  currentHash: expectedHash,
                }),
              },
            ],
            details: {},
          };
        }
        const next = params.replaceAll ? raw.split(old).join(neu) : raw.replace(old, neu);
        const out = await casPutMemory({readScope:toolContext.pageScope,
          path,
          content: next,
          projectId: toolContext.projectId,
          expectedHash,
          actor: `agent:${toolContext.parentAgentId || "worker"}`,
          changeSummary: "memory_merge patch",
        });
        return {
          content: [{ type: "text", text: JSON.stringify({ ...memoryWriteReceipt(out), replaced: count }) }],
          details: out,
        };
      },
    },

    {
      name: "memory_grep",
      label: "Grep memory files",
      description:
        "Case-insensitive substring line-match across memory files, returning matching lines with line numbers. Use when you already know the exact string (proper noun, character name, exact phrase). For fuzzy recall of a vague topic use memory_search.",
      parameters: Type.Object({
        query: Type.String(),
        limit: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        const q = String(params.query || "");
        const limit = Math.min(20, Math.max(1, Number(params.limit) || 10));
        let rows = [];
        try {
          rows = memoryLookupRows(await api.searchMemory(q, {projectId: toolContext.projectId,limit:100,signal:toolContext.ctx.signal}));
        } catch(error) {
          return memoryLookupFailure("memory_grep",error,toolContext.ctx.signal);
        }
        const ql = q.toLowerCase();
        const files = [];
        for (const r of rows || []) {
          if (!readableMemoryPath(r.path, toolContext.projectId, toolContext.memoryOwner)) continue;
          const hits = [];
          const lines = String(r.content || "").split("\n");
          lines.forEach((line, i) => {
            if (ql && line.toLowerCase().includes(ql)) {
              hits.push({ line: i + 1, text: line.trim().slice(0, 200) });
            }
          });
          if (hits.length) files.push({ path: r.path, matches: hits.slice(0, 5) });
          if (files.length >= limit) break;
        }
        return {
          content: [{ type: "text", text: JSON.stringify({ query: q, files }) }],
          details: { count: files.length },
        };
      },
    },

    {
      name: "memory_freeze",
      label: "Freeze memory file",
      description:
        "Mark a memory file as read-only (frozen). Use for finalized decisions or characters that must not change.",
      parameters: Type.Object({
        path: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const path = resolveFleetMemoryPath(params.path, toolContext.fleetWorkdir, toolContext.projectId);
        const row = await api.freezeMemoryFile(path);
        return {
          content: [{ type: "text", text: JSON.stringify({ path, frozen: !!row.frozen }) }],
          details: {},
        };
      },
    }
  ];
}
