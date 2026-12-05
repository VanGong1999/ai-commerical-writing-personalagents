import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../src/apiClient.js';
import {createWritingTools} from '../src/tools.js';
import {createLedgerReadCache} from '../src/ledgerReadCache.js';
const path='/memories/projects/p/bible/world.md';
const parse=out=>JSON.parse(out.content[0].text);
const tools=()=>createWritingTools({projectId:'p',parentAgentId:'me',allowlist:['memory_get','bible_read','payoff_ledger_read','payoff_ledger'],securityMode:'yolo',publish:()=>{}});

test('versioned bounded memory reads share exact-repeat references across aliases and allow explicit reread',async()=>{
 const old=api.getMemoryPage;let calls=[];
 try{
  api.getMemoryPage=async(p,opts)=>{calls.push([p,opts]);return{path:p,hash:'v1',contentHash:'v1',content:'目标7319',charOffset:9900,endCharOffset:9906,totalChars:10000,nextCharOffset:9906,truncated:true,matched:true,matchCharOffset:9900,isHypothesis:true,sourceRunId:'origin'};};
  const list=tools();const read=(name,id,args={})=>list.find(t=>t.name===name).execute(id,{path,query:'目标',...args}).then(parse);
  const first=await read('memory_get','one');assert.equal(first.content,'目标7319');
  const repeat=await read('bible_read','two');assert.equal(repeat.repeated,true);assert.equal(repeat.previousToolCallId,'one');assert.equal(repeat.content,undefined);
  assert.equal((await read('bible_read','three',{reread:true})).content,'目标7319');
  assert.equal(calls[0][1].project_id,'p');assert.equal(calls[0][1].agent_id,'me');assert.equal(calls[0][1].query,'目标');
 }finally{api.getMemoryPage=old;}
});

test('memory infrastructure failure is never reported as missing file',async()=>{
 const old=api.getMemoryPage;
 try{api.getMemoryPage=async()=>{throw new Error('503 unavailable');};for(const name of ['memory_get','bible_read']){const out=await tools().find(t=>t.name===name).execute('read',{path});assert.match(JSON.stringify(out),/503/);assert.doesNotMatch(JSON.stringify(out),/memory_not_found/);};}
 finally{api.getMemoryPage=old;}
});

test('real memory page shape supports partial overlap reuse across memory_get and bible_read',async()=>{
 const old=api.getMemoryPage;
 const body='中😀文。'.repeat(1000),chars=[...body],hash='a'.repeat(64);
 try{
  api.getMemoryPage=async(p,opts)=>{const start=opts.char_offset||0,end=start+1200;return{path:p,hash,contentHash:hash,
   offsetUnit:'unicode_codepoint',content:chars.slice(start,end).join(''),charOffset:start,endCharOffset:end,
   nextCharOffset:end,totalChars:chars.length,writeHashVerified:true,isHypothesis:false,sourceRunId:'origin'};};
  const list=tools(),read=(name,id,charOffset,extra={})=>list.find(t=>t.name===name).execute(id,{path,charOffset,...extra}).then(parse);
  await read('memory_get','one',0);
  const sparse=await read('bible_read','two',600);
  assert.equal(sparse.content,undefined);assert.equal(sparse.sparse,true);
  assert.deepEqual(sparse.textSegments,[{offset:1200,endCharOffset:1800,text:chars.slice(1200,1800).join('')}]);
  assert.equal(sparse.hash,hash);assert.equal(sparse.writeHashVerified,true);assert.equal(sparse.sourceRunId,'origin');
  assert.equal(sparse.charOffset,600);assert.equal(sparse.nextCharOffset,1800);
  assert.equal((await read('memory_get','three',600,{reread:true})).content,chars.slice(600,1800).join(''));
 }finally{api.getMemoryPage=old;}
});

test('ledger reads use bounded endpoint, preserve late-entry identity, and deduplicate full entries',async()=>{
 const old=api.getLedgerPage,oldFull=api.getMemoryFile;let full=0;
 try{
  api.getMemoryFile=async()=>{full++;throw new Error('must not fetch full ledger');};
  api.getLedgerPage=async(p,opts)=>{assert.equal(opts.query,'R77');assert.equal(opts.entry_offset,12);return{path:p,hash:'v1',contentHash:'v1',totalEntries:20000,matchedEntries:1,entryOffset:12,entries:[{id:'F19999',entryIndex:19999,text:'R77:7319'}],overdue:['F19999'],overdueCount:20000};};
  const tool=tools().find(t=>t.name==='payoff_ledger_read');const args={query:'R77',entryOffset:12,currentEp:5};
  const first=parse(await tool.execute('one',args));assert.equal(first.entries[0].entryIndex,19999);
  const again=parse(await tool.execute('two',args));assert.equal(again.repeated,true);assert.equal(again.entries,undefined);assert.equal(again.previousToolCallId,'one');assert.equal(full,0);
 }finally{api.getLedgerPage=old;api.getMemoryFile=oldFull;}
});

test('ledger text ranges reuse across queries while current episode metadata stays fresh',async()=>{
 const original=api.getLedgerPage,chars=[...('中😀文。'.repeat(1000))];let version='a'.repeat(64),calls=0;
 try{
  api.getLedgerPage=async(path,opts)=>{calls++;const start=opts.text_offset || 0,end=start+1000,overdue=opts.current_ep>5;
   return {path,contentHash:version,hash:version,offsetUnit:'unicode_codepoint',currentEp:opts.current_ep,
    query:opts.query ?? null,totalEntries:2,totalOpen:2,overdueCount:overdue?1:0,overdue:overdue?['hook']:[],healthy:!overdue,
    entries:[{id:'hook',entryIndex:opts.entry_index || 0,status:'open',dueEp:5,text:chars.slice(start,end).join(''),
      textCharOffset:start,endTextCharOffset:end,nextTextCharOffset:end,totalTextChars:chars.length,textTruncated:true}],returnedCount:1};};
  const tool=tools().find(t=>t.name==='payoff_ledger_read');
  const read=(id,args)=>tool.execute(id,{entryIndex:0,textLimit:1000,...args}).then(parse);
  const first=await read('first',{currentEp:2,textOffset:0});assert.equal(first.overdueCount,0);
  const second=await read('second',{currentEp:8,textOffset:500});
  assert.equal(second.overdueCount,1);assert.deepEqual(second.overdue,['hook']);assert.equal(second.healthy,false);
  assert.equal(second.entries[0].text,undefined);assert.equal(second.entries[0].sparse,true);
  assert.deepEqual(second.entries[0].textSegments,[{offset:1000,endCharOffset:1500,text:chars.slice(1000,1500).join('')}]);
  const third=await read('third',{currentEp:9,textOffset:500,query:'中'});
  assert.equal(third.currentEp,9);assert.equal(third.query,'中');assert.equal(third.entries[0].repeated,true);
  assert.equal(third.entries[0].text,undefined);
  assert.equal((await read('fourth',{currentEp:8,textOffset:500,reread:true})).entries[0].text,chars.slice(500,1500).join(''));
  version='b'.repeat(64);assert.equal((await read('new-version',{currentEp:8,textOffset:500})).entries[0].text.length>0,true);
  assert.equal((await read('other-entry',{entryIndex:1,currentEp:8,textOffset:500})).entries[0].text.length>0,true);
  assert.equal(calls,6);
 }finally{api.getLedgerPage=original;}
});

test('ledger metadata-heavy pages remain bounded without dropping current entries',()=>{
 const read=createLedgerReadCache(['p','me']);
 const page={path:'/memories/projects/p/foreshadow_ledger.json',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',
  currentEp:2,overdueCount:0,overdue:[],title:'',entries:Array.from({length:40},(_,i)=>({id:'F'+i,entryIndex:i,
   status:'open',text:'中',textCharOffset:0,endTextCharOffset:1,nextTextCharOffset:null,totalTextChars:1}))};
 page.title='x'.repeat(8192-Buffer.byteLength(JSON.stringify(page)));
 assert.equal(Buffer.byteLength(JSON.stringify(page)),8192);
 read(page,'first');const result=read({...page,currentEp:8},'second');
 assert.ok(Buffer.byteLength(JSON.stringify(result))<=8192);
 assert.equal(result.currentEp,8);assert.equal(result.entries.length,40);
 assert.ok(result.entries.every(entry=>entry.text==='中'));
});

test('ledger permission loss is checked even after a successful cached body read',async()=>{
 const original=api.getLedgerPage;let denied=false,calls=0;
 try{
  api.getLedgerPage=async path=>{calls++;if(denied)throw Error('403 scope revoked');return {path,contentHash:'a'.repeat(64),
   offsetUnit:'unicode_codepoint',entries:[{id:'F',entryIndex:0,text:'中'.repeat(1000),textCharOffset:0,endTextCharOffset:1000}]};};
  const tool=tools().find(t=>t.name==='payoff_ledger_read');
  await tool.execute('first',{});denied=true;
  const result=parse(await tool.execute('second',{}));
  assert.equal(result.ok,false);assert.notEqual(result.repeated,true);assert.equal(result.entries,undefined);
  assert.match(JSON.stringify(result),/403 scope revoked/);assert.equal(calls,2);
 }finally{api.getLedgerPage=original;}
});

test('a fresh tool instance restores only model-visible literal memory pages',async()=>{
 const original=api.getMemoryPage;let calls=0;
 try{
  api.getMemoryPage=async()=>{calls++;return {path,contentHash:'a'.repeat(64),hash:'a'.repeat(64),
   content:'中😀文。'.repeat(300),charOffset:0,endCharOffset:1200,nextCharOffset:1200,totalChars:3000,offsetUnit:'unicode_codepoint'};};
  const firstTools=tools();const first=await firstTools.find(t=>t.name==='memory_get').execute('first',{path});
  const history=[{role:'assistant',tool_calls:[{id:'first',function:{name:'memory_get',arguments:JSON.stringify({path})}}]},
   {role:'tool',tool_call_id:'first',content:first.content[0].text}];
  const restored=tools();restored._setReadContext?.(history);
  const value=parse(await restored.find(t=>t.name==='bible_read').execute('restored',{path}));
  assert.equal(value.repeated,true);assert.equal(value.previousToolCallId,'first');assert.equal(value.content,undefined);
  assert.equal(calls,2);
 }finally{api.getMemoryPage=original;}
});

test('read cache loses coverage when the actual model context no longer contains its body',async()=>{
 const original=api.getMemoryPage;
 try{
  api.getMemoryPage=async()=>({path,contentHash:'a'.repeat(64),hash:'a'.repeat(64),content:'中'.repeat(1200),
   charOffset:0,endCharOffset:1200,totalChars:3000,offsetUnit:'unicode_codepoint'});
  const list=tools(),read=list.find(t=>t.name==='memory_get');await read.execute('first',{path});
  list._setReadContext?.([]);
  const value=parse(await read.execute('after-compaction',{path}));
  assert.equal(value.content,'中'.repeat(1200));assert.notEqual(value.repeated,true);
 }finally{api.getMemoryPage=original;}
});

test('large ledger write returns a bounded durable receipt without echoing the complete input',async()=>{
 const names=['getMemoryFile','putMemoryFileCas'];const old=Object.fromEntries(names.map(n=>[n,api[n]]));
 try{
  api.getMemoryFile=async()=>{throw new Error('404 missing');};
  api.putMemoryFileCas=async body=>({path:body.path,hash:(await import('node:crypto')).createHash('sha256').update(body.content).digest('hex')});
  const tool=tools().find(t=>t.name==='payoff_ledger');
  const out=parse(await tool.execute('write',{action:'replace',entries:Array.from({length:1000},(_,i)=>({id:`F${i}`,text:'中文'.repeat(100),status:'open'})),currentEp:5}));
  assert.ok(Buffer.byteLength(JSON.stringify(out))<=8192);assert.equal(out.totalEntries,1000);assert.match(out.hash,/^[0-9a-f]{64}$/);assert.equal(out.entries,undefined);
 }finally{Object.assign(api,old);}
});
