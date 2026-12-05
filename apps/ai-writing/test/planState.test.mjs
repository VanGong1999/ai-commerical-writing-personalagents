import test from 'node:test';
import assert from 'node:assert/strict';
import {planFromSteps,parsePlan} from '../src/features/agent-chat/planState.ts';

const payload={event:'plan',tool:'plan',ok:true,goal:'核对',steps:[{stage:'检查',agents:[],requiresAck:false,custom:{text:'中文😀'}}],executionStatus:'planned'};
const step=(seq,p=payload,kind='dispatch')=>({id:String(seq),seq,kind,payload:p,actor:'chief',createdAt:''});

test('refresh and replay restore the latest durable plan rather than array order or model claims',()=>{
 const newer={...payload,goal:'新计划'};
 const result=planFromSteps([step(5,newer),step(2),step(9,{...payload,goal:'伪造'},'tool_call')]);
 assert.equal(result.goal,'新计划');
 assert.deepEqual(result.steps,payload.steps);
 assert.equal(result.executionStatus,'planned');
 assert.equal(planFromSteps([]),null);
});

test('malformed history or live event cannot create a crashing card',()=>{
 for(const steps of [null,{},[null],[{stage:'x',agents:{}}],[{stage:'x',agents:'writer'}],[{stage:'x',agents:[{}]}],[{stage:'x',requiresAck:'false'}]]) {
  assert.equal(parsePlan({...payload,steps}),null);
 }
 assert.equal(planFromSteps([step(8,{...payload,ok:false}),step(9,{event:'plan',goal:'only prose'})]),null);
 assert.equal(planFromSteps([step(8,{...payload,executionStatus:'running'})]),null);
});

test('legacy valid plan events remain restorable and free-form metadata is preserved',()=>{
 const legacy={event:'plan',goal:'旧计划',steps:[{stage:'检查',agents:['orch.writing'],requiresAck:true,custom:{text:'保留'}}]};
 assert.deepEqual(planFromSteps([step(1,legacy)]).steps,legacy.steps);
 assert.equal(planFromSteps([step(1,legacy)]).executionStatus,'planned');
});

test('valid Unicode labels use the same codepoint lengths as Python schema',()=>{
 const value={...payload,goal:'😀'.repeat(1100),steps:[{stage:'😀'.repeat(120),name:'😀'.repeat(300),agents:['😀'.repeat(120)]}]};
 assert.deepEqual(parsePlan(value).steps,value.steps);
});

test('new marked receipts require true success, nonblank goal and unique agents',()=>{
 for(const bad of [{...payload,ok:'false'},{...payload,ok:undefined},{...payload,goal:'  '},
  {...payload,steps:[{stage:'x',agents:['writer','writer']}]}]) {
  assert.equal(parsePlan(bad),null);
  assert.equal(planFromSteps([step(1),step(2,bad)]).goal,payload.goal);
 }
 for(const label of ['\uFEFF','\x85','\x1c'])assert.equal(parsePlan({...payload,steps:[{stage:label}]}),null);
});
