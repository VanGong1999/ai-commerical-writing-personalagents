/** kb-write-report tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { findPlaceholder } from "@xiezuomanju/agent-runtime";
import { reportWriteResult } from '../writingToolSupport.js';

export function createKbWriteReportTools(toolContext) {
  return [

    {
      name: "kb_write_report",
      label: "KB write report",
      description: toolContext.parentAgentId === "kb.report_pipeline" ? "保存当前输入文档的独立报告并取得关联项目产物 ID。每个 reportType 单独调用。" : "Trigger or write a dissect report for a KB doc",
      parameters: Type.Object({
        docId: Type.String(),
        reportType: Type.String(),
        body: toolContext.parentAgentId === "kb.report_pipeline" ? Type.Object({title:Type.String(),bodyMarkdown:Type.String()}) : Type.Optional(Type.Any()),
      }),
      async execute(_toolCallId, params) {
        if (toolContext.parentAgentId !== "kb.report_pipeline") {
          const row = await api.writeKbReport(params.docId, params.reportType, params.body);
          return {content:[{type:"text",text:JSON.stringify(row)}],details:{}};
        }
        const scope = toolContext.ctx.completionScope;
        if (!scope?.docId || params.docId !== scope.docId || !params.body?.bodyMarkdown?.trim() || findPlaceholder(params.body.bodyMarkdown)) {
          throw new Error("请指定本次输入的 docId，并提供 body.title 和 body.bodyMarkdown 正文");
        }
        const row = await api.writeKbReport(scope.docId, params.reportType, {...params.body, runId: toolContext.runId, projectId: toolContext.projectId});
        const verified = await scope.verifiedReports();
        const artifact = verified.find(a => a.bodyJson.reportId === row.id);
        if (!artifact) throw new Error("未找到匹配本次运行的已保存报告与项目产物");
        toolContext.successfulTools.add("kb_write_report");
        const delivery = {ok:true,docId:scope.docId,reportId:row.id,reportType:row.reportType,
          artifactId:artifact.id,runId: toolContext.runId,projectId: toolContext.projectId,status:"completed",contentHash:row.bodyJson.contentHash};
        return reportWriteResult(artifact, delivery, toolContext.runId, `agent:${toolContext.parentAgentId}`);
      },
    }
  ];
}
