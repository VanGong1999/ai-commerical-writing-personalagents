/** story-ledger tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { payoffLedgerAction } from "@xiezuomanju/agent-runtime";
import { createHash } from "node:crypto";
import { artifactWriteResult, buildArtifactPayload, casPutMemory, isMemoryFileMissing } from '../writingToolSupport.js';

export function createStoryLedgerTools(toolContext) {
  return [

    {
      name: "exchange_chain_step",
      label: "Exchange chain step",
      description: "Record next prompt chain step as artifact",
      parameters: Type.Object({
        step: Type.Number(),
        input: Type.String(),
        output: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const art = await api.createArtifact(
          toolContext.projectId,
          buildArtifactPayload({
            runId: toolContext.runId,
            type: "other",
            title: `交换法步骤 ${params.step}`,
            bodyMarkdown: `## 输入\n${params.input}\n\n## 输出\n${params.output}`,
            bodyJson: { step: params.step, input: params.input, output: params.output },
            status: "draft",
          }),
        );
        return artifactWriteResult(art);
      },
    },

    {
      name: "payoff_ledger_read",
      label: "Read payoff ledger page",
      description: "只读分页/搜索已保存伏笔台账，整份响应最多 8192 UTF-8 字节。query 精确定位，entryOffset=nextEntryOffset 翻页；单条长文本用 entryIndex 与 textOffset=nextTextCharOffset 续读。续读带 expectedHash=contentHash 锁定版本。全台账统计独立于本页；overdue 只列本页 ID，overdueCount 是总数；未给 currentEp 时逾期结论可能未知。条目text已读时返回该条目调用引用；部分重叠以textSegments返回条目新增正文码点区间。即使正文复用，本轮状态、currentEp和逾期统计仍是新值。正文压缩后可reread=true。",
      parameters: Type.Object({
        action:Type.Optional(Type.Union([Type.Literal('load'),Type.Literal('audit')])),
        currentEp:Type.Optional(Type.Union([Type.String(),Type.Number()])),
        query:Type.Optional(Type.String({maxLength:256})),entryId:Type.Optional(Type.String({maxLength:256})),
        entryIndex:Type.Optional(Type.Number({minimum:0})),status:Type.Optional(Type.String({maxLength:128})),
        overdueOnly:Type.Optional(Type.Boolean()),entryOffset:Type.Optional(Type.Number({minimum:0})),
        limit:Type.Optional(Type.Number({minimum:1,maximum:40})),textOffset:Type.Optional(Type.Number({minimum:0})),
        textLimit:Type.Optional(Type.Number({minimum:1,maximum:4000})),expectedHash:Type.Optional(Type.String()),
        reread:Type.Optional(Type.Boolean()),
      },{additionalProperties:false}),
      async execute(id,params) {
        const allowed=['action','currentEp','query','entryId','entryIndex','status','overdueOnly','entryOffset','limit','textOffset','textLimit','expectedHash','reread'];
        if(Object.keys(params).some(k=>!allowed.includes(k)) || params.action!==undefined && !['load','audit'].includes(params.action))
          throw new Error('只读台账仅接受 load/audit 及分页搜索参数。');
        return toolContext.readLedgerPage(id,params);
      },
    },

    {
      name: "payoff_ledger",
      label: "Payoff ledger",
      description:
        "更新已保存伏笔台账（需要写权限）：plant 埋点、payoff 回收、replace 替换；只读查询请使用 payoff_ledger_read。兼容旧 load/audit 调用。",
      parameters: Type.Object({
        action: Type.Optional(
          Type.Union([
            Type.Literal("load"),
            Type.Literal("plant"),
            Type.Literal("payoff"),
            Type.Literal("audit"),
            Type.Literal("replace"),
          ]),
        ),
        openHooks: Type.Optional(Type.Array(Type.String())),
        payoffs: Type.Optional(Type.Array(Type.String())),
        entries: Type.Optional(
          Type.Array(
            Type.Object({
              id: Type.String(),
              plantEp: Type.Optional(Type.Union([Type.String(), Type.Number()])),
              dueEp: Type.Optional(Type.Union([Type.String(), Type.Number()])),
              status: Type.Optional(Type.String()),
              text: Type.Optional(Type.String()),
              payoffEp: Type.Optional(Type.Union([Type.String(), Type.Number()])),
            }),
          ),
        ),
        currentEp: Type.Optional(Type.Union([Type.String(), Type.Number()])),
        hookText: Type.Optional(Type.String()),
        hookId: Type.Optional(Type.String()),
        dueEp: Type.Optional(Type.Union([Type.String(), Type.Number()])),
      }),
      async execute(_toolCallId, params) {
        const path = `/memories/projects/${toolContext.projectId}/foreshadow_ledger.json`;
        const action = payoffLedgerAction(params);
        if (!action) throw new Error("Invalid payoff ledger action or entries");
        if (action==='load' || action==='audit') return toolContext.readLedgerPage(_toolCallId,params);
        const num = (v) => Number(String(v ?? "").replace(/\D/g, "")) || 0;
        const cur = num(params.currentEp);

        let ledger = { schemaVersion: "foreshadow-ledger/1", entries: [] };
        let file;
        let missing = false;
        try {
          file = await api.getMemoryFile(path);
        } catch (error) {
          if (!isMemoryFileMissing(error)) throw error;
          missing = true;
        }
        if (!missing) {
          if (file?.path !== path || typeof file.content !== "string")
            throw new Error("Invalid payoff ledger row");
          ledger = JSON.parse(file.content);
          if (!Array.isArray(ledger?.entries) || ledger.entries.some(e => typeof e?.id !== "string"))
            throw new Error("Invalid payoff ledger entries");
        }

        if (action === "replace" && params.entries?.length) {
          ledger.entries = params.entries.map((e) => ({
            id: e.id,
            plantEp: num(e.plantEp) || cur || 1,
            dueEp: num(e.dueEp) || (num(e.plantEp) || cur || 1) + 5,
            text: e.text || "",
            status: e.status || "open",
            payoffEp: e.payoffEp ? num(e.payoffEp) : undefined,
          }));
        } else if (action === "plant" && (params.hookText || params.entries?.[0])) {
          const text = params.hookText || params.entries[0].text || "";
          const id = params.hookId || params.entries?.[0]?.id || `F${ledger.entries.length + 1}`;
          ledger.entries.push({
            id,
            plantEp: cur || num(params.entries?.[0]?.plantEp) || 1,
            dueEp: num(params.dueEp) || num(params.entries?.[0]?.dueEp) || (cur || 1) + 5,
            text,
            status: "open",
          });
        } else if (action === "payoff") {
          const id = params.hookId || "";
          const text = params.hookText || "";
          for (const e of ledger.entries) {
            const hit =
              (id && e.id === id) ||
              (text && (e.text.includes(text) || text.includes(e.text.slice(0, 12))));
            if (hit && e.status === "open") {
              e.status = "paid";
              e.payoffEp = cur || e.payoffEp;
            }
          }
          for (const p of params.payoffs || []) {
            for (const e of ledger.entries) {
              if (e.status === "open" && (e.text.includes(p) || p.includes(e.text.slice(0, 12)))) {
                e.status = "paid";
                e.payoffEp = cur || e.payoffEp;
              }
            }
          }
        }

        let writtenHash;
        if (action !== "load" && action !== "audit") {
          const expectedHash = missing ? null : file.hash;
          if (!missing && expectedHash !== createHash("sha256").update(file.content).digest("hex"))
            throw new Error("Invalid payoff ledger content hash");
          ledger.updatedAt = new Date().toISOString();
          const content = JSON.stringify(ledger, null, 2);
          const out = await casPutMemory({readScope:toolContext.pageScope,
            path, content, projectId: toolContext.projectId, expectedHash, sourceRunId: toolContext.runId,
            actor: `agent:${toolContext.parentAgentId || "worker"}`,
          });
          if (!out.ok) return { content: [{ type: "text", text: JSON.stringify(out) }], details: out };
          if (out.row?.path !== path || out.hash !== createHash("sha256").update(content).digest("hex"))
            throw Object.assign(new Error("Payoff ledger write returned no matching receipt"), { code: "mutation_result_unknown" });
          writtenHash = out.hash;
        }
        const openHooks = params.openHooks || [];
        const payoffs = params.payoffs || [];
        const unpaid = openHooks.filter((h) => !payoffs.some((p) => p.includes(h) || h.includes(p)));
        const openEntries = ledger.entries.filter((e) => (e.status || "open") === "open");
        const overdue = openEntries.filter((e) => cur > 0 && e.dueEp > 0 && cur > e.dueEp);
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                path,
                action,
                open: openHooks.length || openEntries.length,
                paid: ledger.entries.filter((e) => e.status === "paid").length,
                unpaidCount: unpaid.length,
                totalEntries: ledger.entries.length,
                hash: writtenHash,
                next: "写入已确认；使用 payoff_ledger_read 按 query/entryId 分页核对。",
                openEntries: openEntries.length,
                overdueCount: cur > 0 ? overdue.length : (openEntries.length ? null : 0),
                healthy: cur > 0 ? overdue.length === 0 : (openEntries.length ? null : true),
                beforeExtendOk: cur > 0 ? overdue.length === 0 : (openEntries.length ? null : true),
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "stage_lock",
      label: "Stage lock",
      description: "Query or ack project stage lock (can_jump / ack / advance)",
      parameters: Type.Object({
        format: Type.String(),
        currentStageId: Type.String(),
        completed: Type.Optional(Type.Array(Type.String())),
        action: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        try {
          const res = await api.stageLock({
            format: params.format,
            currentStageId: params.currentStageId,
            completed: params.completed || [],
            action: params.action || "can_jump",
          });
          return {
            content: [{ type: "text", text: JSON.stringify(res) }],
            details: {},
          };
        } catch (err) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({ ok: false, error: String(err.message || err) }),
              },
            ],
            details: {},
          };
        }
      },
    },

    {
      name: "table_write",
      label: "Table write",
      description: "Normalize rows into a markdown table (Charlie outline/table helper)",
      parameters: Type.Object({
        headers: Type.Array(Type.String()),
        rows: Type.Array(Type.Array(Type.String())),
      }),
      async execute(_toolCallId, params) {
        const headers = params.headers || [];
        const rows = params.rows || [];
        const line = (cells) => `| ${cells.map((c) => String(c).replace(/\|/g, "\\|")).join(" | ")} |`;
        const sep = `| ${headers.map(() => "---").join(" | ")} |`;
        const md = [line(headers), sep, ...rows.map((r) => line(r))].join("\n");
        return { content: [{ type: "text", text: md }], details: { rows: rows.length } };
      },
    },

    {
      name: "outline_table",
      label: "Outline table",
      description: "Build episode outline markdown table from episode objects",
      parameters: Type.Object({
        episodes: Type.Array(
          Type.Object({
            episodeNo: Type.Optional(Type.Number()),
            title: Type.Optional(Type.String()),
            summary: Type.Optional(Type.String()),
            thrill: Type.Optional(Type.String()),
            hook: Type.Optional(Type.String()),
          }),
        ),
      }),
      async execute(_toolCallId, params) {
        const eps = params.episodes || [];
        const headers = ["集", "标题", "摘要", "爽点", "钩子"];
        const rows = eps.map((e) => [
          String(e.episodeNo ?? ""),
          e.title || "",
          e.summary || "",
          e.thrill || "",
          e.hook || "",
        ]);
        const line = (cells) => `| ${cells.map((c) => String(c).replace(/\|/g, "\\|")).join(" | ")} |`;
        const md = [
          line(headers),
          `| ${headers.map(() => "---").join(" | ")} |`,
          ...rows.map((r) => line(r)),
        ].join("\n");
        return { content: [{ type: "text", text: md }], details: { count: eps.length } };
      },
    }
  ];
}
