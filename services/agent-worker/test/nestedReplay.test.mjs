import {beforeEach as beforeApiAcceptance} from 'node:test';
import {apiProof,installApiAcceptance} from './helpers/apiAcceptance.mjs';
beforeApiAcceptance(t=>installApiAcceptance(t));
import {captureAcceptance,currentAgentSkill} from '../src/acceptanceEvidence.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {projectNestedReplay} from '../src/nestedReplay.js';
import {getAgent} from '@xiezuomanju/agent-runtime';
import {doneContractHash} from '../src/contractEvidence.js';
const input={format:'manju',task:'核对来源'};
const hash=createHash('sha256').update(JSON.stringify(input)).digest('hex');
const context={controlRunId:'root',parentRunId:'root',runId:'child',agentId:'worker',projectId:'p',input,jobId:'j'};
const row=(id,kind,payload)=>({id,seq:Number(id.slice(1)),runId:'root',kind,payload,actor:'agent:worker'});
const admission=row('s1','subagent',{phase:'admitted',spawning_run_id:'root',spawned_run_id:'child',agent_id:'worker',inputHash:hash});
const root=steps=>({run:{id:'root',projectId:'p',inputJson:{assistantPrompt:'父任务私有说明'}},steps:[admission,...steps]});

test('child restores only its own ledger and admitted descendants from the control run',()=>{
 const steps=[row('s2','reply',{text:'父任务正文'}),row('s3','reply',{child_run_id:'sibling',parent_run_id:'root',text:'兄弟机密'}),
  row('s4','tool_result',{child_run_id:'child',parent_run_id:'root',id:'read',name:'artifact_list',result:'已读证据'}),
  row('s5','subagent',{child_run_id:'child',parent_run_id:'root',phase:'admitted',spawning_run_id:'child',spawned_run_id:'grandchild',agent_id:'reviewer'}),
  row('s6','reply',{child_run_id:'grandchild',parent_run_id:'child',text:'后代报告'})];
 const source=root(steps);const replay=projectNestedReplay(source,context);
 assert.deepEqual(replay.steps.map(s=>s.id),['s4','s5','s6']);
 assert.equal(replay.steps[0].runId,'child');
 assert.equal(replay.steps[0].payload.child_run_id,undefined);
 assert.equal(replay.steps[2].payload.child_run_id,'grandchild');
 assert.deepEqual(replay.run.inputJson,input);
 assert.equal(source.steps.find(s=>s.id==='s4').payload.child_run_id,'child');
});

test('missing, foreign or changed admission cannot silently start a fresh child',()=>{
 for(const [source,changed] of [[null,{}],[{run:{id:'other',projectId:'p'},steps:[admission]},{}],[root([]),{parentRunId:'other'}],[root([]),{agentId:'other'}],[root([]),{input:{...input,task:'不同任务'}}]]) {
  assert.throws(()=>projectNestedReplay(source,{...context,...changed}),{code:'SUBAGENT_REPLAY_UNAVAILABLE'});
 }
});

test('closed child without a recoverable result cannot invoke the model again',()=>{
 assert.throws(()=>projectNestedReplay(root([row('s2','run_end',{child_run_id:'child',parent_run_id:'root',status:'succeeded'})]),context),
  {code:'SUBAGENT_ALREADY_TERMINAL'});
});

test('acknowledged child result is projected for redelivery under the exact original input',()=>{
 const result={runId:'child',status:'succeeded',artifactIds:['a'],outputVersions:{a:2},receipt:{apiAcceptance:apiProof(),inputHash:hash.slice(0,24),doneContractHash:doneContractHash(getAgent('topic.logline_title').doneContract),acceptance:captureAcceptance(getAgent('topic.logline_title'),currentAgentSkill(getAgent('topic.logline_title')))}};
 const replay=projectNestedReplay(root([row('s2','receipt',{child_run_id:'child',parent_run_id:'root',status:'succeeded',nestedTerminalResult:result}),
  row('s3','run_end',{child_run_id:'child',parent_run_id:'root',status:'succeeded'})]),context);
 assert.equal(replay.nestedTerminal,true);
 assert.deepEqual(replay.steps[0].payload.terminalResult,result);
 assert.equal(replay.steps[0].payload.jobId,'j');
});

test('actual nested executor reads the control ledger and redelivers success without another model call',async t=>{
 const {api}=await import('../src/apiClient.js');
 const {runAgentJob}=await import('../src/runSession.js');
 for(const key of Object.keys(api)) if(key!=='getAcceptanceEnvironment' && typeof api[key]==='function') t.mock.method(api,key,async()=>{throw new Error('unexpected execution: '+key);});
 const result={runId:'child',status:'succeeded',artifactIds:['a'],outputVersions:{a:2},receipt:{apiAcceptance:apiProof(),inputHash:hash.slice(0,24),doneContractHash:doneContractHash(getAgent('topic.logline_title').doneContract),acceptance:captureAcceptance(getAgent('topic.logline_title'),currentAgentSkill(getAgent('topic.logline_title')))}};
 const agentId='topic.logline_title';const calls=[];
 t.mock.method(api,'getRunReplay',async id=>{calls.push(id);return id==='root'?{run:root([]).run,steps:[
  {...admission,payload:{...admission.payload,agent_id:agentId}},
  row('s2','receipt',{child_run_id:'child',parent_run_id:'root',status:'succeeded',nestedTerminalResult:result}),
  row('s3','run_end',{child_run_id:'child',parent_run_id:'root',status:'succeeded'}),
 ]}:null;});
 t.mock.method(api,'listArtifacts',async()=>[{id:'a',projectId:'p',version:2,createdByRunId:'child'}]);
 const actual=await runAgentJob({job:{id:'j',projectId:'p',payload:{nested:true,depth:1,parentRunId:'root',controlRunId:'root',controlJobId:'parent-job'}},
  run:{id:'child',projectId:'p',agentId,inputJson:input},publish(){}});
 assert.deepEqual(actual,result);
 assert.deepEqual(calls,['root']);
});

test('recovered output must still exist at its acknowledged version and execution owner',async()=>{
 const {assertNestedOutputs}=await import('../src/nestedReplay.js');
 const result={runId:'child',artifactIds:['a'],outputVersions:{a:2}};
 const valid={id:'a',projectId:'p',version:2,createdByRunId:'child'};
 assert.doesNotThrow(()=>assertNestedOutputs(result,[valid],'p'));
 for(const rows of [[],[{...valid,version:3}],[{...valid,createdByRunId:'sibling'}],[{...valid,projectId:'other'}],[{...valid,status:'archived'}]]) {
  assert.throws(()=>assertNestedOutputs(result,rows,'p'),{code:'SUBAGENT_OUTPUT_STALE'});
 }
});

test('terminal status without available output does not credit child artifacts',async()=>{
 const {childOutcomeEvidence,successfulDescendantRunIds}=await import('../src/completionArtifacts.js');
 const state=childOutcomeEvidence({status:'succeeded',terminalProofRequired:true,required:false});
 assert.equal(state.usable,false);
 assert.equal(state.withheld,true);
 assert.equal(state.errorCode,'nested_output_unavailable');
 const steps=[{kind:'subagent',payload:{phase:'admitted',spawning_run_id:'p',spawned_run_id:'c',required:false}},
  {kind:'subagent',payload:{spawning_run_id:'p',spawned_run_id:'c',...state}}];
 assert.equal(successfulDescendantRunIds(steps,'p').size,0);
});

test('acknowledged child receipt repairs a lost final marker before returning without model work',async t=>{
 const {api}=await import('../src/apiClient.js');
 const {runAgentJob}=await import('../src/runSession.js');
 for(const key of Object.keys(api)) if(key!=='getAcceptanceEnvironment' && typeof api[key]==='function') t.mock.method(api,key,async()=>{throw new Error('unexpected execution: '+key);});
 const agentId='topic.logline_title';
 const result={runId:'child',status:'succeeded',artifactIds:[],outputVersions:{},receipt:{apiAcceptance:apiProof(),inputHash:hash.slice(0,24),doneContractHash:doneContractHash(getAgent('topic.logline_title').doneContract),acceptance:captureAcceptance(getAgent('topic.logline_title'),currentAgentSkill(getAgent('topic.logline_title')))}};
 const steps=[{...admission,payload:{...admission.payload,agent_id:agentId}},
  row('s2','receipt',{child_run_id:'child',parent_run_id:'root',status:'succeeded',nestedTerminalResult:result})];
 t.mock.method(api,'getRunReplay',async id=>{assert.equal(id,'root');return {run:root([]).run,steps};});
 t.mock.method(api,'listArtifacts',async()=>[]);
 const written=[];
 t.mock.method(api,'appendRunStep',async(id,body)=>{
  assert.equal(id,'root');assert.equal(body.kind,'run_end');assert.equal(body.job_id,'parent-job');
  written.push(body);steps.push(row('s3','run_end',body.payload));return {ok:true};
 });
 const actual=await runAgentJob({job:{id:'j',projectId:'p',payload:{nested:true,depth:1,parentRunId:'root',controlRunId:'root',controlJobId:'parent-job'}},
  run:{id:'child',projectId:'p',agentId,inputJson:input},publish(){}});
 assert.deepEqual(actual,result);
 assert.equal(written.length,1);
 assert.equal(written[0].payload.child_run_id,'child');
 assert.equal(written[0].payload.status,'succeeded');
});

test('fresh scout stores a recoverable result and the same child redelivers it after restart',async t=>{
 const {api}=await import('../src/apiClient.js');
 const {runAgentJob,runNestedAgentJob}=await import('../src/runSession.js');
 const {resolveSubagent}=await import('@xiezuomanju/agent-runtime');
 const {mkdtempSync,rmSync}=await import('node:fs');
 const {tmpdir}=await import('node:os');
 const {join}=await import('node:path');
 const directory=mkdtempSync(join(tmpdir(),'nested-scout-'));
 const previous=process.env.AGENT_SESSION_ROOT;process.env.AGENT_SESSION_ROOT=directory;
 t.after(()=>{if(previous===undefined)delete process.env.AGENT_SESSION_ROOT;else process.env.AGENT_SESSION_ROOT=previous;rmSync(directory,{recursive:true,force:true});});
 for(const key of Object.keys(api)) if(key!=='getAcceptanceEnvironment' && typeof api[key]==='function') t.mock.method(api,key,async()=>[]);
 const steps=[];let requests=0;
 t.mock.method(api,'getRunReplay',async id=>{assert.equal(id,'root');return {run:root([]).run,steps};});
 t.mock.method(api,'getProject',async()=>({id:'p',format:'manju',progress:{}}));
 t.mock.method(api,'appendRunStep',async(id,body)=>{assert.equal(id,'root');steps.push({...body,id:'s'+(steps.length+1),seq:steps.length+1,runId:'root'});});
 t.mock.method(api,'agentChat',async()=>{
  requests++;
  return {choices:[{finish_reason:requests===1?'tool_calls':'stop',message:requests===1?{tool_calls:['FormatSelected','ChunkPolicy'].map((name,i)=>({id:'g'+i,type:'function',function:{name:'gate_run',arguments:JSON.stringify({name})}}))}:{content:'已核对格式与范围。没有额外来源，结论仅限本次门禁。'}}]};
 });
 const scout=resolveSubagent('scout');
 const first=await runNestedAgentJob({agentId:scout.agentId,subagentRole:'scout',projectId:'p',parentRunId:'root',controlRunId:'root',controlJobId:'parent-job',
  input,depth:1,maxTurns:3,toolsAllowlist:scout.toolsAllowlist,securityMode:'readonly',publish(){},checkAdmission:async()=>{},
  admitChild:async(id,binding)=>steps.push({...admission,payload:{...admission.payload,spawned_run_id:id,agent_id:scout.agentId,inputHash:binding.inputHash}})});
 assert.equal(first.status,'succeeded',JSON.stringify(first));
 assert.equal(requests,2);
 const receipt=steps.find(s=>s.kind==='receipt' && s.payload.child_run_id===first.runId);
 assert.equal(receipt.payload.nestedTerminalResult.runId,first.runId);
 const second=await runAgentJob({job:{id:first.runId.replace(/_run$/,''),projectId:'p',payload:{nested:true,subagentRole:'scout',depth:1,parentRunId:'root',controlRunId:'root',controlJobId:'parent-job'}},
  run:{id:first.runId,projectId:'p',agentId:scout.agentId,inputJson:input},publish(){},checkAdmission:async()=>{}});
 assert.deepEqual(second,first);
 assert.equal(requests,2);
});

test('old parent authorization cannot restore a child even when child task text is unchanged',()=>{
 const replay=root([]);replay.run.inputJson={steerRevision:'new-author-direction'};
 assert.throws(()=>projectNestedReplay(replay,context),{code:'SUBAGENT_REPLAY_UNAVAILABLE'});
});

test('conflicting historical sibling admission does not poison an independently verified branch',()=>{
 const replay=root([row('s2','subagent',{phase:'admitted',spawning_run_id:'root',spawned_run_id:'sibling',agent_id:'a'}),
  row('s3','subagent',{phase:'admitted',spawning_run_id:'root',spawned_run_id:'sibling',agent_id:'b'})]);
 assert.doesNotThrow(()=>projectNestedReplay(replay,context));
});

test('restored in-place review validates every written version with native write evidence',async()=>{
 const {assertNestedOutputs}=await import('../src/nestedReplay.js');
 const result={runId:'child',artifactIds:[],outputVersions:{candidate:2}};
 const current={id:'candidate',projectId:'p',version:2,createdByRunId:'root'};
 assert.throws(()=>assertNestedOutputs(result,[{...current,version:3}],'p'),{code:'SUBAGENT_OUTPUT_STALE'});
 assert.throws(()=>assertNestedOutputs(result,[current],'p'),{code:'SUBAGENT_OUTPUT_STALE'});
 const steps=[{kind:'tool_call',runId:'child',seq:1,payload:{id:'update',name:'artifact_update',args:{artifactId:'candidate',expectedVersion:1}}},
  {kind:'tool_result',runId:'child',seq:2,payload:{id:'update',name:'artifact_update',status:'done',artifactWrite:{id:'candidate',projectId:'p',version:2}}}];
 assert.doesNotThrow(()=>assertNestedOutputs(result,[current],'p',steps));
 assert.throws(()=>assertNestedOutputs(result,[current],'p',steps.map(s=>({...s,runId:'sibling'}))),{code:'SUBAGENT_OUTPUT_STALE'});
});
