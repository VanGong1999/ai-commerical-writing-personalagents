import {beforeEach as beforeApiAcceptance} from 'node:test';
import {apiProof,installApiAcceptance} from './helpers/apiAcceptance.mjs';
beforeApiAcceptance(t=>installApiAcceptance(t));
import {captureAcceptance,currentAgentSkill} from '../src/acceptanceEvidence.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {api} from '../src/apiClient.js';
import {runAgentJob} from '../src/runSession.js';
import {getAgent} from '@xiezuomanju/agent-runtime';
import {doneContractHash} from '../src/contractEvidence.js';
import {delegationIdentity} from '../src/delegationState.js';

function history(){
 const args={role:'scout',mode:'parallel',tasks:['保持成功分支','只重试此分支']};
 const identity=delegationIdentity({parentRunId:'r',toolCallId:'spawn',revision:null,role:'scout',agentId:'orch.writing',tasks:args.tasks,required:true,artifactIds:[],genderPath:null,references:[]});
 const steps=[];const add=(kind,payload,extra={})=>steps.push({id:'s'+(steps.length+1),seq:steps.length+1,kind,payload,runId:'r',...extra});
 add('tool_call',{id:'spawn',name:'subagent_spawn',args});
 for (let index=0;index<2;index++)add('subagent',{phase:'admitted',spawning_run_id:'r',spawned_run_id:['good','bad'][index],...identity(index),inputHash:'a'.repeat(64),agent_id:'orch.writing',task:args.tasks[index],required:true});
 add('receipt',{child_run_id:'good',status:'succeeded',nestedTerminalResult:{runId:'good',status:'succeeded',artifactIds:[],outputVersions:{},receipt:{apiAcceptance:apiProof(),doneContractHash:doneContractHash(getAgent('orch.writing').doneContract),acceptance:captureAcceptance(getAgent('orch.writing'),currentAgentSkill(getAgent('orch.writing')))}}});
 add('run_end',{child_run_id:'good',parent_run_id:'r',status:'succeeded'});add('run_end',{child_run_id:'bad',parent_run_id:'r',status:'failed'});
 add('subagent',{spawning_run_id:'r',spawned_run_id:'good',...identity(0),status:'succeeded'});add('subagent',{spawning_run_id:'r',spawned_run_id:'bad',...identity(1),status:'failed'});
 add('tool_result',{id:'spawn',name:'subagent_spawn',status:'done',result:JSON.stringify({ok:false,results:[{...identity(0),runId:'good'}],failed:[{...identity(1),runId:'bad'}]})});
 add('branch_retry',{jobId:'j',branchId:identity(1).branchId,inputIndex:1,sourceChildRunId:'bad',expectedOutcomeId:'s8',sourceCallId:'spawn',args,artifactVersionPins:{},request:{expectedLeaseVersion:4}},{id:'author',actor:'user'});
 return steps;
}

test('real parent execution retries one failed scout, retains sibling and clears the old required failure',async t=>{
 const previousWindow=process.env.LLM_CONTEXT_WINDOW_TOKENS;process.env.LLM_CONTEXT_WINDOW_TOKENS='100000';
 t.after(()=>{if(previousWindow===undefined)delete process.env.LLM_CONTEXT_WINDOW_TOKENS;else process.env.LLM_CONTEXT_WINDOW_TOKENS=previousWindow;});
 // Native receipt/pair preservation and strict small-window overflow are tested separately.
 const directory=mkdtempSync(join(tmpdir(),'branch-retry-'));const previous=process.env.AGENT_SESSION_ROOT;process.env.AGENT_SESSION_ROOT=directory;
 t.after(()=>{if(previous===undefined)delete process.env.AGENT_SESSION_ROOT;else process.env.AGENT_SESSION_ROOT=previous;rmSync(directory,{recursive:true,force:true});});
 for(const key of Object.keys(api))if(key!=='getAcceptanceEnvironment' && typeof api[key]==='function')t.mock.method(api,key,async()=>[]);
 const steps=history(),counts=new Map();const input={format:'manju'};
 t.mock.method(api,'getRunReplay',async id=>{assert.equal(id,'r');return {run:{id:'r',projectId:'p',inputJson:input},steps};});
 t.mock.method(api,'getRun',async()=>({id:'r',projectId:'p',inputJson:input}));
 t.mock.method(api,'getProject',async()=>({id:'p',format:'manju',progress:{}}));
 t.mock.method(api,'appendRunStep',async(id,step)=>{assert.equal(id,'r');if(step.kind==='subagent'&&step.payload.phase==='admitted'&&steps.some(s=>s.kind==='subagent'&&s.payload.phase==='admitted'&&s.payload.spawned_run_id===step.payload.spawned_run_id))return;steps.push({...step,id:step.payload.event_id || 'new'+steps.length,seq:steps.length+1,runId:'r'});});
 t.mock.method(api,'agentChat',async body=>{
  if(body.runId==='r') assert.ok(!body.messages.some(m=>m.role==='user' && m.content?.includes('请完成任务：创建候选产物')), 'read-only orchestrator must not be told to create artifacts');
  const key=body.runId;const n=(counts.get(key)||0)+1;counts.set(key,n);
  for(const [index,message] of body.messages.entries())if(message.tool_calls?.length)assert.deepEqual(body.messages.slice(index+1,index+1+message.tool_calls.length).map(m=>[m.role,m.tool_call_id]),message.tool_calls.map(c=>['tool',c.id]));
  const actions=n===1?['FormatSelected','ChunkPolicy'].map(name=>['gate_run',{name}]):key==='r'&&n===2?[['done_check',{}]]:[];
  return {choices:[{finish_reason:actions.length?'tool_calls':'stop',message:actions.length?{tool_calls:actions.map(([name,args],i)=>({id:key+'-'+n+'-'+i,type:'function',function:{name,arguments:JSON.stringify(args)}}))}:{content:'已核对所选分支的格式与范围，完成本次核查。'}}]};
 });
 const outcome=await runAgentJob({job:{id:'j',projectId:'p',leaseVersion:5,payload:{maxTurns:4,operatorDecision:'resume',branchRetryAdmissionId:'author'}},run:{id:'r',agentId:'orch.writing',inputJson:input},publish(){},checkAdmission:async()=>{}});
 assert.equal(outcome.status,'succeeded',JSON.stringify(outcome));
 const admitted=steps.filter(s=>s.kind==='subagent'&&s.payload.phase==='admitted'&&s.payload.retryAdmissionId==='author');
 assert.equal(admitted.length,1);
 assert.equal(admitted[0].payload.task,'只重试此分支');
 assert.equal(admitted[0].payload.attempt,2);
 assert.ok(outcome.descendantRunIds.includes('good'));
 assert.ok(outcome.descendantRunIds.includes(admitted[0].payload.spawned_run_id));
 assert.ok(!outcome.descendantRunIds.includes('bad'));
 assert.equal([...counts.keys()].filter(id=>id!=='r').length,1);
 const childId=admitted[0].payload.spawned_run_id;
 const childCalls=counts.get(childId);
 const terminalIndex=steps.findIndex(s=>s.kind==='run_end'&&s.payload.child_run_id===childId);
 steps.splice(terminalIndex+1); // crash after child completion, before parent receives its outcome
 rmSync(directory,{recursive:true,force:true});
 counts.delete('r');
 const resumed=await runAgentJob({job:{id:'j',projectId:'p',leaseVersion:6,payload:{maxTurns:4,operatorDecision:'resume',branchRetryAdmissionId:'author'}},
  run:{id:'r',agentId:'orch.writing',inputJson:input},publish(){},checkAdmission:async()=>{}});
 assert.equal(resumed.status,'succeeded');
 assert.equal(counts.get(childId),childCalls,'completed child is redelivered without another model request');
 assert.equal(steps.filter(s=>s.kind==='subagent'&&s.payload.phase==='admitted'&&s.payload.retryAdmissionId==='author').length,1);
 const beforeRedelivery=new Map(counts);
 const redelivered=await runAgentJob({job:{id:'j',projectId:'p',leaseVersion:7,payload:{operatorDecision:'resume',branchRetryAdmissionId:'author'}},
  run:{id:'r',agentId:'orch.writing',inputJson:input},publish(){},checkAdmission:async()=>{}});
 assert.deepEqual(redelivered,resumed);
 assert.deepEqual(counts,beforeRedelivery);
});
