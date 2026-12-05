import {beforeEach as beforeApiAcceptance} from 'node:test';
import {apiProof,installApiAcceptance} from './helpers/apiAcceptance.mjs';
beforeApiAcceptance(t=>installApiAcceptance(t));
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {api} from '../src/apiClient.js';
import {runAgentJob} from '../src/runSession.js';

for (const required of [false,true,undefined,"admitted_optional"]) {
 test(`parent with completed gates resumes child failure with required=${required}`,async t=>{
  for(const key of Object.keys(api)) if(key!=='getAcceptanceEnvironment' && typeof api[key]==='function') t.mock.method(api,key,async()=>[]);
  const root=mkdtempSync(join(tmpdir(),'required-child-'));
  const oldRoot=process.env.AGENT_SESSION_ROOT; process.env.AGENT_SESSION_ROOT=root;
  t.after(()=>{if(oldRoot===undefined) delete process.env.AGENT_SESSION_ROOT;else process.env.AGENT_SESSION_ROOT=oldRoot;rmSync(root,{recursive:true,force:true});});
  api.getProject=async()=>({id:'p',format:'manju',progress:{}});
  api.getRunReplay=async()=>({steps:[...(required==='admitted_optional'?[{kind:'subagent',payload:{phase:'admitted',required:false,spawning_run_id:'parent',spawned_run_id:'review'}}]:[]),{kind:'subagent',payload:{spawning_run_id:'parent',spawned_run_id:'review',status:'failed',...(required===undefined || required==='admitted_optional'?{}:{required})}}]});
  let calls=0;
  api.agentChat=async()=>{
   calls++;
   const actions=calls===1?[['format','gate_run',{name:'FormatSelected'}],['chunk','gate_run',{name:'ChunkPolicy'}]]:calls===2?[['done','done_check',{}]]:[];
   return {choices:[{finish_reason:actions.length?'tool_calls':'stop',message:actions.length?{tool_calls:actions.map(([id,name,args])=>({id,type:'function',function:{name,arguments:JSON.stringify(args)}}))}:{content:'完成格式与范围确认。'}}]};
  };
  const result=await runAgentJob({job:{id:'j',projectId:'p',payload:{maxTurns:4}},run:{id:'parent',agentId:'orch.writing',inputJson:{format:'manju',pipelineExecutionId:'group',pipelineStageId:'S0_SETUP'}},publish(){}});
  assert.equal(result.status,required===false || required==='admitted_optional'?'succeeded':'failed');
  assert.ok(!result.descendantRunIds.includes('review'));
  if(required===false || required==='admitted_optional') {
   assert.equal(result.optionalChildFailures[0].runId,'review');
   assert.match(result.receipt.narrative,/可选/);
  } else assert.equal(result.exitReason,'subagent_failed');
 });
}
