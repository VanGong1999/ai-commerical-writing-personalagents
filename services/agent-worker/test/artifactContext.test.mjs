import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../src/apiClient.js';
import {createWritingTools} from '../src/tools.js';

function tool(name) {
  return createWritingTools({projectId:'p',runId:'run',publish(){},allowlist:['artifact_list','artifact_create']}).find(t=>t.name===name);
}
const parse = response => JSON.parse(response.content[0].text);
const rows = Array.from({length:45},(_,i)=>({id:`a${i}`,projectId:'p',type:'other',title:`候选${i}`,status:'candidate',version:1,createdByRunId:'run',updatedAt:'2026-11-19',bodyMarkdown:`正文${i} `+'甲'.repeat(12000),bodyJson:{episodeNo:i,notes:'乙'.repeat(12000)}}));

test('compact artifact list paginates metadata without emitting any bodies',async()=>{
  const original=api.listArtifacts;
  try {
    api.listArtifacts=async()=>rows;
    const list=tool('artifact_list');
    const first=parse(await list.execute('first',{}));
    assert.ok(first.artifacts.length>0 && first.artifacts.length<=40);
    assert.ok(Buffer.byteLength(JSON.stringify(first))<=8192);
    assert.equal(first.hasMore,true);
    assert.equal(first.nextOffset,first.artifacts.length);
    assert.equal(first.count,45);
    assert.doesNotMatch(JSON.stringify(first),/甲|乙/);
    const rest=parse(await list.execute('rest',{offset:first.nextOffset}));
    assert.deepEqual(rest.artifacts.map(a=>a.id),rows.slice(first.nextOffset).map(a=>a.id));
    assert.equal(rest.hasMore,false);
  } finally { api.listArtifacts=original; }
});

test('full reads require bounded pages and can select one exact artifact',async()=>{
  const original=api.listArtifacts;
  try {
    api.listArtifacts=async()=>rows;
    const list=tool('artifact_list');
    const first=parse(await list.execute('full',{full:true}));
    assert.equal(first.artifacts.length,3);
    assert.equal(first.hasMore,true);
    assert.ok(JSON.stringify(first).length<30000);
    const exact=parse(await list.execute('exact',{full:true,artifactId:'a7',bodyOffset:4,bodyLimit:100}));
    assert.equal(exact.count,1);
    assert.equal(exact.artifacts.length,1);
    const artifact=exact.artifacts[0];
    assert.equal(artifact.id,'a7');
    assert.equal(artifact.bodyMarkdown,rows[7].bodyMarkdown.slice(4,104));
    assert.equal(artifact.bodyCoverage.markdown.hasMore,true);
    assert.equal(artifact.bodyCoverage.markdown.nextOffset,104);
    assert.equal(artifact.bodyCoverage.json.totalChars,JSON.stringify(rows[7].bodyJson).length);
    assert.equal(artifact.bodyJson,undefined);
    assert.equal(artifact.bodyJsonText.length,100);
    assert.match(exact.hint,/artifactId|bodyOffset/);
    const capped=parse(await list.execute('capped',{full:true,limit:999,bodyLimit:999999}));
    assert.ok(capped.artifacts.length>0 && capped.artifacts.length<=10);
    assert.ok(Buffer.byteLength(JSON.stringify(capped))<=8192);
    assert.ok(capped.artifacts.every(a=>a.bodyMarkdown.length<=8000 && (a.bodyJsonText||'').length<=8000));
    assert.equal(rows[7].bodyMarkdown.length,12004);
  } finally { api.listArtifacts=original; }
});

test('small JSON remains structured, missing identity is honest, and create returns only receipt',async()=>{
  const original={list:api.listArtifacts,create:api.createArtifact};
  try {
    api.listArtifacts=async()=>[{...rows[0],bodyMarkdown:'短文',bodyJson:{episodeNo:1}}];
    const list=tool('artifact_list');
    const small=parse(await list.execute('small',{full:true,artifactId:'a0'}));
    assert.deepEqual(small.artifacts[0].bodyJson,{episodeNo:1});
    assert.equal(small.artifacts[0].bodyCoverage.markdown.truncated,false);
    assert.deepEqual(parse(await list.execute('missing',{artifactId:'missing'})).artifacts,[]);
    api.createArtifact=async()=>rows[0];
    const created=parse(await tool('artifact_create').execute('create',{type:'other',title:'正文',bodyMarkdown:'甲'.repeat(12000)}));
    assert.equal(created.id,'a0');
    assert.equal(created.version,1);
    assert.equal(created.createdByRunId,'run');
    assert.equal(created.bodyChars,rows[0].bodyMarkdown.length);
    assert.equal(created.bodyMarkdown,undefined);
    assert.equal(created.bodyJson,undefined);
    assert.ok(JSON.stringify(created).length<1000);
  } finally {api.listArtifacts=original.list;api.createArtifact=original.create;}
});

test('body pagination preserves emoji boundaries and can read the complete unchanged source',async()=>{
  const original=api.listArtifacts;
  const body='甲'.repeat(99)+'😀'+'乙'.repeat(180);
  try {
    api.listArtifacts=async()=>[{...rows[0],bodyMarkdown:body,bodyJson:null}];
    const list=tool('artifact_list');
    let offset=0, combined='';
    do {
      const page=parse(await list.execute('page',{artifactId:'a0',full:true,bodyOffset:offset,bodyLimit:100})).artifacts[0];
      assert.equal(page.bodyCoverage.markdown.offset,offset);
      combined+=page.bodyMarkdown;
      offset=page.bodyCoverage.markdown.nextOffset;
    } while(offset!==null);
    assert.equal(combined,body);
    const middle=parse(await list.execute('middle',{artifactId:'a0',full:true,bodyOffset:100,bodyLimit:100,reread:true})).artifacts[0];
    assert.equal(middle.bodyCoverage.markdown.offset,99);
    assert.ok(middle.bodyMarkdown.startsWith('😀'));
  } finally {api.listArtifacts=original;}
});

test('artifact positions pin identity, version and field; stale versions expose no body',async()=>{
  const original=api.listArtifacts;
  let row={...rows[0],bodyMarkdown:'甲'.repeat(99)+'😀定位针'+'乙'.repeat(10000),bodyJson:{notes:'JSON定位针'}};
  try {
    api.listArtifacts=async()=>[row];
    const list=tool('artifact_list');
    const located=parse(await list.execute('locate',{artifactId:row.id,query:'定位针',bodyField:'markdown'}));
    assert.equal(located.artifacts[0].matches[0].offset,101);
    const hint=located.artifacts[0].matches[0].readHint;
    assert.equal(hint.expectedVersion,1);
    assert.equal(hint.artifactId,row.id);
    assert.equal(hint.bodyField,'markdown');
    const page=parse(await list.execute('page',hint)).artifacts[0];
    assert.ok(page.bodyMarkdown.includes('定位针'));
    assert.equal(page.bodyJson,undefined);
    assert.equal(page.bodyCoverage.markdown.offsetUnit,'UTF-16');
    const next=page.bodyCoverage.markdown.readHint;
    assert.equal(next.expectedVersion,1);
    row={...row,version:2,bodyMarkdown:'新版禁止使用旧位置'};
    const stale=parse(await list.execute('stale',next));
    assert.equal(stale.error,'artifact_version_conflict');
    assert.equal(stale.currentVersion,2);
    assert.equal(stale.artifacts,undefined);
    assert.doesNotMatch(JSON.stringify(stale),/新版禁止/);
    const invalid=parse(await list.execute('invalid',{full:true,expectedVersion:2}));
    assert.equal(invalid.error,'artifact_identity_required');
  }finally {api.listArtifacts=original;}
});

test('artifact search has bounded literal hits and selects JSON separately',async()=>{
  const original=api.listArtifacts;
  try {
    api.listArtifacts=async()=>[{...rows[0],bodyMarkdown:'needle'.repeat(1000),bodyJson:{notes:'😀JSONneedle'}}];
    const list=tool('artifact_list');
    const located=parse(await list.execute('find',{artifactId:'a0',query:'needle',bodyField:'json'}));
    assert.equal(located.artifacts[0].matches.length,1);
    assert.equal(located.artifacts[0].matches[0].field,'json');
    const page=parse(await list.execute('read',located.artifacts[0].matches[0].readHint)).artifacts[0];
    assert.deepEqual(page.bodyJson,{notes:'😀JSONneedle'});
    assert.equal(page.bodyMarkdown,undefined);
    const repeated=parse(await list.execute('many',{artifactId:'a0',query:'needle',bodyField:'markdown'}));
    assert.ok(repeated.artifacts[0].matches.length<=5);
    assert.equal(repeated.artifacts[0].hasMoreMatches,true);
    assert.ok(Buffer.byteLength(JSON.stringify(repeated))<8192);
    const absent=parse(await list.execute('absent',{artifactId:'a0',query:'not-present'}));
    assert.deepEqual(absent.artifacts[0].matches,[]);
    assert.equal(absent.artifacts[0].bodyMarkdown,undefined);
  }finally {api.listArtifacts=original;}
});

test('minimum-size search hints still contain the entire maximum-length literal',async()=>{
  const original=api.listArtifacts;
  try {
    const query='😀'+'针'.repeat(254);
    api.listArtifacts=async()=>[{...rows[0],bodyMarkdown:'甲'.repeat(120)+query+'乙'.repeat(200)}];
    const list=tool('artifact_list');
    const hit=parse(await list.execute('find',{artifactId:'a0',query,bodyLimit:100})).artifacts[0].matches[0];
    const page=parse(await list.execute('read',hit.readHint)).artifacts[0];
    assert.ok(page.bodyMarkdown.includes(query));
  }finally {api.listArtifacts=original;}
});

test('bounded artifact search can continue past five matches with a version-pinned cursor',async()=>{
  const original=api.listArtifacts;
  try {
    api.listArtifacts=async()=>[{...rows[0],bodyMarkdown:'针 '.repeat(9),bodyJson:null}];
    const list=tool('artifact_list');
    const first=parse(await list.execute('first',{artifactId:'a0',query:'针',bodyField:'markdown'})).artifacts[0];
    assert.equal(first.matches.length,5);
    const next=first.nextMatchHints[0];
    assert.equal(next.expectedVersion,1);assert.equal(next.bodyOffset,10);
    const rest=parse(await list.execute('rest',next)).artifacts[0];
    assert.deepEqual(rest.matches.map(hit=>hit.offset),[10,12,14,16]);
    assert.equal(rest.hasMoreMatches,false);assert.deepEqual(rest.nextMatchHints,[]);
  }finally {api.listArtifacts=original;}
});

test('entire artifact responses fit UTF8 budget and all continuation cursors advance',async()=>{
 const original=api.listArtifacts;
 try {
  api.listArtifacts=async()=>rows.map(row=>({...row,bodyMarkdown:'中😀\\\"\n'.repeat(4000)}));
  const list=tool('artifact_list');
  const result=await list.execute('large',{full:true,limit:10,bodyLimit:8000});
  assert.ok(Buffer.byteLength(result.content[0].text)<=8192);
  const page=parse(result);
  assert.ok(page.artifacts.length>0 && page.artifacts.length<=10);
  assert.equal(page.nextOffset,page.artifacts.length);
  for(const row of page.artifacts){
   assert.ok(row.bodyCoverage.markdown.nextOffset>0);
   assert.ok(row.bodyCoverage.json.nextOffset>0);
  }
  const exact=parse(await list.execute('exact',{artifactId:'a0',full:true,bodyField:'markdown',bodyLimit:8000})).artifacts[0];
  assert.ok(exact.bodyMarkdown.isWellFormed());
  assert.equal(exact.bodyCoverage.markdown.end,exact.bodyMarkdown.length);
 }finally{api.listArtifacts=original;}
});

test('artifact reuse keeps version and field identity and restores only visible evidence',async()=>{
 const original=api.listArtifacts;
 let row={...rows[0],bodyMarkdown:'中😀文段。'.repeat(2000),bodyJson:{notes:'中😀文段。'.repeat(2000)}};
 const make=()=>createWritingTools({projectId:'p',runId:'run',publish(){},allowlist:['artifact_list']});
 try {
  api.listArtifacts=async()=>[row];
  const tools=make(),list=tools.find(t=>t.name==='artifact_list');
  const args={artifactId:'a0',expectedVersion:1,full:true,bodyField:'markdown',bodyLimit:1200};
  const first=parse(await list.execute('first',args));
  const sparse=parse(await list.execute('partial',{...args,bodyOffset:600})).artifacts[0];
  assert.equal(sparse.bodyCoverage.markdown.sparse,true);
  assert.ok(sparse.bodyCoverage.markdown.textSegments.length>0);
  assert.equal(sparse.bodyMarkdown,undefined);
  const repeat=parse(await list.execute('repeat',args));
  assert.equal(repeat.artifacts[0].bodyCoverage.markdown.repeated,true);
  assert.equal(repeat.artifacts[0].bodyCoverage.markdown.previousToolCallId,'first');
  assert.equal(parse(await list.execute('reread',{...args,reread:true})).artifacts[0].bodyMarkdown,first.artifacts[0].bodyMarkdown);
  assert.equal(parse(await list.execute('json',{...args,bodyField:'json'})).artifacts[0].bodyCoverage.json.repeated,undefined);
  const messages=[{role:'assistant',tool_calls:[{id:'first',function:{name:'artifact_list',arguments:JSON.stringify(args)}}]},
   {role:'tool',tool_call_id:'first',content:JSON.stringify(first)}];
  const restarted=make();restarted._setReadContext(messages);
  assert.equal(parse(await restarted[0].execute('restored',args)).artifacts[0].bodyCoverage.markdown.previousToolCallId,'first');
  const missing=[{role:'assistant',tool_calls:[{id:'repeat',function:{name:'artifact_list',arguments:JSON.stringify(args)}}]},
   {role:'tool',tool_call_id:'repeat',content:JSON.stringify(repeat)}];
  assert.equal(JSON.parse(restarted._prepareReadContext(missing).at(-1).content).error,'read_evidence_compacted');
  restarted._setReadContext([]);
  assert.equal(parse(await restarted[0].execute('lost',args)).artifacts[0].bodyMarkdown,first.artifacts[0].bodyMarkdown);
  row={...row,version:2};
  assert.equal(parse(await list.execute('new',{...args,expectedVersion:2})).artifacts[0].bodyCoverage.markdown.repeated,undefined);
 }finally{api.listArtifacts=original;}
});

test('budget-shrunken continuation hints remain valid input and error replies are bounded',async()=>{
 const {validateArgs,buildProviderTool}=await import('../src/toolSchema.js');
 const original=api.listArtifacts;
 try {
  api.listArtifacts=async()=>rows;
  const list=tool('artifact_list');
  const page=parse(await list.execute('large',{full:true,limit:10,bodyLimit:8000}));
  for(const row of page.artifacts)for(const coverage of Object.values(row.bodyCoverage)){
   if(coverage.readHint)assert.equal(validateArgs(coverage.readHint,buildProviderTool(list).function.parameters).ok,true);
  }
  const error=await list.execute('missing',{artifactId:'甲'.repeat(4000),expectedVersion:1,full:true});
  assert.ok(Buffer.byteLength(error.content[0].text)<=8192);
  assert.equal(parse(error).error,'artifact_not_found');
 }finally{api.listArtifacts=original;}
});

test('missing artifact errors cannot echo unbounded caller identifiers',async()=>{
 const original=api.listArtifacts;
 try{
  api.listArtifacts=async()=>[];
  const result=await tool('artifact_list').execute('missing',{artifactId:'甲'.repeat(4000),expectedVersion:1});
  assert.ok(Buffer.byteLength(result.content[0].text)<=8192);
  assert.equal(parse(result).error,'artifact_not_found');
 }finally{api.listArtifacts=original;}
});

test('directory budget fitting serializes each manuscript body at most once',async()=>{
 const original=api.listArtifacts;
 let serializations=0;
 try{
  const many=Array.from({length:100},(_,i)=>({...rows[0],id:'a'+i,title:'甲'.repeat(80),
   bodyJson:{toJSON(){serializations++;return {notes:'正文'.repeat(2000)};}}}));
  api.listArtifacts=async()=>many;
  const result=await tool('artifact_list').execute('directory',{limit:100});
  assert.ok(Buffer.byteLength(result.content[0].text)<=8192);
  assert.ok(parse(result).artifacts.length>0);
  assert.ok(serializations<=100,`serialized bodies ${serializations} times`);
 }finally{api.listArtifacts=original;}
});

test('JSON sparse pages restore their own literal ranges without crossing into identical markdown',async()=>{
 const original=api.listArtifacts;
 const bodyJson={notes:'中😀文段。'.repeat(2000)},serialized=JSON.stringify(bodyJson);
 try{
  api.listArtifacts=async()=>[{...rows[0],bodyJson,bodyMarkdown:serialized}];
  const make=()=>createWritingTools({projectId:'p',runId:'run',publish(){},allowlist:['artifact_list']});
  const tools=make(),list=tools[0],args={artifactId:'a0',full:true,bodyField:'json',bodyLimit:1200};
  const first=parse(await list.execute('json-first',args));
  const page=parse(await list.execute('json-partial',{...args,bodyOffset:600})).artifacts[0];
  const coverage=page.bodyCoverage.json;
  assert.equal(coverage.sparse,true);
  assert.equal(coverage.textSegments[0].text,serialized.slice(first.artifacts[0].bodyCoverage.json.end,coverage.end));
  assert.ok(coverage.textSegments[0].text.isWellFormed());
  const markdown=parse(await list.execute('markdown',{...args,bodyField:'markdown'})).artifacts[0];
  assert.equal(markdown.bodyMarkdown,first.artifacts[0].bodyJsonText);
  const restart=make();restart._setReadContext([{role:'assistant',tool_calls:[{id:'json-first',function:{name:'artifact_list',arguments:JSON.stringify(args)}}]},
   {role:'tool',tool_call_id:'json-first',content:JSON.stringify(first)}]);
  assert.equal(parse(await restart[0].execute('restored',args)).artifacts[0].bodyCoverage.json.previousToolCallId,'json-first');
 }finally{api.listArtifacts=original;}
});

test('over-budget metadata returns an error and never registers undelivered body ranges',async()=>{
 const original=api.listArtifacts;
 let row={...rows[0],title:'标题'.repeat(4000)};
 try{
  api.listArtifacts=async()=>[row];
  const list=tool('artifact_list'),args={artifactId:'a0',full:true,bodyField:'markdown',bodyLimit:1200};
  const error=await list.execute('rejected',args);
  assert.ok(Buffer.byteLength(error.content[0].text)<=8192);
  assert.equal(parse(error).error,'artifact_page_budget_exceeded');
  row={...row,title:'修正标题'};
  const valid=parse(await list.execute('valid',args)).artifacts[0];
  assert.equal(typeof valid.bodyMarkdown,'string');
  assert.equal(valid.bodyCoverage.markdown.repeated,undefined);
 }finally{api.listArtifacts=original;}
});
