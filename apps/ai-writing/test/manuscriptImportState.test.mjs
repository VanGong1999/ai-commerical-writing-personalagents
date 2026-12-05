import test from 'node:test';
import assert from 'node:assert/strict';
import {prepareImportCommit,readImportIntent,writeImportEditor,readImportEditor,applyImportPage} from '../src/features/projects/manuscriptImportState.ts';
const id='12345678-1234-4234-8234-123456789abc',hash='a'.repeat(64),section='b'.repeat(32);
const storage=()=>{const data=new Map();return {getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)}};
test('lost response and reload preserve exact author decision and request UUID',()=>{
 const store=storage(),decisions=[{sectionId:section,action:'replace',targetId:'artifact'}];
 const first=prepareImportCommit(store,id,hash,decisions,()=>id);
 assert.equal(first.persisted,true);
 assert.deepEqual(readImportIntent(store,id,hash),first.input);
 const retry=prepareImportCommit(store,id,hash,decisions,()=>{throw Error('must reuse UUID')});
 assert.deepEqual(retry.input,first.input);
});
test('changed decisions or plan never reuse a previous commit identity',()=>{
 const store=storage();prepareImportCommit(store,id,hash,[{sectionId:section,action:'skip'}],()=>id);
 const next='87654321-1234-4234-8234-123456789abc';
 assert.equal(prepareImportCommit(store,id,hash,[{sectionId:section,action:'copy'}],()=>next).input.requestId,next);
 assert.equal(readImportIntent(store,id,'c'.repeat(64)),null);
});
test('unavailable storage does not prevent safe server idempotency',()=>{
 const broken={getItem(){throw Error('blocked')},setItem(){throw Error('full')}};
 const value=prepareImportCommit(broken,id,hash,[],()=>id);
 assert.equal(value.persisted,false);assert.equal(value.input.requestId,id);
});

test('unconfirmed mappings survive reload without storing source body',()=>{
 const store=storage();const state={revision:1,planHash:hash,projectId:'',format:'male_long',title:'编辑中的标题',mappings:[{sectionId:section,number:30,title:'待核对章节',enabled:true}],choices:[],dirty:true};
 assert.equal(writeImportEditor(store,id,state),true);
 assert.deepEqual(readImportEditor(store,id),state);
});
test('actual page starts are retained and a failed switch leaves the old view coherent',()=>{
 const page=(offset,end,next)=>({sectionId:section,content:'😀',offset,endOffset:end,totalChars:9000,nextOffset:next,contentHash:hash});
 const first=applyImportPage(null,section,page(0,1940,1940),'open');
 const second=applyImportPage(first,section,page(1940,3880,3880),'next');
 const third=applyImportPage(second,section,page(3880,5820,5820),'next');
 assert.deepEqual(third.history,[0,1940]);
 assert.equal(applyImportPage(third,section,page(1940,3880,3880),'previous').page.offset,1940);
 assert.throws(()=>applyImportPage(first,'c'.repeat(32),page(1940,3880,3880),'next'));
 assert.equal(first.sectionId,section);
});
