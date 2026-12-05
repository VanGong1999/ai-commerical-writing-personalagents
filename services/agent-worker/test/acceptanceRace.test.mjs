import {beforeEach as beforeApiAcceptance} from 'node:test';
import {apiProof,installApiAcceptance} from './helpers/apiAcceptance.mjs';
beforeApiAcceptance(t=>installApiAcceptance(t));
import test from 'node:test';
import assert from 'node:assert/strict';
import fs,{mkdtempSync,rmSync} from 'node:fs';
import {syncBuiltinESMExports} from 'node:module';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {api} from '../src/apiClient.js';
import {runAgentJob} from '../src/runSession.js';
import {getAgent,loadSkill} from '@xiezuomanju/agent-runtime';
import {captureAcceptance} from '../src/acceptanceEvidence.js';
import {doneContractHash} from '../src/contractEvidence.js';

for(const mode of ['child changes during parent work','root changes during cached output verification'])test(mode,async t=>{
 const agent=getAgent(mode.startsWith('child')?'topic.logline_title':'orch.writing');
 const skill=loadSkill(agent.skillPath),input={format:'manju'};
 const result={runId:'child',status:'succeeded',artifactIds:[],outputVersions:{},receipt:{apiAcceptance:apiProof(),doneContractHash:doneContractHash(agent.doneContract),acceptance:captureAcceptance(agent,skill)}};
 const steps=mode.startsWith('child')?[
  {kind:'subagent',payload:{phase:'admitted',spawning_run_id:'r',spawned_run_id:'child',agent_id:agent.id,required:true,parentSteerRevision:null,branchId:'b'}},
  {kind:'receipt',payload:{child_run_id:'child',nestedTerminalResult:result}},
  {kind:'run_end',payload:{child_run_id:'child',status:'succeeded'}},
  {kind:'subagent',payload:{spawning_run_id:'r',spawned_run_id:'child',status:'succeeded',required:true,branchId:'b',parentSteerRevision:null}},
 ]:[{kind:'receipt',payload:{jobId:'j',terminalResult:{...result,runId:'r',descendantRunIds:[],receipt:{...result.receipt,inputHash:createHash('sha256').update(JSON.stringify(input)).digest('hex').slice(0,24)}}}}];
 for(const name of Object.keys(api))if(name!=='getAcceptanceEnvironment' && typeof api[name]==='function')t.mock.method(api,name,async()=>[]);
 t.mock.method(api,'getRunReplay',async()=>({run:{id:'r',projectId:'p',inputJson:input},steps}));
 t.mock.method(api,'getRun',async()=>({id:'r',projectId:'p',inputJson:input}));
 t.mock.method(api,'getProject',async()=>({id:'p',format:'manju',progress:{}}));
 t.mock.method(api,'appendRunStep',async(_id,step)=>{steps.push({...step,id:'s'+steps.length,seq:steps.length+1,runId:'r'});});
 let changed=false,turn=0;
 t.mock.method(api,'listArtifacts',async()=>{if(mode.startsWith('root'))changed=true;return[];});
 t.mock.method(api,'agentChat',async()=>{
  assert.ok(mode.startsWith('child'),'cached path must not execute model work');changed=true;turn++;
  const actions=turn===1?['FormatSelected','ChunkPolicy'].map(name=>['gate_run',{name}]):turn===2?[['done_check',{}]]:[];
  return{choices:[{finish_reason:actions.length?'tool_calls':'stop',message:actions.length?{tool_calls:actions.map(([name,args],i)=>({id:'t'+turn+i,type:'function',function:{name,arguments:JSON.stringify(args)}}))}:{content:'done'}}]};
 });
 const original=fs.readFileSync,dir=mkdtempSync(join(tmpdir(),'acceptance-race-'));
 const oldRoot=process.env.AGENT_SESSION_ROOT;process.env.AGENT_SESSION_ROOT=dir;
 fs.readFileSync=(path,...args)=>{const value=original(path,...args);return changed&&String(path)===skill.path?String(value)+'\nChanged acceptance rule.':value;};syncBuiltinESMExports();
 try{
  await assert.rejects(runAgentJob({job:{id:'j',projectId:'p',leaseVersion:1,payload:{maxTurns:4}},run:{id:'r',agentId:'orch.writing',inputJson:input},publish(){}}),{code:'RUN_CONTRACT_CHANGED'});
  assert.equal(steps.filter(s=>s.kind==='receipt'&&s.payload?.terminalResult?.runId==='r').length,mode.startsWith('child')?0:1);
 }finally{fs.readFileSync=original;syncBuiltinESMExports();if(oldRoot===undefined)delete process.env.AGENT_SESSION_ROOT;else process.env.AGENT_SESSION_ROOT=oldRoot;rmSync(dir,{recursive:true,force:true});}
});

test('a relaxed successful run is not upgraded to strict success by cached replay',async t=>{
 const steps=[],input={format:'manju'};
 for(const name of Object.keys(api))if(name!=='getAcceptanceEnvironment' && typeof api[name]==='function')t.mock.method(api,name,async()=>[]);
 t.mock.method(api,'getRunReplay',async()=>({run:{id:'r',projectId:'p',inputJson:input},steps}));
 t.mock.method(api,'getRun',async()=>({id:'r',projectId:'p',inputJson:input}));
 t.mock.method(api,'getProject',async()=>({id:'p',format:'manju',progress:{}}));
 t.mock.method(api,'appendRunStep',async(_id,step)=>steps.push({...step,id:'s'+steps.length,seq:steps.length+1,runId:'r'}));
 let calls=0;t.mock.method(api,'agentChat',async()=>{calls++;return{choices:[{finish_reason:'stop',message:{content:'No contract gates executed.'}}]};});
 const dir=mkdtempSync(join(tmpdir(),'acceptance-policy-')),oldRoot=process.env.AGENT_SESSION_ROOT,oldPolicy=process.env.AGENT_ENFORCE_DONE;
 process.env.AGENT_SESSION_ROOT=dir;process.env.AGENT_ENFORCE_DONE='false';
 const run={id:'r',agentId:'topic.logline_title',inputJson:input};
 try{
  const first=await runAgentJob({job:{id:'j',projectId:'p',leaseVersion:1,payload:{maxTurns:1}},run,publish(){}});
  assert.equal(first.status,'succeeded');assert.equal(first.receipt.acceptance.enforcement.enforceDoneContract,false);
  const before=calls;process.env.AGENT_ENFORCE_DONE='true';
  await assert.rejects(runAgentJob({job:{id:'j',projectId:'p',leaseVersion:2,payload:{maxTurns:1}},run,publish(){}}),{code:'RUN_CONTRACT_CHANGED'});
  assert.equal(calls,before);
 }finally{
  if(oldRoot===undefined)delete process.env.AGENT_SESSION_ROOT;else process.env.AGENT_SESSION_ROOT=oldRoot;
  if(oldPolicy===undefined)delete process.env.AGENT_ENFORCE_DONE;else process.env.AGENT_ENFORCE_DONE=oldPolicy;
  rmSync(dir,{recursive:true,force:true});
 }
});
