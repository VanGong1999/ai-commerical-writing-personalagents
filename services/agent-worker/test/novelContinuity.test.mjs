import test from "node:test";
import assert from "node:assert/strict";
import {api} from "../src/apiClient.js";
import {runAgentJob} from "../src/runSession.js";
import {runLifecycleHooks} from "../src/batchLifecycle.js";
import {installApiAcceptance} from "./helpers/apiAcceptance.mjs";

const projectId = "book";
const agentId = "prose.novel_body";
const previous = {id:"ch99", version:4, type:"manuscript", status:"adopted", projectId,
  bodyJson:{chapter_no:99, summary:"守桥人已离开", openHooks:["铜钥匙的主人"],
    characterStates:[{name:"阿言",location:"东门",emotion:"警惕"}]},
  bodyMarkdown:"河岸".repeat(3000)+"🌧停在旧桥北岸。"};

function setup(t, rows) {
  installApiAcceptance(t);
  for (const [name,method] of Object.entries(api)) {
    if (name !== "getAcceptanceEnvironment" && typeof method === "function") t.mock.method(api,name,async()=>[]);
  }
  api.getProject.mock.mockImplementation(async()=>({id:projectId,format:"male_long",progress:{}}));
  api.getRunReplay.mock.mockImplementation(async()=>({steps:[]}));
  api.getMemoryFile.mock.mockImplementation(async path=>{
    if (path.endsWith("characters.md")) return {content:"守桥人"};
    if (path.endsWith("ch-099.md")) return {content:"作废的结局"};
    throw Object.assign(new Error("404 missing"), {status:404});
  });
  api.listArtifacts.mock.mockImplementation(async (_,type)=>type==="manuscript" ? rows : []);
  const packs = [];
  api.putMemoryFile.mock.mockImplementation(async body=>{if (body.path.endsWith("/bible_pack.md")) packs.push(body.content);});
  return packs;
}

test("chapter-only dispatch pins the adopted previous ending in the actual request and pack", async t=>{
  const decoy = { ...previous, bodyMarkdown:"无关结局" };
  const packs = setup(t,[previous, {...decoy,status:"archived"}, {...decoy,projectId:"other"},
    {...decoy,status:"candidate"}, {...decoy,bodyJson:{chapterNo:101}}]);
  let sent;
  api.agentChat.mock.mockImplementation(async ({messages})=>{
    sent=messages;
    throw Object.assign(new Error("captured request"),{retryable:false});
  });
  await assert.rejects(runAgentJob({
    job:{id:"chapter100",projectId,leaseVersion:1,payload:{maxTurns:1}},
    run:{id:"novel-100",agentId,inputJson:{format:"male_long",chapterNo:100}},
    publish() {},
  }), /captured request/);
  for (const text of [packs[0],sent.filter(m=>m.role==="user").map(m=>m.content).join("\n")]) {
    assert.match(text,/🌧停在旧桥北岸/);
    assert.match(text,/守桥人已离开/);
    assert.match(text,/铜钥匙的主人/);
    assert.match(text,/ch99/);
    assert.match(text,/阿言.*东门.*警惕/);
    assert.doesNotMatch(text,/无关结局|作废的结局|首集\/首章|(?:河岸){300}/);
  }
});

test("batch continuation picks its assigned predecessor, never a different adopted branch", async t=>{
  const packs = setup(t,[previous,{...previous,id:"ours",createdByRunId:"prior",status:"candidate",bodyMarkdown:"本批上一章"}]);
  await runLifecycleHooks({projectId,agentId,input:{chapter_no:100,taskGroupId:"g",
    batchBodySlots:[{episodeNo:99,runId:"prior"},{episodeNo:100,runId:"current"}]}});
  assert.match(packs[0],/本批上一章/);
  assert.doesNotMatch(packs[0],/北岸|作废的结局/);
});

test("ambiguous previous chapters require verification instead of picking a draft or old journal", async t=>{
  const packs = setup(t,[previous,{...previous,id:"duplicate"}]);
  await runLifecycleHooks({projectId,agentId,input:{chapterNo:100}});
  assert.match(packs[0],/核对/);
  assert.doesNotMatch(packs[0],/北岸|作废的结局|首集\/首章/);
});

test("chapter lookup uses the project endpoint without requesting an entire book", async t=>{
  let request;
  t.mock.method(globalThis, "fetch", async url=>{
    request = new URL(url);
    return Response.json([]);
  });
  await api.listArtifacts(projectId, "manuscript", {chapterNo:99});
  assert.equal(request.pathname,"/api/v1/projects/book/artifacts");
  assert.equal(request.searchParams.get("chapter_no"),"99");
  assert.equal(request.searchParams.get("type"),"manuscript");
});
