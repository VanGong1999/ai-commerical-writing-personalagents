#!/usr/bin/env node
import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {api,waitRun} from './e2e-helpers.mjs';

// Exercise the normal Worker assembly, including binding, admission and terminal
// proof, rather than constructing a partial replacement for production tools.
const existingParent = process.env.E2E_PARENT_RUN_ID
  ? await api('GET',`/runs/${process.env.E2E_PARENT_RUN_ID}`) : null;
const project = existingParent ? {id:existingParent.projectId}
  : await api('POST','/projects',{title:`E2E-MiniMax-nested-${Date.now()}`,format:'manju',market:'cn'});
const childTask='先读 deliver/logline 技能，为《重生破产前夜》写一条片名与一句话卖点。林舟重生回破产前三天，通过谈判阻止合伙人周明夺权。创建一个 logline 候选，执行 Schema、TitleClarityGate 和 done_check。';
const parent = existingParent || await api('POST','/runs',{projectId:project.id,agentId:'orch.writing',
  inputJson:{format:'manju',task:`本次必须使用 subagent_spawn 委派，且只调用一次：role=custom, agentId=topic.logline_title, mode=single, task=${childTask}。等待子任务成功，使用子任务产物完成父任务，不要自行创建重复产物。`}});
assert.equal(parent.agentId,'orch.writing','parent must use the production orchestrator');
await waitRun(parent.id,'nested test parent');
const replay=await api('GET',`/runs/${parent.id}/replay`);
const spawn=replay.steps.find(s=>s.kind==='tool_call' && !s.payload?.child_run_id &&
  s.payload.name==='subagent_spawn' && s.payload.args?.agentId==='topic.logline_title');
assert.ok(spawn,'missing persisted parent delegation call');
const output=replay.steps.find(s=>s.kind==='tool_result' && !s.payload?.child_run_id && s.payload.id===spawn.payload.id);
assert.ok(output,'missing persisted delegation result');
const result=JSON.parse(output.payload.result);
writeFileSync(process.env.E2E_SUBAGENT_REPORT || '/tmp/xzm-minimax-subagent-report.json',JSON.stringify({projectId:project.id,parentRunId:parent.id,result},null,2));
assert.equal(result.ok,true);
assert.equal(result.status,'succeeded');
assert.equal(result.artifactIds.length,1);
assert.ok(replay.steps.some(s=>s.kind==='subagent' && s.payload.phase==='admitted' &&
  s.payload.spawning_run_id===parent.id && s.payload.spawned_run_id===result.runId),'missing child admission');
assert.ok(replay.steps.some(s=>s.kind==='run_end' && s.payload.child_run_id===result.runId &&
  s.payload.status==='succeeded'),'missing persisted child terminal proof');
assert.ok(replay.steps.some(s=>s.kind==='tool_call' && s.payload.child_run_id===result.runId &&
  s.payload.name==='skill_read' && JSON.stringify(s.payload.args).includes('deliver/logline')));
const artifacts=await api('GET',`/projects/${project.id}/artifacts`);
const artifact=artifacts.find(a=>a.id===result.artifactIds[0] && a.createdByRunId===result.runId && a.type==='logline');
assert.ok(artifact,'missing child-owned logline');
const version=result.outputVersions?.[artifact.id];
assert.ok(Number.isSafeInteger(version) && version>0,'missing output version evidence');
assert.equal(artifact.version,version);
assert.ok(replay.steps.some(s=>s.kind==='tool_result' && s.payload.child_run_id===result.runId &&
  s.payload.status==='done' && s.payload.artifactWrite?.id===artifact.id &&
  s.payload.artifactWrite.projectId===project.id && s.payload.artifactWrite.version===version),'missing persisted artifact write receipt');
console.log(`PASS subagent_spawn -> ${result.agentId || 'topic.logline_title'} ${result.runId} artifacts=1`);
