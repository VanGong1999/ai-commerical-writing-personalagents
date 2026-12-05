

import { createReadProgressTracker } from './readProgress.js';

import { conflictReadEvidence } from './memoryWriteReceipt.js';
import { createReadPageCache } from './readPageCache.js';
import { createLedgerReadCache } from './ledgerReadCache.js';
import { nativeReadFrames, rawTextSource, verifyNativeReadReferences } from './nativeReadContext.js';

import { ownsRetainedCandidate } from './retainedArtifacts.js';

import { join } from "node:path";

import { resolveFleetMemoryPath } from "./resumeReplay.js";

import { Type } from "@sinclair/typebox";
import { allPassed, getAgent, checkLogicAck, checkPromptLockHash, normalizeGateName, resolveSubagent, gateToolCall, defaultSecurityPolicy, withSecurityGate, agentPrivateMemoryGate, callBudgetGate } from "@xiezuomanju/agent-runtime";

import { api } from "./apiClient.js";

import { selectCompletionArtifacts, assertReusableArtifacts } from "./completionArtifacts.js";

import { CORE_TOOL_NAMES, getCatalogEntry, resolveToolAccess, sideEffectOfTool } from "./toolCatalog.js";
import { buildToolIndex } from "./toolNames.js";
import { PARALLEL_READ_TOOLS, activeRunManuscripts, buildArtifactPayload, checkSavedFinalStoryGraph, decimalCitationOffset, getCatalogRisk, isMemoryFileMissing, manuscriptRevisionStages, readableMemoryPath, textPresent } from './writingToolSupport.js';
export { activeRunManuscripts, checkSavedFinalStoryGraph, PARALLEL_READ_TOOLS, buildArtifactPayload } from './writingToolSupport.js';
import { createArtifactListTools } from './tools/artifact-list.js';
import { createOntologyTools } from './tools/ontology.js';
import { createArtifactCreateTools } from './tools/artifact-create.js';
import { createProjectTools } from './tools/project.js';
import { createGateRunTools } from './tools/gate-run.js';
import { createPromptAndUsageTools } from './tools/prompt-and-usage.js';
import { createKbSearchTools } from './tools/kb-search.js';
import { createTextChecksTools } from './tools/text-checks.js';
import { createArtifactUpdateTools } from './tools/artifact-update.js';
import { createMemoryTools } from './tools/memory.js';
import { createChecklistAndPromptsTools } from './tools/checklist-and-prompts.js';
import { createKbReadTools } from './tools/kb-read.js';
import { createKbWriteReportTools } from './tools/kb-write-report.js';
import { createJobsTools } from './tools/jobs.js';
import { createSceneDesignTools } from './tools/scene-design.js';
import { createArtifactComparisonTools } from './tools/artifact-comparison.js';
import { createStoryLedgerTools } from './tools/story-ledger.js';
import { createEditorialChecksTools } from './tools/editorial-checks.js';
import { createExportAndDecayTools } from './tools/export-and-decay.js';
import { createSkillsTools } from './tools/skills.js';
import { createDiscoveryTools } from './tools/discovery.js';
import { createDoneCheckTools } from './tools/done-check.js';
import { createDelegationTools } from './tools/delegation.js';
import { createFilesystemTools } from './tools/filesystem.js';

export function createWritingTools(ctx) {
  const {
    projectId,
    publish,
    allowlist,
    jobId,
    runId,
    doneContract,
    allowedGateNames,
    securityMode = "safe",
    onGateEvidence,
    depth = 0,
    parentAgentId,
    spawnNested,
    fleetWorkdir,
  } = ctx;
  const memoryOwner = depth > 0 ? runId : parentAgentId;
  const readScope=[projectId,memoryOwner || 'worker'];
  const readProgress=createReadProgressTracker(readScope);
  let pageCache = createReadPageCache();
  let ledgerPageCache = createLedgerReadCache(readScope,128,pageCache);
  const pageScope = {project_id:projectId,agent_id:memoryOwner || 'worker'};
  const pageResult = (page,id,params) => ({content:[{type:'text',text:JSON.stringify(pageCache(page,id,params))}],details:{}});
  const rawPageResult = (page,id,params,{body,path,format}) => {
    const {content:_content,raw:_raw,...metadata}=page;
    const fullVisible={...metadata,...(format?{contentFormat:format}:{}),content:body};
    // Reject before recording range evidence: metadata alone can consume the
    // API's entire budget, leaving no room for the Worker format marker.
    if(Buffer.byteLength(JSON.stringify(fullVisible),'utf8')>8192){
      return {content:[{type:'text',text:JSON.stringify({ok:false,isError:true,error:'read_metadata_exceeds_budget',
        next:'Use the source-specific read tool or shorten source metadata.'})}],details:{},isError:true};
    }
    const source=rawTextSource(readScope,path);
    const normalized=pageCache({...metadata,...(format?{contentFormat:format}:{}),
      sourceId:source,offset:page.charOffset,text:body},id,params);
    const {sourceId:_sourceId,offset:_offset,text,...visible}=normalized;
    if(Object.hasOwn(page,'offset'))visible.offset=page.offset;
    if(typeof text==='string')visible.content=text;
    return {content:[{type:'text',text:JSON.stringify(visible)}],details:{}};
  };
  const readMemoryPage = async (id,params) => {
    const path = resolveFleetMemoryPath(params.path, fleetWorkdir, projectId);
    if (!readableMemoryPath(path,projectId,memoryOwner,true))
      return {content:[{type:'text',text:JSON.stringify({ok:false,isError:true,error:'memory_scope_denied'})}],details:{},isError:true};
    try {
      const page=await api.getMemoryPage(path,{...pageScope,offset:params.offset,limit:params.limit,
        char_offset:params.charOffset,query:params.query,expected_hash:params.expectedHash,max_bytes:8000});
      if(typeof page.content==='string'&&page.offsetUnit==='unicode_codepoint'&&/^[a-f0-9]{64}$/.test(page.contentHash || '')){
        return rawPageResult(page,id,params,{body:page.content,path});
      }
      return pageResult(page,id,params);
    } catch(error) {
      if (!isMemoryFileMissing(error)) throw error;
      return {content:[{type:'text',text:JSON.stringify({ok:false,isError:true,error:'memory_not_found',path,
        next:'用 memory_search / memory_list 确认路径；禁止原样重复读取缺失文件。'})}],details:{},isError:true};
    }
  };
  const readLedgerPage = async (id,params) => {
    const path=`/memories/projects/${projectId}/foreshadow_ledger.json`;
    try {
      const page=await api.getLedgerPage(path,{...pageScope,query:params.query,entry_id:params.entryId,
        entry_index:params.entryIndex,status:params.status,overdue_only:params.overdueOnly,current_ep:params.currentEp,
        entry_offset:params.entryOffset,limit:params.limit,text_offset:params.textOffset,text_limit:params.textLimit,
        expected_hash:params.expectedHash,max_bytes:8000});
      return {content:[{type:'text',text:JSON.stringify(ledgerPageCache({...page,action:params.action || 'load'},id,params))}],details:{}};
    } catch(error) {
      if (!isMemoryFileMissing(error)) throw error;
      return {content:[{type:'text',text:JSON.stringify({ok:false,isError:true,error:'ledger_not_found',path})}],details:{},isError:true};
    }
  };
  const ownsCandidate = row => {
    if (ctx.completionScope?.reuseArtifactIds?.includes(row?.id)) {
      assertReusableArtifacts([row],{projectId,reuseArtifactIds:[row.id],
        reuseArtifactVersions:{[row.id]:ctx.completionScope.reuseArtifactVersions?.[row.id]}});
      return true;
    }
    return row?.createdByRunId===runId || ownsRetainedCandidate(ctx.retainedRecovery,row);
  };
  const gateEvidence = {};
  const successfulTools = new Set();
  const artifactCreates = new Map();
  const withArtifactIdentity = async (key, write) => {
    const previous = artifactCreates.get(key) || Promise.resolve();
    let release;
    const pending = new Promise(resolve => { release = resolve; });
    artifactCreates.set(key, pending);
    await previous;
    try { return await write(); }
    finally { release(); if (artifactCreates.get(key) === pending) artifactCreates.delete(key); }
  };
  const setup = ctx.pipelineMember && parentAgentId === "orch.writing" && /^S0_/.test(ctx.pipelineStageId);
  const genreReview = ctx.pipelineMember && parentAgentId === "topic.genre_trim";
  const proactive = parentAgentId === "colleague.proactive";
  const knowledge = ctx.knowledge;
  const scout = ctx.subagentRole === "scout" && depth > 0;
  const scopedRole = Boolean(scout || knowledge || setup || genreReview || proactive);
  const ownedRevision = knowledge?.canReviseOwnReport === true && knowledge.tools?.includes("artifact_create") && allowlist?.includes("artifact_create") &&
    knowledge.id === parentAgentId && knowledge.runId === runId && knowledge.runProjectId === projectId && Boolean(jobId);
  const {format, pipelineExecutionId, pipelineStageId, episodeNo, manuscript, episode_outline, sourceIndex} = ctx.bodyInput || {};
  const manuscriptRevision = !scopedRole && depth === 0 && runId && ctx.pipelineMember && format === "manju" &&
    textPresent(pipelineExecutionId) && pipelineStageId === ctx.pipelineStageId && manuscriptRevisionStages.get(parentAgentId) === pipelineStageId &&
    typeof pipelineStageId === "string" && Number.isSafeInteger(episodeNo) && episodeNo >= 1 && episodeNo <= 3 &&
    [manuscript, episode_outline].every(ref => textPresent(ref?.id) && Number.isSafeInteger(ref.version) && ref.version > 0) &&
    allowlist?.includes("artifact_create");
  const edition = ref => textPresent(ref?.id) && Number.isSafeInteger(ref.version) && ref.version > 0;
  const editionList = (refs, count) => Array.isArray(refs) && refs.length === count && refs.every(edition);
  const pitchRole = parentAgentId === "deliver.pitch_pack";
  const pitchRevision = pitchRole && !scopedRole && depth === 0 && runId && jobId && ctx.pipelineMember && format === "manju" &&
    textPresent(projectId) && textPresent(pipelineExecutionId) && pipelineStageId === "S11_PITCH" && pipelineStageId === ctx.pipelineStageId &&
    [sourceIndex?.core_hook, sourceIndex?.logline, sourceIndex?.signedReport].every(edition) &&
    editionList(sourceIndex.characters, 1) && editionList(sourceIndex.episode_outline, 10) && editionList(sourceIndex.manuscripts, 3) &&
    allowlist?.includes("artifact_create");
  const activeRunPitch = rows => selectCompletionArtifacts(rows, {runId}).filter(row => row.projectId === projectId && row.type === "other");
  const finalLogicReview = !scopedRole && depth === 0 && runId && ctx.pipelineMember && format === "manju" &&
    parentAgentId === "qc.logic_heuristic" && pipelineStageId === "S10_HUMAN_QC" && pipelineStageId === ctx.pipelineStageId &&
    textPresent(pipelineExecutionId) && ctx.bodyInput.story_graph?.path === `/memories/projects/${projectId}/story_graph.md`;
  const reportRows = () => knowledge
    ? api.knowledgeReports(runId, jobId, knowledge.version)
    : api.listArtifacts(projectId);
  const sharedGateNames = scopedRole ? [] : (ctx.commonGateNames || []);
  async function verifyKnowledgeReport(body, saved = false, revision = false) {
    if (!textPresent(body?.verified)) throw new Error("bodyJson.verified 需要非空文本");
    const items = body.unknowns;
    // Adapt only a new tool call. A persisted report must already have its canonical text and numeric anchors.
    if (!saved && Array.isArray(items) && items.length && items.every(textPresent)) {
      if (Object.hasOwn(body, "unknownItems") && JSON.stringify(body.unknownItems) !== JSON.stringify(items))
        throw new Error("bodyJson.unknownItems 与 unknowns 列表不一致");
      body = {...body, unknowns:items.join("\n"), unknownItems:items};
    }
    if (!textPresent(body.unknowns)) throw new Error(saved ? "已保存的 bodyJson.unknowns 需要非空文本"
      : "bodyJson.unknowns 需要非空文本，或由非空文本组成的非空列表");
    if (!Array.isArray(body.citations) || !body.citations.length || body.citations.length > 24)
      throw new Error("bodyJson.citations 需要 1–24 条授权原文引用");
    const proposed = body.citations.map((cite, index) => {
      const hasOffset = cite && Object.hasOwn(cite, "providedOffset");
      const hasHash = cite && Object.hasOwn(cite, "sourceHash");
      if ((saved || revision) && hasOffset !== hasHash) throw new Error("已保存引文的核验信息不完整");
      const field = (saved || revision) && hasOffset ? "providedOffset" : "offset";
      const supplied = cite?.[field];
      const offset = !saved && field === "offset" && typeof supplied === "string" && decimalCitationOffset.test(supplied)
        ? Number(supplied) : supplied;
      if (!knowledge.documentIds.includes(cite?.docId)) throw new Error(`bodyJson.citations[${index}].docId 必须属于本次授权文档`);
      if (!Number.isSafeInteger(offset) || offset < 0) throw new Error(`bodyJson.citations[${index}].${field} 需要 0 至 9007199254740991 的十进制整数`);
      if (!textPresent(cite.quote) || [...cite.quote].length > 2400)
        throw new Error(`bodyJson.citations[${index}].quote 需要非空的逐字原文，最多 2400 个 Unicode 字符`);
      return {docId:cite.docId, quote:cite.quote, offset, ...(cite.refId != null ? {refId:cite.refId} : {})};
    });
    const {citations} = await api.knowledgeCitations(runId, ctx.jobId, knowledge.version, proposed);
    if (!Array.isArray(citations) || citations.length !== proposed.length) throw new Error("未取得完整引文核验结果");
    const anchored = citations.map((anchor, index) => {
      const original = body.citations[index];
      if ((saved || (revision && Object.hasOwn(original, "sourceHash"))) && (original.offset !== anchor.offset ||
          (Object.hasOwn(original, "sourceHash") && original.sourceHash !== anchor.sourceHash)))
        throw new Error("已保存的证据位置或原文版本发生变化");
      return {...original, ...anchor};
    });
    return {...body, citations:anchored};
  }
  async function knowledgeSchema(artifactId, artifacts, checkedVersion) {
    const check = {id:"schema", name:"Schema", result:"fail", message:"需要本次运行保存的知识报告"};
    try {
      const rows = selectCompletionArtifacts(artifacts ?? await reportRows(), {runId});
      const reports = rows.filter(row => row.type === "qc_report");
      const report = reports[0];
      if (reports.length !== 1 || report.id !== artifactId || report.status !== "candidate" || report.bodyJson?.agentId !== parentAgentId ||
          report.bodyJson?.roleVersion !== knowledge.version || !Number.isInteger(report.version) || report.version < 1)
        return check;
      if (report.versionActor !== `agent:${runId}`)
        return {...check, message:"当前报告版本缺少本次运行的唯一写入凭据，请用 artifact_list 核对候选并向用户说明"};
      if (checkedVersion != null && report.version !== checkedVersion)
        return {...check, message:"知识报告版本发生变化，请重新运行 Schema"};
      await verifyKnowledgeReport(report.bodyJson, true);
      return {...check, result:"pass", message:"已核验本次报告版本及其授权原文",
        evidence:{source:"knowledge_report", artifactId:report.id, version:report.version, versionActor:report.versionActor}};
    } catch (error) {
      return {...check, message:String(error?.message || "知识报告复核失败")};
    }
  }
  async function recheckKnowledgeSchema(artifacts) {
    const prior = gateEvidence.Schema;
    if (prior?.result !== "pass") return;
    const binding = prior.evidence;
    const check = binding?.source === "knowledge_report" && Number.isInteger(binding.version)
      ? await knowledgeSchema(binding.artifactId, artifacts, binding.version)
      : {id:"schema", name:"Schema", result:"fail", message:"知识报告缺少版本核验记录"};
    rememberGateEvidence([check], "Schema");
  }
  const gateScope = scout ? new Set(["FormatSelected", "ChunkPolicy"]) : Array.isArray(allowedGateNames)
    ? new Set([...allowedGateNames, ...sharedGateNames].map(normalizeGateName)) : null;
  const showGoldFinger = !gateScope || gateScope.has("GoldFingerMinimal") || gateScope.has("GoldFingerMinimalGate");
  const showGenre = !gateScope || gateScope.has("GenreTrim") || gateScope.has("GenreTrimGate");
  if (gateScope && showGenre) {
    gateScope.add("GenreTrim");
    gateScope.add("GenreTrimGate");
  }
  const gateParameterNames = [...(gateScope || [])];
  if (!scout && gateScope?.has("FormatSelected")) gateParameterNames.push("Format");
  const contentIndependentGateKeys = new Set();
  const editorialGates = new Set(["HookPresence", "Ep1Hook", "RedlineHard", "Novelization", "DeAIChecklist", "ShowDontTell",
      "VoiceDiversity","VoiceDiversityGate","OutlineNoEvenActs","OOC","SimilarityRisk","ComedyDose","ComedyDoseGate",
      "GenreTrim","GenreTrimGate","GoldFingerMinimal","GoldFingerMinimalGate","SettingCap","SettingCapGate","EightTropeCoverage"]);
  const rememberGateEvidence = (checks, gateName) => {
    const preserveSeverity = editorialGates.has(gateName) || ["GraphConsistency","ShellGate","LengthDecay"].includes(gateName);
    const result = preserveSeverity && checks.length === 1 ? checks[0].result : allPassed(checks) ? "pass" : "fail";
    const rows = gateName ? [...checks, { id: gateName, name: gateName,
      result, message: `实际运行 ${gateName}`,
      ...((gateName === "FormatSelected" || (gateName === "Schema" && ["saved_scene","knowledge_report"].includes(checks[0]?.evidence?.source)))
        ? { evidence: checks[0].evidence } : {}),
    }] : checks;
    for (const check of rows) {
      if (check.id) gateEvidence[check.id] = check;
      if (check.name) gateEvidence[check.name] = check;
      if (["PromptLock", "FormatSelected"].includes(gateName)) {
        if (check.id) contentIndependentGateKeys.add(check.id);
        if (check.name) contentIndependentGateKeys.add(check.name);
      }
    }
    onGateEvidence?.(rows);
  };
  const invalidateContentGates = () => {
    for (const key of Object.keys(gateEvidence)) {
      if (!contentIndependentGateKeys.has(key)) delete gateEvidence[key];
    }
    if (ctx.retainedRecovery) {
      const gate=tools.find(t=>t.name==='gate_run');
      if (gate) gate.parameters.properties.name=gateParameterNames.length ? Type.Union(gateParameterNames.map(name=>Type.Literal(name))) : Type.String();
      ctx._callableSet?.add('gate_run');ctx._searchableSet?.add('gate_run');
    }
  };
  const currentLogicAck = async (artifacts) => {
    const project = await api.getProject(projectId);
    const progress = project.progress || {};
    const versions = progress.logicAckVersions || {};
    return checkLogicAck((progress.logicAck === true || progress.logic_ack === 1) &&
      Object.keys(progress.artifactReviewRequired || {}).length === 0 &&
      artifacts.every(artifact => versions[artifact.id] === artifact.version));
  };
  const promptAuthor = parentAgentId === "prompt.four_part";
  const loadPrompts = async () => {
    const prompts = (await api.listPrompts()) || [];
    if (!promptAuthor) return prompts;
    const {format} = await api.getProject(projectId);
    return prompts.filter(prompt => prompt.format?.includes("*") || prompt.format?.includes(format));
  };
  const validatePrompt = async ({promptId, lockedSystem, lockedHash}) => {
    if (promptId) {
      const canonical = (await loadPrompts()).find(prompt => prompt.id === promptId);
      const system = lockedSystem ?? canonical?.lockedSystem;
      if (typeof system === "string" && typeof canonical?.lockedHash === "string") {
        return checkPromptLockHash(system, canonical.lockedHash);
      }
    } else if (!promptAuthor && typeof lockedSystem === "string" && typeof lockedHash === "string") {
      return checkPromptLockHash(lockedSystem, lockedHash);
    }
    return {id:"prompt_lock_hash", name:"锁定区完整性", result:"fail", message:"请先用 prompt_render 获取有效 promptId"};
  };
  let promptLockBlocked = false;
  // Done Contract 期望的产物类型：注入工具描述 + 创建后软校验（弱模型高发类型写错）
  const expectedArtifactTypes = new Set(
    (doneContract || [])
      .filter((c) => c?.type === "artifact_count" && c?.artifact)
      .map((c) => String(c.artifact)),
  );
  // 策略栈：内置三层 + 不变量闸门（私有记忆边界、写入类调用预算；每个 Instance 一份计数）
  const securityPolicy = {
    ...defaultSecurityPolicy(securityMode, { projectId }),
    agentId: memoryOwner || undefined,
    gates: [
      { id: "memory_cas_exact_version", check: ({toolName, args}) =>
        ["memory_write", "bible_write", "memory_merge", "fs_write", "fs_edit"].includes(toolName) &&
        [args.expectedHash, args.expected_hash].some(hash => typeof hash === "string" && hash.trim() === "*")
          ? {decision: "deny", reason: "禁止 wildcard 通配 hash；请使用读取版本的精确 expectedHash。"} : null },
      { id: "prompt_lock", check: ({toolName}) => promptLockBlocked && getCatalogEntry(toolName)?.risk === "write" ? {decision:"deny",reason:"锁定提示词校验失败，请用 prompt_validate_lock({promptId}) 修复后再写入"} : null },
      ...(memoryOwner ? [agentPrivateMemoryGate(memoryOwner)] : []),
      callBudgetGate({
        lesson_note: Number(process.env.AGENT_MAX_LESSON_NOTES || 5),
        memory_write: Number(process.env.AGENT_MAX_MEMORY_WRITES || 80),
        memory_merge: Number(process.env.AGENT_MAX_MEMORY_WRITES || 80),
      }),
    ],
  };
  // 嵌套子智能体默认禁止再 spawn（depth>=1）；顶层仍可用
  const blockSpawn = depth >= 1;
  const loglineBody = Type.Object({
    titles:Type.Array(Type.Union([Type.String({minLength:2}),Type.Object({text:Type.String({minLength:2}),
      keywords:Type.Optional(Type.Array(Type.String()))})]),{minItems:1,maxItems:10}),
    logline:Type.String({minLength:1}),blurb_short:Type.Optional(Type.String()),
  },{additionalProperties:true});

  const invokeToolParameters = Type.Object({name:Type.String(),args:Type.Optional(Type.Any())});
  const tools = [
    ...createArtifactListTools({ ctx, knowledge, get pageCache() { return pageCache; }, parentAgentId, projectId, readScope, reportRows, runId }),
    ...createOntologyTools({ jobId, parentAgentId, projectId, publish }),
    ...createArtifactCreateTools({ activeRunPitch, ctx, expectedArtifactTypes, genreReview, invalidateContentGates, knowledge, loglineBody, manuscriptRevision, ownedRevision, parentAgentId, pitchRevision, projectId, publish, reportRows, runId, sourceIndex, successfulTools, verifyKnowledgeReport, withArtifactIdentity }),
    ...createProjectTools({ projectId }),
    ...createGateRunTools({ ctx, currentLogicAck, doneContract, editorialGates, expectedArtifactTypes, finalLogicReview, gateEvidence, gateParameterNames, gateScope, genreReview, knowledge, knowledgeSchema, ownsCandidate, parentAgentId, pitchRevision, projectId, publish, rememberGateEvidence, runId, scout, setup, showGenre, showGoldFinger, get tools() { return tools; }, validatePrompt }),
    ...createPromptAndUsageTools({ promptAuthor, get promptLockBlocked() { return promptLockBlocked; }, set promptLockBlocked(value) { promptLockBlocked=value; }, publish, rememberGateEvidence, validatePrompt }),
    ...createKbSearchTools({ ctx, knowledge, runId }),
    ...createTextChecksTools({  }),
    ...createArtifactUpdateTools({ activeRunPitch, ctx, invalidateContentGates, jobId, knowledge, loglineBody, manuscriptRevision, ownedRevision, parentAgentId, pitchRevision, pitchRole, projectId, runId, sourceIndex, verifyKnowledgeReport }),
    ...createMemoryTools({ ctx, fleetWorkdir, invalidateContentGates, memoryOwner, pageScope, parentAgentId, projectId, readMemoryPage, successfulTools }),
    ...createChecklistAndPromptsTools({ loadPrompts, parentAgentId, proactive, projectId, promptAuthor, runId }),
    ...createKbReadTools({ ctx, knowledge, pageResult, runId }),
    ...createKbWriteReportTools({ ctx, parentAgentId, projectId, runId, successfulTools }),
    ...createJobsTools({ ctx, parentAgentId, projectId, runId, successfulTools }),
    ...createSceneDesignTools({  }),
    ...createArtifactComparisonTools({ projectId }),
    ...createStoryLedgerTools({ pageScope, parentAgentId, projectId, readLedgerPage, runId }),
    ...createEditorialChecksTools({  }),
    ...createExportAndDecayTools({  }),
    ...createSkillsTools({ ctx, parentAgentId, projectId }),
    ...createDiscoveryTools({ ctx, invokeToolParameters }),
    ...createDoneCheckTools({ ctx, currentLogicAck, doneContract, gateEvidence, knowledge, publish, recheckKnowledgeSchema, rememberGateEvidence, reportRows, runId, successfulTools }),
    ...createDelegationTools({ ctx, doneContract, publish, securityMode })
  ];

  // Scope is enforced before requests and again by API traversal, including VFS links.
  const fsScope = { project_id: projectId, agent_id: memoryOwner || "worker" };
  function scopedFsPath(value, { directory = false, search = false, write = false } = {}) {
    let path = String(value || "/");
    if ([".", "./"].includes(path)) path = "/";
    if (search && path === "/") path = `/projects/${projectId}`;
    const project = `/projects/${projectId}`;
    const ancestors = ["/", "/projects", "/memories", "/memories/projects", "/memories/user"];
    const safe = !/[\\%]|(?:^|\/)\.{1,2}(?:\/|$)/.test(path);
    const allowed = safe && (
      (directory && ancestors.includes(path)) || path === project || path.startsWith(project + "/") ||
      readableMemoryPath(path, projectId, fsScope.agent_id, true) ||
      (directory && [ `/memories/projects/${projectId}`, `/memories/projects/${projectId}/procedural/${fsScope.agent_id}`, "/memories/org" ].includes(path)) ||
      ["/files", "/kb"].some(root => path === root || path.startsWith(root + "/"))
    );
    if (write && (path.startsWith("/memories/org/") || path === "/memories/user/preferences.md" || path === "/kb" || path.startsWith("/kb/"))) throw new Error("worker scope: 共享目录为只读");
    if (!allowed) throw new Error("worker scope: 路径不属于当前项目/Agent 或明确共享目录");
    return path;
  }
  // 统一虚拟文件系统（经 API /fs）
  const fsMemoryMutation = async operation => {
    try { return await operation(); }
    catch(error) {
      if(error?.code!=='memory_conflict')throw error;
      return {ok:false,isError:true,error:'memory_conflict',currentHash:error.detail?.current_hash ?? null,
        ...conflictReadEvidence(error.detail || {}),attempts:1};
    }
  };
  const fsReadResults = new Map();
  const fsTools = [
    ...createFilesystemTools({ fsMemoryMutation, fsReadResults, fsScope, parentAgentId, rawPageResult, scopedFsPath })
  ];
  tools.push(...fsTools);

  // bash：仅 AGENT_BASH_ENABLED=true 时启用；白名单命令，cwd=/workspace
  if (String(process.env.AGENT_BASH_ENABLED || "").toLowerCase() === "true") {
    tools.push({
      name: "bash",
      label: "Bash (sandboxed)",
      description:
        "Run a whitelisted shell command under /workspace (ls/cat/rg/grep/find/wc/head/tail/sed -n/pandoc/python3/git status|diff).",
      parameters: Type.Object({
        command: Type.String(),
        timeout_s: Type.Optional(Type.Number()),
      }),
      async execute(_id, params) {
        const { runBash } = await import("./bash.js");
        const out = await runBash(params.command, { timeoutS: params.timeout_s || 30 });
        publish?.({ type: "tool_call", tool: "bash", args: { command: params.command } });
        return {
          content: [{ type: "text", text: JSON.stringify(out) }],
          details: out,
        };
      },
    });
  }

  const configuredTools = proactive ? getAgent(parentAgentId).tools : (allowlist || []);
  const agentAllow = configuredTools.map((n) => String(n).replace(/\./g, "_"))
    .filter(name => !(knowledge || pitchRole) || name !== "artifact_update");
  if (knowledge) agentAllow.push("artifact_list");
  if (ownedRevision || manuscriptRevision || pitchRevision) agentAllow.push("artifact_update");
  if (ctx.retainedRecovery) agentAllow.push('artifact_update');
  const { searchable, callable, allow } = resolveToolAccess({
    allowlist: agentAllow,
    securityMode,
  });
  // nested 写权限只取显式 allowlist；core 可见性不能赋予 scout 写权限。
  if (allowlist?.length && (ctx.nestedStrictAllowlist || ["orch.batch_writer","kb.report_pipeline"].includes(parentAgentId))) {
    const strict = new Set(agentAllow);
    for (const n of [...searchable]) {
      if (!strict.has(n) && getCatalogRisk(n) === "write") searchable.delete(n);
    }
    for (const n of [...callable]) {
      if (!strict.has(n) && getCatalogRisk(n) === "write") callable.delete(n);
    }
  }
  if (scopedRole) {
    const scoped = new Set(scout ? resolveSubagent("scout").toolsAllowlist.filter(name => agentAllow.includes(name)) : knowledge ? agentAllow : ["gate_run", "done_check", "skill_read", "tool_search"]);
    if (proactive) for (const name of agentAllow) scoped.add(name);
    if (setup) scoped.add("project_get");
    if (genreReview || ctx.recoveringSetup) scoped.add("artifact_list");
    if (genreReview) scoped.add("artifact_create");
    for (const names of [searchable, callable]) {
      for (const name of names) if (!scoped.has(name)) names.delete(name);
    }
    // Legacy discovery and dispatch use the same scoped index and permissions.
    if (proactive) {
      callable.add("tool_schema_get");
      callable.add("tool_invoke");
    }
  }
  if (ctx.pipelineMember) {
    const forbidden = ["subagent_spawn", "job_cancel", "ontology_action"];
    if (parentAgentId !== "orch.batch_writer") forbidden.push("job_enqueue");
    for (const name of forbidden) {
      searchable.delete(name);
      callable.delete(name);
    }
  }
  if (parentAgentId === 'orch.writing') {
    for (const name of [...callable]) if (getCatalogRisk(name)==='write' && !agentAllow.includes(name)) {
      callable.delete(name);searchable.delete(name);
    }
  }
  if (blockSpawn) {
    searchable.delete("subagent_spawn");
    callable.delete("subagent_spawn");
  }
  if (ctx.retainedRecovery) for (const names of [searchable,callable]) {
    for (const name of [...names]) if (name!=='artifact_update' &&
      (getCatalogRisk(name)==='write' || sideEffectOfTool(name)!=='none')) names.delete(name);
  }
  const catalog = scopedRole ? tools.filter(tool => searchable.has(tool.name)) : tools;
  ctx._allToolsCatalog = catalog;
  ctx._toolIndex = buildToolIndex(catalog);
  ctx._toolNames = catalog.map(tool => tool.name);
  ctx._searchableSet = searchable;
  ctx._callableSet = callable;
  ctx._invokeAllowSet = callable;
  ctx._agentAllowSet = allow;

  // 初始可见：core + agent allowlist（不含 schema_get/invoke；它们仅兼容分发）
  const HIDDEN_META = new Set(["tool_schema_get", "tool_invoke"]);
  const initialVisibleNames = new Set([
    ...CORE_TOOL_NAMES,
    ...agentAllow.filter((n) => callable.has(n)),
  ]);
  if (!blockSpawn && allow.has("subagent_spawn")) initialVisibleNames.add("subagent_spawn");
  // project_get / skill_list 常用只读：若在 callable 中可进初始面（减小空转）
  for (const extra of ["project_get", "skill_list", "memory_get", "fs_ls", "fs_read"]) {
    if (callable.has(extra)) initialVisibleNames.add(extra);
  }

  // 安全门包装：ask → API 审批（限时等待，超时拒绝）
  const askRunId = runId || ctx.run?.id || null;
  const waitForApproval = async (toolName, args, reason) => {
    if (!askRunId) return false;
    const timeoutMs = Number(process.env.AGENT_SECURITY_ASK_TIMEOUT_MS || 90000);
    try {
      const created = await api.createSecurityAsk(askRunId, {
        tool: toolName,
        args: args || {},
        reason: reason || "",
        timeout_s: Math.ceil(timeoutMs / 1000),
      });
      const askId = created?.askId;
      if (!askId) return false;
      const start = Date.now();
      while (Date.now() - start < timeoutMs) {
        await new Promise((r) => setTimeout(r, 2000));
        ctx.signal?.throwIfAborted();
        const st = await api.getSecurityAsk(askRunId, askId).catch(() => null);
        if (!st) continue;
        if (st.status === "approved") return true;
        if (st.status === "denied") return false;
      }
      await api.respondSecurityAsk(askRunId, askId, false, "timeout").catch(() => {});
      return false;
    } catch {
      ctx.signal?.throwIfAborted();
      return false;
    }
  };

  // Approval may arrive long after the native dispatch was admitted. Check
  // outside the approval transport catch before the gate invokes the operation.
  const onAsk = async (...args) => {
    if (!await waitForApproval(...args)) return false;
    await ctx.checkAdmission?.();
    ctx.signal?.throwIfAborted();
    return true;
  };

  // 全量 gated 索引（含 deferred），供自动路由与 tool_invoke 兼容路径
  const allGated = (proactive || scout ? tools.filter(tool => callable.has(tool.name)) : knowledge ? catalog : tools).map((t) => ({
    ...t,
    execute: withSecurityGate(t, securityPolicy, onAsk,ctx.signal),
    _security: { gateToolCall, policy: securityPolicy },
  }));
  ctx._gatedToolIndex = buildToolIndex(allGated);

  const visible = allGated.filter(
    (t) =>
      initialVisibleNames.has(t.name) &&
      callable.has(t.name) &&
      !HIDDEN_META.has(t.name) &&
      !(blockSpawn && t.name === "subagent_spawn"),
  );
  visible._catalogNames = ctx._toolNames;
  visible._pipelineSetup = setup;
  visible._scopedRole = scopedRole;
  visible._allGated = allGated;
  visible._callableSet = callable;
  visible._searchableSet = searchable;
  visible._initialVisibleNames = scopedRole ? visible.map(tool => tool.name) : [...initialVisibleNames];
  visible._ctx = ctx;
  visible._budgetReadScope=[...readScope];
  if (knowledge) visible._recheckKnowledgeSchema = recheckKnowledgeSchema;
  if (parentAgentId === "qc.bible_guard") visible._invalidateBibleWrite = () => {
    invalidateContentGates();
    successfulTools.delete("memory_write");
    successfulTools.delete("done_check");
  };
  visible._gateEvidence = gateEvidence;
  visible._prepareReadContext=messages=>verifyNativeReadReferences(messages,readScope);
  visible._readProofMessages=messages=>new Set(nativeReadFrames(messages,readScope).map(frame=>frame.message));
  visible._observeReadProgress=(name,args,text,id)=>readProgress.observe(name,args,text,id);
  visible._setReadContext=messages=>{
    readProgress.restore(messages);
    pageCache=createReadPageCache();
    ledgerPageCache=createLedgerReadCache(readScope,128,pageCache);
    fsReadResults.clear();
    for(const frame of nativeReadFrames(messages,readScope))
      if(!frame.ambiguous)for(const view of frame.views)for(const page of view.literals)pageCache(page,frame.id,{reread:true});
  };
  visible._successfulTools = successfulTools;
  return visible;
}
