import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, readFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
import {runNestedProcess} from '../src/nestedProcess.js';

// A direct-child-only kill leaves this real command alive. It can keep the
// result pipe open or write after the parent reports the branch has stopped.
for (const mode of ['abort', 'timeout', 'success']) {
  for (const inheritedOutput of [true, false]) {
    test(`${mode} reaps an owned SIGTERM-ignoring command (${inheritedOutput ? 'inherited' : 'closed'} output)`,
      {skip:process.platform === 'win32'}, async t => {
      const folder = await mkdtemp(join(tmpdir(), 'nested-command-'));
      const marker = join(folder, 'late-write');
      const controller = new AbortController();
      let pid, pending;
      t.after(async () => {
        if (pid) { try { process.kill(pid, 'SIGKILL'); } catch (e) { if (e.code !== 'ESRCH') throw e; } }
        if (pending) await pending;
        await rm(folder, {recursive:true, force:true});
      });
      const command = `const fs=require('node:fs');
        process.on('SIGTERM',()=>{});
        setTimeout(()=>fs.writeFileSync(${JSON.stringify(marker)},'unexpected late effect'),450);
        setTimeout(()=>process.exit(0),1600);
        process.send('ready');`;
      const source = `const {spawn}=require('node:child_process');
        process.on('SIGTERM',()=>process.exit(0));
        const command=spawn(process.execPath,['-e',${JSON.stringify(command)}],
          {stdio:['ignore',${JSON.stringify(inheritedOutput ? 'inherit' : 'ignore')},'ignore','ipc']});
        command.once('message',()=>{
          console.log(JSON.stringify({kind:'event',event:command.pid}));
          if(${JSON.stringify(mode)}==='success') {
            console.log(JSON.stringify({kind:'result',result:'complete'}));process.exit(0);
          }
        });`;
      pending = runNestedProcess({args:['-e',source], signal:controller.signal,
        timeoutMs:mode === 'timeout' ? 200 : 2000, graceMs:30,
        publish:value => { pid=value; if (mode === 'abort') controller.abort(); },
      }).then(result => ({result}), error => ({error}));
      const outcome = await Promise.race([pending, delay(900).then(() => ({stalled:true}))]);
      assert.ok(pid, 'the actual command must start before cancellation');
      assert.equal(outcome.stalled, undefined, 'owned command must not hold the branch pipe open');
      if (mode === 'success') assert.equal(outcome.result, 'complete');
      else assert.equal(outcome.error?.code, mode === 'abort' ? 'SUBAGENT_CANCELLED' : 'SUBAGENT_TIMEOUT');
      await delay(500);
      await assert.rejects(readFile(marker), {code:'ENOENT'}, 'no command writes after branch completion');
    });
  }
}
