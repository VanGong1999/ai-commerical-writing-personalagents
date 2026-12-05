/** Re-deliver a real completed root receipt through the production executor. */
import fs from 'node:fs';
import {api} from '../../services/agent-worker/src/apiClient.js';
import {runAgentJob} from '../../services/agent-worker/src/runSession.js';
import {resolveSubagent} from '../../packages/agent-runtime/src/index.ts';
import {nestedInputHash} from '../../services/agent-worker/src/nestedReplay.js';
const reportPath=process.env.E2E_SOURCE_REPORT||'/tmp/real-acceptance-ledger.json';
const original=JSON.parse(fs.readFileSync(reportPath));
const run=await api.getRun(original.parentRunId);
const job=(await api.listJobs()).find(job=>job.resultRef===run.id);
if(!job)throw Error('Missing original root job');
const before=await api.getRunReplay(run.id);
const saved=before.steps.findLast(s=>s.kind==='receipt'&&s.payload?.terminalResult?.runId===run.id)?.payload.terminalResult;
if(!saved?.receipt?.acceptance)throw Error('Actual provider result lacks acceptance evidence');
let result,error;
try{result=await runAgentJob({job,run,publish(){}});}catch(caught){error=caught;}
const expectStale=process.env.E2E_EXPECT_STALE==='1';
if(expectStale?error?.code!=='RUN_CONTRACT_CHANGED':!!error)throw error||Error('Expected stale success to be withheld');
const children=[];
if(!expectStale&&process.env.E2E_VERIFY_CHILDREN==='1'){
 for(const step of before.steps.filter(s=>s.kind==='subagent'&&s.payload?.phase==='admitted')){
  const admitted=step.payload,input={format:run.inputJson.format,task:admitted.task};
  if(nestedInputHash(input)!==admitted.inputHash)throw Error('Test cannot reconstruct exact admitted child input');
  const role=before.steps.find(s=>s.kind==='tool_call'&&s.payload?.id===admitted.sourceCallId)?.payload.args?.role;
  if(role!=='scout')throw Error('This acceptance case verifies the built-in scout only');
  const childId=admitted.spawned_run_id;
  const child=await runAgentJob({job:{id:childId.slice(0,-4),projectId:run.projectId,payload:{nested:true,depth:1,
    parentRunId:run.id,controlRunId:run.id,controlJobId:job.id,controlLeaseVersion:job.leaseVersion,
    subagentRole:role,securityMode:'readonly',nestedStrictAllowlist:true,toolsAllowlist:resolveSubagent(role).toolsAllowlist,input}},
   run:{id:childId,agentId:admitted.agent_id,projectId:run.projectId,inputJson:input},publish(){}});
  if(child.status!=='succeeded')throw Error('Child receipt could not be redelivered');
  children.push({runId:child.runId,receiptId:child.receiptId,acceptanceHash:child.receipt.acceptance.hash,status:child.status});
 }
}
const after=await api.getRunReplay(run.id);
if(!expectStale&&JSON.stringify(result.optionalChildFailures)!==JSON.stringify(saved.optionalChildFailures))throw Error('Cached delivery lost its optional failure disclosure');
if(JSON.stringify(after.steps)!==JSON.stringify(before.steps)||!expectStale&&(result.status!=='succeeded'||result.receipt.acceptance.hash!==saved.receipt.acceptance.hash))throw Error('Receipt validation changed execution history');
const out={runId:run.id,status:expectStale?'withheld':result.status,errorCode:error?.code,changedComponents:error?.changedComponents,receiptId:saved.receiptId,acceptance:saved.receipt.acceptance,optionalChildFailures:result?.optionalChildFailures,children,stepsUnchanged:true,stepCount:after.steps.length};
fs.writeFileSync(process.env.E2E_REPLAY_REPORT||'/tmp/real-acceptance-replay.json',JSON.stringify(out,null,2));
console.log(JSON.stringify(out));
