import test from 'node:test';
import assert from 'node:assert/strict';
import {createReadPageCache} from '../src/readPageCache.js';
import {createWritingTools} from '../src/tools.js';
import {api} from '../src/apiClient.js';
const parse=out=>JSON.parse(out.content[0].text);
const page=(offset=0,end=1000,hash='a'.repeat(64))=>({source:'documents',sourceId:'documents:doc',docId:'doc',contentHash:hash,
 offsetUnit:'unicode_codepoint',offset,endCharOffset:end,totalChars:10000,nextOffset:end,text:'中'.repeat(end-offset)});

test('KB exact and covered ranges reuse references, while reread and changed versions deliver text',()=>{
 const read=createReadPageCache();
 assert.equal(read(page(),'one').text.length,1000);
 const covered=read(page(200,800),'two');assert.equal(covered.repeated,true);assert.equal(covered.text,undefined);assert.equal(covered.previousToolCallId,'one');
 const overlapping=read(page(800,1500),'three');assert.equal(overlapping.text,undefined);assert.equal(overlapping.overlapChars,200);assert.equal(overlapping.newChars,500);
 assert.equal(overlapping.sparse,true);assert.deepEqual(overlapping.textSegments,[{offset:1000,endCharOffset:1500,text:'中'.repeat(500)}]);
 assert.deepEqual(overlapping.reusedRanges,[{offset:800,endCharOffset:1000,previousToolCallId:'one'}]);
 assert.equal(read(page(200,800),'four',{reread:true}).text.length,600);
 assert.equal(read(page(200,800,'b'.repeat(64)),'five').text.length,600);
 assert.equal(read({...page(200,800),authorizationVersion:'new'},'six').text.length,600);
});

test('uploaded kb_read is bounded and refetches before deduplication, with explicit reread',async t=>{
 const calls=t.mock.method(api,'getKbDocText',async(id,opts)=>{assert.equal(id,'doc');assert.equal(opts.query,'锚点');assert.equal(opts.max_bytes,7600);return page();});
 const list=createWritingTools({projectId:'p',allowlist:['kb_read'],publish(){}});const read=list.find(x=>x.name==='kb_read');
 assert.equal(parse(await read.execute('one',{docId:'doc',sourceScope:'documents',query:'锚点'})).text.length,1000);
 const repeat=parse(await read.execute('two',{docId:'doc',sourceScope:'documents',query:'锚点'}));assert.equal(repeat.repeated,true);assert.equal(repeat.text,undefined);
 assert.equal(parse(await read.execute('three',{docId:'doc',sourceScope:'documents',query:'锚点',reread:true})).text.length,1000);
 assert.equal(calls.mock.callCount(),3);
});

test('an explicitly requested methodology source never falls through to an uploaded document with the same ID',async t=>{
 t.mock.method(api,'getKnowledgeDoc',async()=>{throw Error('404 missing methodology');});
 const uploaded=t.mock.method(api,'getKbDocText',async()=>page());
 const tool=createWritingTools({projectId:'p',allowlist:['kb_read'],publish(){}}).find(x=>x.name==='kb_read');
 const result=parse(await tool.execute('one',{docId:'doc',sourceScope:'methodology'}));
 assert.equal(result.ok,false);assert.equal(uploaded.mock.callCount(),0);
});

test('legacy text pages without source version proof never become reusable range evidence',()=>{
 const read=createReadPageCache();const legacy={docId:'doc',offset:0,text:'未版本化原文'};
 assert.equal(read(legacy,'one').text,legacy.text);
 assert.equal(read(legacy,'two').text,legacy.text);
});

test('partial overlaps return all Unicode gaps and retain original text-call provenance',()=>{
 const read=createReadPageCache();
 const source=Array.from({length:1800},(_,i)=>['中','😀','文','\r','\n'][i%5]);
 const at=(start,end)=>({...page(start,end),text:source.slice(start,end).join('')});
 read(at(0,400),'first');read(at(800,1200),'second');
 const mixed=read(at(0,1600),'gaps');
 assert.equal(mixed.sparse,true);
 assert.deepEqual(mixed.textSegments,[{offset:400,endCharOffset:800,text:source.slice(400,800).join('')},
  {offset:1200,endCharOffset:1600,text:source.slice(1200,1600).join('')}]);
 assert.deepEqual(mixed.reusedRanges,[{offset:0,endCharOffset:400,previousToolCallId:'first'},
  {offset:800,endCharOffset:1200,previousToolCallId:'second'}]);
 assert.equal(mixed.nextOffset,1600);assert.equal(mixed.overlapChars,800);assert.equal(mixed.newChars,800);
 assert.equal(read(at(0,400),'original').previousToolCallId,'first');
 assert.equal(read(at(400,800),'fresh').previousToolCallId,'gaps');
 assert.equal(read(at(0,1600),'explicit',{reread:true}).text,source.slice(0,1600).join(''));
 assert.ok(Buffer.byteLength(JSON.stringify(mixed))<Buffer.byteLength(JSON.stringify(at(0,1600))));
});

test('tiny partial overlaps return full text when sparse metadata would cost more',()=>{
 const read=createReadPageCache();read(page(0,2),'first');
 const result=read(page(1,5),'second');
 assert.equal(result.text,'中'.repeat(4));assert.equal(result.sparse,undefined);
});

test('scoped knowledge reads revalidate authorization before returning a cached page',async t=>{
 let authorized=true;
 const calls=t.mock.method(api,'knowledgePage',async(...args)=>{
  assert.equal(args[5],'authorization-v1');
  if(!authorized)throw Error('409 authorization changed');
  return page();
 });
 const tool=createWritingTools({projectId:'p',runId:'run',jobId:'job',parentAgentId:'adviser',
  knowledge:{version:'authorization-v1',documentIds:['doc']},allowlist:['kb_read'],publish(){}}).find(x=>x.name==='kb_read');
 assert.equal(parse(await tool.execute('one',{docId:'doc'})).authorizationVersion,'authorization-v1');
 assert.equal(parse(await tool.execute('two',{docId:'doc'})).repeated,true);
 authorized=false;
 const denied=parse(await tool.execute('three',{docId:'doc'}));
 assert.equal(denied.ok,false);assert.notEqual(denied.repeated,true);assert.equal(denied.text,undefined);assert.match(JSON.stringify(denied),/authorization changed/);
 assert.equal(calls.mock.callCount(),3);
});

for(const sourceScope of [undefined,'methodology'])test('an unavailable methodology URL containing 404 is not a missing source: '+sourceScope,async t=>{
 t.mock.method(api,'getKnowledgeDoc',async()=>{throw Error('503 /kb/knowledge/docs/doc404?offset=0 unavailable');});
 const uploaded=t.mock.method(api,'getKbDocText',async()=>({...page(),text:'UNRELATED_UPLOADED_TEXT'}));
 const tool=createWritingTools({projectId:'p',allowlist:['kb_read'],publish(){}}).find(x=>x.name==='kb_read');
 const result=parse(await tool.execute('one',{docId:'doc404',sourceScope}));
 assert.equal(uploaded.mock.callCount(),0);
 assert.match(JSON.stringify(result),/503/);assert.notEqual(result.error,'doc_not_found');
});
