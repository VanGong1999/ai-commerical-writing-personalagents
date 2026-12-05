import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {jobRetryDecision} from '../src/requestRetry.js';
import {validateApiAcceptance,assertApiReceipt,sharedGateHash} from '../src/apiAcceptance.js';
import {withApiAcceptance,apiAcceptanceHeaders,poisonApiAcceptance,acceptanceFailure} from '../src/apiAcceptanceContext.js';
const canonical=value=>Array.isArray(value)?value.map(canonical):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])])):value;
const seal=body=>({...body,hash:createHash('sha256').update(JSON.stringify(canonical(body))).digest('hex')});
const proof=()=>seal({version:1,python:{sourceHash:'a'.repeat(64),runtime:{python:'3.12',importPolicy:{mode:'source-isolated-v1'}}},gate:{version:1,sharedHash:sharedGateHash(),sourceHash:'b'.repeat(64),runtime:{node:process.versions.node,v8:process.versions.v8,icu:process.versions.icu}}});
test('API proof is canonical, matches actual shared gate sources and detects remote drift',()=>{
 const current=proof();assert.deepEqual(validateApiAcceptance(current),current);
 assert.doesNotThrow(()=>assertApiReceipt({receipt:{apiAcceptance:current}},current));
 assert.throws(()=>assertApiReceipt({receipt:{}},current),{code:'RUN_CONTRACT_CHANGED'});
 const changed=seal({...Object.fromEntries(Object.entries(current).filter(([k])=>k!=='hash')),python:{sourceHash:'c'.repeat(64),runtime:{python:'3.12',importPolicy:{mode:'source-isolated-v1'}}}});
 assert.throws(()=>assertApiReceipt({receipt:{apiAcceptance:current}},changed),{code:'RUN_CONTRACT_CHANGED'});
 assert.throws(()=>validateApiAcceptance({...current,hash:'fake'}),{code:'API_ACCEPTANCE_UNAVAILABLE'});
 const mismatch=seal({...Object.fromEntries(Object.entries(current).filter(([k])=>k!=='hash')),gate:{...current.gate,sharedHash:'d'.repeat(64)}});
 assert.throws(()=>validateApiAcceptance(mismatch),{code:'API_ACCEPTANCE_CHANGED'});
});
test('concurrent jobs retain separate request versions and a caught version error poisons further requests',async()=>{
 const [a,b]=await Promise.all(['a','b'].map(id=>withApiAcceptance({hash:id},async()=>{await new Promise(r=>setTimeout(r,3));return apiAcceptanceHeaders()['X-XZM-Acceptance-Hash'];})));
 assert.deepEqual([a,b],['a','b']);assert.deepEqual(apiAcceptanceHeaders(),{});
 withApiAcceptance({hash:'x'},()=>{assert.deepEqual(apiAcceptanceHeaders('/acceptance/environment'),{});poisonApiAcceptance(acceptanceFailure('API_ACCEPTANCE_CHANGED','new version'));assert.throws(()=>apiAcceptanceHeaders(),{code:'API_ACCEPTANCE_CHANGED'});});
});

test('HTTP precondition rejection is typed, never retried or converted into uncertain memory write',async()=>{
 const {api}=await import('../src/apiClient.js');const old=globalThis.fetch;const current=proof();
 try{
  let calls=0;
  globalThis.fetch=async(_url,init)=>{calls++;assert.equal(init.headers['X-XZM-Acceptance-Hash'],current.hash);return new Response(JSON.stringify({detail:{code:'API_ACCEPTANCE_CHANGED',message:'changed'}}),{status:409});};
  await withApiAcceptance(current,async()=>{
   await assert.rejects(api.getProject('p'),error=>error.code==='API_ACCEPTANCE_CHANGED'&&error.retryable===false);
   await assert.rejects(api.getProject('p'),{code:'API_ACCEPTANCE_CHANGED'});
  });assert.equal(calls,1);
  await withApiAcceptance(current,()=>assert.rejects(api.putMemoryFileCas({path:'/memories/projects/p/a.md',content:'stale'}),{code:'API_ACCEPTANCE_CHANGED'}));
  assert.equal(calls,2);
 }finally{globalThis.fetch=old;}
});

test('lease abort cannot erase an already observed non-retryable API version rejection',async t=>{
 const {api}=await import('../src/apiClient.js');const {runAgentJob}=await import('../src/runSession.js');
 t.mock.method(api,'getAcceptanceEnvironment',async()=>proof());
 t.mock.method(api,'agentChat',async()=>assert.fail('version rejection must stop before model work'));
 let calls=0;
 await assert.rejects(runAgentJob({job:{id:'j',projectId:'p',payload:{}},run:{id:'r',agentId:'orch.writing',inputJson:{}},publish(){},
  checkAdmission:async()=>{calls++;if(calls>1){poisonApiAcceptance(acceptanceFailure('API_ACCEPTANCE_CHANGED','API changed during heartbeat'));throw new Error('lease_unverified');}}
 }),error=>error.code==='API_ACCEPTANCE_CHANGED'&&error.retryable===false&&jobRetryDecision(error,0,2).retry===false);
});
