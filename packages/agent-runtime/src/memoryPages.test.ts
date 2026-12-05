import test from 'node:test';
import assert from 'node:assert/strict';
import {compactMessages, type ChatMessage} from './context.ts';

for (const [name,page] of Object.entries({
 fs_read:{path:'/projects/p/artifacts/other/a.md',contentHash:'v3',offsetUnit:'unicode_codepoint',content:'450|锚点7319',charOffset:9900,endCharOffset:9906,nextCharOffset:9906,totalChars:20000,truncated:true},
 memory_get:{path:'/memories/projects/p/bible/world.md',contentHash:'v1',hash:'v1',offsetUnit:'unicode_codepoint',content:'锚点🙂7319',charOffset:9900,endCharOffset:9907,nextCharOffset:9907,totalChars:20000,truncated:true,sourceRunId:'origin'},
 payoff_ledger_read:{path:'/memories/projects/p/foreshadow_ledger.json',contentHash:'v2',hash:'v2',entryOffset:0,nextEntryOffset:1,totalEntries:20000,matchedEntries:50,overdueCount:30,entries:[{entryIndex:19999,id:'F19999',text:'锚点7319',textCharOffset:0,endTextCharOffset:6,nextTextCharOffset:null,totalTextChars:6,textTruncated:false}]}
})) test(`compaction preserves version and exact source cursor for ${name}`,()=>{
 const messages:ChatMessage[]=[{role:'system',content:'SYS'},{role:'user',content:'Locate evidence'},
 {role:'assistant',content:'',tool_calls:[{id:'read1',function:{name,arguments:JSON.stringify({path:page.path,query:'锚点'})}}]},
 {role:'tool',tool_call_id:'read1',content:JSON.stringify(page)},
 ...Array.from({length:10},()=>({role:'assistant' as const,content:'padding '.repeat(500)})),{role:'user',content:'continue'}];
 const result=compactMessages(messages,{triggerTokens:1000,keepTailTokens:500});
 const body=JSON.stringify(result.messages);
 assert.match(body,/7319/);assert.match(body,/contentHash/);assert.match(body,name==='payoff_ledger_read'?/19999/:/9900/);
});

for(const repeated of [false,true]) test('KB compaction keeps canonical versioned positions and explicit reread references: '+repeated,()=>{
 const page={sourceId:'documents:doc',docId:'doc',source:'documents',contentHash:'a'.repeat(64),offsetUnit:'unicode_codepoint',
  offset:9820,endCharOffset:9920,matchOffset:9900,nextOffset:9920,totalChars:20000,truncated:true,
  ...(repeated?{repeated:true,previousToolCallId:'original-read'}:{text:'前'.repeat(80)+'锚点7319'+'尾'.repeat(14)})};
 const messages:ChatMessage[]=[{role:'system',content:'SYS'},{role:'user',content:'Locate evidence'},
  {role:'assistant',tool_calls:[{id:'read-kb',function:{name:'kb_read',arguments:JSON.stringify({docId:'doc',query:'锚点'})}}]},
  {role:'tool',tool_call_id:'read-kb',content:JSON.stringify(page)},
  ...Array.from({length:10},()=>({role:'assistant' as const,content:'padding '.repeat(500)})),{role:'user',content:'continue'}];
 const result=compactMessages(messages,{triggerTokens:1000,keepTailTokens:500});
 const body=JSON.stringify(result.messages);
 for(const needle of ['documents:doc','9900','9920','unicode_codepoint'])assert.ok(body.includes(needle),needle);
 assert.ok(body.includes(repeated?'original-read':'7319'));
});
