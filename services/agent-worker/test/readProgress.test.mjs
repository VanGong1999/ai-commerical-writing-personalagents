import test from 'node:test';
import assert from 'node:assert/strict';
import {createReadProgressTracker,readAdvancesWork} from '../src/readProgress.js';
const scope=['p','worker'];
const memory=(start=0,end=1200,hash='a'.repeat(64))=>({path:'/memories/projects/p/bible/a.md',contentHash:hash,
 offsetUnit:'unicode_codepoint',charOffset:start,endCharOffset:end,content:'中'.repeat(end-start)});
const run=(tracker,id,args={},page=memory(),name='memory_get')=>tracker.observe(name,args,JSON.stringify(page),id);
const pair=(id,args,page,name='memory_get')=>[{role:'assistant',tool_calls:[{id,function:{name,arguments:JSON.stringify(args)}}]},
 {role:'tool',tool_call_id:id,content:JSON.stringify(page)}];

test('new ranges protect read-only pagination while repeats warn after three and unrelated success cannot reset',()=>{
 const t=createReadProgressTracker(scope);
 assert.equal(run(t,'first').newUnits,1200);
 assert.equal(run(t,'next',{},memory(600,1800)).newUnits,600);
 for(let i=1;i<=3;i++){
  const result=run(t,'repeat'+i,{},memory(200,1100),i%2?'bible_read':'memory_get');
  assert.equal(result.newUnits,0);assert.equal(result.noNewStreak,i);
  assert.equal(Boolean(result.hint),i===3);
  assert.equal(readAdvancesWork(result),false);
  assert.equal(t.observe('project_get',{},'{}','meta'),null);
 }
 const fresh=run(t,'v2',{},memory(0,1200,'b'.repeat(64)));
 assert.equal(fresh.newUnits,1200);assert.equal(fresh.noNewStreak,0);
 assert.equal(readAdvancesWork(fresh),true);
});

test('explicit reread is intentional, partial pages advance, and missing messages restore fresh coverage',()=>{
 const t=createReadProgressTracker(scope);run(t,'first');
 const intentional=run(t,'again',{reread:true});
 assert.equal(intentional.status,'intentional_reread');assert.equal(readAdvancesWork(intentional),true);assert.equal(intentional.hint,undefined);
 const {content,...meta}=memory(600,1800);
 const partial={...meta,sparse:true,textSegments:[{offset:1200,endCharOffset:1800,text:'中'.repeat(600)}],
  reusedRanges:[{offset:600,endCharOffset:1200,previousToolCallId:'first'}]};
 assert.equal(run(t,'partial',{},partial).newUnits,600);
 t.restore(pair('first',{},memory()));
 assert.equal(run(t,'restored').newUnits,0);
 t.restore([]);
 assert.equal(run(t,'body-restored').newUnits,1200);
});

test('searches distinguish new candidates, repeated evidence, empty results and service failures',()=>{
 const t=createReadProgressTracker(scope),search=(id,hits,extra={})=>t.observe('kb_search',{query:id,sourceScope:'documents'},JSON.stringify({hits,...extra}),id);
 assert.equal(search('one',[{docId:'a',snippet:'原文',readHint:{offset:10,expectedHash:'a'.repeat(64)}}]).newCandidates,1);
 assert.equal(search('two',[{docId:'a',snippet:'原文',score:99,readHint:{offset:10,expectedHash:'a'.repeat(64)}}]).newCandidates,0);
 assert.equal(search('three',[]).status,'empty');
 assert.ok(search('four',[]).hint);
 assert.equal(search('unavailable',[],{errors:[{error:'search_unavailable'}]}),null);
 assert.equal(search('new',[{docId:'b',snippet:'新原文'}]).noNewStreak,0);
});

test('causal wrappers restore streaks, copied user text and ambiguous tool IDs never seed',()=>{
 const first=memory(),history=[...pair('first',{},first),...pair('repeat1',{},first),...pair('repeat2',{},first)];
 const t=createReadProgressTracker(scope);t.restore(history);
 assert.equal(run(t,'repeat3').noNewStreak,3);
 t.restore([{role:'user',content:JSON.stringify(first)}]);assert.equal(run(t,'new').newUnits,1200);
 const duplicate=pair('duplicate',{},first);duplicate.push({...duplicate[1]});
 t.restore(duplicate);assert.equal(run(t,'new2').newUnits,1200);
 const wrapped=pair('wrapper',{name:'bible_read',args:{}},first,'tool_invoke');
 t.restore(wrapped);assert.equal(run(t,'alias').newUnits,0);
});

test('ledger writes are never classified as empty reads and failed tools do not reset read streaks',()=>{
 const t=createReadProgressTracker(scope),ledger={path:'/memories/projects/p/foreshadow_ledger.json',contentHash:'a'.repeat(64),entries:[]};
 assert.equal(run(t,'replace',{action:'replace',entries:[]},ledger,'payoff_ledger'),null);
 run(t,'first');run(t,'repeat1');
 assert.equal(run(t,'failed',{}, {ok:false,error:'source_unavailable'}),null);
 assert.equal(run(t,'repeat2').noNewStreak,2);
});

test('malformed successful lookup envelopes cannot crash or manufacture empty evidence',()=>{
 const t=createReadProgressTracker(scope);
 for(const [name,data] of [['memory_grep',{files:[null]}],['memory_grep',{files:[{path:'p',matches:{bad:true}}]}],
  ['artifact_list',{artifacts:[null]}],['kb_search',{hits:[{docId:'a',snippets:{bad:true}}]}]]){
  assert.doesNotThrow(()=>t.observe(name,{},JSON.stringify(data),'bad'));
 }
});

test('UTF-16 artifact units and JSON/markdown identities never cross-contaminate',async()=>{
 const {artifactTextSource}=await import('../src/artifactReadPages.js');
 const t=createReadProgressTracker(scope);
 const packet=(field,version=1)=>{
  const row={id:'a',version};
  return {artifacts:[{...row,[field==='markdown'?'bodyMarkdown':'bodyJsonText']:'😀'.repeat(600),
   bodyCoverage:{[field]:{sourceId:artifactTextSource(scope,row,field),contentHash:'a'.repeat(64),offsetUnit:'UTF-16',offset:0,end:1200}}}]};
 };
 const one=run(t,'md',{},packet('markdown'),'artifact_list');
 assert.equal(one.newUnits,1200);assert.deepEqual(one.offsetUnits,['UTF-16']);
 assert.equal(run(t,'json',{},packet('json'),'artifact_list').newUnits,1200);
 assert.equal(run(t,'md-again',{},packet('markdown'),'artifact_list').newUnits,0);
 assert.equal(run(t,'md-v2',{},packet('markdown',2),'artifact_list').newUnits,1200);
});

test('empty query misses cannot become progress merely by setting reread',()=>{
 const t=createReadProgressTracker(scope),empty={...memory(0,0),matched:false};
 for(let i=1;i<=3;i++){
  const result=run(t,'empty'+i,{reread:true},empty);
  assert.equal(result.status,'empty');assert.equal(result.noNewStreak,i);
  assert.equal(readAdvancesWork(result),false);
 }
});

test('failed receipts and duplicate same-batch declarations cannot seed restored evidence',()=>{
 const t=createReadProgressTracker(scope),failed=pair('failed',{},memory());failed[1].failedRead=true;
 t.restore(failed);assert.equal(run(t,'first-real').newUnits,1200);
 const duplicate=pair('duplicate',{},memory());
 duplicate[0].tool_calls.unshift({id:'duplicate',function:{name:'memory_write',arguments:'{}'}});
 t.restore(duplicate);assert.equal(run(t,'first-unambiguous').newUnits,1200);
});

test('partial search errors preserve real hits and fs_find uses production paths envelope',()=>{
 const t=createReadProgressTracker(scope);
 const partial=t.observe('kb_search',{sourceScope:'all'},JSON.stringify({hits:[{docId:'a',snippet:'原文'}],errors:[{source:'methodology',error:'remote_unavailable'}]}),'partial');
 assert.equal(partial.newCandidates,1);
 assert.equal(t.observe('fs_find',{},JSON.stringify({paths:['/docs/a'],count:1}),'find').newCandidates,1);
 for(let i=1;i<=3;i++)assert.equal(t.observe('fs_find',{},JSON.stringify({paths:[],count:0}),'empty'+i).noNewStreak,i);
});

test('snippet reorder, mirror fields and broader lookup filters never manufacture candidates',()=>{
 const t=createReadProgressTracker(scope),a={text:'第一处',locator:{offset:10}},b={text:'第二处',locator:{offset:20}};
 const hit={docId:'a',source:'documents',snippets:[a,b],snippet:a.text,position:a.locator};
 const one=t.observe('kb_search',{sourceScope:'documents'},JSON.stringify({hits:[hit]}),'first');
 assert.equal(one.newCandidates,2);
 const reordered={...hit,snippets:[b,a],snippet:b.text,position:b.locator,score:100};
 assert.equal(t.observe('kb_search',{sourceScope:'documents'},JSON.stringify({hits:[reordered]}),'reorder').newCandidates,0);
 assert.equal(t.observe('kb_search',{sourceScope:'all'},JSON.stringify({hits:[hit]}),'broader').newCandidates,0);
});

test('deep locator JSON cannot let a diagnostic terminate an otherwise successful tool',()=>{
 const text='{"hits":[{"docId":"a","position":'+'['.repeat(8000)+'0'+']'.repeat(8000)+'}]}';
 assert.doesNotThrow(()=>createReadProgressTracker(scope).observe('kb_search',{},text,'deep'));
});

test('fs_find paths alone advances and empty paths warns',()=>{
 const t=createReadProgressTracker(scope);
 assert.equal(t.observe('fs_find',{},'{"paths":["/docs/a"],"count":1}','find').newCandidates,1);
 assert.equal(t.observe('fs_find',{},'{"paths":[],"count":0}','empty').status,'empty');
});

test('same-batch duplicate call declarations alone are ambiguous on restore',()=>{
 const t=createReadProgressTracker(scope),duplicate=pair('same',{},memory());
 duplicate[0].tool_calls.unshift({id:'same',function:{name:'memory_write',arguments:'{}'}});
 t.restore(duplicate);assert.equal(run(t,'real').newUnits,1200);
});

test('adjacent duplicate result IDs never restore observed coverage',()=>{
 const duplicate=pair('same',{},memory());duplicate.push({...duplicate[1]});
 const t=createReadProgressTracker(scope);t.restore(duplicate);
 assert.equal(run(t,'real').newUnits,1200);
});

test('restored read and candidate progress equals uninterrupted tracking when rounds reuse IDs',()=>{
  for (const kind of ['read','search']) {
    const live=createReadProgressTracker(scope),restored=createReadProgressTracker(scope);
    const name=kind==='read'?'memory_get':'memory_search';
    const values=kind==='read'?[memory(),memory(1200,2400)]:[{hits:[{path:'/p/a',contentHash:'a'}]},{hits:[{path:'/p/b',contentHash:'b'}]}];
    const history=[];
    for(const value of values){run(live,'same',{},value,name);history.push(...pair('same',{},value,name));}
    restored.restore(history);
    const expected=run(live,'next',{},values[0],name),actual=run(restored,'next',{},values[0],name);
    assert.deepEqual(actual,expected,kind);
  }
});
