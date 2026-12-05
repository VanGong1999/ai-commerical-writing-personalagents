import assert from 'node:assert/strict';
import test from 'node:test';
import {getAgent} from './registry.ts';
import {revalidationPolicy} from './revalidation.ts';

test('revalidation preserves the native contract and blocks actions or author acknowledgements',()=>{
 const agent=getAgent('topic.logline_title')!;
 const policy=revalidationPolicy(agent);
 assert.equal(policy.eligible,true);
 assert.match(policy.definitionHash,/^[a-f0-9]{64}$/);
 for(const id of ['prose.storyboard','qc.bible_guard','qc.human_checklist','topic.core_hook_critic']){
  const result=revalidationPolicy(getAgent(id));
  assert.equal(result.eligible,false,id);assert.ok(result.reason);
 }
 assert.equal(revalidationPolicy(undefined).eligible,false);
 assert.notEqual(revalidationPolicy({...agent,doneContract:[...agent.doneContract,{type:'gate_pass',gates:['NewGate']}]}).definitionHash,policy.definitionHash);
});
