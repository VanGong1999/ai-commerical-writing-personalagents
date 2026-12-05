import test from 'node:test';
import assert from 'node:assert/strict';
import {buildDelegationTree} from '../src/features/runs/delegationTree.ts';
const step=(seq,payload,kind='subagent')=>({id:'s'+seq,seq,kind,payload,actor:'worker',createdAt:'2026-12-04'});
const admission=(child,index,seq=1,extra={})=>step(seq,{phase:'admitted',spawning_run_id:'root',spawned_run_id:child,branchId:'b'+index,delegationId:'plan',inputIndex:index,task:'同名任务',required:true,...extra});
const outcome=(child,status,seq,extra={})=>step(seq,{spawning_run_id:'root',spawned_run_id:child,status,...extra});

test('same-name siblings render in plan order with distinct identity and latest evidence',()=>{
 const nodes=buildDelegationTree([admission('a',0,1),admission('b',1,2),outcome('b','failed',3,{errorCode:'SUBAGENT_TIMEOUT'}),outcome('a','succeeded',4,{artifact_ids:['draft'],outputVersions:{draft:2}})],'root',{status:'failed'});
 assert.deepEqual(nodes.map(n=>n.runId),['a','b']);
 assert.deepEqual(nodes.map(n=>n.status),['succeeded','failed']);
 assert.deepEqual(nodes.map(n=>n.inputIndex),[0,1]);
 assert.equal(nodes[1].errorCode,'SUBAGENT_TIMEOUT');
 assert.deepEqual(nodes[0].artifacts,[{id:'draft',version:2}]);
 assert.equal(nodes[0].evidenceStepId,'s4');
});

test('terminal parent cannot leave an admitted-only child looking actively running',()=>{
 const [node]=buildDelegationTree([admission('a',0)],'root',{status:'failed'});
 assert.equal(node.status,'unconfirmed');
 assert.equal(buildDelegationTree([admission('a',0)],'root',{status:'running'})[0].status,'running');
});

test('old authorization and withheld outputs cannot look like accepted success',()=>{
 const nodes=buildDelegationTree([admission('a',0,1,{parentSteerRevision:'old'}),outcome('a','succeeded',3),admission('b',1,2,{parentSteerRevision:'new'}),outcome('b','succeeded',4,{withheld:true})],'root',{status:'succeeded',revision:'new'});
 assert.deepEqual(nodes.map(n=>n.status),['stale','withheld']);
});

test('legacy descendants, disconnected ancestry and cycles are bounded and visible',()=>{
 const steps=[admission('a',0),step(2,{phase:'admitted',spawning_run_id:'a',spawned_run_id:'nested'}),step(3,{spawning_run_id:'a',spawned_run_id:'nested',status:'failed'}),step(4,{spawning_run_id:'missing',spawned_run_id:'orphan',status:'failed'}),step(5,{spawning_run_id:'cycle-b',spawned_run_id:'cycle-a',status:'failed'}),step(6,{spawning_run_id:'cycle-a',spawned_run_id:'cycle-b',status:'failed'})];
 const nodes=buildDelegationTree(steps,'root',{status:'failed'});
 assert.equal(nodes.length,5);
 assert.equal(nodes.find(n=>n.runId==='nested').depth,2);
 assert.equal(nodes.find(n=>n.runId==='orphan').orphan,true);
 assert.equal(new Set(nodes.map(n=>n.runId)).size,5);
});

test('revoked ancestor authorization also withholds successful descendant output',()=>{
 const steps=[admission('a',0,1,{parentSteerRevision:'old'}),outcome('a','succeeded',2),
  step(3,{phase:'admitted',spawning_run_id:'a',spawned_run_id:'nested'}),
  step(4,{spawning_run_id:'a',spawned_run_id:'nested',status:'succeeded',artifact_ids:['old-draft']})];
 const nodes=buildDelegationTree(steps,'root',{status:'succeeded',revision:'new'});
 assert.deepEqual(nodes.map(n=>n.status),['stale','stale']);
});

test('paused parent does not present an admitted child as actively executing',()=>{
 const [node]=buildDelegationTree([admission('a',0)],'root',{status:'paused'});
 assert.equal(node.status,'paused');
});

test('unproven ancestry and unversioned legacy outcomes cannot imply accepted current output',()=>{
 const legacy=[step(1,{spawning_run_id:'root',spawned_run_id:'legacy',status:'succeeded'})];
 assert.equal(buildDelegationTree(legacy,'root',{status:'succeeded',revision:'new'})[0].status,'stale');
 const orphan=[step(1,{spawning_run_id:'missing',spawned_run_id:'orphan',status:'succeeded'})];
 assert.equal(buildDelegationTree(orphan,'root',{status:'succeeded'})[0].status,'unconfirmed');
});

test('only the current native root success receipt can disclose optional delivery warnings',async()=>{
 const {deliveryWarnings}=await import('../src/features/runs/delegationTree.ts');
 const receipt=(seq,result,child)=>step(seq,{...(child?{child_run_id:child}:{}),terminalResult:result},'receipt');
 const result={runId:'root',status:'succeeded',steerRevision:'current',artifactIds:['draft'],optionalChildFailures:[{runId:'review',errorCode:'SUBAGENT_TIMEOUT',exitReason:'timed out'}]};
 const steps=[receipt(1,result)];
 assert.deepEqual(deliveryWarnings(steps,'root',{status:'succeeded',revision:'current'}).map(w=>w.runId),['review']);
 assert.deepEqual(deliveryWarnings(steps,'root',{status:'failed',revision:'current'}),[]);
 assert.deepEqual(deliveryWarnings(steps,'root',{status:'succeeded',revision:'new'}),[]);
 assert.deepEqual(deliveryWarnings([receipt(1,result,'child')],'root',{status:'succeeded',revision:'current'}),[]);
 assert.deepEqual(deliveryWarnings([...steps,receipt(2,{...result,optionalChildFailures:[]})],'root',{status:'succeeded',revision:'current'}),[]);
});
