/** artifact-update tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { ownsRetainedCandidate, acceptRetainedWrite } from '../retainedArtifacts.js';
import { findPlaceholder } from "@xiezuomanju/agent-runtime";
import { isDeepStrictEqual } from "node:util";
import { roleOutputError } from "../typedRoleOutput.js";
import { activeRunManuscripts, artifactReceipt, artifactWriteResult, knowledgeReportBody, reportText, structuredOutputCheck } from '../writingToolSupport.js';

export function createArtifactUpdateTools(toolContext) {
  return [

    {
      name: "artifact_update",
      label: "Update artifact",
      description: toolContext.knowledge ? "仅修订本次运行自己的候选知识报告。先核对现有内容，以明确的 expectedVersion 修改标题、正文或完整证据，随后重新运行 Schema。"
        : toolContext.ctx.critic ? "按父产物提交所有所选行的 reviews，仅传 artifactId、冻结的 expectedVersion 和 reviews。"
        : toolContext.pitchRevision ? "仅修订本次运行自己的投稿候选。用 artifact_list 核对 ID 和 expectedVersion；如修改 bodyJson，原样保留 sourceIndex。修改后重跑门禁。"
        : "Revise an existing artifact using expectedVersion from its latest read. A stale version is rejected; inspect the artifact before retrying. Re-run content gates after writing.",
      parameters: Type.Object({
        artifactId: Type.String(),
        expectedVersion: Type.Integer({ minimum: 1 }),
        ...(toolContext.knowledge ? {
          title:Type.Optional(reportText), bodyMarkdown:Type.Optional(reportText), bodyJson:Type.Optional(knowledgeReportBody),
        } : toolContext.ctx.critic ? {reviews:Type.Array(Type.Object({
          ref:Type.String(),rank:Type.Integer({minimum:1}),
          marketFit:Type.Integer({minimum:1,maximum:5}),innovation:Type.Integer({minimum:1,maximum:5}),
          motivation:Type.Integer({minimum:1,maximum:5}),opening:Type.Integer({minimum:1,maximum:5}),compliance:Type.Integer({minimum:1,maximum:5}),
          recommendation:Type.Union(["建议采用","可改后再评","淘汰"].map(value=>Type.Literal(value))),reason:Type.String()
        }))} : {
        title: Type.Optional(Type.String()),
        bodyMarkdown: Type.Optional(Type.String()),
        bodyJson: Type.Optional(toolContext.parentAgentId==='topic.logline_title' ? toolContext.loglineBody : Type.Any()),
        ...(!toolContext.pitchRevision ? {status: Type.Optional(Type.String())} : {}),
        }),
      }, toolContext.knowledge ? {additionalProperties:false} : {}),
      async execute(_toolCallId, params) {
        if (toolContext.pitchRole && !toolContext.pitchRevision) throw new Error("当前岗位未绑定可修订的漫剧投稿任务。");
        if (toolContext.ctx.retainedRecovery) {
          const row=(await api.listArtifacts(toolContext.projectId)).find(a=>a.id===params.artifactId);
          if (!ownsRetainedCandidate(toolContext.ctx.retainedRecovery,row) || row.version!==params.expectedVersion || params.status!==undefined)
            throw new Error('409 retained_candidate_version_changed：请重新核对作者确认的候选版本。');
        }
        if (toolContext.knowledge) {
          if (!toolContext.ownedRevision) throw new Error("当前岗位无候选修订权限");
          const {artifactId, expectedVersion, title, bodyMarkdown, bodyJson, ...extra} = params;
          if (!Number.isSafeInteger(expectedVersion) || expectedVersion < 1 || Object.keys(extra).length ||
              [title, bodyMarkdown, bodyJson].every(value => value === undefined))
            throw new Error("用 artifact_list 核对版本，仅提交 expectedVersion 和需修订的报告字段");
          const edits = {title, bodyMarkdown};
          if (bodyJson !== undefined) edits.bodyJson = await toolContext.verifyKnowledgeReport(bodyJson, false, true);
          if (findPlaceholder(edits)) throw new Error("请填写实际修订内容，去除占位符");
          toolContext.invalidateContentGates();
          const art = await api.reviseKnowledgeReport(toolContext.runId, toolContext.jobId, artifactId, {
            roleVersion:toolContext.knowledge.version, leaseVersion:toolContext.ctx.leaseVersion ?? 0, expectedVersion, ...edits,
          });
          return artifactWriteResult(art, artifactReceipt(art));
        }
        if (toolContext.ctx.critic) {
          const art=await toolContext.ctx.critic.write(params);
          return artifactWriteResult(art, artifactReceipt(art));
        }
        if (toolContext.pitchRevision) {
          if (Object.hasOwn(params, "status")) throw new Error("投稿岗位仅可修订候选内容，稿件状态由主人处理。");
          const own = toolContext.activeRunPitch(await api.listArtifacts(toolContext.projectId)).find(row => row.id === params.artifactId);
          if (!own || own.status !== "candidate" || !isDeepStrictEqual(own.bodyJson?.sourceIndex, toolContext.sourceIndex)) {
            throw new Error("只能修订本次运行中来源索引一致的投稿候选。");
          }
          if (own.version !== params.expectedVersion) throw new Error("409 version_conflict：请用 artifact_list 重新核对候选版本。");
          if (Object.hasOwn(params, "bodyJson") && !isDeepStrictEqual(params.bodyJson?.sourceIndex, toolContext.sourceIndex)) {
            throw new Error("修订时必须原样保留本次投稿的 bodyJson.sourceIndex。");
          }
        } else if (toolContext.ctx.pipelineMember) {
          const rows = await api.listArtifacts(toolContext.projectId);
          const own = (toolContext.manuscriptRevision ? activeRunManuscripts(rows, toolContext.runId) : rows).find(a => a.id === params.artifactId);
          if (!own || own.createdByRunId !== toolContext.runId) throw new Error("本次接力只能修改本岗位创建的候选。");
          if (toolContext.manuscriptRevision && params.status !== undefined) throw new Error("本岗位仅修订当前正文候选的标题或内容，稿件状态由主人处理。");
        }
        if (!Number.isInteger(params.expectedVersion) || params.expectedVersion < 1) {
          throw new Error("expectedVersion 必须是从产物读取的正整数版本号");
        }
        if (!toolContext.pitchRevision && Object.hasOwn(params, "bodyJson")) {
          const current = (await api.listArtifacts(toolContext.projectId)).find(a => a.id === params.artifactId);
          if (!current) throw new Error("未找到待修改的产物");
          const typedError = roleOutputError(toolContext.parentAgentId, current.type, params.bodyJson);
          if (typedError) return {content:[{type:"text", text:JSON.stringify({ok:false, error:"invalid_business_output", message:typedError, sideEffect:false})}], details:{ok:false}};
          if (["scene", "select_score"].includes(current.type)) {
            const check = structuredOutputCheck(current.type, params.bodyJson);
            if (check.result !== "pass") throw new Error(check.message);
          }
        }
        toolContext.invalidateContentGates();
        const art = await api.updateArtifact(toolContext.projectId, params.artifactId, {
          expectedVersion: params.expectedVersion,
          title: params.title,
          bodyMarkdown: params.bodyMarkdown,
          bodyJson: params.bodyJson,
          status: params.status,
          ...(toolContext.ctx.retainedRecovery ? {generationRunId:toolContext.runId,generationLeaseVersion:toolContext.ctx.retainedRecovery.controlLeaseVersion} : {}),
        });
        acceptRetainedWrite(toolContext.ctx.retainedRecovery,art,params.expectedVersion);
        return artifactWriteResult(art, artifactReceipt(art));
      },
    }
  ];
}
