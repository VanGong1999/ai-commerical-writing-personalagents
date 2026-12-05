import test from 'node:test';
import assert from 'node:assert/strict';

test('attempt counter restores admissions without counting duplicated events or other parents',async()=>{
  const {branchAttemptCounter}=await import('../src/delegationState.js');
  const entry=(parent,child,attempt)=>({kind:'subagent',payload:{phase:'admitted',spawning_run_id:parent,spawned_run_id:child,branchId:'b',attempt}});
  const next=branchAttemptCounter([entry('p','c1',1),entry('p','c1',1),entry('p','c2',2),entry('other','c3',50)],'p');
  assert.equal(next('b'),3);
  assert.equal(next('b'),4);
  assert.equal(next('new'),1);
});

test('only an author-bound completed retry replaces the old required failure',async()=>{
 const {currentChildOutcomes,successfulDescendantRunIds}=await import('../src/completionArtifacts.js');
 const admission=(child,extra={})=>({kind:'subagent',payload:{phase:'admitted',spawning_run_id:'p',spawned_run_id:child,branchId:'b',...extra}});
 const outcome=(child,status,id)=>({id,kind:'subagent',payload:{spawning_run_id:'p',spawned_run_id:child,status}});
 const steps=[admission('old'),outcome('old','failed','old-outcome'),
  {id:'author',runId:'p',kind:'branch_retry',actor:'user',payload:{branchId:'b',sourceChildRunId:'old',expectedOutcomeId:'old-outcome'}},
  admission('new',{retryAdmissionId:'author',retryOfChildRunId:'old'}),
  {kind:'run_end',payload:{child_run_id:'new',status:'succeeded'}},outcome('new','succeeded','new-outcome')];
 assert.deepEqual(currentChildOutcomes(steps,'p').map(b=>b.child),['new']);
 assert.deepEqual([...successfulDescendantRunIds(steps,'p')],['new']);
 const forged=steps.map(s=>s.id==='author'?{...s,actor:'agent:forged'}:s);
 assert.deepEqual(currentChildOutcomes(forged,'p').map(b=>b.child),['old']);
 assert.equal(successfulDescendantRunIds(forged,'p').size,0);
});
