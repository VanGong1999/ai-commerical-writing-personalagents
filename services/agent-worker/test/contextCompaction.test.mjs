import test from 'node:test';
import assert from 'node:assert/strict';
import { maybeCompact } from '../src/contextCompaction.js';

test('handoff preserves newest settled tool group and later steering verbatim', async()=>{
 const messages=[{role:'system',content:'SYS'},{role:'user',content:'GOAL'},...Array.from({length:15},()=>({role:'assistant',content:'x'.repeat(1000)})),{role:'assistant',tool_calls:[{id:'last-call',function:{name:'gate_run',arguments:'{}'}}]},{role:'tool',tool_call_id:'last-call',content:'{"ok":true,"id":"gate-stable"}'},{role:'user',content:'【追加指令】保留结尾约束'}];
 const r=await maybeCompact({api:{chat:async()=>({content:'Summary of earlier completed work; continue checking results.'})},messages,cfg:{triggerTokens:1,keepTailTokens:100,handoffAfterCompactions:1},state:{compactions:0,handoffs:0},runId:'r',agentId:'a',projectId:'p',goal:'GOAL'});
 assert.equal(r.event.kind,'handoff');
 assert.ok(r.messages.some(m=>m.tool_call_id==='last-call'));
 assert.ok(r.messages.some(m=>m.tool_calls?.some(c=>c.id==='last-call')));
 assert.equal(r.messages.at(-1).content,'【追加指令】保留结尾约束');
});

test('handoff includes authoritative user instructions exactly once',async()=>{
 const steer='【追加指令】只处理选中段落';
 const messages=[{role:'system',content:'SYS'},{role:'user',content:'GOAL'},...Array.from({length:15},()=>({role:'assistant',content:'x'.repeat(1000)})),{role:'user',content:steer},{role:'assistant',content:'Latest observation'}];
 const r=await maybeCompact({api:{chat:async()=>({content:'Structured earlier work summary with enough detail to proceed.'})},messages,cfg:{triggerTokens:1,keepTailTokens:100,handoffAfterCompactions:1},state:{compactions:0,handoffs:0},runId:'r',agentId:'a',projectId:'p',goal:'GOAL'});
 assert.equal(r.messages.filter(m=>m.content===steer).length,1);
});

test('truncated LLM summaries fall back to deterministic evidence',async()=>{
 const messages=[{role:'system',content:'SYS'},{role:'user',content:'GOAL'},...Array.from({length:15},()=>({role:'assistant',content:'x'.repeat(1000)}))];
 const r=await maybeCompact({api:{chat:async()=>({content:'This is incomplete summary content with enough length to pass the old guard.',finishReason:'length'})},messages,cfg:{triggerTokens:1,keepTailTokens:100},state:{compactions:0,handoffs:0},projectId:'p',agentId:'a',runId:'r'});
 assert.equal(r.event.method,'deterministic');assert.match(r.event.fallbackReason,/summary_incomplete/);
});

test('repeated handoffs retain prior write and child run identities',async()=>{
 let messages=[{role:'system',content:'SYS'},{role:'user',content:'GOAL'},{role:'assistant',tool_calls:[{id:'write',function:{name:'artifact_create',arguments:'{}'}}]},{role:'tool',tool_call_id:'write',content:JSON.stringify({id:'must-survive',runId:'child-run',agentId:'writer',status:'succeeded'})}];
 const state={compactions:0,handoffs:0};
 for(let n=0;n<3;n++){
 messages.push(...Array.from({length:12},()=>({role:'assistant',content:'x'.repeat(1000)})));
 const r=await maybeCompact({api:{chat:async()=>({content:'Current completed work and next actionable gaps summarized.'})},messages,cfg:{triggerTokens:1,keepTailTokens:1,handoffAfterCompactions:1},state,projectId:'p',agentId:'a',runId:'r',goal:'GOAL'});messages=r.messages;
 assert.match(JSON.stringify(messages),/must-survive/);assert.match(JSON.stringify(messages),/child-run/);
 }
});

test('full request budget forces compaction for schema overhead below history trigger',async()=>{
 const {fitRequestContext}=await import('../src/contextCompaction.js');
 const latest={role:'user',content:'当前原文 version=42 hash=abc'};
 const messages=[{role:'system',content:'SYS'},{role:'user',content:'批准指令'},...Array.from({length:15},()=>({role:'assistant',content:'observation '.repeat(100)})),latest];
 let forced=0;
 const result=await fitRequestContext({messages,tools:[{type:'function',function:{name:'read',description:'schema'.repeat(80)}}],budget:{windowTokens:6500,outputTokens:1000,marginTokens:100},compact:async()=>{
  forced++;
  return maybeCompact({messages,cfg:{triggerTokens:0,keepTailTokens:1},state:{compactions:0,handoffs:0},runId:'r',agentId:'a',projectId:'p'});
 }});
 assert.equal(forced,1);assert.ok(result.messages.includes(latest));
 assert.ok(result.messages.some(m=>m.content==='批准指令'));
});

test('full request budget rejects mandatory tools or instructions without truncation',async()=>{
 const {fitRequestContext}=await import('../src/contextCompaction.js');
 const user={role:'user',content:'不可裁剪的原稿'.repeat(100)};
 const messages=[{role:'system',content:'SYS'},user];
 await assert.rejects(()=>fitRequestContext({messages,tools:[],budget:{windowTokens:1500,outputTokens:1000,marginTokens:100},compact:async()=>({messages})}),error=>error.code==='context_budget_exceeded');
 assert.equal(user.content,'不可裁剪的原稿'.repeat(100));
});

test('automatic compaction does not replace history with a larger summary or spend a handoff',async()=>{
  const messages=[{role:'system',content:'rules'}, {role:'user',content:'只读'},
    {role:'assistant',content:'x'.repeat(6800)}, {role:'assistant',content:'current'}];
  const state={compactions:0,handoffs:0};
  const result=await maybeCompact({messages,api:{chat:async()=>({content:'膨胀'.repeat(4000)})},
    state,cfg:{triggerTokens:1400,keepTailTokens:1,handoffAfterCompactions:1}});
  assert.equal(result.event,null);
  assert.equal(result.messages,messages);
  assert.deepEqual(state,{compactions:0,handoffs:0});
});

test('a large pinned task alone cannot keep triggering paid summaries of tiny updates',async()=>{
  let calls=0;
  const messages=[{role:'system',content:'rules'}, {role:'user',content:'完整约束'.repeat(3000)},
    {role:'assistant',content:'已查项目'}, {role:'assistant',content:'current'}];
  const result=await maybeCompact({messages,api:{chat:async()=>{calls++;return {content:'summary'.repeat(9)};}},
    state:{compactions:0,handoffs:0},cfg:{triggerTokens:1400,keepTailTokens:1}});
  assert.equal(calls,0);
  assert.equal(result.messages,messages);
});
