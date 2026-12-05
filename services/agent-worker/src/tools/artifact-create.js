/** artifact-create tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { ArtifactTypeSchema } from "../../../../packages/domain/src/enums.ts";
import { sceneBodyContract, findPlaceholder } from "@xiezuomanju/agent-runtime";
import { Type } from "@sinclair/typebox";
import { roleOutputError } from "../typedRoleOutput.js";
import { isDeepStrictEqual } from "node:util";
import { api } from "../apiClient.js";
import { activeRunManuscripts, artifactReceipt, artifactWriteResult, buildArtifactPayload, knowledgeReportBody, structuredOutputCheck } from '../writingToolSupport.js';

export function createArtifactCreateTools(toolContext) {
  return [

    {
      name: "artifact_create",
      label: "Create artifact",
      description: toolContext.knowledge ? "保存一份基于授权原文的 qc_report 候选。bodyMarkdown 按用户要求撰写，bodyJson 提交已证实内容、未知项和引文。用返回的报告 ID 运行 Schema。"
        : toolContext.genreReview ? "保存本次题材参考报告，传 type、title 和非空 bodyMarkdown。已有报告先用 artifact_list 核对。"
        : toolContext.manuscriptRevision ? "为本集创建一次完整 manuscript 候选，bodyJson 保留 episodeNo 和 sourceManuscript。已有候选时用 artifact_list 核对 ID 和当前版本，再用 artifact_update 修订同一个 ID。不要改标题重复创建。"
        : toolContext.pitchRevision ? "仅创建一份 other 投稿候选，bodyJson.sourceIndex 原样保存。已有本次候选时用 artifact_list 核对 ID 和版本，再用 artifact_update 修订同一份。"
        : `Create a writing artifact candidate（映射类型会自动改走 ontology_action）。本任务要求的产物类型：${[...toolContext.expectedArtifactTypes].join("、") || "以 SKILL 的 artifact_create 字段契约为准"}。合法 type：${ArtifactTypeSchema.options.join("|")}。优先用 ontology_action。${toolContext.expectedArtifactTypes.has("scene") ? sceneBodyContract : ""}`,
      parameters: Type.Object({
        type: toolContext.knowledge ? Type.Literal("qc_report") : Type.String({
          description:
            `Artifact type。本任务期望：${[...toolContext.expectedArtifactTypes].join("、") || "按 SKILL 契约"}。示例：outline|episode_outline|chapter_outline|manuscript|scene|qc_report`,
        }),
        title: Type.String({ description: "Short title" }),
        bodyMarkdown: Type.String({ description: "Markdown body (required)" }),
        bodyJson: toolContext.knowledge ? knowledgeReportBody : toolContext.parentAgentId==='topic.logline_title' ? toolContext.loglineBody : Type.Optional(Type.Any()),
      }),
      async execute(_toolCallId, params) {
        if (toolContext.ctx.retainedRecovery) throw new Error('恢复任务只修订已确认的候选，不能另建产物。');
        // 兼容：模型偶发把 bodyJson 传成 JSON 字符串 → 尝试解析，避免 422 返工。
        const singleManuscript = toolContext.manuscriptRevision && params.type === "manuscript";
        const singlePitch = toolContext.pitchRevision && params.type === "other";
        return toolContext.withArtifactIdentity(toolContext.knowledge ? "knowledge_report" : singleManuscript ? "manuscript" : singlePitch ? "pitch_pack" : `${params.type}:${String(params.title).trim()}`, async () => {
        let bodyJson = params.bodyJson ?? null;
        if (typeof bodyJson === "string" && bodyJson.trim()) {
          try {
            bodyJson = JSON.parse(bodyJson);
          } catch {
            bodyJson = null;
          }
        }
        if (toolContext.knowledge) {
          if (params.type !== "qc_report") throw new Error("知识岗位仅可保存 qc_report");
          const report = await toolContext.verifyKnowledgeReport(bodyJson);
          bodyJson = {...report, agentId:toolContext.parentAgentId, roleVersion:toolContext.knowledge.version};
        }
        const typedError = roleOutputError(toolContext.parentAgentId, params.type, bodyJson);
        if (typedError) return {content:[{type:"text", text:JSON.stringify({ok:false, error:"invalid_business_output", message:typedError, sideEffect:false})}], details:{ok:false}};
        if (toolContext.ctx.batchEpisodeNo && ["scene","manuscript"].includes(params.type)) {
          if (bodyJson?.episodeNo != null && bodyJson.episodeNo !== toolContext.ctx.batchEpisodeNo)
            throw new Error("正文集号与当前子任务不同");
          bodyJson = {...bodyJson, episodeNo:toolContext.ctx.batchEpisodeNo};
        }
        if (["scene", "select_score"].includes(params.type)) {
          const check = structuredOutputCheck(params.type, bodyJson);
          if (check.result !== "pass") throw new Error(check.message);
        }
        // 占位符防御：禁止「[梗概内容]」之类模板空壳入库（弱/本地模型高发）
        const placeholder = findPlaceholder(bodyJson) || findPlaceholder(params.bodyMarkdown);
        if (placeholder) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "placeholder_body",
                  message: `检测到未填写的占位符「${String(placeholder).slice(0, 40)}」。请写入真实内容后重新 artifact_create，不要用模板空壳占位。`,
                  retryable: true,
                }),
              },
            ],
            details: {},
          };
        }
        if (toolContext.expectedArtifactTypes.size && !toolContext.expectedArtifactTypes.has(params.type)) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "wrong_artifact_type",
                  message: `Done Contract 期望类型为 ${[...toolContext.expectedArtifactTypes].join("、")}，拒绝创建「${params.type}」。请改用正确 type 重新 artifact_create（禁止用 other 存档正文）。`,
                  retryable: true,
                }),
              },
            ],
            details: {},
          };
        }
        if (singlePitch && !isDeepStrictEqual(bodyJson?.sourceIndex, toolContext.sourceIndex)) {
          throw new Error("投稿候选的 bodyJson.sourceIndex 必须原样保留本次任务的来源索引。");
        }
        if (toolContext.runId) {
          const rows = await toolContext.reportRows();
          const candidates = singleManuscript ? activeRunManuscripts(rows, toolContext.runId) : singlePitch ? toolContext.activeRunPitch(rows) : [];
          if (candidates.length > 1) {
            return {content:[{type:"text",text:JSON.stringify({ok:false,isError:true,error:"artifact_revision_required",
              message:singlePitch ? "本次运行已有多份有效投稿产物，请主人确认保留哪份并归档其余产物。"
                : "本次运行已有多份有效正文候选，请给主人确认保留哪份并归档其余候选，再修订保留的 ID。"})}],details:{}};
          }
          const existing = singleManuscript || singlePitch ? candidates[0] : rows.find(artifact =>
            artifact.createdByRunId === toolContext.runId && artifact.type === params.type &&
            (toolContext.knowledge || String(artifact.title).trim() === String(params.title).trim()));
          if (existing) {
            const sameTitle = !(toolContext.knowledge || singleManuscript || singlePitch) || existing.title === params.title;
            const editablePitch = singlePitch && existing.status === "candidate" && isDeepStrictEqual(existing.bodyJson?.sourceIndex, toolContext.sourceIndex);
            if (existing.id && sameTitle && (!toolContext.knowledge || existing.status === "candidate") && (!singlePitch || editablePitch) && existing.bodyMarkdown === params.bodyMarkdown && JSON.stringify(existing.bodyJson ?? null) === JSON.stringify(bodyJson)) {
              toolContext.successfulTools.add("artifact_create");
              return {content:[{type:'text',text:JSON.stringify({...artifactReceipt(existing),reused:true})}],details:{}};
            }
            return {content:[{type:'text',text:JSON.stringify({ok:false,isError:true,error:'artifact_revision_required',
              artifactId:existing.id,expectedVersion:existing.version,
              message:toolContext.knowledge ? (toolContext.ownedRevision && existing.status === "candidate" && existing.bodyJson?.agentId === toolContext.parentAgentId && existing.bodyJson?.roleVersion === toolContext.knowledge.version
                ? "本次已保存一份报告。用 artifact_list({full:true}) 核对署名和内容，需要纠正时用 artifact_update 提交该 artifactId 和核对时的 expectedVersion；随后重新运行 Schema。"
                : "用 artifact_list 核对本次报告状态，当前候选无法修订。")
                : toolContext.genreReview
                ? '本次已有同题报告。用 artifact_list 核对原文，合格时用原 artifactId 运行 Schema。仅在实质内容需要纠正时保存一份注明修正内容的报告。'
                : singlePitch && !editablePitch
                ? '本次已有投稿产物，其状态或来源索引需要主人核对。'
                : '同一任务已创建此候选。请用 artifact_update 修改该 artifactId（先读取最新版本），不要换标题重复新建。'})}],details:{}};
          }
        }
        // Clear before sending: an ambiguous response may already have committed.
        toolContext.invalidateContentGates();
        const art = await api.createArtifact(
          toolContext.projectId,
          buildArtifactPayload({
            runId: toolContext.runId,
            type: params.type,
            title: params.title,
            bodyMarkdown: params.bodyMarkdown,
            bodyJson,
            status: "candidate",
          }),
        );
        if (!art?.id) throw new Error("artifact_create 返回缺少持久化 artifact id，不能计为完成");
        toolContext.successfulTools.add("artifact_create");
        toolContext.publish({ type: "artifact", title: params.title, artifactType: params.type });
        return artifactWriteResult(art, artifactReceipt(art));
        });
      },
    }
  ];
}
