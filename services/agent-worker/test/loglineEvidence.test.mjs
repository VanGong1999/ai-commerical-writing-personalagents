import assert from 'node:assert/strict';
import test from 'node:test';
import {getAgent} from '@xiezuomanju/agent-runtime';
import {Value} from '@sinclair/typebox/value';
import {api} from '../src/apiClient.js';
import {createWritingTools} from '../src/tools.js';
import {providerMessages} from '../src/providerMessages.js';

const agent=getAgent('topic.logline_title');
function tools() {
 return createWritingTools({projectId:'p',runId:'child',parentAgentId:agent.id,
  allowlist:agent.tools,doneContract:agent.doneContract,publish(){}});
}

test('saved title candidates, not long manuscript text, determine title clarity',async t=>{
 let artifact={id:'a',projectId:'p',type:'logline',createdByRunId:'child',version:1,
  bodyMarkdown:'正文'.repeat(1000),bodyJson:{logline:'林舟重生，谈判夺回公司。',titles:[{text:'重生破产前夜'}]}};
 t.mock.method(api,'listArtifacts',async()=>[artifact]);
 const gate=tools().find(x=>x.name==='gate_run');
 const run=async name=>JSON.parse((await gate.execute('gate',{name,payload:{artifactId:'a'}})).content[0].text);
 assert.equal((await run('Schema')).passed,true);
 assert.equal((await run('TitleClarityGate')).passed,true);
 artifact={...artifact,bodyJson:{...artifact.bodyJson,titles:[{text:'重生破产前夜'},{text:'长'.repeat(100)}]}};
 assert.equal((await run('TitleClarityGate')).passed,false);
 artifact={...artifact,createdByRunId:'other'};
 assert.equal((await run('Schema')).passed,false);
 assert.equal((await run('TitleClarityGate')).passed,false);
});

test('logline writer can repair its candidate and has a typed array contract',()=>{
 const all=tools();
 assert.ok(all.find(x=>x.name==='artifact_update'));
 const schema=all.find(x=>x.name==='artifact_create').parameters;
 const args={type:'logline',title:'重生破产前夜',bodyMarkdown:'林舟重生后夺回公司。',bodyJson:{logline:'重生后夺回公司。',titles:[{text:'重生破产前夜'}]}};
 assert.equal(Value.Check(schema,args),true);
 assert.equal(Value.Check(schema,{...args,bodyJson:{...args.bodyJson,titles:{item:args.bodyJson.titles}}}),false);
 assert.ok(agent.doneContract.some(x=>x.type==='gate_pass' && x.gates.includes('TitleClarityGate')));
});

test('provider projection preserves reasoning and tool bindings without duplicate journal evidence',()=>{
 const message={role:'assistant',content:'已保存证据',tool_calls:[{id:'call'}],reasoning_content:'reason',
  reasoning_details:[{type:'reasoning.text',text:'reason'}],compactionEvidence:{text:'duplicate'.repeat(1000)}};
 const projected=providerMessages([message])[0];
 assert.equal(projected.compactionEvidence,undefined);
 assert.deepEqual(projected.tool_calls,message.tool_calls);
 assert.equal(projected.reasoning_content,'reason');
 assert.deepEqual(projected.reasoning_details,message.reasoning_details);
 assert.ok(message.compactionEvidence);
});

test('current role gates accept the explicitly pinned saved edition without recreating it',async t=>{
 let row={id:'old',projectId:'p',type:'logline',createdByRunId:'source',version:2,status:'candidate',
  bodyJson:{logline:'林舟重生，谈判夺回公司。',titles:[{text:'重生破产前夜'}]}};
 t.mock.method(api,'listArtifacts',async()=>[row]);
 const all=createWritingTools({projectId:'p',runId:'new',parentAgentId:agent.id,allowlist:agent.tools,
  doneContract:agent.doneContract,completionScope:{runId:'new',projectId:'p',reuseArtifactIds:['old'],reuseArtifactVersions:{old:2}},publish(){}});
 const gate=all.find(x=>x.name==='gate_run');
 for(const name of ['Schema','TitleClarityGate'])assert.equal(JSON.parse((await gate.execute('check',{name,payload:{artifactId:'old'}})).content[0].text).passed,true);
 row={...row,version:3};
 await assert.rejects(gate.execute('check',{name:'Schema',payload:{artifactId:'old'}}),e=>e.code==='RUN_CONTRACT_CHANGED');
});
