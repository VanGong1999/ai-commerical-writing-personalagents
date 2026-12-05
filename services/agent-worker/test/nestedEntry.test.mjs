import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ENTRY = join(HERE, "..", "src", "nestedEntry.js");

describe("nestedEntry", () => {
  it("exits 2 when NESTED_AGENT_SPEC is missing", () => {
    const r = spawnSync(process.execPath, [ENTRY], {
      env: { ...process.env, NESTED_AGENT_SPEC: "" },
    });
    assert.equal(r.status, 2);
    assert.match(String(r.stderr), /missing NESTED_AGENT_SPEC/);
  });
});

it('IPC entry receives a bounded spec without environment payload', async () => {
  const {runNestedProcess} = await import('../src/nestedProcess.js');
  const url = new URL('../src/nestedProcess.js', import.meta.url).href;
  const source = `import {receiveNestedSpec,writeFrame} from ${JSON.stringify(url)};
    const spec=await receiveNestedSpec(); await writeFrame({kind:'result',result:spec}); process.disconnect();`;
  const spec={job:{id:'job',payload:{text:'中文来源'.repeat(30000)}},run:{id:'run'}};
  const actual=await runNestedProcess({args:['--input-type=module','-e',source],spec,timeoutMs:1000});
  assert.deepEqual(actual,spec);
});

it('entry rejects invalid, oversized and disconnected bootstrap inputs', async () => {
  const {receiveNestedSpec} = await import('../src/nestedProcess.js');
  const {EventEmitter} = await import('node:events');
  for (const [value,code] of [
    ['{','SUBAGENT_INPUT_INVALID'],
    [JSON.stringify({job:{id:'j'},run:{id:'r'},input:'猫'.repeat(1500000)}),'SUBAGENT_INPUT_TOO_LARGE'],
    ['{}','SUBAGENT_INPUT_INVALID'],
  ]) {
    await assert.rejects(receiveNestedSpec({env:{NESTED_AGENT_SPEC:value}}),{code});
  }
  const channel=new EventEmitter();channel.connected=true;
  const pending=receiveNestedSpec({channel,env:{},timeoutMs:1000});
  channel.emit('disconnect');
  await assert.rejects(pending,{code:'SUBAGENT_START_FAILED'});
  assert.equal(channel.listenerCount('message'),0);
  assert.equal(channel.listenerCount('disconnect'),0);
});

it('real nested dispatch preserves bounded-input failure for terminal recovery', () => {
  const sessionURL=new URL('../src/runSession.js',import.meta.url).href;
  const source=`import {runNestedAgentJob} from ${JSON.stringify(sessionURL)};
    const result=await runNestedAgentJob({agentId:'topic.logline_title',projectId:'p',parentRunId:'parent',
      input:{task:'猫'.repeat(800000)},depth:1});
    console.log(JSON.stringify(result));`;
  const child=spawnSync(process.execPath,['--input-type=module','-e',source],{
    env:{...process.env,AGENT_SUBAGENT_FORK:'true',MINIMAX_API_KEY:'',DEEPSEEK_API_KEY:'',OPENAI_COMPAT_API_KEY:''},
    timeout:10000,encoding:'utf8',
  });
  assert.equal(child.status,0,child.stderr);
  const result=JSON.parse(child.stdout.trim().split('\n').at(-1));
  assert.equal(result.status,'failed');
  assert.equal(result.errorCode,'SUBAGENT_INPUT_TOO_LARGE');
  assert.equal(result.terminalProofRequired,true);
  assert.ok(result.runId.startsWith('nested_parent_1_'));
});

it('inline dispatch rechecks cancellation after admission before further work', async t => {
  const {runNestedAgentJob}=await import('../src/runSession.js');
  const {api}=await import('../src/apiClient.js');
  let apiCalls=0;
  for (const key of Object.keys(api)) if(typeof api[key]==='function') {
    t.mock.method(api,key,async()=>{apiCalls++;throw new Error('unexpected work after deadline');});
  }
  const previous=process.env.AGENT_SUBAGENT_TIMEOUT_MS;
  process.env.AGENT_SUBAGENT_TIMEOUT_MS='10';
  t.after(()=>{if(previous===undefined)delete process.env.AGENT_SUBAGENT_TIMEOUT_MS;else process.env.AGENT_SUBAGENT_TIMEOUT_MS=previous;});
  const result=await runNestedAgentJob({agentId:'topic.logline_title',projectId:'p',parentRunId:'parent',input:{task:'写作'},depth:1,
    checkAdmission:async()=>{await new Promise(resolve=>setTimeout(resolve,30));}});
  assert.equal(result.errorCode,'SUBAGENT_TIMEOUT');
  assert.equal(apiCalls,0,'expired admission must not start replay reads or other work');
});
