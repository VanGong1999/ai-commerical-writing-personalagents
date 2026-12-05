import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const cases=JSON.parse(readFileSync(new URL('../../../scripts/checks/fixtures/tool-call-causality.json',import.meta.url),'utf8'));
test('shared protocol vectors distinguish rounds without changing provider IDs',async()=>{
  const {pairedCalls}=await import('../src/features/agent-chat/toolCallCausality.ts');
  for (const c of cases) assert.deepEqual(pairedCalls(c.messages),c.pairs,c.name);
});
test('two rendered declarations sharing an ID retain their own result text',async()=>{
  const {toolResultsByDeclaration}=await import('../src/features/agent-chat/toolCallCausality.ts');
  const messages=cases[0].messages.map((row,index)=>({id:'m'+index,role:row.role,content:row.content,
    toolCalls:row.tool_calls,actions:row.role==='tool'?[{type:'tool_result',tool_call_id:row.tool_call_id}]:[]}));
  const results=toolResultsByDeclaration(messages);
  assert.equal(results.get('m0').get('same'),'first');
  assert.equal(results.get('m2').get('same'),'second');
});

test('rendered results preserve Bot and ordinary actor provenance',async()=>{
  const {toolResultsByDeclaration}=await import('../src/features/agent-chat/toolCallCausality.ts');
  for (const [left,right] of [['A','B'],[null,'B'],['A',null]]) {
    const messages=[{id:'declaration',role:'assistant',botId:left,toolCalls:[{id:'same'}]},
      {id:'receipt',role:'tool',botId:right,content:'other actor result',actions:[{type:'tool_result',tool_call_id:'same'}]}];
    assert.equal(toolResultsByDeclaration(messages).get('declaration')?.get('same'),undefined);
  }
});
