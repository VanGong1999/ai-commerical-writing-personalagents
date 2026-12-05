import test from 'node:test';
import assert from 'node:assert/strict';
import {observeMemory,editMemory,finishMemorySave,storeMemoryDraft,loadMemoryDraft} from '../src/features/memory/memoryDraft.ts';
const source=(hash,content,path='/memories/projects/p/bible/a.md')=>({hash,content,path});
const storage=()=>{const data=new Map();return{getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};};

test('refresh keeps dirty text and original CAS baseline while showing server conflict',()=>{
 let state=observeMemory(null,source('v1','base'));
 state=editMemory(state,'my unsaved draft');state=observeMemory(state,source('v2','other author'));
 assert.equal(state.content,'my unsaved draft');assert.equal(state.base.hash,'v1');assert.equal(state.latest.hash,'v2');
});
test('clean refresh adopts new source; matching saved draft reconciles cleanly',()=>{
 let state=observeMemory(null,source('v1','base'));state=observeMemory(state,source('v2','new'));
 assert.equal(state.content,'new');assert.equal(state.base.hash,'v2');assert.equal(state.latest,null);
 state=editMemory(state,'saved elsewhere');state=observeMemory(state,source('v3','saved elsewhere'));
 assert.equal(state.base.hash,'v3');assert.equal(state.latest,null);
});
test('late save confirms submitted snapshot without overwriting typing or another path',()=>{
 let state=editMemory(observeMemory(null,source('v1','base')),'sent');
 const submitted={path:state.path,content:state.content,expectedHash:'v1'};
 state=editMemory(state,'typed during save');state=finishMemorySave(state,submitted,source('v2','sent'));
 assert.equal(state.content,'typed during save');assert.equal(state.base.content,'sent');assert.equal(state.base.hash,'v2');
 const other=observeMemory(null,source('b1','other','/memories/projects/p/bible/b.md'));
 assert.deepEqual(finishMemorySave(other,submitted,source('v2','sent')),other);
});
test('draft persistence isolates tabs, restores source version, and never clears newer text',()=>{
 const store=storage();let a=editMemory(observeMemory(null,source('v1','base')),'tab A');
 const b=editMemory(observeMemory(null,source('v1','base')),'tab B');
 assert.equal(storeMemoryDraft(store,'tab-a',a),true);storeMemoryDraft(store,'tab-b',b);
 assert.equal(loadMemoryDraft(store,'tab-a',a.path).content,'tab A');assert.equal(loadMemoryDraft(store,'tab-b',a.path).content,'tab B');
 const recovered=observeMemory(loadMemoryDraft(store,'tab-a',a.path),source('v2','other'));
 assert.equal(recovered.content,'tab A');assert.equal(recovered.latest.hash,'v2');
 a=editMemory(a,'newer A');storeMemoryDraft(store,'tab-a',a);
 storeMemoryDraft(store,'tab-a',observeMemory(null,source('v2','tab A')),{onlyClearContent:'tab A'});
 assert.equal(loadMemoryDraft(store,'tab-a',a.path).content,'newer A');
});
test('unavailable or malformed storage is explicit and never loaded as server facts',()=>{
 const state=editMemory(observeMemory(null,source('v1','base')),'draft');
 assert.equal(storeMemoryDraft({setItem(){throw Error('quota');}},'tab',state),false);
 assert.equal(loadMemoryDraft({getItem(){return '{broken';}},'tab',state.path),null);
});

test('undoing all local edits removes the old draft instead of reviving it on reload',()=>{
 const store=storage();const base=observeMemory(null,source('v1','base'));
 storeMemoryDraft(store,'tab',editMemory(base,'discarded edit'));
 storeMemoryDraft(store,'tab',editMemory(base,'base'));
 assert.equal(loadMemoryDraft(store,'tab',base.path),null);
});

test('opener-cloned session identity gets a new owner while original tab keeps its draft namespace',async()=>{
 const {claimMemoryTab}=await import('../src/features/memory/memoryTab.ts');
 const locks=new Set();const lockManager={request:async(name,_options,callback)=>{if(locks.has(name))return callback(null);locks.add(name);return callback({name});}};
 const a=storage();a.setItem('memory-editor-tab','inherited');
 const first=await claimMemoryTab(a,lockManager,()=> 'new-a');assert.equal(first,'inherited');
 const clone=storage();clone.setItem('memory-editor-tab','inherited');
 const second=await claimMemoryTab(clone,lockManager,()=> 'new-child');assert.equal(second,'new-child');
 assert.equal(a.getItem('memory-editor-tab'),'inherited');assert.equal(clone.getItem('memory-editor-tab'),'new-child');
});
