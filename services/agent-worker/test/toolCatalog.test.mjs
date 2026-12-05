import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  TOOL_CATALOG,
  CORE_TOOL_NAMES,
  catalogNames,
  getCatalogEntry,
  resolveToolAccess,
  searchCatalog,
  formatCategoryIndexForPrompt,
} from "../src/toolCatalog.js";

const HERE = dirname(fileURLToPath(import.meta.url));

test("每个目录项有 snake_case 名、category、keywords、risk", () => {
  for (const e of TOOL_CATALOG) {
    assert.match(e.name, /^[a-z][a-z0-9_]*$/, `bad name: ${e.name}`);
    assert.ok(e.category, `missing category: ${e.name}`);
    assert.ok(Array.isArray(e.keywords) && e.keywords.length > 0, `keywords: ${e.name}`);
    assert.ok(["read", "write", "meta"].includes(e.risk), `risk: ${e.name}`);
  }
  const names = catalogNames();
  assert.equal(new Set(names).size, names.length, "duplicate catalog names");
});

test("CORE_TOOL_NAMES 覆盖关键交付路径", () => {
  for (const n of [
    "tool_search",
    "skill_read",
    "artifact_create",
    "artifact_list",
    "bible_read",
    "memory_search",
    "gate_run",
    "done_check",
  ]) {
    assert.ok(CORE_TOOL_NAMES.includes(n), n);
  }
});

test("目录覆盖 tools.js 中注册的工具名", () => {
  const src = readFileSync(join(HERE, "../src/tools.js"), "utf8");
  const registered = [
    ...src.matchAll(/^\s*name:\s*"([a-z0-9_]+)"/gm),
  ].map((m) => m[1]);
  const unique = [...new Set(registered)];
  const cat = new Set(catalogNames());
  const missing = unique.filter((n) => !cat.has(n));
  assert.deepEqual(missing, [], `catalog missing: ${missing.join(", ")}`);
});

test("写类不在 allowlist 时不可搜", () => {
  const { searchable, callable } = resolveToolAccess({
    allowlist: ["scan_length"],
    securityMode: "safe",
  });
  assert.ok(searchable.has("scan_length"));
  assert.ok(searchable.has("gate_run")); // core
  assert.ok(searchable.has("want_how_concretize")); // read deferred
  assert.equal(searchable.has("bible_write"), false);
  assert.equal(callable.has("bible_write"), false);
  assert.ok(getCatalogEntry("artifact.create")?.name === "artifact_create" || getCatalogEntry("artifact_create"));
});

test("中文关键词能搜到工具", () => {
  const hits = searchCatalog("20节拍");
  assert.ok(hits.some((h) => h.name === "beat20_scaffold"), JSON.stringify(hits));
  const hits2 = searchCatalog("去AI味");
  assert.ok(hits2.some((h) => h.name === "scan_banned_phrases"));
});

test("类别索引非空", () => {
  const text = formatCategoryIndexForPrompt();
  assert.match(text, /结构/);
  assert.match(text, /tool_search/);
});

test("lesson_note 对所有 Agent 可搜可调（仅写自己的私有经验）", () => {
  const { searchable, callable } = resolveToolAccess({ allowlist: [], securityMode: "safe" });
  assert.ok(searchable.has("lesson_note"));
  assert.ok(callable.has("lesson_note"));
  assert.equal(callable.has("bible_write"), false);
});

test("中文正文阅读意图召回实际读取工具并说明分页契约", () => {
  const { searchable } = resolveToolAccess({ allowlist: [], securityMode: "safe" });
  for (const query of ["读取正文", "读取已保存的稿件正文", "请精读正文"]) {
    const hits = searchCatalog(query, { searchable });
    assert.equal(hits[0]?.name, "artifact_list", JSON.stringify({ query, hits }));
    assert.equal(hits[0].risk, "read");
    assert.match(hits[0].description, /artifactId/);
    assert.match(hits[0].description, /full: true/);
    assert.match(hits[0].description, /bodyOffset/);
    assert.match(hits[0].description, /版本/);
  }
});

test('persistent helpers require explicit write permission and unknown calls are uncertain',async()=>{
 const {sideEffectOfTool}=await import('../src/toolCatalog.js');
 const access=resolveToolAccess({allowlist:[],securityMode:'safe'});
 for(const name of ['checklist_open','exchange_chain_step','payoff_ledger']) {
  assert.equal(getCatalogEntry(name).risk,'write',name);
  assert.equal(access.callable.has(name),false,name);
 }
 assert.equal(sideEffectOfTool('exchange_chain_step',{}),'artifact_write');
 assert.notEqual(sideEffectOfTool('unknown_tool_xyz'),'none');
});

test('separate ledger read capability never accepts updates and does not change persisted content',async t=>{
 const {api}=await import('../src/apiClient.js');
 const {createWritingTools}=await import('../src/tools.js');
 const content=JSON.stringify({schemaVersion:'foreshadow-ledger/1',entries:[{id:'F1',text:'丢失的钥匙',status:'open',dueEp:2}]});
 t.mock.method(api,'getLedgerPage',async path=>({path,contentHash:'v1',entries:[{id:'F1',text:'丢失的钥匙'}],overdueCount:1}));
 t.mock.method(api,'putMemoryFile',async()=>assert.fail('read capability attempted a write'));
 const tools=createWritingTools({projectId:'p',runId:'r',securityMode:'readonly',allowlist:['payoff_ledger_read'],publish(){}});
 const read=tools._allGated.find(x=>x.name==='payoff_ledger_read');
 const output=await read.execute('read',{action:'audit',currentEp:5});
 assert.equal(JSON.parse(output.content[0].text).action,'audit');
 const invalid=await read.execute('write',{action:'plant',hookText:'禁止写入'});
 assert.ok(invalid.isError || JSON.parse(invalid.content[0].text).isError);
 assert.equal(api.putMemoryFile.mock.callCount(),0);
});

test('formatters have no persistence effects while legacy generic dispatch remains uncertain',async()=>{
 const {sideEffectOfTool}=await import('../src/toolCatalog.js');
 for (const name of ['table_write','export_doc','usage_log']) assert.equal(sideEffectOfTool(name,{}),'none',name);
 assert.notEqual(sideEffectOfTool('tool_invoke',{name:'artifact_create',args:{}}),'none');
});

test('prototype property names remain unknown effects, including custom readonly whitelists',async()=>{
 const {declaredToolEffect,gateToolCall}=await import('@xiezuomanju/agent-runtime');
 for(const name of ['constructor','__proto__','toString']) {
  assert.equal(declaredToolEffect(name),'artifact_write');
  assert.equal(gateToolCall(name,{}, {mode:'readonly',readonlyAllow:[name]}).decision,'deny');
 }
});

test('empty permitted search results do not promise newly loaded tools',async()=>{
 const {createWritingTools}=await import('../src/tools.js');
 const {getAgent}=await import('@xiezuomanju/agent-runtime');
 const tools=createWritingTools({projectId:'p',runId:'r',parentAgentId:'orch.writing',allowlist:getAgent('orch.writing').tools,publish(){}});
 const response=JSON.parse((await tools.find(t=>t.name==='tool_search').execute('search',{query:'fs_write'})).content[0].text);
 assert.equal(response.tools.length,0);
 assert.match(response.hint,/没有.*可调用工具/);
});

test('prompt tool index lists only capabilities searchable by this role',()=>{
 const text=formatCategoryIndexForPrompt(new Set(['artifact_list','payoff_ledger_read']));
 assert.match(text,/artifact_list/);assert.match(text,/payoff_ledger_read/);
 assert.doesNotMatch(text,/artifact_create|checklist_open|exchange_chain_step|memory_write/);
});
