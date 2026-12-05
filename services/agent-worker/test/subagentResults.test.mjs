import test from 'node:test';
import assert from 'node:assert/strict';
import {createWritingTools} from '../src/tools.js';
import {toProviderSchema,validateArgs} from '../src/toolSchema.js';

function spawnTool(spawnNested, extra={}) {
  return createWritingTools({projectId:'p',runId:'parent',publish(){},
    allowlist:['subagent_spawn'],spawnNested,
    bindDelegation:async()=>({revision:null,check:async()=>{},acceptResults:async()=>{}}),...extra}).find(t=>t.name==='subagent_spawn');
}

test('actual composed delegation schema closes declared root without weakening branch constraints',()=>{
 const tool=spawnTool(async()=>({status:'succeeded',runId:'child'}));
 const provided=toProviderSchema(tool.parameters);
 assert.equal(provided.additionalProperties,false);
 for(const args of [{role:'scout',task:'read'},{role:'worker',mode:'parallel',tasks:['a','b']}]) {
  assert.equal(validateArgs(args,tool.parameters).ok,true);
  assert.equal(validateArgs({...args,PRIVATE_KEY:'PRIVATE_VALUE'},tool.parameters).ok,false);
 }
 assert.equal(validateArgs({role:'worker',mode:'parallel',tasks:[]},tool.parameters).ok,false);
 assert.equal(validateArgs({role:'scout',task:'read',agentId:'wrong'},tool.parameters).ok,false);
});

test('direct compat executor rejects unknown wrapper parameters before target dispatch',async()=>{
 const tools=createWritingTools({projectId:'p',runId:'r',publish(){}});
 const invoke=tools._allGated.find(t=>t.name==='tool_invoke');
 const packet=JSON.parse((await invoke.execute('id',{name:'tool_search',args:{query:'read'},PRIVATE_KEY:'PRIVATE_VALUE'})).content[0].text);
 assert.equal(packet.error,'invalid_args');
 assert.equal(packet.rule,'additionalProperties');
 assert.equal(JSON.stringify(packet).includes('PRIVATE'),false);
});

test('failed child completion is returned as failure to the parent',async()=>{
  const tool=spawnTool(async()=>({status:'failed',exitReason:'done_contract_exhausted',runId:'child'}));
  const result=JSON.parse((await tool.execute('c',{role:'worker',task:'写作'})).content[0].text);
  assert.equal(result.ok,false);
});

test('parallel child exceptions cannot be reported as successful collaboration',async()=>{
  const tool=spawnTool(async()=>{throw new Error('provider unavailable');});
  const result=JSON.parse((await tool.execute('c',{role:'worker',task:'写作',mode:'parallel',tasks:['a','b']})).content[0].text);
  assert.equal(result.ok,false);
  assert.equal(result.failed.length,2);
});

test('successful child exposes run and artifact evidence',async()=>{
  const tool=spawnTool(async()=>({status:'succeeded',runId:'child',artifactIds:['a'],exitReason:'done_contract_pass'}));
  const result=JSON.parse((await tool.execute('c',{role:'worker',task:'写作'})).content[0].text);
  assert.equal(result.ok,true);
  assert.equal(result.runId,'child');
  assert.deepEqual(result.artifactIds,['a']);
});

test('canonical orchestrator sees spawn, regular writer and read-only scout remain isolated',async()=>{
  const {assertRegistered,resolveSubagent}=await import('@xiezuomanju/agent-runtime');
  const make=(allowlist,extra={})=>createWritingTools({projectId:'p',runId:'parent',publish(){},allowlist,...extra});
  const canonical=make(assertRegistered('orch.writing').tools).find(tool=>tool.name==='subagent_spawn');
  assert.ok(canonical);
  const result=await canonical.execute('c',{role:'worker',task:'t',depth:0});
  assert.equal(JSON.parse(result.content[0].text).error,'depth_exceeded');
  assert.ok(!make(assertRegistered('topic.core_hook_batch').tools).some(tool=>tool.name==='subagent_spawn'));
  const scout=make(resolveSubagent('scout').toolsAllowlist,{depth:1,securityMode:'readonly',nestedStrictAllowlist:true});
  assert.ok(!scout.some(tool=>['subagent_spawn','artifact_create'].includes(tool.name)));
  for (const name of ['fs_ls','fs_read','fs_grep','fs_find']) assert.ok(scout.some(tool=>tool.name===name), name);
});

test('parallel tasks satisfy the public schema without a redundant single task', async()=>{
  const {Value}=await import('@sinclair/typebox/value');
  const tool=spawnTool(async()=>({status:'succeeded',runId:'child'}));
  assert.equal(Value.Check(tool.parameters,{role:'worker',mode:'parallel',tasks:['a','b']}),true);
});

test('invalid delegation inputs fail closed before starting a child', async()=>{
  for (const params of [
    {role:'typo',task:'a'}, {role:'worker',mode:'chain',task:'a'},
    {role:'worker'}, {role:'worker',task:'   '}, {role:'custom',task:'a'},
    {role:'worker',mode:'parallel',tasks:['a',' ']},
    {role:'worker',mode:'parallel',tasks:['a',42]},
  ]) {
    let calls=0;
    const result=JSON.parse((await spawnTool(async()=>{calls++; return {status:'succeeded',runId:'child'};}).execute('c',params)).content[0].text);
    assert.equal(result.ok,false,JSON.stringify(params));
    assert.equal(calls,0,JSON.stringify(params));
  }
});

test('explicit custom role and agentId remain supported',async()=>{
  const result=JSON.parse((await spawnTool(async spec=>({status:'succeeded',runId:spec.agentId})).execute('c',{
    role:'custom',agentId:'topic.logline_title',task:'write',
  })).content[0].text);
  assert.equal(result.ok,true);
  assert.equal(result.runId,'topic.logline_title');
});

test('parallel reports preserve input order despite reverse completion',async()=>{
  const pending={};
  const tool=spawnTool(({task})=>new Promise((resolve,reject)=>{pending[task]={resolve,reject};}));
  const running=tool.execute('c',{role:'worker',mode:'parallel',tasks:['first','second','third']});
  await new Promise(resolve=>setImmediate(resolve));
  pending.third.resolve({status:'succeeded',runId:'third'});
  pending.second.reject(new Error('second failed'));
  pending.first.resolve({status:'succeeded',runId:'first'});
  const result=JSON.parse((await running).content[0].text);
  assert.deepEqual(result.results.map(r=>r.task),['first','third']);
  assert.deepEqual(result.failed.map(r=>r.task),['second']);
});

test('parallel persistence failures remain fatal after siblings settle',async()=>{
  const fatal=Object.assign(new Error('cannot persist'),{code:'RUN_STEP_PERSIST_FAILED'});
  let finish;
  const tool=spawnTool(({task})=>task==='fatal'?Promise.reject(fatal):new Promise(resolve=>{finish=resolve;}));
  const running=tool.execute('c',{role:'worker',mode:'parallel',tasks:['fatal','sibling']});
  await new Promise(resolve=>setImmediate(resolve));
  finish({status:'succeeded',runId:'sibling'});
  await assert.rejects(running,error=>error===fatal);
});

test('required defaults true and optional advisory delegation is explicit',async()=>{
  for (const [params,expected] of [[{},true],[{required:false},false]]) {
    const tool=spawnTool(async spec=>({status:'succeeded',runId:String(spec.required)}));
    const result=JSON.parse((await tool.execute('c',{role:'worker',task:'write',...params})).content[0].text);
    assert.equal(result.runId,String(expected));
    assert.equal(result.required,expected);
  }
});

test('required must be a boolean before child admission',async()=>{
  const tool=spawnTool(async()=>({status:'succeeded',runId:'should-not-run'}));
  const result=JSON.parse((await tool.execute('c',{role:'worker',task:'write',required:'false'})).content[0].text);
  assert.equal(result.ok,false);
  assert.equal(result.field,'required');
});

test('public schema rejects malformed modes roles tasks and mixed single inputs',async()=>{
  const {Value}=await import('@sinclair/typebox/value');
  const tool=spawnTool(async()=>({status:'succeeded',runId:'child'}));
  for(const params of [
    {role:'typo',task:'a'}, {role:'worker',mode:'chain',task:'a'}, {role:'worker',task:' '},
    {role:'worker',task:'a',tasks:['b']}, {role:'worker',mode:'parallel',tasks:[' ']},
    {role:'worker',mode:'parallel',tasks:[]}, {role:'worker',mode:'parallel',tasks:['a','b','c','d']},
  ]) assert.equal(Value.Check(tool.parameters,params),false,JSON.stringify(params));
  assert.equal(Value.Check(tool.parameters,{role:'worker',task:'legacy label',mode:'parallel',tasks:['a']}),true);
});

test('single fatal persistence failure is not masked by result acceptance rejection',async()=>{
  const fatal=Object.assign(new Error('cannot persist'),{code:'RUN_STEP_PERSIST_FAILED'});
  const tool=spawnTool(async()=>{throw fatal;},{bindDelegation:async()=>({acceptResults:async()=>{throw new Error('stale context');}})});
  await assert.rejects(tool.execute('c',{role:'worker',task:'write'}),error=>error===fatal);
});

test('single and parallel failures expose child run, terminal status and actionable error code',async()=>{
  for (const params of [{task:'write'},{mode:'parallel',tasks:['write']}]) {
    const tool=spawnTool(async()=>({runId:'child-timeout',status:'failed',exitReason:'subagent timeout',errorCode:'SUBAGENT_TIMEOUT'}));
    const result=JSON.parse((await tool.execute('c',{role:'worker',...params})).content[0].text);
    const failure=result.failed?.[0] || result;
    assert.equal(failure.errorCode,'SUBAGENT_TIMEOUT');
    assert.equal(failure.runId,'child-timeout');
    assert.equal(failure.terminalStatus,'failed');
  }
});

test('unknown child write outcome remains fatal for single and parallel delegation',async()=>{
  for (const params of [{task:'write'},{mode:'parallel',tasks:['write']}]) {
    const tool=spawnTool(async()=>({runId:'unknown-child',status:'failed',exitReason:'write acknowledgement lost',errorCode:'mutation_result_unknown'}));
    await assert.rejects(tool.execute('c',{role:'worker',...params}),{code:'mutation_result_unknown'});
  }
});

test('duplicate task labels keep distinct stable branch identities across replay',async()=>{
  const captured=[];
  const tool=spawnTool(async spec=>{captured.push(spec);return {runId:'child-'+captured.length,status:'succeeded',attempt:1};});
  const params={role:'worker',mode:'parallel',tasks:['同名任务','同名任务']};
  const run=async id=>JSON.parse((await tool.execute(id,params)).content[0].text);
  const first=await run('call-a');
  const replay=await run('call-a');
  const separate=await run('call-b');
  assert.ok(first.results[0].branchId);
  assert.notEqual(first.results[0].branchId,first.results[1].branchId);
  assert.deepEqual(first.results.map(r=>r.branchId),replay.results.map(r=>r.branchId));
  assert.notEqual(first.results[0].branchId,separate.results[0].branchId);
  assert.deepEqual(first.results.map(r=>r.inputIndex),[0,1]);
  assert.equal(captured[0].branchId,first.results[0].branchId);
  assert.equal(captured[1].delegationId,first.results[0].delegationId);
});

test('failed branch retains its input position and identity',async()=>{
  const tool=spawnTool(async()=>({runId:'failed-child',status:'failed',errorCode:'SUBAGENT_TIMEOUT'}));
  const result=JSON.parse((await tool.execute('call',{role:'worker',mode:'parallel',tasks:['a','a']})).content[0].text);
  assert.deepEqual(result.failed.map(r=>r.inputIndex),[0,1]);
  assert.ok(result.failed[0].branchId);
  assert.notEqual(result.failed[0].branchId,result.failed[1].branchId);
});

test('author retry executes only the selected input while preserving its original branch identity',async()=>{
 const params={role:'scout',mode:'parallel',tasks:['keep','retry']};
 const first=JSON.parse((await spawnTool(async()=>({runId:'old',status:'succeeded'})).execute('original',params)).content[0].text);
 const selected=first.results[1];const calls=[];
 const retry={active:true,executionCallId:'retry-call',sourceCallId:'original',branchId:selected.branchId,inputIndex:1,admissionId:'author-request',sourceChildRunId:'failed-child'};
 const tool=spawnTool(async spec=>{calls.push(spec);return {runId:'new',status:'succeeded'};},{delegationRetry:retry});
 const report=JSON.parse((await tool.execute('retry-call',params)).content[0].text);
 assert.deepEqual(calls.map(c=>c.task),['retry']);
 assert.equal(report.results[0].branchId,selected.branchId);
 assert.equal(calls[0].retryAdmissionId,'author-request');
 assert.equal(calls[0].retryOfChildRunId,'failed-child');
 retry.active=false;
 const denied=JSON.parse((await tool.execute('new-model-call',params)).content[0].text);
 assert.equal(denied.ok,false);assert.equal(calls.length,1);
});

test('scout dispatch schema rejects invented agent names before model output can execute',async()=>{
 const {Value}=await import('@sinclair/typebox/value');
 const tool=spawnTool(async()=>assert.fail('invalid scout must not start'));
 for(const agentId of ['ledger.audit_scout','scout']) assert.equal(Value.Check(tool.parameters,{role:'scout',task:'audit',agentId}),false);
 assert.equal(Value.Check(tool.parameters,{role:'scout',task:'audit'}),true);
 assert.equal(Value.Check(tool.parameters,{role:'scout',task:'audit',agentId:'orch.writing'}),true);
 assert.match(tool.description,/omit agentId/i);
});

test('scout result explains that a report needs no generated artifact and names parent acceptance steps',async()=>{
 const tool=spawnTool(async()=>({status:'succeeded',runId:'child',report:'只读证据。'}),{doneContract:[{type:'gate_pass',gates:['FormatSelected','ChunkPolicy']}]});
 const result=JSON.parse((await tool.execute('scout',{role:'scout',task:'核查'})).content[0].text);
 assert.match(result.completionHint,/无需.*产物/);
 assert.match(result.completionHint,/FormatSelected/);
 assert.match(result.completionHint,/done_check/);
});

test('scout handoff does not claim report delivery for missing reports or failed executions',async()=>{
 for(const status of ['succeeded','failed','cancelled']) {
  const tool=spawnTool(async()=>({status,runId:'child'}));
  const result=JSON.parse((await tool.execute('missing',{role:'scout',task:'核查'})).content[0].text);
  assert.equal(result.completionHint,undefined,status);
 }
});
