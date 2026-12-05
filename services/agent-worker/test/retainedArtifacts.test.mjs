import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveRetainedRecovery,retainedCompletionArtifacts,acceptRetainedWrite} from '../src/retainedArtifacts.js';
import {createWritingTools} from '../src/tools.js';
import {getAgent} from '@xiezuomanju/agent-runtime';
import {api} from '../src/apiClient.js';
const input={branchRecovery:{admissionId:'author'}};
const artifact={id:'a',projectId:'p',version:1,type:'logline',status:'candidate',createdByRunId:'failed',bodyJson:{titles:[{text:'重生破产前夜'}],logline:'林舟重生谈判夺回公司。'}};
function history(){return {run:{id:'root',projectId:'p',inputJson:{}},steps:[
 {id:'author',runId:'root',kind:'branch_retry',seq:1,actor:'user',payload:{branchId:'branch',sourceChildRunId:'failed',retainedArtifactVersions:{a:1},retainedArtifactOwners:{a:'failed'},request:{retainedArtifactVersions:{a:1}}}},
 {id:'admit',runId:'root',kind:'subagent',seq:2,payload:{phase:'admitted',spawning_run_id:'root',spawned_run_id:'child',retryAdmissionId:'author',retryOfChildRunId:'failed',branchId:'branch'}}]};}
const options={runId:'child',parentRunId:'root',projectId:'p'};
test('author-approved saved candidates can pass QA without changing their creation version',async t=>{
 const recovery=resolveRetainedRecovery(history(),input,options);
 const agent=getAgent('topic.logline_title');
 t.mock.method(api,'listArtifacts',async()=>[artifact]);
 const tools=createWritingTools({projectId:'p',runId:'child',depth:1,parentAgentId:agent.id,allowlist:agent.tools,
  retainedRecovery:recovery,completionScope:{runId:'child',retainedRecovery:recovery},doneContract:agent.doneContract,publish(){}});
 for (const name of ['Schema','TitleClarityGate']) {
  const gate=tools.find(x=>x.name==='gate_run');
  assert.equal(JSON.parse((await gate.execute('gate-'+name,{name,payload:{artifactId:'a'}})).content[0].text).passed,true);
 }
 assert.equal((await tools.find(x=>x.name==='done_check').execute('done',{})).details.ok,true);
 assert.ok(!tools._callableSet.has('artifact_create'));
 assert.ok(!tools._callableSet.has('fs_write'));
 assert.ok(tools._callableSet.has('artifact_update'));
});
test('retained candidate permissions reject forged author and detect intervening edits',()=>{
 const h=history();h.steps[0].actor='agent:writer';
 assert.throws(()=>resolveRetainedRecovery(h,input,options),/authorization/);
 const recovery=resolveRetainedRecovery(history(),input,options);
 assert.deepEqual(retainedCompletionArtifacts(recovery,[artifact]),[artifact]);
 assert.throws(()=>retainedCompletionArtifacts(recovery,[{...artifact,version:2}]),/version/);
 acceptRetainedWrite(recovery,{...artifact,version:2},1);
 assert.equal(retainedCompletionArtifacts(recovery,[{...artifact,version:2}])[0].version,2);
 assert.throws(()=>acceptRetainedWrite(recovery,{...artifact,id:'sibling',version:3},2));
});

test('parent delivers an approved child result even when the candidate keeps its original failed creator',async()=>{
 const {selectCompletionArtifacts}=await import('../src/completionArtifacts.js');
 const scope={runId:'root',descendantRunIds:['child'],descendantArtifactVersions:new Map([['a',1]])};
 assert.deepEqual(selectCompletionArtifacts([artifact],scope),[artifact]);
 assert.throws(()=>selectCompletionArtifacts([{...artifact,version:2}],scope),{code:'SUBAGENT_OUTPUT_STALE'});
 assert.throws(()=>selectCompletionArtifacts([{...artifact,id:'unrelated'}],scope),{code:'SUBAGENT_OUTPUT_STALE'});
});

test('retained recovery excludes read-labelled tools that actually write',()=>{
 const recovery=resolveRetainedRecovery(history(),input,options);
 const agent=getAgent('topic.logline_title');
 const tools=createWritingTools({projectId:'p',runId:'child',parentAgentId:agent.id,allowlist:agent.tools,retainedRecovery:recovery,publish(){}});
 for(const name of ['checklist_open','payoff_ledger','artifact_create','fs_write','memory_write']) assert.ok(!tools._callableSet.has(name),name);
});

test('parent fails explicitly when a confirmed child delivery changes',async()=>{
 const {selectCompletionArtifacts}=await import('../src/completionArtifacts.js');
 for(const rows of [[],[{...artifact,version:2}],[{...artifact,status:'rejected'}]]) {
  assert.throws(()=>selectCompletionArtifacts(rows,{runId:'root',descendantArtifactVersions:new Map([['a',1]])}),{code:'SUBAGENT_OUTPUT_STALE'});
 }
});

test('body recovery measures the authorized saved edition and avoids lifecycle writes',async t=>{
 const {runLifecycleHooks,runPostLifecycleHooks}=await import('../src/batchLifecycle.js');
 const recovery=resolveRetainedRecovery(history(),input,options);
 const body={...artifact,type:'manuscript',bodyMarkdown:'正文'.repeat(600),bodyJson:{episodeNo:1}};
 t.mock.method(api,'listArtifacts',async()=>[body]);
 const write=t.mock.method(api,'putMemoryFile',async()=>assert.fail('unexpected project memory write'));
 const scope={projectId:'p',runId:'child',agentId:'prose.episode_body',input:{format:'manju'},retainedRecovery:recovery,publish(){}};
 await runLifecycleHooks(scope);
 const measured=await runPostLifecycleHooks(scope);
 assert.equal(measured.decay.result,'pass');
 assert.equal(measured.decay.evidence.artifactId,'a');
 assert.equal(measured.decay.evidence.version,1);
 assert.equal(write.mock.callCount(),0);
});

test('recovery exposes remaining gates so repeated passed checks cannot consume all turns',async t=>{
 const {validateArgs}=await import('../src/toolSchema.js');
 const recovery=resolveRetainedRecovery(history(),input,options),agent=getAgent('topic.logline_title');
 let current={...artifact};
 t.mock.method(api,'listArtifacts',async()=>[current]);
 t.mock.method(api,'updateArtifact',async(_p,_id,body)=>{current={...current,version:current.version+1,bodyMarkdown:body.bodyMarkdown};return current;});
 const tools=createWritingTools({projectId:'p',runId:'child',parentAgentId:agent.id,allowlist:agent.tools,
  retainedRecovery:recovery,completionScope:{runId:'child',retainedRecovery:recovery},doneContract:agent.doneContract,publish(){}});
 const gate=tools.find(x=>x.name==='gate_run');
 await gate.execute('title',{name:'TitleClarityGate',payload:{artifactId:'a'}});
 assert.equal(validateArgs({name:'TitleClarityGate'},gate.parameters).ok,false);
 assert.equal(validateArgs({name:'Schema',payload:{artifactId:'a'}},gate.parameters).ok,true);
 await gate.execute('schema',{name:'Schema',payload:{artifactId:'a'}});
 assert.ok(!tools._callableSet.has('gate_run'));
 await tools.find(x=>x.name==='artifact_update').execute('edit',{artifactId:'a',expectedVersion:1,bodyMarkdown:'完整修订稿'});
 assert.ok(tools._callableSet.has('gate_run'));
 assert.equal(validateArgs({name:'TitleClarityGate',payload:{artifactId:'a'}},gate.parameters).ok,true);
});
