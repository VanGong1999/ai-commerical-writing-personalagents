import test from "node:test";
import assert from "node:assert/strict";
import {compactMessages} from "@xiezuomanju/agent-runtime";
import {maybeCompact} from "../src/contextCompaction.js";
import {providerMessages} from "../src/providerMessages.js";
import {artifactBodyPage} from "../src/writingToolSupport.js";

const goal = {role:"user",content:"继续写长篇，严格区分相关和因果。"};
const direction = {role:"user",content:"【追加指令】删去第三人称，保留反例。"};
const tail = {role:"assistant",content:"continue"};
const cfg = {triggerTokens:0,keepTailTokens:1,handoffAfterCompactions:1};
const article = "论点：只报告相关性。"+"论据🌱".repeat(30000)+"尚待讨论：样本选择偏差。";

function read(id,row) {
  return [
    {role:"assistant", tool_calls:[{id,function:{name:"artifact_list",arguments:'{"full":true}'}}]},
    {role:"tool",tool_call_id:id,content:JSON.stringify({artifacts:[row],returnedCount:1})},
  ];
}

function page(start,version=1,text=article) {
  const {text:bodyMarkdown,coverage} = artifactBodyPage(text,start,800);
  return {id:"paper",version,type:"manuscript",status:"adopted",bodyMarkdown,bodyCoverage:{markdown:coverage}};
}

function noise(n) {
  return Array.from({length:12},(_,i)=>read("r"+n+"-"+i,{id:"other"+i,type:"report",version:1})).flat();
}

test("a long article and chapter plan survive 24 handoffs, failed summaries and JSON restarts", async()=>{
  const state={compactions:0,handoffs:0};
  let messages=[goal,...read("start",page(0)),...read("end",page(article.length-700)),direction,
    ...read("outline",{id:"plan",type:"chapter_outline",version:8,bodyJson:{
      chapterNo:120,title:"暴雨",summary:"沈川仍不知道暗号",storylineRole:"回收铜钥匙"}})];
  for(let round=0;round<24;round++){
    const result=await maybeCompact({
      messages:[...messages,...noise(round),tail],cfg,state,goal:[goal.content,direction.content],
      api:{chat:async()=>{
        if (round%2) throw new Error("offline");
        return {content:"Progress summary omitting the source material entirely."};
      }},
      agentId:"prose.novel_body",projectId:"p",runId:"r",
    });
    assert.equal(result.event.kind,"handoff");
    messages=JSON.parse(JSON.stringify(result.messages));
    const sent=providerMessages(messages).map(m=>m.content).join("\n");
    for (const fact of ["只报告相关性","样本选择偏差","沈川仍不知道暗号","回收铜钥匙",direction.content]) {
      assert.equal(sent.split(fact).length,2,`round ${round}: ${fact}`);
    }
    assert.ok(sent.length < 12000);
    assert.equal(sent.isWellFormed(),true);
  }
});

test("a later article revision retires old quotes without treating a middle page as the ending",()=>{
  const first=compactMessages([goal,...read("first",page(0)),...read("last",page(article.length-700)),...noise(1),tail],cfg);
  const newer="甲".repeat(1200)+"新版反例：漏报"+"乙".repeat(8000);
  const next=compactMessages([...first.messages,...read("new",page(1200,2,newer)),...noise(2),tail],cfg);
  assert.match(next.summary,/新版反例：漏报/);
  assert.doesNotMatch(next.summary,/只报告相关性|样本选择偏差/);
  assert.match(next.summary,/"offset":1200/);
  assert.doesNotMatch(next.summary,/"ending":/);
});

test("failed reads, archived chapters and invalid page lengths cannot supply continuity quotes",()=>{
  const bad={...page(0),bodyMarkdown:"伪造的起笔"};
  const failed=read("failed",page(0));
  failed[1].failedRead=true;
  const history=[goal,...read("bad",bad),...failed,...read("archived",{...page(article.length-700),status:"archived"}),...noise(1),tail];
  const result=compactMessages(history,cfg);
  assert.doesNotMatch(result.summary,/伪造的起笔|只报告相关性|样本选择偏差/);
});

test("a confirmed update clears old manuscript text, including recent observations",()=>{
  const old=compactMessages([goal,...read("old",page(0)),tail],cfg);
  assert.match(old.summary,/只报告相关性/);
  const result=compactMessages([...old.messages,
    {role:"assistant",tool_calls:[{id:"save",function:{name:"artifact_update",arguments:"{}"}}]},
    {role:"tool",tool_call_id:"save",content:JSON.stringify({ok:true,id:"paper",version:2})},tail],cfg);
  assert.doesNotMatch(result.summary,/只报告相关性/);
  assert.match(result.summary,/"version":2/);
});
