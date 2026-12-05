import test from 'node:test';
import assert from 'node:assert/strict';
import { validateKbSource, saveKbSource } from '../src/features/kb/kbUpload.ts';
test('source needs content and is bounded by UTF8 bytes, not JS length',()=>{
 assert.ok(validateKbSource(null,''));
 assert.ok(validateKbSource(null,' \r\n'));
 assert.equal(validateKbSource(null,'中😀',7),null);
 assert.ok(validateKbSource(null,'中😀x',7));
 assert.ok(validateKbSource({size:1},'text'));
 assert.ok(validateKbSource({size:0},''));
 assert.equal(validateKbSource({size:7},'',7),null);
 assert.ok(validateKbSource({size:8},'',7));
});
test('saved source survives analysis failure; upload failure never requests analysis',async()=>{
 let calls=0;
 const doc={id:'doc',title:'source'};
 const result=await saveKbSource(async()=>doc,async()=>{calls++;throw Error('response lost')});
 assert.equal(result.doc,doc);assert.equal(result.analyze,null);assert.equal(calls,1);
 await assert.rejects(saveKbSource(async()=>{throw Error('upload failed')},async()=>{calls++}));
 assert.equal(calls,1);
});
import { kbTextBody } from '../src/features/kb/kbUpload.ts';
test('pasted source wire encoding preserves LF, CRLF, plus signs, and astral Unicode',()=>{
 const source='line1\nline2\r\n中文😀 + % & =';
 const body=kbTextBody(source);
 assert.ok(body instanceof URLSearchParams);
 assert.equal(new URLSearchParams(body.toString()).get('content'),source);
});
