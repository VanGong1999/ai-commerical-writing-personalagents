import test from 'node:test';
import assert from 'node:assert/strict';
import { api } from '../src/apiClient.js';
import { createWritingTools } from '../src/tools.js';

test('worker fs tools deny foreign and unbound paths before requesting API, scope allowed traversal', async () => {
 const names = ['fsLs','fsRead','fsGrep','fsFind'];
 const original = Object.fromEntries(names.map(n => [n,api[n]]));
 const calls = [];
 try {
  for (const name of names) api[name] = async (...args) => { calls.push([name,...args]); return {}; };
  const tools = createWritingTools({projectId:'p',parentAgentId:'me',publish:()=>{},allowlist:['fs_ls','fs_read','fs_grep','fs_find'],securityMode:'yolo'});
  for(const name of ['fs_ls','fs_read','fs_grep','fs_find']) {
   const tool = tools.find(t=>t.name===name);
   for(const path of ['/memories/projects/p2/bible/a.md','/memories/projects/p/procedural/other/a.md','/projects/p2','/runs','/threads','/inbox','/workspace','/memories/user/private.md']) {
    const before = calls.length;
    try { await tool.execute('deny',{path,pattern:'needle'}); } catch {}
    assert.equal(calls.length,before,name+path);
   }
   await tool.execute('allow', {path:name==='fs_read'?'/memories/projects/p/bible/a.md':undefined,pattern:'needle'});
  }
  assert.equal(calls.length,4);
  for(const [name,path,opts] of calls) {
   const scope = typeof path==='object'?path:opts;
   assert.equal(scope.project_id,'p',name);
   assert.equal(scope.agent_id,'me',name);
   if(name==='fsGrep'||name==='fsFind') assert.equal(scope.path,'/projects/p');
  }
 } finally {Object.assign(api,original);}
});

test('fs_read bounds pages, exposes cursors and avoids exact duplicate results with explicit reread', async () => {
 const original = api.fsRead;
 let version = 'v1';
 const calls = [];
 api.fsRead = async (path,opts) => { calls.push(opts); return {path,content:'1|hello',raw:'hello',contentHash:version,charOffset:0,endCharOffset:5,nextCharOffset:5,truncated:true,offsetUnit:'unicode_codepoint'}; };
 try {
  const tool = createWritingTools({projectId:'p',parentAgentId:'me',publish:()=>{},allowlist:['fs_read'],securityMode:'yolo'}).find(t=>t.name==='fs_read');
  const path='/memories/projects/p/bible/a.md';
  const first=await tool.execute('first',{path});
  const data=JSON.parse(first.content[0].text);
  assert.equal(calls[0].max_chars,12000);
  assert.equal(data.nextCharOffset,5);
  const second=await tool.execute('second',{path});
  assert.equal(JSON.parse(second.content[0].text).previousToolCallId,'first');
  assert.ok(!second.content[0].text.includes('hello'));
  assert.equal(second.details.contentHash,'v1');
  const repeatedAgain=await tool.execute('second-again',{path});
  assert.equal(JSON.parse(repeatedAgain.content[0].text).previousToolCallId,'first');
  const reread=await tool.execute('third',{path,reread:true});
  assert.equal(JSON.parse(reread.content[0].text).content,'1|hello');
  version='v2';
  const changed=await tool.execute('fourth',{path,char_offset:5,expected_hash:'v1',max_chars:900000});
  assert.equal(JSON.parse(changed.content[0].text).contentHash,'v2');
  assert.equal(calls.at(-1).char_offset,5);
  assert.equal(calls.at(-1).expected_hash,'v1');
  assert.equal(calls.at(-1).max_chars,12000);
 } finally { api.fsRead=original; }
});

test('versioned fs_read uses raw Unicode ranges, shares memory evidence, and never duplicates body in details',async()=>{
 const original={fsRead:api.fsRead,getMemoryPage:api.getMemoryPage};
 const chars=[...('中😀文\r\n'.repeat(600))],hash='a'.repeat(64),path='/memories/projects/p/bible/a.md';
 const page=start=>({path,raw:chars.slice(start,start+1200).join(''),content:'7|NUMBERED_DISPLAY_MUST_NOT_BECOME_SOURCE',
  charOffset:start,endCharOffset:start+1200,offset:7,totalChars:chars.length,nextCharOffset:start+1200,
  offsetUnit:'unicode_codepoint',contentHash:hash});
 try{
  api.fsRead=async(p,opts)=>page(opts.char_offset || 0);
  api.getMemoryPage=async(p,opts)=>{const out=page(opts.char_offset || 0);return{...out,raw:undefined,
   content:out.raw,hash,writeHashVerified:true};};
  const list=createWritingTools({projectId:'p',parentAgentId:'me',publish(){},allowlist:['fs_read','memory_get']});
  const read=(name,id,args)=>list.find(t=>t.name===name).execute(id,{path,...args});
  const first=await read('fs_read','first',{char_offset:0});const firstValue=JSON.parse(first.content[0].text);
  assert.equal(firstValue.content,chars.slice(0,1200).join(''));assert.equal(firstValue.contentFormat,'raw');
  assert.equal(firstValue.offset,7);assert.equal(first.details.content,undefined);assert.equal(first.details.raw,undefined);
  const second=JSON.parse((await read('fs_read','second',{char_offset:600})).content[0].text);
  assert.equal(second.sparse,true);assert.equal(second.content,undefined);
  assert.deepEqual(second.textSegments,[{offset:1200,endCharOffset:1800,text:chars.slice(1200,1800).join('')}]);
  const memory=JSON.parse((await read('memory_get','third',{charOffset:600})).content[0].text);
  assert.equal(memory.repeated,true);assert.equal(memory.content,undefined);assert.equal(memory.writeHashVerified,true);
  const reread=JSON.parse((await read('fs_read','fourth',{char_offset:600,reread:true})).content[0].text);
  assert.equal(reread.content,chars.slice(600,1800).join(''));assert.equal(reread.contentFormat,'raw');
 }finally{Object.assign(api,original);}
});

test('VFS metadata at the API byte ceiling cannot overflow the final tool response',async()=>{
 const original=api.fsRead;
 const page={path:'/memories/projects/p/bible/a.md',raw:'x',content:'1|x',title:'',contentHash:'a'.repeat(64),
  charOffset:0,endCharOffset:1,nextCharOffset:null,offset:1,offsetUnit:'unicode_codepoint'};
 page.title='x'.repeat(8192-Buffer.byteLength(JSON.stringify(page)));
 assert.equal(Buffer.byteLength(JSON.stringify(page)),8192);
 try{
  api.fsRead=async()=>page;
  const tool=createWritingTools({projectId:'p',parentAgentId:'me',publish(){},allowlist:['fs_read']}).find(t=>t.name==='fs_read');
  const result=await tool.execute('ceiling',{path:page.path});
  assert.ok(Buffer.byteLength(result.content[0].text)<=8192);
  assert.equal(JSON.parse(result.content[0].text).ok,false);
  page.title='';
  const next=JSON.parse((await tool.execute('after-rejection',{path:page.path})).content[0].text);
  assert.equal(next.content,'x');assert.equal(next.overlapChars,0);
 }finally{api.fsRead=original;}
});

test('clearing visible context also clears legacy VFS exact-page references',async()=>{
 const original=api.fsRead;
 try{
  api.fsRead=async path=>({path,content:'1|legacy',raw:'legacy',contentHash:'v1',charOffset:0,endCharOffset:6});
  const list=createWritingTools({projectId:'p',parentAgentId:'me',publish(){},allowlist:['fs_read']});
  const read=list.find(t=>t.name==='fs_read'),path='/memories/projects/p/bible/legacy.md';
  await read.execute('first',{path});list._setReadContext?.([]);
  const result=JSON.parse((await read.execute('after-context-loss',{path})).content[0].text);
  assert.equal(result.content,'1|legacy');assert.notEqual(result.repeated,true);
 }finally{api.fsRead=original;}
});
