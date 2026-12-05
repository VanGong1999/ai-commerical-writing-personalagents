import test from 'node:test';
import assert from 'node:assert/strict';
import {promptBudgetLimit,budgetWarning,budgetHandoff,previousBudgetHandoff} from '../src/budgetDelivery.js';
import {persistEvent,runAgentJob} from '../src/runSession.js';
import {installApiAcceptance} from './helpers/apiAcceptance.mjs';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fitRequestContext} from '../src/contextCompaction.js';
import {runStepForEvent} from '../src/runStepLog.js';
import {api} from '../src/apiClient.js';
import {openaiToolLoop} from '../src/runSession.js';
import {getAgent,loadSkill} from '@xiezuomanju/agent-runtime';

test('invalid configured budget cannot silently disable the cap, explicit zero stops immediately',()=>{
 assert.equal(promptBudgetLimit({},'0'),0);
 assert.equal(promptBudgetLimit({},undefined),400000);
 for(const value of ['NaN','Infinity','-1','word'])assert.throws(()=>promptBudgetLimit({},value));
 assert.equal(budgetWarning({used:80,limit:100,turn:0,maxTurns:24}).reason,'prompt_budget');
 assert.equal(budgetWarning({used:0,limit:100,turn:6,maxTurns:8}).reason,'turn_budget');
 assert.equal(budgetWarning({used:0,limit:100,turn:0,maxTurns:24}),null);
});

test('optional platform hint fits the exact admitted request or is omitted without evicting source messages',async()=>{
 const messages=[{role:'system',content:'base'},{role:'user',content:'actual task'}];
 const hint={role:'system',content:'【预算收尾】'+ 'x'.repeat(2000)};
 const fitted=await fitRequestContext({messages,tools:[],budget:{windowTokens:2500,outputTokens:100,marginTokens:100},optionalHint:hint,compact:()=>{throw Error('base fits');}});
 assert.deepEqual(fitted.requestMessages,messages);
 assert.equal(fitted.optionalHintIncluded,false);
 const room=await fitRequestContext({messages,tools:[],budget:{windowTokens:10000,outputTokens:100,marginTokens:100},optionalHint:hint,compact:()=>{throw Error('no compaction');}});
 assert.equal(room.requestMessages[1],hint);
 assert.equal(room.optionalHintIncluded,true);
 assert.deepEqual(messages,[{role:'system',content:'base'},{role:'user',content:'actual task'}]);
});

test('handoff is bounded metadata, not a completion claim or fabricated full-source coverage',()=>{
 const page={path:'/memories/projects/p/bible/a.md',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',charOffset:0,endCharOffset:3,content:'中😀文'};
 const messages=[{role:'assistant',tool_calls:[{id:'read',function:{name:'memory_get',arguments:'{}'}}]},
  {role:'tool',tool_call_id:'read',content:JSON.stringify(page)}];
 const handoff=budgetHandoff({runId:'r',reason:'prompt_budget',phase:'limit_reached',used:101,limit:100,turn:1,maxTurns:2,
  messages,scope:['p','worker'],artifacts:[{id:'a',version:2,type:'logline',bodyMarkdown:'PRIVATE_BODY'}]});
 assert.equal(handoff.complete,false);
 assert.equal(handoff.coverage.scope,'current_visible_literal_ranges');
 assert.equal(handoff.coverage.uncovered,'unknown');
 assert.deepEqual(handoff.coverage.sources[0].ranges,[[0,3]]);
 assert.equal(handoff.coverage.sources[0].toolCallId,'read');
 assert.deepEqual(handoff.artifacts,[{id:'a',version:2,type:'logline'}]);
 assert.equal(JSON.stringify(handoff).includes('PRIVATE_BODY'),false);
 assert.ok(Buffer.byteLength(JSON.stringify(handoff))<=8192);
 const event=runStepForEvent({type:'budget_handoff',payload:handoff},'r','agent');
 assert.equal(event.kind,'budget_handoff');
});

test('failed/duplicated receipts and user-copied bodies cannot establish read coverage',()=>{
 const page=JSON.stringify({path:'/x',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',charOffset:0,endCharOffset:1,content:'中',ok:false});
 const make=messages=>budgetHandoff({messages,scope:['p','worker'],artifacts:[],phase:'limit_reached',reason:'context_budget'}).coverage.sources;
 assert.deepEqual(make([{role:'user',content:page}]),[]);
 assert.deepEqual(make([{role:'assistant',tool_calls:[{id:'x',function:{name:'memory_get',arguments:'{}'}}]},
  {role:'tool',tool_call_id:'x',content:page}]),[]);
 const valid=page.replace(',"ok":false','');
 assert.deepEqual(make([{role:'assistant',tool_calls:[{id:'x',function:{name:'memory_get',arguments:'{}'}}]},
  {role:'tool',tool_call_id:'x',content:valid},{role:'tool',tool_call_id:'x',content:valid}]),[]);
});

test('adjacent read ranges retain their own proving receipt IDs',()=>{
 const messages=[];
 for(let i=0;i<2;i++)messages.push({role:'assistant',tool_calls:[{id:'r'+i,function:{name:'memory_get',arguments:'{}'}}]},
  {role:'tool',tool_call_id:'r'+i,content:JSON.stringify({path:'/x',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',charOffset:i*3,endCharOffset:i*3+3,content:'中😀文'})});
 const rows=budgetHandoff({messages,scope:['p','worker'],artifacts:[]}).coverage.sources;
 assert.deepEqual(rows.map(r=>[r.toolCallId,r.ranges]),[['r0',[[0,3]]],['r1',[[3,6]]]]);
});

test('entire persisted payload including nested identity fields fits the handoff cap',async t=>{
 let actual;
 t.mock.method(api,'appendRunStep',async(_,step)=>{actual=step.payload;});
 const payload=budgetHandoff({runId:'r',artifacts:Array.from({length:32},(_,i)=>({id:String(i)+'中'.repeat(60),version:1,type:'other'})),messages:[],scope:[]});
 await persistEvent({controlRunId:'parent',parentRunId:'parent',append(){}}, {type:'budget_handoff',runId:'child',agentId:'writer',payload:{...payload,event_id:'e'.repeat(200),turn_id:'t'.repeat(200)}});
 assert.ok(Buffer.byteLength(JSON.stringify(actual),'utf8')<=8192);
 assert.equal(actual.child_run_id,'child');
});

test('gateway context rejection retains boundary without changing its recovery semantics',async t=>{
 for(const name of Object.keys(api))if(typeof api[name]==='function')t.mock.method(api,name,async()=>[]);
 const steps=[];api.appendRunStep=async(_,step)=>steps.push(step);
 const error=Object.assign(Error('gateway refused exact request'),{code:'context_budget_exceeded',retryable:false});
 api.agentChat=async()=>{throw error;};
 const agent=getAgent('orch.writing');
 await assert.rejects(openaiToolLoop({agent,skill:loadSkill(agent.skillPath),tools:[],projectId:'p',runId:'r',prompt:'read',publish(){},nested:true,harness:{maxTurns:3,maxRepairRounds:2}}),e=>e===error);
 assert.ok(steps.some(step=>step.kind==='budget_handoff'&&step.payload.reason==='context_budget'));
});

test('last-turn contract repair cannot hide turn exhaustion',async t=>{
 for(const name of Object.keys(api))if(typeof api[name]==='function')t.mock.method(api,name,async()=>[]);
 const steps=[];api.appendRunStep=async(_,step)=>steps.push(step);
 api.agentChat=async()=>({choices:[{finish_reason:'stop',message:{content:'partial'}}]});
 const agent=getAgent('orch.writing');
 const result=await openaiToolLoop({agent,skill:loadSkill(agent.skillPath),tools:[],projectId:'p',runId:'r',prompt:'read',publish(){},nested:true,harness:{maxTurns:1,maxRepairRounds:2,enforceDoneContract:true}});
 assert.equal(result.exitReason,'max_turns');
 assert.ok(steps.some(step=>step.kind==='budget_handoff'&&step.payload.reason==='turn_budget'&&step.payload.phase==='limit_reached'));
});

test('recovery predecessor is this run actual checkpoint, not child or prior unknown recovery',()=>{
 const make=(id,payload)=>({id,kind:'budget_handoff',payload});
 const own=make('own',{runId:'parent'});
 assert.equal(previousBudgetHandoff([own,make('child',{runId:'child',child_run_id:'child'}),make('recovery',{runId:'parent',recoveryBoundary:true})],'parent'),own);
});

test('production recovery preserves exhausted budget before uncertain-write refusal and does not duplicate it',async t=>{
 const oldLimit=process.env.AGENT_MAX_PROMPT_TOKENS,oldRoot=process.env.AGENT_SESSION_ROOT;
 const folder=mkdtempSync(join(tmpdir(),'budget-recovery-'));
 process.env.AGENT_MAX_PROMPT_TOKENS='1';process.env.AGENT_SESSION_ROOT=folder;
 t.after(()=>{for(const [name,value] of [['AGENT_MAX_PROMPT_TOKENS',oldLimit],['AGENT_SESSION_ROOT',oldRoot]])if(value===undefined)delete process.env[name];else process.env[name]=value;rmSync(folder,{recursive:true,force:true});});
 for(const name of Object.keys(api))if(typeof api[name]==='function')t.mock.method(api,name,async()=>[]);
 installApiAcceptance(t);
 const steps=[{id:'usage',seq:1,kind:'usage',actor:'agent:orch.writing',payload:{prompt_tokens:20,event_id:'usage'}},
  {id:'response',seq:2,kind:'model_response',actor:'agent:orch.writing',turnId:'t',payload:{event_id:'response',turn_id:'t',content:null,tool_calls:[{id:'write',type:'function',function:{name:'artifact_update',arguments:'{"artifactId":"a","expectedVersion":1,"title":"pending"}'}}]}}];
 api.getRunReplay=async()=>({run:{id:'r',inputJson:{format:'manju'}},steps:[...steps]});
 api.appendRunStep=async(_,step)=>steps.push({...step,id:'s'+steps.length,seq:steps.length+1});
 const options={job:{id:'j',projectId:'p',leaseVersion:1,payload:{maxTurns:2}},run:{id:'r',agentId:'orch.writing',inputJson:{format:'manju'}},resume:{checkpoint:{turn:1}},publish(){}};
 await assert.rejects(runAgentJob(options),/未确认写操作/);
 assert.equal(steps.filter(s=>s.kind==='budget_handoff').length,1);
 await assert.rejects(runAgentJob(options),/未确认写操作/);
 assert.equal(steps.filter(s=>s.kind==='budget_handoff').length,1);
 assert.equal(api.agentChat.mock.callCount(),0);
});

for(const afterRead of [false,true])test('actual loop persists budget boundary before rejecting '+(afterRead?'after a read':'at restored exhaustion'),async t=>{
 const old=process.env.AGENT_MAX_PROMPT_TOKENS;process.env.AGENT_MAX_PROMPT_TOKENS='10';
 t.after(()=>{if(old===undefined)delete process.env.AGENT_MAX_PROMPT_TOKENS;else process.env.AGENT_MAX_PROMPT_TOKENS=old;});
 for(const name of Object.keys(api))if(typeof api[name]==='function')t.mock.method(api,name,async()=>[]);
 const steps=[],requests=[];
 api.appendRunStep=async(_,step)=>steps.push(step);
 api.agentChat=async body=>{requests.push(body);return {usage:{prompt_tokens:20},choices:[{finish_reason:'tool_calls',message:{tool_calls:[{id:'read',function:{name:'memory_get',arguments:'{"path":"/x"}'}}]}}]};};
 const page={path:'/x',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',charOffset:0,endCharOffset:3,content:'中😀文'};
 const tools=[{name:'memory_get',parameters:{type:'object',properties:{path:{type:'string'}}},execute:async()=>({content:[{type:'text',text:JSON.stringify(page)}]})}];
 const agent=getAgent('orch.writing');
 await assert.rejects(openaiToolLoop({agent,skill:loadSkill(agent.skillPath),tools,projectId:'p',runId:'r',prompt:'read only',publish(){},nested:true,
  completionScope:{verifiedReports:async()=>[]},priorEvents:afterRead?[]:[{type:'usage',payload:{prompt_tokens:20}}],harness:{maxTurns:2,maxRepairRounds:0}}),/budget exhausted/);
 assert.equal(requests.length,afterRead?1:0);
 const checkpoint=steps.find(step=>step.kind==='budget_handoff'&&step.payload.phase==='limit_reached');
 assert.ok(checkpoint,'hard rejection retains durable handoff');
 assert.equal(checkpoint.payload.complete,false);
 if(afterRead){
  assert.deepEqual(checkpoint.payload.coverage.sources[0].ranges,[[0,3]]);
  assert.ok(requests[0].messages.some(m=>m.role==='system'&&m.content.startsWith('【预算收尾】')));
 }
});
