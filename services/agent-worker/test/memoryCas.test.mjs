import test from 'node:test';
import assert from 'node:assert/strict';
import { api } from '../src/apiClient.js';
import { createWritingTools } from '../src/tools.js';
const path = '/memories/projects/p/bible/world.md';
const tools = () => createWritingTools({projectId:'p',parentAgentId:'me',allowlist:['memory_write','bible_write','memory_get','bible_read'],securityMode:'yolo',publish:()=>{}});
const result = out => JSON.parse(out.content[0].text);

test('CAS conflict returns winner for explicit merge without replaying stale content', async () => {
 const old = api.putMemoryFileCas; let writes=0; let winner='other agent confirmed decision';
 try {
  api.putMemoryFileCas=async body=>{writes++;if(writes===1){const error=new Error('conflict');error.code='memory_conflict';error.detail={current_hash:'winner',current_content:winner,current_content_truncated:false};throw error;}winner=body.content;return{hash:'overwritten'};};
  for(const name of ['memory_write','bible_write']) {
   writes=0;
   const out=result(await tools().find(t=>t.name===name).execute('write',{path,content:'stale replacement',expectedHash:'old'}));
   assert.equal(writes,1,name); assert.equal(out.error,'memory_conflict'); assert.equal(out.currentHash,'winner'); assert.equal(out.currentContent,winner);
   assert.equal(winner,'other agent confirmed decision');
  }
 } finally {api.putMemoryFileCas=old;}
});

test('omitted hash cannot overwrite existing files; only confirmed 404 permits new creation',async()=>{
 const oldGet=api.getMemoryPage,oldPut=api.putMemoryFileCas;let calls=0;
 try {
  api.putMemoryFileCas=async body=>{calls++;assert.equal(body.expected_hash,null);return{hash:'created'};};
  api.getMemoryPage=async()=>({hash:'current',content:'confirmed'});
  const tool=tools().find(t=>t.name==='memory_write');
  const out=result(await tool.execute('write',{path,content:'blind'}));
  assert.equal(out.error,'memory_hash_required');assert.equal(calls,0);
  api.getMemoryPage=async()=>{throw new Error('503 unavailable');};
  try {await tool.execute('write',{path,content:'blind'});}catch{}
  assert.equal(calls,0);
  api.getMemoryPage=async()=>{throw new Error('404 /memory/file: missing');};
  assert.equal(result(await tool.execute('write',{path,content:'new'})).ok,true);assert.equal(calls,1);
 }finally{api.getMemoryPage=oldGet;api.putMemoryFileCas=oldPut;}
});

test('both memory readers return version and provenance alongside paged content',async()=>{
 const oldGet=api.getMemoryPage,oldTouch=api.touchMemory;
 try {
  api.getMemoryPage=async()=>({path,hash:'version',content:'line 1',truncated:true,nextCharOffset:7,isHypothesis:true,sourceRunId:'run-origin',updatedAt:'2026-11-19'});
  api.touchMemory=async()=>null;
  for(const name of ['memory_get','bible_read']){
   const out=result(await tools().find(t=>t.name===name).execute('read',{path,limit:1}));
   assert.equal(out.hash,'version',name);assert.equal(out.isHypothesis,true,name);assert.equal(out.sourceRunId,'run-origin',name);assert.equal(out.updatedAt,'2026-11-19',name);assert.equal(out.truncated,true,name);
  }
 }finally{api.getMemoryPage=oldGet;api.touchMemory=oldTouch;}
});

test('CAS transport uncertainty and proxy errors preserve inspection requirement without retries', async()=>{
 const original=globalThis.fetch;
 try {
  for(const mode of ['network','body','proxy']) {
   let calls=0;
   globalThis.fetch=async()=>{calls++;if(mode==='network')throw new TypeError('fetch failed after commit');if(mode==='body')return {text:async()=>{throw new TypeError('stream lost');}};return new Response('gateway failed',{status:502});};
   await assert.rejects(api.putMemoryFileCas({path,content:'new',expected_hash:'old'}),e=>e.code==='mutation_result_unknown');
   assert.equal(calls,1,mode);
  }
  let calls=0;
  globalThis.fetch=async()=>{calls++;return new Response(JSON.stringify({detail:{current_hash:'winner',current_content:'newer'}}),{status:409});};
  await assert.rejects(api.putMemoryFileCas({path,content:'stale',expected_hash:'old'}),e=>e.code==='memory_conflict'&&e.detail.current_hash==='winner');
  assert.equal(calls,1);
 }finally{globalThis.fetch=original;}
});

test('all worker CAS writers reject wildcard hashes at security boundary before reads or writes',async()=>{
 const names=['getMemoryFile','putMemoryFileCas','fsWrite','fsEdit'];const old=Object.fromEntries(names.map(n=>[n,api[n]]));let calls=0;
 try{
  for(const name of names)api[name]=async()=>{calls++;return {hash:'current',content:'old'};};
  const tools=createWritingTools({projectId:'p',parentAgentId:'me',allowlist:['memory_write','bible_write','memory_merge','fs_write','fs_edit'],securityMode:'yolo',publish:()=>{}});
  for(const name of ['memory_write','bible_write','memory_merge','fs_write','fs_edit']){
   for(const field of ['expectedHash','expected_hash']){
    const out=await tools.find(t=>t.name===name).execute('wildcard',{path,content:'stale',old:'old',new:'stale',[field]:'*'});
    assert.equal(calls,0,name+field);assert.match(JSON.stringify(out),/wildcard|通配/);
   }
  }
  const internalWriter=tools._ctx._allToolsCatalog.find(t=>t.name==='memory_write');
  const internal=result(await internalWriter.execute('internal',{path,content:'stale',expectedHash:'*'}));
  assert.equal(internal.error,'memory_hash_required');assert.equal(calls,0);
 }finally{Object.assign(api,old);}
});

test('truncated conflict content is labelled preview, never promoted to complete merge input',async()=>{
 const old=api.putMemoryFileCas;
 try{
  api.putMemoryFileCas=async()=>{const e=new Error('conflict');e.code='memory_conflict';e.detail={current_hash:'winner',current_content:'汉'.repeat(1500),current_content_truncated:true,current_total_chars:100000,current_next_char_offset:1500,current_content_hash:'winner'};throw e;};
  for(const name of ['memory_write','bible_write']){
   const out=result(await tools().find(t=>t.name===name).execute('write',{path,content:'stale',expectedHash:'old'}));
   assert.equal(out.currentContent,undefined);assert.equal(out.currentContentComplete,false);assert.equal(out.currentPreview.nextCharOffset,out.currentPreview.endCharOffset);assert.ok(out.currentPreview.nextCharOffset<1500);assert.equal(out.currentPreview.totalChars,100000);assert.ok(Buffer.byteLength(JSON.stringify(out))<=8192);
  }
 }finally{api.putMemoryFileCas=old;}
});

test('missing hash checks only a bounded page and never echoes the entire existing file',async()=>{
 const oldFull=api.getMemoryFile,oldPage=api.getMemoryPage;
 try{
  api.getMemoryFile=async()=>assert.fail('preflight downloaded full memory');
  api.getMemoryPage=async(p,scope)=>{assert.equal(scope.project_id,'p');assert.equal(scope.agent_id,'me');return{path:p,hash:'current',contentHash:'current',content:'preview',charOffset:0,endCharOffset:7,totalChars:100000,nextCharOffset:7,truncated:true,readComplete:false};};
  const out=result(await tools().find(t=>t.name==='memory_write').execute('write',{path,content:'blind'}));
  assert.equal(out.error,'memory_hash_required');assert.equal(out.currentContent,undefined);assert.equal(out.currentPreview.nextCharOffset,7);assert.equal(out.attempts,0);
 }finally{api.getMemoryFile=oldFull;api.getMemoryPage=oldPage;}
});

test('all memory CAS write tools omit successful full-content echoes from model receipts',async()=>{
 const oldFull=api.getMemoryFile,oldPut=api.putMemoryFileCas;const big='汉'.repeat(100000)+'TARGET';
 try{
  api.getMemoryFile=async()=>({path,hash:'old',content:big});
  api.putMemoryFileCas=async body=>({path,hash:'new',content:body.content,updatedAt:'2026-12-05'});
  const list=createWritingTools({projectId:'p',parentAgentId:'me',allowlist:['memory_write','bible_write','memory_merge'],securityMode:'yolo',publish:()=>{}});
  for(const name of ['memory_write','bible_write','memory_merge']){
   const out=result(await list.find(t=>t.name===name).execute('write',{path,content:big,old:'TARGET',new:'PATCHED',expectedHash:'old'}));
   assert.equal(out.ok,true,name);assert.equal(out.row.content,undefined,name);assert.equal(out.row.hash,'new');assert.ok(Buffer.byteLength(JSON.stringify(out))<=8192,name);
  }
 }finally{api.getMemoryFile=oldFull;api.putMemoryFileCas=oldPut;}
});

test('memory curator can use exact patches without granting them to read-only scouts',async()=>{
 const {getAgent,resolveSubagent}=await import('@xiezuomanju/agent-runtime');
 assert.ok(getAgent('mem.curator').tools.includes('memory_merge'));
 assert.ok(!resolveSubagent('scout').toolsAllowlist.includes('memory_merge'));
});

test('complete conflict text is included only once and fits the model response budget',async()=>{
 const old=api.putMemoryFileCas;
 try{
  api.putMemoryFileCas=async()=>{const e=new Error('conflict');e.code='memory_conflict';e.detail={current_hash:'winner',current_content:'x'.repeat(4096),current_content_truncated:false,current_total_chars:4096};throw e;};
  const out=result(await tools().find(t=>t.name==='bible_write').execute('write',{path,content:'stale',expectedHash:'old'}));
  assert.equal(out.currentContentComplete,true);assert.equal(out.currentContent.length,4096);assert.ok(Buffer.byteLength(JSON.stringify(out))<=8192);
 }finally{api.putMemoryFileCas=old;}
});

test('escaped conflict previews remain bounded after model JSON serialization',async()=>{
 const old=api.putMemoryFileCas;
 try{
  for(const point of ['\\','"','\u0001','🙂']){
   api.putMemoryFileCas=async()=>{const e=new Error('conflict');e.code='memory_conflict';e.detail={current_hash:'winner',current_content:point.repeat(6000),current_content_truncated:true,current_total_chars:100000};throw e;};
   const out=result(await tools().find(t=>t.name==='bible_write').execute('write',{path,content:'stale',expectedHash:'old'}));
   assert.ok(Buffer.byteLength(JSON.stringify(out))<=8192);assert.equal(out.currentPreview.endCharOffset,[...out.currentPreview.content].length);
  }
 }finally{api.putMemoryFileCas=old;}
});

test('VFS conflict adapter preserves structured evidence without embedding an escaped JSON document in its message',async()=>{
 const old=globalThis.fetch;
 try{
  globalThis.fetch=async()=>new Response(JSON.stringify({detail:{error:'memory_conflict',current_hash:'winner',current_content:'\\'.repeat(2000),current_content_truncated:true,current_total_chars:100000}}),{status:409});
  await assert.rejects(api.fsEdit({path,old:'old',new:'new',expected_hash:'stale'}),error=>error.code==='memory_conflict'&&error.detail.current_hash==='winner'&&error.message.length<300);
 }finally{globalThis.fetch=old;}
});
