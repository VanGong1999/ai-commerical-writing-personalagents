// Offline protocol/fault-injection regressions; real-model acceptance is separate.
import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../src/apiClient.js';
import {Type} from '@sinclair/typebox';
import {openaiToolLoop} from '../src/runSession.js';
import {getAgent,loadSkill} from '@xiezuomanju/agent-runtime';

for(const code of ['RUN_STEP_PERSIST_FAILED','AbortError','ABORT_ERR'])test('session dispatch preserves '+code,async t=>{
 const error=code==='AbortError'?new DOMException('cancelled','AbortError'):Object.assign(Error('control'),{code});
 const agent=getAgent('orch.writing'),steps=[];
 for(const key of Object.keys(api))if(typeof api[key]==='function')t.mock.method(api,key,async()=>[]);
 api.appendRunStep=async(_,step)=>steps.push(step);
 let requests=0;
 api.agentChat=async()=>{requests++;return {choices:[{finish_reason:'tool_calls',message:{tool_calls:[{id:'read',type:'function',function:{name:'memory_search',arguments:'{"query":"q"}'}}]}}]};};
 const tools=[{name:'memory_search',parameters:{type:'object',properties:{query:{type:'string'}}},execute:async()=>{throw error;}}];
 await assert.rejects(openaiToolLoop({agent,skill:loadSkill(agent.skillPath),tools,projectId:'p',runId:'r',prompt:'read only',publish(){},nested:true,
  harness:{maxTurns:1,maxRepairRounds:0},completionScope:{runId:'r'}}),caught=>caught===error);
 assert.equal(requests,1);
 assert.equal(steps.some(step=>step.kind==='tool_result'&&step.payload.status==='error'),false);
});

test('an uncertain write keeps its inspection barrier even if its error is named AbortError',async t=>{
 const error=Object.assign(Error('write outcome unknown'),{code:'mutation_result_unknown',name:'AbortError'});
 const agent=getAgent('orch.writing'),steps=[];
 for(const key of Object.keys(api))if(typeof api[key]==='function')t.mock.method(api,key,async()=>[]);
 api.appendRunStep=async(_,step)=>steps.push(step);
 api.agentChat=async()=>({choices:[{finish_reason:'tool_calls',message:{tool_calls:[{id:'write',type:'function',function:{name:'artifact_update',arguments:'{"artifactId":"a","expectedVersion":1,"title":"revision"}'}}]}}]});
 const tools=[{name:'artifact_update',parameters:{type:'object'},execute:async()=>{throw error;}}];
 await assert.rejects(openaiToolLoop({agent,skill:loadSkill(agent.skillPath),tools,projectId:'p',runId:'r',prompt:'revision',publish(){},nested:true,
  harness:{maxTurns:1,maxRepairRounds:0},completionScope:{runId:'r'}}),caught=>/中断恢复核查/.test(caught.message));
 const result=steps.find(step=>step.kind==='tool_result');
 assert.equal(JSON.parse(result.payload.result).error,'mutation_result_unknown');
 assert.equal(JSON.parse(result.payload.result).requiresVerification,true);
});

for(const invalidOuter of [true,false])test('compat dispatch rejects unknown '+(invalidOuter?'outer':'target')+' parameters before execution',async t=>{
 const agent=getAgent('orch.writing'),steps=[];
 for(const key of Object.keys(api))if(typeof api[key]==='function')t.mock.method(api,key,async()=>[]);
 api.appendRunStep=async(_,step)=>steps.push(step);
 const args={name:'memory_search',args:{query:'q',...(invalidOuter?{}:{PRIVATE_KEY:'PRIVATE_VALUE'})},...(invalidOuter?{PRIVATE_KEY:'PRIVATE_VALUE'}:{})};
 api.agentChat=async()=>({choices:[{finish_reason:'tool_calls',message:{tool_calls:[{id:'compat',type:'function',function:{name:'tool_invoke',arguments:JSON.stringify(args)}}]}}]});
 let executed=0;
 const tools=[{name:'tool_invoke',parameters:Type.Object({name:Type.String(),args:Type.Any()}),execute:async()=>{throw Error('wrapper must be dispatched by loop');}},
  {name:'memory_search',parameters:Type.Object({query:Type.String()}),execute:async()=>{executed++;return {content:[{type:'text',text:'{"items":[]}'}]};}}];
 await assert.rejects(openaiToolLoop({agent,skill:loadSkill(agent.skillPath),tools,projectId:'p',runId:'r',prompt:'read only',publish(){},nested:true,harness:{maxTurns:1,maxRepairRounds:2},completionScope:{runId:'r'}}),error=>{
  assert.match(error.message,/未声明的顶层参数/);
  assert.equal(error.message.includes('PRIVATE'),false);
  return true;
 });
 assert.equal(executed,0);
 assert.equal(steps.some(step=>step.kind==='tool_call'),false,'entire candidate batch rejected before dispatch');
});
