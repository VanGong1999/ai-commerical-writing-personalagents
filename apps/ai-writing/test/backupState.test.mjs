import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareRestore, canRestore, readExportIntent, prepareExport, clearExportIntent, backupError } from '../src/features/backups/backupState.ts';
const id='12345678-1234-4234-8234-123456789abc', second='87654321-1234-4234-8234-123456789abc', hash='a'.repeat(64);
const storage=()=>{const values=new Map();return {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)}};
test('restore response loss and reload preserve exact plan and request identity',()=>{
 const s=storage(),first=prepareRestore(s,id,hash,true,()=>id);
 assert.equal(first.persisted,true);
 assert.deepEqual(prepareRestore(s,id,hash,true,()=>{throw Error('UUID must be reused')}),first);
 assert.equal(prepareRestore(s,id,'b'.repeat(64),true,()=>second).input.requestId,second);
 assert.throws(()=>prepareRestore(s,id,hash,false,()=>id));
});
test('export intent survives reload until a receipt is observed',()=>{
 const s=storage(),first=prepareExport(s,()=>id);
 assert.equal(readExportIntent(s),id);
 assert.deepEqual(prepareExport(s,()=>{throw Error('must not create second export')}),first);
 clearExportIntent(s);assert.equal(readExportIntent(s),null);
 assert.equal(prepareExport(s,()=>second).requestId,second);
});
test('confirmation requires a current ready validated conflict-free preview and explicit acknowledgement',()=>{
 const current={id,kind:'restore',status:'ready',expiresAt:'2030-01-02T00:00:00Z',preview:{planHash:hash,canRestore:true,conflictCount:0}};
 const now=Date.parse('2030-01-01T00:00:00Z');
 assert.equal(canRestore(current,true,now),true);
 for(const candidate of [{...current,status:'committed'},{...current,kind:'export'},{...current,expiresAt:'2000-01-01Z'},{...current,preview:{...current.preview,conflictCount:1}},{...current,preview:{...current.preview,canRestore:false}}])assert.equal(canRestore(candidate,true,now),false);
 assert.equal(canRestore(current,false,now),false);
 assert.equal(canRestore(current,true,Date.parse('2030-01-02T00:00:00Z')),false);
});
test('storage failure preserves in-memory server idempotency and raw errors cannot expose internal data',()=>{
 const broken={getItem(){throw Error('blocked')},setItem(){throw Error('full')}};
 assert.equal(prepareRestore(broken,id,hash,true,()=>id).persisted,false);
 const privateError=new Error('{"detail":"private database path or secret"}');
 assert.ok(!backupError(privateError).includes('private'));
 assert.match(backupError(new Error('{"detail":{"code":"backup_target_changed"}}')),/变化|重新/);
});
