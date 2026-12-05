/** jobs tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";

export function createJobsTools(toolContext) {
  return [

    {
      name: "job_enqueue",
      label: "Enqueue job",
      description: toolContext.parentAgentId === "orch.batch_writer" ? "Dispatch this run’s approved outline range. Use type autopilot.batch and an empty payload." : "Enqueue a background job",
      parameters: Type.Object({
        type: Type.String(),
        payload: Type.Optional(Type.Any()),
      }),
      async execute(_toolCallId, params) {
        if (toolContext.parentAgentId === "orch.batch_writer") {
          if (params.type !== "autopilot.batch" || Object.keys(params.payload || {}).length)
            throw new Error('批次范围由本次任务确定，请使用 {"type":"autopilot.batch","payload":{}}');
          const group = await api.dispatchBatch(toolContext.projectId, toolContext.runId);
          if (!group.taskGroupId || !group.episodeNos?.length || group.runIds?.length !== group.episodeNos.length + 1)
            throw new Error("未取得持久化批次收据");
          toolContext.successfulTools.add("job_enqueue");
          toolContext.ctx.completionScope.dispatchReceipt = group;
          return {content:[{type:"text",text:JSON.stringify(group)}],details:group};
        }
        const job = await api.enqueueJob({
          type: params.type,
          payload: { ...(params.payload || {}), projectId: toolContext.projectId },
          project_id: toolContext.projectId,
        });
        return { content: [{ type: "text", text: JSON.stringify(job) }], details: {} };
      },
    },

    {
      name: "job_cancel",
      label: "Cancel job",
      description: "Cancel a background job",
      parameters: Type.Object({
        jobId: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const job = await api.cancelJob(params.jobId);
        return { content: [{ type: "text", text: JSON.stringify(job) }], details: {} };
      },
    }
  ];
}
