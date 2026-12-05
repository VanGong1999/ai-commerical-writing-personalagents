

import { conflictReadEvidence } from './memoryWriteReceipt.js';

import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { marked } from "marked";
import parse5 from "parse5";
import { Type } from "@sinclair/typebox";
import { checkSavedScene, runGateBattery } from "@xiezuomanju/agent-runtime";

import { StoryGraphBodySchema } from "../../../packages/domain/src/story-graph.ts";

import { api } from "./apiClient.js";

import { isActiveCompletionArtifact, selectCompletionArtifacts } from "./completionArtifacts.js";

import { getCatalogEntry } from "./toolCatalog.js";

export const manuscriptRevisionStages = new Map([
  ["prose.qa_correct", "S6_QA"],
  ["prose.length_decay_fix", "S6_QA"],
  ["prose.storyboard", "S7_STORYBOARD"],
  ["prose.dialogue_pressure", "S8_DIALOGUE"],
  ["qc.de_ai", "S9_DE_AI"],
]);

export function activeRunManuscripts(rows, runId) {
  return selectCompletionArtifacts(rows, {runId}).filter(row => row.type === "manuscript");
}

export function checkSavedFinalStoryGraph(artifact, projectId, payload) {
  const id = payload.artifactId || payload.artifact_id;
  const graph = id && artifact?.id === id && artifact.projectId === projectId && artifact.type === "story_graph" &&
    isActiveCompletionArtifact(artifact) && Number.isSafeInteger(artifact.version) && artifact.version > 0
    ? StoryGraphBodySchema.safeParse(artifact.bodyJson) : null;
  if (!graph?.success || graph.data.kind !== "story_graph" || !graph.data.nodes.length) {
    return { id:"graph_consistency", name:"剧情图一致性", result:"inconclusive",
      message:'请用 artifact_list({type:"story_graph",full:false}) 查找本项目当前有效图的 ID，再用 payload.artifactId 运行 GraphConsistency。门禁直接读取已保存的结构化图。' };
  }
  const [check] = runGateBattery("GraphConsistency", {...payload, graph:graph.data, requireNonEmpty:true});
  return {...check, evidence:{source:"saved_story_graph", projectId, artifactId:id, version:artifact.version}};
}

export const biblePackFields = [
  "locked_cast", "gold_finger_limits", "last_summary", "recent_journals",
  "story_graph_slice", "recent_character_states", "open_foreshadows", "forbidden_drifts",
];
export const optionalPackCollections = new Set(["recent_journals","recent_character_states","open_foreshadows","forbidden_drifts"]);

// Accept the skill's YAML fields or named Markdown sections used by the lifecycle pack.
export function incompleteBiblePackFields(content) {
  const sections = new Map();
  let current;
  let fieldIndent = -1;
  for (const line of content.split(/\r?\n/)) {
    const yaml = /^( *)([\w-]+):(?:\s+(.*))?\s*$/.exec(line);
    const heading = /^#{1,6}\s+(.+?)\s*$/.exec(line);
    if (heading || (yaml && (biblePackFields.includes(yaml[2]) || yaml[1].length <= fieldIndent))) {
      const key = heading ? heading[1] : yaml[2];
      current = biblePackFields.includes(key) ? key : undefined;
      fieldIndent = yaml?.[1].length ?? -1;
      if (current) {
        if (sections.has(current)) return [current];
        sections.set(current, [yaml?.[3] ?? ""]);
      }
    } else if (current) sections.get(current).push(line);
  }
  return biblePackFields.filter(field => {
    const value = (sections.get(field) || []).filter(line => !/^\s*(?:#|\x60\x60\x60)/.test(line)).join("\n").trim();
    if (/^(?:\[\s*\]|\{\s*\})$/.test(value)) return !optionalPackCollections.has(field);
    return !/[\p{L}\p{N}]/u.test(value) || /^(?:null|~)$/i.test(value);
  });
}

export function extractAbilityRule(body, markdown, fallback = {}) {
  const renderRule = (value, depth = 0) => {
    if (typeof value === "string") return value.trim();
    if (!value || typeof value !== "object" || depth > 3) return "";
    return Object.entries(value).map(([key, child]) => {
      // Category metadata alone contributes no mechanism, regardless of the author's label.
      if (["type", "category", "类型", "类别"].includes(key.trim().toLowerCase())) return "";
      const rendered = renderRule(child, depth + 1);
      return rendered ? `${key}：${rendered}` : "";
    }).filter(Boolean).join("；");
  };
  const md = String(markdown || "");
  const section = md.match(/(?:^|\n)#{1,6}\s*金手指[^\n]*\n([\s\S]*?)(?=\n#{1,2}\s|$)/)?.[1]
    || md.match(/(?:^|\n)[-* ]*金手指[：:]\s*([^\n]+)/)?.[1];
  const candidates = [body, fallback].flatMap(source =>
    ["goldFinger", "gold_finger", "金手指", "rule", "rules"].map(key => renderRule(source[key]))
  );
  candidates.push(section?.trim() || (fallback.text ? String(fallback.text).trim() : ""));
  // Match a complete label. Extra prose on the same bullet is still saved rule evidence.
  const categoryOnly = /^(?:[-*]\s*)?(?:(?:类型|type|category)\s*[：:]\s*)?(?:系统|先知|天赋|本体)[。.!！]?$/iu;
  const customLabelOnly = /^(?:[-*]\s*)?(?:类型|type|category)\s*[：:]\s*(?!系统|先知|天赋|本体)[\p{L}\p{N}_-]+[。.!！]?$/iu;
  return candidates.find(rule => rule && !categoryOnly.test(rule) && !customLabelOnly.test(rule)) || "";
}

export const textPresent = value => typeof value === "string" && value.trim().length > 0;
export const nonReportElements = new Set(["h1","h2","h3","h4","h5","h6","head","title","th","script","style","template","noscript"]);
export const textBoundaries = new Set(["p","div","br","hr","li","dt","dd","blockquote","pre","td","section","article","header","footer"]);

// Markdown escapes code literals; parsing its HTML decodes character references exactly once.
// Keep inline fragments together so styling a word in the report title does not turn it into body text.
export function genreReportHasBody(markdown, title) {
  if (!textPresent(markdown)) return false;
  const document = parse5.parseFragment(marked.parse(markdown));
  const pieces = [];
  function collect(node) {
    if (nonReportElements.has(node.tagName) || node.attrs?.some(attr => attr.name === "hidden")) return;
    if (node.nodeName === "#text") {
      pieces.push(node.value.replace(/\s+/gu, " "));
      return;
    }
    const block = textBoundaries.has(node.tagName);
    if (block) pieces.push("\n");
    for (const child of node.childNodes || []) collect(child);
    if (block) pieces.push("\n");
  }
  collect(document);
  const normalizedTitle = (title || "").replace(/\s+/gu, " ").trim();
  return pieces.join("").split("\n").some(block => {
    const text = block.replace(/\s+/gu, " ").trim();
    return /[\p{L}\p{N}]/u.test(text) && text !== normalizedTitle;
  });
}

export const savedReviewOutputs = {
  "topic.genre_trim": a => {
    const body = a.bodyJson?.genre_trim ?? a.bodyJson ?? {};
    const title = a.title?.trim();
    const hasReport = value => genreReportHasBody(value, title);
    return hasReport(a.bodyMarkdown) ||
      [body.report, body.summary, body.analysis, body.freshness_note].some(hasReport) ||
      [body.blacklist_hits, body.watchlist_hits, body.rewrite_hints].some(list => Array.isArray(list) && list.some(hasReport));
  },
  "prose.dialogue_voice": a => a.type === "manuscript" &&
    [a.bodyMarkdown, a.bodyJson?.script_body, a.bodyJson?.text].some(textPresent),
  "imitate.wash": a => ["other","qc_report","analysis_report"].includes(a.type) && textPresent(a.bodyMarkdown),
  "scene.comedy": a => a.type === "other" && Array.isArray(a.bodyJson?.comedy_inserts) && a.bodyJson.comedy_inserts.length > 0 &&
    a.bodyJson.comedy_inserts.every(row => textPresent(row?.beat) && textPresent(row?.element)),
  "world.setting_cap": (a, {maxMainSettings}) => a.type === "other" && Array.isArray(a.bodyJson?.settings_found) &&
    (a.bodyJson.settings_found.length > 0 || textPresent(a.bodyJson.verdict)) &&
    a.bodyJson.settings_found.every(row => textPresent(row?.name) && typeof row.is_main === "boolean") &&
    (maxMainSettings === undefined || (Number.isSafeInteger(maxMainSettings) && maxMainSettings >= 0 &&
      a.bodyJson.settings_found.filter(row => row.is_main).length <= maxMainSettings)),
  "struct.bridge8": (a, {requireTropeTag}) => {
    const plan = a.bodyJson?.trope_plan;
    const categories = ["打脸","碾压","运气","地位","集体","因果","极限","哲思"];
    if (a.type !== "other" || !Array.isArray(plan?.secondary) ||
        !plan.secondary.every(tag => categories.includes(tag))) return false;
    return (categories.includes(plan.primary) && textPresent(plan.visual_beat) ||
      requireTropeTag !== true && (plan.primary == null || plan.primary === "") &&
      plan.secondary.length === 0 && textPresent(plan.no_fit_reason));
  },
  "topic.world_setting": a => ["setting","world","world_setting","other"].includes(a.type) &&
    Boolean(extractAbilityRule(a.bodyJson || {}, a.bodyMarkdown)),
};
export function structuredOutputCheck(type, body) {
  if (type === "scene") return checkSavedScene(body);
  const score = body?.select_score ?? body;
  const valid = ["data", "genre", "structure", "characters"].every(key => {
    const value = score?.[key]?.score;
    return Number.isInteger(value) && value >= 1 && value <= 5;
  }) && ["go", "hold", "no-go"].includes(score?.decision);
  return {id:"select_score", name:"选书四指标", result:valid ? "pass" : "fail",
    message:"bodyJson 需要 data、genre、structure、characters 四项各含整数 score 1–5，以及 decision 为 go/hold/no-go"};
}

/** 纯读工具：可在同一轮内并发执行（无副作用/无动态加载/无 CAS 写）。 */
export const PARALLEL_READ_TOOLS = new Set([
  "bible_read",
  "memory_get",
  "memory_search",
  "memory_grep",
  "kb_read",
  "kb_search",
  "artifact_list",
  "skill_list",
  "skill_read",
  "project_get",
]);

export const HERE = dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = join(HERE, "..", "..", "..");
export const KB_INDEX = join(REPO_ROOT, "knowledge", "00-meta", "search-index.json");

export function loadKbIndex() {
  if (!existsSync(KB_INDEX)) return [];
  try {
    const raw = JSON.parse(readFileSync(KB_INDEX, "utf8"));
    if (Array.isArray(raw)) return raw;
    // search-index.json 主字段为 articles；兼容旧 items/entries
    return raw.articles || raw.items || raw.entries || [];
  } catch {
    return [];
  }
}

export function searchKnowledgeLocal(query, { category, limit = 8 } = {}) {
  const q = String(query || "")
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  if (!q.length) return [];
  let rows = loadKbIndex();
  if (category) rows = rows.filter((r) => String(r.category || "").includes(category));
  const scored = rows
    .map((r) => {
      const hay = [r.title, r.summary, ...(r.tags || []), r.path]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      let score = 0;
      for (const term of q) {
        if (hay.includes(term)) score += term.length > 1 ? 2 : 1;
        if (String(r.title || "")
          .toLowerCase()
          .includes(term))
          score += 3;
      }
      return { ...r, score };
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);
  return scored;
}

export function isMemoryFileMissing(error) {
  const status = error?.status ?? error?.statusCode ?? error?.response?.status;
  return status === 404 || (status == null && /^404(?:\s|$)/.test(String(error?.message || "")));
}

/** CAS never retries stale content against another writer's newer hash. */
export async function casPutMemory({
  path,
  content,
  projectId,
  expectedHash,
  actor = "agent:worker",
  isHypothesis = false,
  changeSummary,
  sourceRunId,
  readScope,
}) {
  if (String(expectedHash ?? "").trim() === "*") {
    return { ok: false, isError: true, error: "memory_hash_required", path,
      message: "禁止 wildcard 通配 hash；必须提供读取版本的精确 expectedHash。", attempts: 0 };
  }
  let hash = expectedHash;
  if (hash === undefined) {
    let current;
    try {
      current = await api.getMemoryPage(path,{...readScope,max_bytes:6000});
    } catch (error) {
      if (!isMemoryFileMissing(error)) throw error;
      hash = null; // Only a confirmed missing file permits create-only CAS.
    }
    if (hash !== null) {
      return {
        ok: false, isError: true, error: "memory_hash_required", path,
        message: "文件已存在：请先读取并基于其内容修改，写入时传入该版本的 expectedHash。禁止自动采用最新 hash 覆盖。",
        currentHash: current?.hash ?? null,
        ...conflictReadEvidence({current_content:current?.content,current_content_hash:current?.contentHash,
          current_total_chars:current?.totalChars,current_content_truncated:current?.readComplete===true ? false : true}),
        attempts: 0,
      };
    }
  }
  try {
    const row = await api.putMemoryFileCas({
      path, content, project_id: projectId, projectId,
      is_hypothesis: !!isHypothesis, expected_hash: hash, check_cas: true,
      actor, change_summary: changeSummary || undefined, source_run_id: sourceRunId,
    });
    return { ok: true, path, hash: row?.hash || null, row, attempts: 1 };
  } catch (error) {
    if (error?.code !== "memory_conflict") throw error;
    const detail = error.detail || {};
    return {
      ok: false, isError: true, error: "memory_conflict", path,
      message: "乐观并发冲突：其他 agent 已更新，旧写入未执行且不会自动重试。请核对当前版本后合并。",
      currentHash: detail.current_hash ?? detail.currentHash ?? null,
      ...conflictReadEvidence(detail),
      actor: detail.actor, attempts: 1,
    };
  }
}

/**
 * 构造 artifact 创建请求体；把 runId 写入 createdByRunId，
 * 供后端 daemon 在 run 成功后按 created_by_run_id == run.id 采纳本步产物。
 */
export function buildArtifactPayload({ runId, type, title, bodyMarkdown, bodyJson, status }) {
  return { type, title, bodyMarkdown, bodyJson, status, createdByRunId: runId };
}

export function artifactReceipt(row, texts) {
  const body = row.bodyJson || {};
  return {
    id: row.id, projectId: row.projectId, type: row.type, title: row.title,
    status: row.status, version: row.version, createdByRunId: row.createdByRunId,
    schemaVersion: row.schemaVersion, parentId: row.parentId, batchId: row.batchId, adoptedAt: row.adoptedAt,
    createdAt: row.createdAt, updatedAt: row.updatedAt,
    bodyChars: (texts?.markdown ?? String(row.bodyMarkdown || "")).length,
    bodyJsonChars: (texts?.json ?? JSON.stringify(row.bodyJson ?? null)).length,
    words: Number(body.wordCount ?? 0) || (texts?.markdown ?? String(row.bodyMarkdown || "")).replace(/\s/g, "").length,
    episodeNo: body.episodeNo ?? body.episode_no ?? body.chapterNo ?? null,
  };
}

// Only a successful persistent mutator can issue this evidence. Read tools and
// idempotent "already exists" observations deliberately return no write marker.
export function artifactWriteResult(row, display = row) {
  const {id, projectId, version} = row;
  return {content: [{type: "text", text: JSON.stringify(display)}],
    details: {}, artifactWrite: {id, projectId, version}};
}

// These two idempotent creation endpoints can return an existing report. Verify
// the immutable initial write before attaching a receipt to such a response.
export async function reportWriteResult(row, display, runId, actor) {
  const response = {content: [{type:"text",text:JSON.stringify(display)}], details:{}};
  if (row.createdByRunId !== runId) return response;
  const history = await api.listArtifactVersions(row.projectId, row.id).catch(() => []);
  const initial = history.find(v => v.artifactId === row.id && v.version === 1 && v.actor === actor);
  return initial ? artifactWriteResult({...row, version:initial.version}, display) : response;
}

export function boundedInteger(value, fallback, maximum, minimum = 0) {
  return Number.isFinite(Number(value)) && value != null
    ? Math.max(minimum, Math.min(maximum, Math.floor(Number(value)))) : fallback;
}

export function artifactBodyPage(text, offset, limit) {
  let start = Math.min(offset, text.length);
  const lowSurrogateAt = index => index < text.length && /[\uDC00-\uDFFF]/.test(text[index]);
  if (start > 0 && lowSurrogateAt(start)) start -= 1;
  let end = Math.min(text.length, start + limit);
  if (end > start && lowSurrogateAt(end)) end -= 1;
  return { text: text.slice(start, end), coverage: {
    offset: start, end, totalChars: text.length, offsetUnit: "UTF-16",
    truncated: start > 0 || end < text.length, hasMore: end < text.length,
    nextOffset: end < text.length ? end : null,
  } };
}

/** Retrieval scope is enforced again even if an older server ignores filters. */
export function readableMemoryPath(path, projectId, agentId, shared = false) {
  if (typeof path !== "string" || /\\|(?:^|\/)\.\.(?:\/|$)|%2e/i.test(path)) return false;
  const prefix = `/memories/projects/${projectId}/`;
  if (!path.startsWith(prefix)) return shared && (path.startsWith("/memories/org/") || path === "/memories/user/preferences.md");
  const relative = path.slice(prefix.length);
  return !relative.startsWith("procedural/") || relative.startsWith(`procedural/${agentId}/`);
}

export const decimalCitationOffset = /^(?:0|[1-9][0-9]{0,15})$/;
export const reportText = Type.String({pattern:"\\S"});
export const knowledgeReportBody = Type.Object({
  verified: Type.String({pattern:"\\S", description:"授权原文能证实的内容"}),
  unknowns: Type.Union([reportText, Type.Array(reportText, {minItems:1})], {
    description:"原文未能证实的事项，写成一段非空文本或逐项列出。",
  }),
  citations: Type.Array(Type.Object({
    refId: Type.Optional(Type.String({minLength:1, description:"引用用户选区时复制该选区的 id。"})),
    docId: Type.String({minLength:1, description:"复制授权文档的 docId（kb_read 返回 doc_id）"}),
    quote: Type.String({pattern:"\\S", description:"从 snippet 或 text 逐字复制，保留空格和标点，最多 2400 个 Unicode 字符。"}),
    offset: Type.Union([
      Type.Integer({minimum:0, maximum:Number.MAX_SAFE_INTEGER}),
      Type.String({pattern:decimalCitationOffset.source}),
    ], {description:"从零起的字符位置，使用非负安全整数或无前导零的十进制整数字符串（最大 9007199254740991）。"
      + "可以直接用命中片段或阅读页返回的 offset。引文若不在该起点，系统仅在授权文档中逐字匹配唯一时定位。多处匹配时复制更长的唯一原文或给出准确位置。"}),
  }), {minItems:1, maxItems:24}),
});

export function getCatalogRisk(name) {
  return getCatalogEntry(name)?.risk || "read";
}

export async function speakAloud(_toolCallId, params) {
  const maxChars = params.maxChars ?? 40;
  if (!Array.isArray(params.lines) || !params.lines.every(line => typeof line === "string") || !Number.isFinite(maxChars) || maxChars < 0) throw new TypeError("Expected lines and a nonnegative maxChars");
  const issues = [];
  for (const [i, line] of (params.lines || []).entries()) {
    const t = String(line || "");
    if (t.length > maxChars) issues.push({ at: i, reason: "过长", len: t.length });
    if ((t.match(/[，,]/g) || []).length >= 4) issues.push({ at: i, reason: "逗号过多" });
  }
  return {
    content: [{ type: "text", text: JSON.stringify({ ok: true, qualityAdvisory: issues.length > 0, maxChars, issues }) }],
    details: {},
  };
}
