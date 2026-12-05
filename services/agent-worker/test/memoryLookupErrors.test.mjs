import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../src/apiClient.js';
import {createWritingTools} from '../src/tools.js';
import {acceptanceFailure} from '../src/apiAcceptanceContext.js';
const parse=out=>JSON.parse(out.content[0].text);
const make=signal=>createWritingTools({projectId:'p',runId:'r',publish(){},signal,allowlist:['memory_search','memory_grep','memory_list']}).filter(tool=>['memory_search','memory_grep','memory_list'].includes(tool.name));

test('backend failures are bounded errors, never empty search/grep/list successes',async()=>{
 const original={searchMemory:api.searchMemory,memoryTree:api.memoryTree};
 try{
  const failure=async()=>{throw Error('500 /memory/search?secret=PRIVATE_QUERY '+ 'PRIVATE_CREDENTIAL'.repeat(1000));};
  api.searchMemory=failure;api.memoryTree=failure;
  for(const tool of make()){
   const out=await tool.execute('failure',{query:'PRIVATE_QUERY'}),data=parse(out);
   assert.equal(out.isError,true,tool.name);assert.equal(data.ok,false);
   assert.equal(data.error,'memory_lookup_unavailable');assert.equal(data.sourceStatus,500);
   assert.equal(data.retryable,true);assert.equal(data.hits,undefined);assert.equal(data.files,undefined);
   assert.ok(Buffer.byteLength(out.content[0].text)<1500);
   assert.doesNotMatch(JSON.stringify(out),/PRIVATE_QUERY|PRIVATE_CREDENTIAL/);
  }
 }finally{Object.assign(api,original);}
});

test('empty successful arrays remain empty, malformed response is a protocol error',async()=>{
 const original={searchMemory:api.searchMemory,memoryTree:api.memoryTree};
 try{
  api.searchMemory=async()=>[];api.memoryTree=async()=>[];
  for(const tool of make()){
   const empty=parse(await tool.execute('empty',{query:'absent'}));
   assert.equal(empty.ok,undefined);
   assert.equal(empty.error,undefined);
   assert.equal((empty.hits || empty.files).length,0);
  }
  for(const invalid of [null,{},[null],[{path:'/memories/projects/p/a',content:{fake:true}}]]){
   api.searchMemory=async()=>invalid;api.memoryTree=async()=>invalid;
   for(const tool of make()){
    const error=parse(await tool.execute('invalid',{query:'absent'}));
    assert.equal(error.error,'invalid_memory_lookup_response');assert.equal(error.retryable,false);
   }
  }
 }finally{Object.assign(api,original);}
});

test('API acceptance, ledger failures and cancellation cannot be disguised as a source outage',async()=>{
 const original={searchMemory:api.searchMemory,memoryTree:api.memoryTree};
 try{
  for(const error of [acceptanceFailure('API_ACCEPTANCE_CHANGED','changed'),Object.assign(Error('ledger'),{code:'RUN_STEP_PERSIST_FAILED'}),new DOMException('aborted','AbortError')]){
   api.searchMemory=async()=>{throw error};api.memoryTree=async()=>{throw error};
   for(const tool of make())await assert.rejects(tool.execute('fatal',{}),caught=>caught===error);
  }
  const controller=new AbortController(),reason=Error('paused');controller.abort(reason);
  api.searchMemory=async()=>{throw Error('network')};api.memoryTree=async()=>{throw Error('network')};
  for(const tool of make(controller.signal))await assert.rejects(tool.execute('paused',{}),caught=>caught===reason);
 }finally{Object.assign(api,original);}
});

test('read-only search POST retries network rejection and cancels backoff promptly',async()=>{
 const previous=globalThis.fetch;let calls=0;
 try{
  globalThis.fetch=async()=>{calls++;if(calls===1)throw TypeError('fetch failed');return new Response('[]',{status:200});};
  assert.deepEqual(await api.searchMemory('q',{projectId:'p'}),[]);assert.equal(calls,2);
  const controller=new AbortController(),reason=Error('paused');calls=0;
  globalThis.fetch=async()=>{calls++;setTimeout(()=>controller.abort(reason),5);throw TypeError('fetch failed');};
  const started=Date.now();
  await assert.rejects(api.searchMemory('q',{projectId:'p',signal:controller.signal}),caught=>caught===reason);
  assert.ok(Date.now()-started<500);assert.equal(calls,1);
 }finally{globalThis.fetch=previous;}
});

test('malformed successful HTTP memory JSON is a nonretryable protocol failure',async()=>{
 const original=globalThis.fetch;
 try{
  for(const body of ['<html>service failed</html>','{','']){
   let requests=0;globalThis.fetch=async()=>{requests++;return new Response(body,{status:200});};
   for(const tool of make()){
    const value=parse(await tool.execute('invalid-json',{query:'secret'}));
    assert.equal(value.error,'invalid_memory_lookup_response');assert.equal(value.retryable,false);
   }
   assert.equal(requests,3);
  }
 }finally{globalThis.fetch=original;}
});

test('HTTP rejection with transport-looking query text is never retried as a network failure',async()=>{
 const original=globalThis.fetch;let requests=0;
 try{
  globalThis.fetch=async()=>{requests++;return new Response('forbidden',{status:403});};
  await assert.rejects(api.searchMemory('aborted fetch failed'),error=>error.status===403);
  assert.equal(requests,1);
 }finally{globalThis.fetch=original;}
});
