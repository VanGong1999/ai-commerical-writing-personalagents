/** done-check tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { countCompletionArtifacts, selectCompletionArtifacts } from "../completionArtifacts.js";
import { evaluateDoneContract } from "@xiezuomanju/agent-runtime";

export function createDoneCheckTools(toolContext) {
  return [

    {
      name: "done_check",
      label: "Evaluate done contract",
      description:
        "Evaluate the registered Done Contract using persisted run-scoped artifacts and actual gate_run evidence. Call with {} after gates. Model-supplied contracts, counts, gate results and approval claims are ignored.",
      parameters: Type.Object({}),
      async execute() {
        // Completion evidence comes from persisted, run-scoped artifacts, never model counts.
        await toolContext.ctx.recheckBibleWrite?.();
        const arts = await toolContext.reportRows();
        if (toolContext.knowledge) await toolContext.recheckKnowledgeSchema(arts);
        if (toolContext.ctx.critic && !(await toolContext.ctx.critic.complete())) {
          delete toolContext.gateEvidence.Schema;
        }
        if (toolContext.gateEvidence.LogicAck) {
          toolContext.rememberGateEvidence([await toolContext.currentLogicAck(arts)], "LogicAck");
        }
        const scoped = toolContext.ctx.completionScope?.verifiedReports ? await toolContext.ctx.completionScope.verifiedReports(arts) : selectCompletionArtifacts(arts || [], toolContext.ctx.completionScope || { runId: toolContext.runId });
        const artifactCounts = countCompletionArtifacts(scoped);
        const ev = evaluateDoneContract(toolContext.doneContract || [], {
          successfulTools: toolContext.successfulTools,
          artifactCounts,
          gateById: toolContext.gateEvidence,
          // No per-checklist human approval endpoint exists; claims cannot create one.
          userAcks: {},
        });
        toolContext.publish?.({ type: "gates", phase: "done_check", gates: ev.checks, ok: ev.ok });
        return {
          content: [
            {
              type: "text",
              text: [
                `## Done 检查结果：${ev.ok ? "✅ 通过，可以结束" : "❌ 未通过，禁止结束"}`,
                ev.ok ? "" : ev.repairHint,
                "## 原始 JSON",
                JSON.stringify(ev),
              ]
                .filter((line) => line !== "")
                .join("\n"),
            },
          ],
          details: { ok: ev.ok },
        };
      },
    }
  ];
}
