import test from 'node:test';
import assert from 'node:assert/strict';
import {createAcceptanceEnvironment,skillReadVersions} from '../src/acceptanceEvidence.js';
const agent={id:'a',tools:['bible_read'],skillPath:'skills/test/SKILL.md',doneContract:[{type:'gate_pass',gates:['Schema']}]};
const skill={name:'a',description:'d',body:'require source versions',gates:['Schema']};
function environment(){const files=new Map([['gate.ts','schema-v1']]);return{files,env:createAcceptanceEnvironment({sources:['gate.ts'],read:path=>files.get(path),readSkill:()=>skill})};}
test('native acceptance covers root skill, tools and validator implementation, not only clause names',()=>{
 const {env}=environment();const proof=env.capture(agent,skill);
 assert.doesNotThrow(()=>env.assert(proof,agent,skill));
 assert.throws(()=>env.assert(proof,agent,{...skill,body:'stricter rules'}),{code:'RUN_CONTRACT_CHANGED'});
 assert.throws(()=>env.assert(proof,{...agent,tools:[...agent.tools,'memory_write']},skill),{code:'RUN_CONTRACT_CHANGED'});
 assert.throws(()=>env.assert(undefined,agent,skill),{code:'RUN_CONTRACT_CHANGED'});
 const newer=createAcceptanceEnvironment({sources:['gate.ts'],read:()=> 'schema-v2',readSkill:()=>skill});
 assert.throws(()=>newer.assert(proof,agent,skill),{code:'RUN_CONTRACT_CHANGED'});
});
test('runtime disk change is not misrepresented as the implementation loaded by the process',()=>{
 const {env,files}=environment();const proof=env.capture(agent,skill);files.set('gate.ts','changed while loaded');
 assert.throws(()=>env.assert(proof,agent,skill),{code:'ACCEPTANCE_RUNTIME_CHANGED'});
 assert.throws(()=>env.capture(agent,skill),{code:'ACCEPTANCE_RUNTIME_CHANGED'});
});
test('actual progressive skill reads bind observed bodies and reject a changed source on resume',()=>{
 const {env}=environment();const extra=skillReadVersions([{type:'tool_result',payload:{name:'skill_read',status:'done',result:JSON.stringify({...skill,relativePath:'test/SKILL.md'})}}]);
 const proof=env.capture(agent,skill,extra);assert.equal(proof.skills.length,1);
 assert.doesNotThrow(()=>env.assert(proof,agent,skill));
 assert.equal(skillReadVersions([{type:'tool_result',payload:{name:'skill_read',status:'error',result:'{}'}}]).length,0);
 const changed=createAcceptanceEnvironment({sources:['gate.ts'],read:()=> 'schema-v1',readSkill:()=>({...skill,body:'changed'})});
 assert.throws(()=>changed.assert(proof,agent,skill),{code:'RUN_CONTRACT_CHANGED'});
 assert.throws(()=>env.capture(agent,skill,[{path:'../outside',hash:'fake'}]),{code:'RUN_CONTRACT_CHANGED'});
});

test('actual runtime and installed schema dependency revisions are independent of declared lock files',()=>{
 const make=runtime=>createAcceptanceEnvironment({sources:['same-lock'],read:()=> 'unchanged lock',readSkill:()=>skill,runtime:()=>runtime});
 const old=make({node:'22',zod:'installed-v1'}).capture(agent,skill);
 assert.throws(()=>make({node:'22',zod:'installed-v2'}).assert(old,agent,skill),{code:'RUN_CONTRACT_CHANGED'});
 assert.throws(()=>make({node:'24',zod:'installed-v1'}).assert(old,agent,skill),{code:'RUN_CONTRACT_CHANGED'});
});

test('a receipt accepted with disabled done enforcement cannot satisfy a strict current policy',()=>{
 const {env}=environment();const relaxed=env.capture(agent,skill,[],{enforceDoneContract:false});
 assert.throws(()=>env.assert(relaxed,agent,skill,{enforceDoneContract:true}),{code:'RUN_CONTRACT_CHANGED'});
 assert.doesNotThrow(()=>env.assert(relaxed,agent,skill,{enforceDoneContract:false}));
});
