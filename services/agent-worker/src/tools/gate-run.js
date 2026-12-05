/** gate-run tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { checkCourseShell, allPassed, checkChunkPolicy, checkFormatSelected, checkHookPresence, checkLengthBand, checkLengthDecay, normalizeGateName, runGateBattery, evaluateDoneGate } from "@xiezuomanju/agent-runtime";
import { api } from "../apiClient.js";
import { typedRole, roleOutputError } from "../typedRoleOutput.js";
import { validChecklist } from "../humanHandoff.js";
import { readSavedBodyDecay } from "../batchLifecycle.js";
import { checkSavedFinalStoryGraph, extractAbilityRule, savedReviewOutputs, structuredOutputCheck } from '../writingToolSupport.js';

export function createGateRunTools(toolContext) {
  return [

    {
      name: "gate_run",
      label: "Run gate",
      description: [
        toolContext.gateScope ? `Run a gate applicable to the current task: ${[...toolContext.gateScope].join(", ")}.` : "Run a deterministic gate by name.",
        toolContext.gateScope?.has("LengthDecay") && "LengthDecay measures the current run’s saved manuscript. Use payload.artifactId to identify it.",
        toolContext.gateScope?.has("Schema") && "Schema: use payload.artifactId for the saved output.",
        toolContext.gateScope?.has("TitleClarityGate") && "TitleClarityGate: use payload.artifactId; checks saved titles[].text (or title), not the manuscript body.",
        toolContext.pitchRevision && "PitchFourPack 使用 payload.counts 中的 coreHook、character、episodeOutline、manuscript。按本次 sourceIndex 核实有正文的实际来源后填写；projectId、artifactId 不会自动计数。",
        toolContext.finalLogicReview && 'GraphConsistency 需要本项目当前 story_graph 的 payload.artifactId。用 artifact_list({type:"story_graph",full:false}) 查 ID，门禁读取保存的图。',
        toolContext.setup && "FormatSelected uses the bound project. ChunkPolicy checks this job's wholeBook and requestedChars.",
        toolContext.showGenre && "GenreTrim is optional. Use payload.genre or payload.body.genre for the explicitly chosen genre, or payload.artifactId for saved bodyJson.genre. Without a chosen genre, skip this check.",
        toolContext.showGoldFinger && "GoldFingerMinimal: pass payload.artifactId or payload.body.goldFinger (explicit mechanism and limits).",
      ].filter(Boolean).join(" "),
      parameters: Type.Object({
        name: toolContext.gateParameterNames.length ? Type.Union(toolContext.gateParameterNames.map(name => Type.Literal(name))) : Type.String({
          description: "Gate id, e.g. LengthBand | HookPresence | Format | Chunk | Logic",
        }),
        payload: Type.Optional(
          Type.Object(
            {
              ...(!toolContext.setup && !toolContext.genreReview ? {
                text: Type.Optional(Type.String()),
                minChars: Type.Optional(Type.Number()),
                maxChars: Type.Optional(Type.Number()),
                projectId: Type.Optional(Type.String()),
                promptId: Type.Optional(Type.String({description:"PromptLock 已保存的模板 ID"})),
              } : {}),
              ...(!toolContext.genreReview ? {format: Type.Optional(Type.String({description:"FormatSelected 以当前项目保存的格式为准，可省略"}))} : {}),
              ...(toolContext.setup ? {
                wholeBook: Type.Optional(Type.Boolean()),
                requestedChars: Type.Optional(Type.Number()),
              } : {}),
              ...(!toolContext.setup ? {artifactId: Type.Optional(Type.String())} : {}),
              ...(toolContext.pitchRevision ? {counts: Type.Optional(Type.Object({
                coreHook: Type.Integer({minimum:0}), character: Type.Integer({minimum:0}),
                episodeOutline: Type.Integer({minimum:0}), manuscript: Type.Integer({minimum:0}),
              }))} : {}),
              ...(toolContext.showGenre ? {
                genre: Type.Optional(Type.String()),
                blacklist: Type.Optional(Type.Array(Type.String(), {description:"仅供参考的匹配词"})),
              } : {}),
              ...(!toolContext.setup ? {body: Type.Optional(Type.Object({
                ...(toolContext.showGenre ? {genre: Type.Optional(Type.String())} : {}),
                ...(toolContext.showGoldFinger ? {
                  goldFinger: Type.Optional(Type.Union([Type.String(), Type.Record(Type.String(), Type.Any())], {description:"GoldFingerMinimal: explicit mechanism and limits"})),
                  rule: Type.Optional(Type.String()),
                  rules: Type.Optional(Type.String()),
                  ruleFieldCount: Type.Optional(Type.Number()),
                } : {}),
              }, {additionalProperties:true}))} : {}),
              ...(toolContext.showGoldFinger ? {
                goldFinger: Type.Optional(Type.Union([Type.String(), Type.Record(Type.String(), Type.Any())])),
                rules: Type.Optional(Type.String()),
                rule: Type.Optional(Type.String()),
              } : {}),
            },
            { additionalProperties: true },
          ),
        ),
      }),
      async execute(_toolCallId, params) {
        const payload = params.payload || {};
        const name = toolContext.scout ? params.name : normalizeGateName(params.name);
        if (toolContext.gateScope && !toolContext.gateScope.has(name)) {
          return {content:[{type:'text',text:JSON.stringify({ok:false,error:'gate_not_applicable',
            message:`${name} 不适用于当前任务，请只执行：${[...toolContext.gateScope].join(', ')}`,
            allowedGates:[...toolContext.gateScope]})}],details:{ok:false}};
        }
        toolContext.publish({ type: "token", text: `\n[gate] 跑 ${name}…\n` });
        // artifactId → 产物文本解析：模型常只传 artifactId，不传 text。
        // 缺 text 时按 bodyMarkdown（非空）→ bodyJson(summary/beats/梗) 组合。
        let resolvedText = String(payload.text || "");
        let resolvedArtifact;
        const isGoldFinger = name === "GoldFingerMinimal" || name === "GoldFingerMinimalGate";
        const checkSavedGraph = toolContext.finalLogicReview && name === "GraphConsistency";
        if (!toolContext.knowledge && name !== "FormatSelected" && name !== "LengthDecay" && (payload.artifactId || payload.artifact_id)) {
          const aid = payload.artifactId || payload.artifact_id;
          const arts = checkSavedGraph ? await api.listArtifacts(toolContext.projectId, "story_graph") : await api.listArtifacts(toolContext.projectId);
          const a = (arts || []).find((x) => x?.id === aid);
          if (a) {
            resolvedArtifact = a;
            const md = String(a.bodyMarkdown || "").trim();
            if (typeof a.bodyJson?.script_body === "string") {
              resolvedText = a.bodyJson.script_body;
            } else if (md) {
              resolvedText = md;
            } else {
              const bj = a.bodyJson || {};
              const beats = Array.isArray(bj.beats) ? bj.beats.join(" ") : "";
              resolvedText = [
                bj.summary,
                bj.core_hook || bj.coreHook,
                bj.titleHook || bj.title,
                bj.crisis,
                bj.cliffType,
              ]
                .filter(Boolean)
                .concat(beats ? [beats] : [])
                .join(" ");
            }
          }
        }
        let checks = [];
        if (toolContext.knowledge && name === "Schema") {
          checks = [await toolContext.knowledgeSchema(payload.artifactId || payload.artifact_id)];
        }
        else if (name === 'TitleClarityGate' && toolContext.parentAgentId==='topic.logline_title' && !resolvedArtifact) {
          checks = [{id:'title_clarity',name:'片名清晰',result:'fail',message:'请传 payload.artifactId，核验本次已保存的片名候选'}];
        }
        else if (name === 'TitleClarityGate' && resolvedArtifact) {
          const rows = resolvedArtifact.bodyJson?.titles ?? resolvedArtifact.bodyJson?.title_candidates;
          const titles = Array.isArray(rows) && rows.length ? rows.map(row=>typeof row==='string' ? row : row?.text ?? row?.title)
            : [resolvedArtifact.bodyJson?.title || resolvedArtifact.title];
          const verified = titles.map((title,index)=>({index,check:runGateBattery('TitleClarityGate',{title})[0]}));
          const failed = verified.filter(row=>row.check.result!=='pass');
          const own = toolContext.parentAgentId!=='topic.logline_title' || toolContext.ownsCandidate(resolvedArtifact);
          checks = [{id:'title_clarity',name:'片名清晰',result:own && !failed.length ? 'pass':'fail',
            message:!own ? '请核验本次保存的片名产物' : failed.length ? failed.map(row=>`候选 ${row.index+1}：${row.check.message}`).join('；') : `${titles.length} 个已保存片名均可检索`}];
        }
        else if (name === 'Schema' && toolContext.parentAgentId==='topic.logline_title') {
          const body=resolvedArtifact?.bodyJson;
          const valid=toolContext.ownsCandidate(resolvedArtifact) && resolvedArtifact?.type==='logline' &&
            typeof body?.logline==='string' && body.logline.trim() && Array.isArray(body.titles) && body.titles.length &&
            body.titles.every(row=>typeof row==='string' ? row.trim() : typeof (row?.text ?? row?.title)==='string' && (row.text ?? row.title).trim());
          checks=[{id:'schema',name:'结构字段',result:valid?'pass':'fail',message:valid?'已保存的 logline 与片名候选完整':'请传本次 logline 产物 artifactId，保存非空 logline 和 titles[].text'}];
        }
        else if (typedRole(toolContext.parentAgentId) && name === "Schema") {
          const error = toolContext.ownsCandidate(resolvedArtifact)
            ? roleOutputError(toolContext.parentAgentId, resolvedArtifact.type, resolvedArtifact.bodyJson, true)
            : "payload.artifactId 必须指向本次保存的产物";
          checks = [{id:"schema",name,result:error ? "fail" : "pass",message:error || "结构已验证"}];
        }
        else if (toolContext.parentAgentId === "topic.story_shell" && ["Schema", "ShellGate"].includes(name)) {
          const saved = resolvedArtifact?.type === "topic_card" && toolContext.ownsCandidate(resolvedArtifact);
          const course = checkCourseShell(saved ? resolvedArtifact.bodyJson || {} : {}, name === "ShellGate");
          checks = [{...course, id:name === "Schema" ? "schema" : course.id, name}];
        }
        else if (name === "Schema" && Object.hasOwn(savedReviewOutputs, toolContext.parentAgentId)) {
          const saved = resolvedArtifact && toolContext.ownsCandidate(resolvedArtifact) && savedReviewOutputs[toolContext.parentAgentId](resolvedArtifact, toolContext.ctx);
          checks = saved ? runGateBattery("Schema", {body:resolvedArtifact.bodyJson, required:payload.required})
            : [{id:"schema", name, result:"fail", message:"请用 artifactId 指向本次保存、含技能书输出字段的产物"}];
        }
        else if (toolContext.parentAgentId === "kb.report_pipeline" && name === "Schema") {
          checks = [{id:"schema",name,result:(await toolContext.ctx.completionScope.verifiedReports()).length >= 4 ? "pass" : "fail",message:"本次文档至少四类已保存且关联的报告"}];
        }
        else if (toolContext.ctx.critic && name === "Schema") checks = [await toolContext.ctx.critic.check(true)];
        else if (name === "Schema" && toolContext.parentAgentId === "qc.human_qc_duanju") {
          const saved = toolContext.ownsCandidate(resolvedArtifact) && resolvedArtifact.type === "qc_report";
          checks = [{id:"schema", name:"Schema", result:saved && validChecklist(toolContext.parentAgentId, resolvedArtifact.bodyJson) ? "pass" : "fail",
            message:"Schema 需要 payload.artifactId 指向本次已保存的完整人工清单"}];
        }
        else if (name === "FormatSelected") {
          const project = toolContext.projectId ? await api.getProject(toolContext.projectId) : null;
          if (!project || project.id !== toolContext.projectId) {
            throw new Error("FormatSelected 无法读取当前绑定项目");
          }
          const format = payload.format === undefined ? project.format : payload.format;
          const check = checkFormatSelected(format);
          if (check.result === "pass" && format !== project.format) {
            check.result = "fail";
            check.message = `参数格式 ${format} 与当前项目格式 ${project.format || "未设置"} 冲突`;
          }
          checks = [{ ...check, evidence: { source: "bound_project", projectId: toolContext.projectId, format: project.format ?? null } }];
        }
        else if (name === "Schema" && (toolContext.expectedArtifactTypes.has("scene") || toolContext.expectedArtifactTypes.has("select_score"))) {
          const type = toolContext.expectedArtifactTypes.has("scene") ? "scene" : "select_score";
          const saved = resolvedArtifact?.type === type && toolContext.ownsCandidate(resolvedArtifact);
          checks = [structuredOutputCheck(type, saved ? resolvedArtifact.bodyJson : null)];
          if (!saved) checks[0].message = "请在 payload.artifactId 指定本次运行已保存的 " + type;
          if (saved && type === "scene") {
            checks[0].evidence = { source: "saved_scene", artifactId: resolvedArtifact.id, version: resolvedArtifact.version };
          }
        }
        else if (name === "GenreTrim" || name === "GenreTrimGate") {
          checks = runGateBattery(name, {
            genre: payload.genre ?? payload.body?.genre ?? resolvedArtifact?.bodyJson?.genre,
            blacklist: payload.blacklist,
          });
        }
        else if (name === "ChunkPolicy") {
          const check = checkChunkPolicy(payload);
          checks = [toolContext.setup && toolContext.ctx.setupChunk && check.result === "pass" ? checkChunkPolicy(toolContext.ctx.setupChunk) : check];
        }
        else if (name === "HumanConfirm") checks = runGateBattery(name, {acked:false});
        else if (name === "LogicAck") {
          const artifacts = await api.listArtifacts(toolContext.projectId);
          checks = [await toolContext.currentLogicAck(artifacts)];
        }
        else if (name === "PromptLock") {
          checks = [await toolContext.validatePrompt(payload)];
        } else if (name === "LengthBand") {
          checks = [
            checkLengthBand(
              resolvedText,
              Number(payload.min_chars || payload.minChars || 800),
              Number(payload.max_chars || payload.maxChars || 1200),
            ),
          ];
        } else if (checkSavedGraph) {
          checks = [checkSavedFinalStoryGraph(resolvedArtifact, toolContext.projectId, payload)];
        } else if (name === "LengthDecay") {
          const { current, decay } = toolContext.runId ? await readSavedBodyDecay({
            retainedRecovery:toolContext.ctx.retainedRecovery,
            projectId: toolContext.projectId, runId: toolContext.runId, agentId: toolContext.parentAgentId, input: toolContext.ctx.bodyInput, artifactId: payload.artifactId ?? payload.artifact_id,
            ratio: payload.ratio,
          }) : { decay: checkLengthDecay({}) };
          checks = [current ? decay : {
            ...decay,
            message: "未找到可用于本次交付核验的已保存正文。先核对本次运行是否已保存目标候选稿及其资格，并用保存时返回的候选 ID 作为 payload.artifactId。" +
              "只有本次运行从未保存该目标稿时，才用 artifact_create 保存一份完整候选稿（原文合格时可原样保存），按任务要求保留正文类型和元数据（如 episodeNo、sourceManuscript），再使用返回的 ID。" +
              "正确 ID 仍无法核验时，检查重复候选和批次资格。手填字数或正文文本不能代替已保存的交付稿。",
          }];
        } else if (name === "HookPresence" || name === "Ep1Hook") {
          const c = checkHookPresence(resolvedText, payload.hook_flag);
          checks = [
            name === "Ep1Hook"
              ? { ...c, id: "ep1_hook", name: "第一集钩子" }
              : c,
          ];
        } else {
          // Structured gates consume body, not the generic text field.
          let gatePayload = { ...payload, text: resolvedText || payload.text };
          if (!gatePayload.body && (payload.artifactId || payload.artifact_id)) {
            const aid = payload.artifactId || payload.artifact_id;
            const arts = resolvedArtifact ? [resolvedArtifact] : await api.listArtifacts(toolContext.projectId).catch(() => []);
            const a = (arts || []).find((x) => x?.id === aid);
            if (a?.bodyJson && typeof a.bodyJson === "object") gatePayload.body = a.bodyJson;
          }
          if (isGoldFinger) {
            const referenced = Boolean(payload.artifactId || payload.artifact_id);
            const sourceBody = referenced ? resolvedArtifact?.bodyJson : gatePayload.body;
            const body = sourceBody && typeof sourceBody === "object" ? sourceBody : {};
            const rule = extractAbilityRule(body, referenced ? resolvedArtifact?.bodyMarkdown : payload.text,
              referenced ? {} : payload);
            gatePayload.body = { goldFinger: rule, ruleFieldCount: rule ? body.ruleFieldCount : undefined };
          }
          checks = runGateBattery(name, gatePayload);
          const unknown = checks.find(
            (c) => String(c?.message || "").includes("未知或未实现的 Gate"),
          );
          if (unknown) {
            // 未注册的 Gate：直接报错回喂模型，且不写入 gate 证据，
            // 避免幻觉 Gate 的 fail 污染 Done Contract / 造成空转。
            return {
              content: [
                {
                  type: "text",
                  text: JSON.stringify({
                    ok: false,
                    isError: true,
                    error: "unknown_gate",
                    message: `Gate「${name}」未注册。可用 Gate 见 Skill 的 gates 声明；请只运行声明过的 Gate。`,
                  }),
                },
              ],
              details: {},
            };
          }
        }
        toolContext.rememberGateEvidence(checks, name);
        toolContext.publish({ type: "gates", gates: checks });
        const requiredGates = (toolContext.doneContract || [])
          .filter(clause => clause.type === "gate_pass")
          .flatMap(clause => clause.gates);
        const remainingRequiredGates = [];
        const failedRequiredGates = [];
        for (const gate of requiredGates) {
          const status = evaluateDoneGate(gate, toolContext.gateEvidence);
          if (status !== "satisfied") remainingRequiredGates.push(gate);
          if (status === "failed") failedRequiredGates.push(gate);
        }
        if (toolContext.ctx.retainedRecovery) {
          const gate=toolContext.tools.find(t=>t.name==='gate_run');
          if (remainingRequiredGates.length) {
            gate.parameters.properties.name=Type.Union(remainingRequiredGates.map(name=>Type.Literal(name)));
          } else {
            toolContext.ctx._callableSet?.delete('gate_run');toolContext.ctx._searchableSet?.delete('gate_run');
          }
        }
        const repairHint = failedRequiredGates.length
          ? `请按检查结果处理未通过的必需门禁（${failedRequiredGates.join("、")}）。`
          : "";
        const completionHint = remainingRequiredGates.length
          ? `${repairHint}通过剩余必需门禁（${remainingRequiredGates.join("、")}）后调用 done_check 核对完整契约。`
          : "没有剩余必需门禁。请调用 done_check 核对实际产物、工具执行和人工确认条款。";
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ passed: allPassed(checks), checks, remainingRequiredGates, completionHint,
                ...(toolContext.editorialGates.has(name) ? {advisory:true} : {}),
                ...(name === "LengthDecay" && payload.cancelOnFail ? { cancelled: [],
                  cancellationNote: "任务结束后，调度器按已验证的结果处理后续依赖。" } : {}),
              }),
            },
          ],
          details: {},
        };
      },
    }
  ];
}
