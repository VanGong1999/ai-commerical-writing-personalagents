import test from 'node:test';
import assert from 'node:assert/strict';
import {taskCompletionInstruction,contractRepairInstruction} from '../src/taskCompletionGuidance.js';

test('gate-only completion does not instruct artifact creation even after failed acceptance',()=>{
 const agent={doneContract:[{type:'gate_pass',gates:['FormatSelected','ChunkPolicy']}]};
 assert.match(taskCompletionInstruction(agent),/未要求新建候选/);
 const repair=contractRepairInstruction({failed:[{id:'done.gate_pass.FormatSelected'}],repairHint:'请运行 FormatSelected'},1,3);
 assert.match(repair,/不要.*创建稿件/);assert.doesNotMatch(repair,/artifact_create/);
});
test('missing artifact counts and retained candidates have different repair paths',()=>{
 const evaluation={failed:[{id:'done.artifact_count.logline'}],repairHint:'缺少 logline'};
 assert.match(contractRepairInstruction(evaluation,1,3),/需要补足数量时用 artifact_create/);
 assert.doesNotMatch(contractRepairInstruction(evaluation,1,3,true),/artifact_create/);
 assert.match(taskCompletionInstruction({},true),/不另建候选/);
});

test('a partly complete batch may create the missing quantity rather than only edit its first candidate',async()=>{
 const {evaluateDoneContract}=await import('@xiezuomanju/agent-runtime');
 const contract=[{type:'artifact_count',artifact:'episode_outline',min:10}];
 const evaluation=evaluateDoneContract(contract,{artifactCounts:{episode_outline:1},gateById:{},successfulTools:new Set(),userAcks:{}});
 const repair=contractRepairInstruction(evaluation,1,3);
 assert.match(repair,/10/);
 assert.match(repair,/artifact_create/);
 assert.doesNotMatch(repair,/仅在尚无候选/);
});
