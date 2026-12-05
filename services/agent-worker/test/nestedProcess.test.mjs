import test from 'node:test';
import assert from 'node:assert/strict';
import {getEventListeners} from 'node:events';
import {runNestedProcess, nestedRunId, writeFrame} from '../src/nestedProcess.js';

test('frozen clock still yields unique sibling identities', () => {
  const original = Date.now;
  Date.now = () => 1;
  try { assert.equal(new Set(Array.from({length:128}, () => nestedRunId('p',1))).size,128); }
  finally { Date.now = original; }
});

test('large final UTF-8 frame drains before exit', async () => {
  const url = new URL('../src/nestedProcess.js', import.meta.url).href;
  const source = `import {writeFrame} from ${JSON.stringify(url)}; await writeFrame({kind:'result', result:'猫'.repeat(900000)}); process.exit(0)`;
  assert.equal(await runNestedProcess({args:['--input-type=module','-e',source]}),'猫'.repeat(900000));
});

for (const mode of ['abort','timeout']) test(mode+' closes a SIGTERM-ignoring child and removes abort listener',async () => {
  const controller = new AbortController();
  const source = "process.on('SIGTERM',()=>{}); console.log(JSON.stringify({kind:'event',event:process.pid})); setInterval(()=>{},1000)";
  let pid;
  await assert.rejects(runNestedProcess({args:['-e',source],signal:controller.signal,timeoutMs:1000,graceMs:30,
    publish:id=>{pid=id;if(mode==='abort') controller.abort();}}), mode==='abort'?/cancelled/:/timeout/);
  assert.ok(pid);
  assert.throws(()=>process.kill(pid,0),{code:'ESRCH'});
  assert.equal(getEventListeners(controller.signal,'abort').length,0);
});

test('existing failed or successful proof wins over exceptional close; pre-proof cancellation writes once',async()=>{
  const {confirmNestedTerminal}=await import('../src/nestedProcess.js');
  for(const status of ['failed','succeeded',null]){
    const steps=status?[{kind:'run_end',payload:{child_run_id:'c',status}}]:[];
    const child={runId:'c',status:'cancelled',exitReason:'cancelled'};
    const confirm=()=>confirmNestedTerminal(child,async()=>({steps}),async payload=>steps.push({kind:'run_end',payload}));
    assert.equal((await confirm()).status,status||'cancelled');
    await confirm();
    assert.equal(steps.length,1);
    if(!status) assert.equal(steps[0].payload.event_id,'c:run_end');
  }
});

test('large Chinese delegation uses IPC instead of operating-system environment limits', async () => {
  const text = '中文委派引用'.repeat(40000);
  const source = `process.once('message', frame => {
    if (frame.kind !== 'init') process.exit(3);
    console.log(JSON.stringify({kind:'result', result:{text:frame.spec.job.input, legacy:process.env.NESTED_AGENT_SPEC ?? null}}));
    process.disconnect();
  });`;
  const result = await runNestedProcess({args:['-e',source], spec:{job:{id:'j',input:text},run:{id:'r'}},
    env:{...process.env,NESTED_AGENT_SPEC:'stale-secret-spec'}, timeoutMs:1000});
  assert.equal(result.text, text);
  assert.equal(result.legacy, null);
});

test('oversized delegation is rejected before starting a child', async () => {
  let started = false;
  await assert.rejects(runNestedProcess({args:['-e',"console.log(JSON.stringify({kind:'event',event:'started'})); console.log(JSON.stringify({kind:'result',result:true}))"],
    spec:{job:{id:'j',input:'猫'.repeat(1500000)},run:{id:'r'}}, publish:()=>{started=true;}}),
    {code:'SUBAGENT_INPUT_TOO_LARGE'});
  assert.equal(started,false);
});

test('child protocol failures retain their error code', async () => {
  await assert.rejects(runNestedProcess({args:['-e',
    "console.log(JSON.stringify({kind:'error',code:'SUBAGENT_INPUT_INVALID',message:'Invalid initialization'}));process.exit(2)"]}),
    {code:'SUBAGENT_INPUT_INVALID'});
});

test('oversized stdout frames stop the child instead of growing parent memory without bound', async () => {
  const source="process.stdout.write('x'.repeat(17*1024*1024)); setInterval(()=>{},1000)";
  await assert.rejects(runNestedProcess({args:['-e',source],timeoutMs:1000,graceMs:30}),
    {code:'SUBAGENT_OUTPUT_TOO_LARGE'});
});

test('unrelated JSON diagnostics cannot crash the parent frame parser', async () => {
  const source="console.log('null');console.log('[]');console.log(JSON.stringify({kind:'result',result:'ok'}))";
  assert.equal(await runNestedProcess({args:['-e',source]}),'ok');
});

test('terminal evidence persists typed failure and overrides an unacknowledged transport error',async()=>{
  const {confirmNestedTerminal}=await import('../src/nestedProcess.js');
  const steps=[];
  const read=async()=>({steps});
  const append=async payload=>steps.push({kind:'run_end',payload});
  await confirmNestedTerminal({runId:'c',status:'failed',exitReason:'subagent timeout',errorCode:'SUBAGENT_TIMEOUT'},read,append);
  assert.equal(steps[0].payload.error_code,'SUBAGENT_TIMEOUT');
  const recovered=await confirmNestedTerminal({runId:'c',status:'failed',errorCode:'SUBAGENT_PROCESS_FAILED'},read,append);
  assert.equal(recovered.errorCode,'SUBAGENT_TIMEOUT');
  const succeeded=await confirmNestedTerminal({runId:'s',status:'failed',errorCode:'SUBAGENT_PROCESS_FAILED'},
    async()=>({steps:[{kind:'run_end',payload:{child_run_id:'s',status:'succeeded'}}]}),append);
  assert.equal(succeeded.status,'succeeded');
  assert.equal(succeeded.errorCode,undefined);
});

test('in-process nested work gets the same configurable timeout and waits for cancellation acknowledgement', async () => {
  const {runWithNestedDeadline}=await import('../src/nestedProcess.js');
  let acknowledge, notified;
  const aborted=new Promise(resolve=>{notified=resolve;});
  let settled=false;
  const pending=runWithNestedDeadline(async signal=>{
    await new Promise(resolve=>{acknowledge=resolve;signal.addEventListener('abort',notified,{once:true});});
    return 'late-success';
  },{timeoutMs:20}).finally(()=>{settled=true;});
  await aborted;
  assert.equal(settled,false,'never synthesize terminal evidence while an inline operation is still running');
  acknowledge();
  await assert.rejects(pending,{code:'SUBAGENT_TIMEOUT'});
});

test('in-process deadline propagates parent cancellation and cleans up its listener', async () => {
  const {runWithNestedDeadline}=await import('../src/nestedProcess.js');
  const parent=new AbortController();
  const pending=runWithNestedDeadline(signal=>new Promise((resolve,reject)=>{
    signal.addEventListener('abort',()=>reject(signal.reason),{once:true});
  }),{signal:parent.signal,timeoutMs:1000});
  parent.abort(new Error('author cancelled'));
  await assert.rejects(pending,{code:'SUBAGENT_CANCELLED'});
  assert.equal(getEventListeners(parent.signal,'abort').length,0);
  assert.equal(await runWithNestedDeadline(async()=>42,{timeoutMs:1000}),42);
});

test('timeout does not hide an unknown mutation or failed persistence acknowledgement',async()=>{
  const {runWithNestedDeadline}=await import('../src/nestedProcess.js');
  for (const code of ['mutation_result_unknown','RUN_STEP_PERSIST_FAILED']) {
    const critical=Object.assign(new Error('acknowledgement unavailable'),{code});
    await assert.rejects(runWithNestedDeadline(async signal=>{
      await new Promise(resolve=>signal.addEventListener('abort',resolve,{once:true}));
      throw critical;
    },{timeoutMs:10}),error=>error===critical);
  }
});
