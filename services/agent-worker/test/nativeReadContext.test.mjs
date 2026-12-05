import test from 'node:test';
import assert from 'node:assert/strict';
import {nativeReadFrames,verifyNativeReadReferences} from '../src/nativeReadContext.js';
import {microCompactToolResults} from '@xiezuomanju/agent-runtime';
import {fitRequestContext} from '../src/contextCompaction.js';

const scope=['p','me'];
const data=()=>({path:'/memories/projects/p/bible/a.md',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',
 charOffset:0,endCharOffset:1200,content:'中'.repeat(1200)});
const pair=(id,value,name='memory_get')=>[{role:'assistant',tool_calls:[{id,function:{name,arguments:'{}'}}]},
 {role:'tool',tool_call_id:id,content:JSON.stringify(value)}];

test('only causal literal bodies seed ranges; user copies and excerpts do not',()=>{
 const page=data(),history=pair('first',page);
 assert.equal(nativeReadFrames(history,scope)[0].views[0].literals[0].text,page.content);
 assert.equal(nativeReadFrames([{role:'user',content:JSON.stringify(page)}],scope).length,0);
 assert.equal(nativeReadFrames(pair('first',page,'list_projects'),scope).length,0);
 assert.equal(nativeReadFrames(pair('first',{excerpt:page.content,contentHash:page.contentHash}),scope).length,0);
});

test('missing source bodies invalidate refs, but same-batch parallel forward references are valid',()=>{
 const first=data(),{content,...metadata}=first;
 const repeated={...metadata,repeated:true,previousToolCallId:'source'};
 const missing=verifyNativeReadReferences(pair('repeat',repeated),scope);
 assert.equal(JSON.parse(missing.at(-1).content).error,'read_evidence_compacted');
 const parallel=[{role:'assistant',tool_calls:[{id:'repeat',function:{name:'memory_get',arguments:'{}'}},
  {id:'source',function:{name:'bible_read',arguments:'{}'}}]},
  {role:'tool',tool_call_id:'repeat',content:JSON.stringify(repeated)},
  {role:'tool',tool_call_id:'source',content:JSON.stringify(first)}];
 assert.equal(verifyNativeReadReferences(parallel,scope),parallel);
 const future=[...pair('repeat',repeated),...pair('source',first)];
 assert.equal(JSON.parse(verifyNativeReadReferences(future,scope)[1].content).needsReread,true);
});

test('micro compaction preserves only explicitly proven bounded read packets',()=>{
 const history=[...pair('first',data()),...pair('other',{result:'x'.repeat(3000)},'list_projects')];
 const proofs=new Set(nativeReadFrames(history,scope).map(frame=>frame.message));
 const result=microCompactToolResults(history,1200,message=>proofs.has(message));
 assert.equal(result[1].content,history[1].content);
});

test('request fitting validates read references before and after forced compaction',async()=>{
 const {content,...metadata}=data(),missing=pair('repeat',{...metadata,repeated:true,previousToolCallId:'source'});
 const options={tools:[],budget:{windowTokens:5000,outputTokens:1000,marginTokens:0},
  prepare:messages=>verifyNativeReadReferences(messages,scope)};
 const direct=await fitRequestContext({...options,messages:missing,compact(){throw Error('unneeded');}});
 assert.equal(JSON.parse(direct.messages.at(-1).content).error,'read_evidence_compacted');
 const compacted=await fitRequestContext({...options,messages:[{role:'user',content:'x'.repeat(20000)},...missing],
  compact:async()=>({messages:missing,event:{kind:'compaction'}})});
 assert.equal(JSON.parse(compacted.messages.at(-1).content).error,'read_evidence_compacted');
});

test('removing an oversized sparse body invalidates later references in the same preparation',()=>{
 const sparse={path:'/memories/projects/p/foreshadow_ledger.json',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',padding:'',
  entries:[{id:'hook',entryIndex:0,textCharOffset:0,endTextCharOffset:2000,sparse:true,
   textSegments:[{offset:1000,endCharOffset:2000,text:'中'.repeat(1000)}],
   reusedRanges:[{offset:0,endCharOffset:1000,previousToolCallId:'absent'}]}]};
 sparse.padding='x'.repeat(8192-Buffer.byteLength(JSON.stringify(sparse)));
 const repeated={path:sparse.path,contentHash:sparse.contentHash,offsetUnit:'unicode_codepoint',
  entries:[{id:'hook',entryIndex:0,textCharOffset:1000,endTextCharOffset:2000,repeated:true,previousToolCallId:'sparse'}]};
 const messages=[...pair('sparse',sparse,'payoff_ledger_read'),...pair('repeat',repeated,'payoff_ledger_read')];
 const result=verifyNativeReadReferences(messages,scope);
 assert.equal(JSON.parse(result[1].content).entries,undefined);
 assert.equal(JSON.parse(result[3].content).error,'read_evidence_compacted');
 assert.deepEqual(verifyNativeReadReferences(result,scope),result);
});

test('ambiguous result IDs cannot bypass validation of their own missing references',()=>{
 const first=data(),{content,...metadata}=first;
 const history=[...pair('duplicate',first),...pair('duplicate',{...metadata,repeated:true,
  previousToolCallId:'absent',readComplete:true})];
 const result=JSON.parse(verifyNativeReadReferences(history,scope).at(-1).content);
 assert.equal(result.error,'read_evidence_compacted');assert.equal(result.readComplete,false);
});

test('unversioned durable read references conservatively require reread',()=>{
 for(const name of ['fs_read','memory_get','payoff_ledger_read']){
  const old={path:'/memories/projects/p/bible/a.md',contentHash:'v1',repeated:true,previousToolCallId:'gone'};
  const result=JSON.parse(verifyNativeReadReferences(pair('legacy',old,name),scope).at(-1).content);
  assert.equal(result.error,'read_evidence_compacted',name);assert.equal(result.needsReread,true,name);
 }
});

test('implicit ledger audit is decoded but an implicit replacement cannot seed reads',()=>{
 const ledger={path:'/memories/projects/p/foreshadow_ledger.json',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',
  entries:[{id:'hook',entryIndex:0,text:'中'.repeat(1200),textCharOffset:0,endTextCharOffset:1200}]};
 assert.equal(nativeReadFrames(pair('audit',ledger,'payoff_ledger'),scope).length,1);
 const write=pair('replace',ledger,'payoff_ledger');
 write[0].tool_calls[0].function.arguments=JSON.stringify({entries:[{id:'hook',text:'replace'}]});
 assert.equal(nativeReadFrames(write,scope).length,0);
 const repeated={...ledger,entries:[{id:'hook',entryIndex:0,textCharOffset:0,endTextCharOffset:1200,repeated:true,previousToolCallId:'gone'}]};
 assert.equal(JSON.parse(verifyNativeReadReferences(pair('audit',repeated,'payoff_ledger'),scope).at(-1).content).needsReread,true);
});

test('failed replay bodies and duplicate same-batch declarations cannot establish literal read proof',()=>{
 const failed=pair('failed',data());failed[1].failedRead=true;
 assert.equal(nativeReadFrames(failed,scope).length,0);
 const duplicate=pair('same',data());
 duplicate[0].tool_calls.unshift({id:'same',function:{name:'memory_write',arguments:'{}'}});
 assert.ok(nativeReadFrames(duplicate,scope).every(frame=>frame.ambiguous));
});

test('same-batch duplicate declarations mark a literal receipt ambiguous',()=>{
 const duplicate=pair('same',data());
 duplicate[0].tool_calls.unshift({id:'same',function:{name:'memory_write',arguments:'{}'}});
 assert.ok(nativeReadFrames(duplicate,scope).every(frame=>frame.ambiguous));
});

test('adjacent duplicate receipts are ambiguous even after the pending call was consumed',()=>{
 const duplicate=pair('same',data());duplicate.push({...duplicate[1]});
 assert.ok(nativeReadFrames(duplicate,scope).every(frame=>frame.ambiguous));
});

test('negative bounded source packets without replay flags cannot seed literal coverage',()=>{
 for(const flag of [{ok:false},{isError:true},{error:'source_failed'}]){
  assert.equal(nativeReadFrames(pair('failed',{...data(),...flag}),scope).length,0);
 }
});

test('separate provider rounds reusing IDs retain native literal read proof',()=>{
 const first=data();
 const second={...first,charOffset:1200,endCharOffset:2400,content:'文'.repeat(1200)};
 const history=[...pair('same',first),...pair('same',second)];
 const frames=nativeReadFrames(history,scope);
 assert.equal(frames.length,2);
 assert.ok(frames.every(frame=>!frame.ambiguous));
 const {content,...metadata}=first;
 const withReference=[...history,...pair('current',{...metadata,repeated:true,previousToolCallId:'same'})];
 assert.equal(verifyNativeReadReferences(withReference,scope),withReference);
});
