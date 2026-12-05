/** filesystem tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { createHash } from "node:crypto";

export function createFilesystemTools(toolContext) {
  return [

    {
      name: "fs_ls",
      label: "FS ls",
      description: "List this project and approved shared VFS roots. Use '/' for root; '.' means root.",
      parameters: Type.Object({
        path: Type.Optional(
          Type.String({ description: "VFS path; default '/'. '.' or './' is treated as '/'." }),
        ),
      }),
      async execute(_id, params) {
        const path = toolContext.scopedFsPath(params.path, { directory: true });
        const out = await api.fsLs(path, toolContext.fsScope);
        return { content: [{ type: "text", text: JSON.stringify(out) }], details: {} };
      },
    },

    {
      name: "fs_read",
      label: "FS read",
      description: "Read a bounded raw source page (contentFormat=raw; no embedded line-number prefixes). offset is the starting line; charOffset/endCharOffset count Unicode codepoints in the API source view, including any CRLF present there; mounted files may normalize newlines. Continue with nextCharOffset as char_offset plus contentHash as expected_hash. Covered ranges reference prior calls; partial overlaps return only new textSegments plus reusedRanges. Shares memory_get/bible_read evidence for the same memory path. Use reread:true to retrieve full text again.",
      parameters: Type.Object({
        path: Type.String(),
        offset: Type.Optional(Type.Number({ description: "Legacy 1-based line offset" })),
        limit: Type.Optional(Type.Number({ description: "Legacy maximum lines" })),
        char_offset: Type.Optional(Type.Integer({ minimum: 0 })),
        max_chars: Type.Optional(Type.Integer({ minimum: 1, maximum: 12000 })),
        expected_hash: Type.Optional(Type.String()),
        reread: Type.Optional(Type.Boolean()),
      }),
      async execute(_id, params) {
        const path = toolContext.scopedFsPath(params.path);
        const out = await api.fsRead(path, {
          offset: params.offset, limit: params.limit,
          char_offset: params.char_offset, max_chars: Math.max(1, Math.min(12000, params.max_chars || 12000)),
          expected_hash: params.expected_hash, ...toolContext.fsScope,
        });
        if(typeof out.raw==='string'&&out.offsetUnit==='unicode_codepoint'&&/^[a-f0-9]{64}$/.test(out.contentHash || '')){
          return toolContext.rawPageResult(out,_id,params,{body:out.raw,path,format:'raw'});
        }
        const signature = createHash("sha256").update(JSON.stringify([path, out.contentHash || out.hash,
          out.charOffset, out.endCharOffset, out.offset, out.limit, out.content, out.raw])).digest("hex");
        const previousToolCallId = toolContext.fsReadResults.get(signature);
        if (!previousToolCallId || params.reread) toolContext.fsReadResults.set(signature, _id);
        if (toolContext.fsReadResults.size > 128) toolContext.fsReadResults.delete(toolContext.fsReadResults.keys().next().value);
        const { raw, ...visible } = out;
        const result = previousToolCallId && !params.reread
          ? { ...visible, content: undefined, previousToolCallId, repeated: true, message: "Same version and range already read. Refer to prior tool call; use reread:true to retrieve text." }
          : { ...visible, content: out.content || raw || "" };
        const {content:_content,raw:_raw,...details}=out;
        return { content: [{ type: "text", text: JSON.stringify(result) }], details };
      },
    },

    {
      name: "fs_write",
      label: "FS write",
      description: "Write a virtual file; /files mounted text requires expectedHash from fs_read and an explicitly writable mount.",
      parameters: Type.Object({ path: Type.String(), content: Type.String(), expectedHash: Type.Optional(Type.String()) }),
      async execute(_id, params) {
        const out = await toolContext.fsMemoryMutation(()=>api.fsWrite({
          path: toolContext.scopedFsPath(params.path, { write: true }),
          content: params.content,
          expected_hash: params.expectedHash,
          check_cas: params.expectedHash !== undefined,
          actor: `agent:${toolContext.parentAgentId || "worker"}`,
        }));
        return { content: [{ type: "text", text: JSON.stringify(out) }], details: out };
      },
    },

    {
      name: "fs_edit",
      label: "FS edit",
      description: "Exact string replace in a virtual file",
      parameters: Type.Object({
        path: Type.String(),
        old: Type.String(),
        new: Type.String(),
        replace_all: Type.Optional(Type.Boolean()),
        expectedHash: Type.Optional(Type.String()),
      }),
      async execute(_id, params) {
        const out = await toolContext.fsMemoryMutation(()=>api.fsEdit({
          path: toolContext.scopedFsPath(params.path, { write: true }),
          old: params.old,
          new: params.new,
          replace_all: !!params.replace_all,
          expected_hash: params.expectedHash,
          check_cas: params.expectedHash !== undefined,
          actor: `agent:${toolContext.parentAgentId || "worker"}`,
        }));
        return { content: [{ type: "text", text: JSON.stringify(out) }], details: out };
      },
    },

    {
      name: "fs_grep",
      label: "FS grep",
      description: "Regex search across virtual filesystem",
      parameters: Type.Object({
        pattern: Type.String(),
        path: Type.Optional(Type.String()),
        glob: Type.Optional(Type.String()),
      }),
      async execute(_id, params) {
        const out = await api.fsGrep({
          pattern: params.pattern,
          path: toolContext.scopedFsPath(params.path, { directory: true, search: true }),
          ...toolContext.fsScope,
          glob: params.glob,
        });
        return { content: [{ type: "text", text: JSON.stringify(out) }], details: out };
      },
    },

    {
      name: "fs_find",
      label: "FS find",
      description: "Find files by glob in virtual filesystem",
      parameters: Type.Object({
        path: Type.Optional(Type.String()),
        glob: Type.Optional(Type.String()),
      }),
      async execute(_id, params) {
        const out = await api.fsFind({
          path: toolContext.scopedFsPath(params.path, { directory: true, search: true }),
          ...toolContext.fsScope,
          glob: params.glob || "**/*",
        });
        return { content: [{ type: "text", text: JSON.stringify(out) }], details: out };
      },
    }
  ];
}
