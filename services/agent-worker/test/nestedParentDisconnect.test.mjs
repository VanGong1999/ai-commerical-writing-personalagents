import test from 'node:test';
import assert from 'node:assert/strict';
import {once} from 'node:events';
import {mkdtemp, readFile, rm} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {setTimeout as delay} from 'node:timers/promises';
import {spawnNestedWorker, signalNestedWorker} from '../src/nestedProcessOwnership.js';

for (const {nested,slowAbort} of [{nested:false},{nested:true},{nested:false,slowAbort:true}]) test(`parent IPC loss stops ${nested ? 'independently grouped descendants' : slowAbort ? 'a synchronously slow abort subscriber' : 'an owned worker and command'} even when work ignores abort`,
  {skip:process.platform === 'win32'}, async t => {
  const folder = await mkdtemp(join(tmpdir(), 'nested-orphan-'));
  const marker = join(folder, 'late-write');
  const url = new URL('../src/nestedProcess.js', import.meta.url).href;
  const command = `require('node:fs');process.on('SIGTERM',()=>{});
    setTimeout(()=>require('node:fs').writeFileSync(${JSON.stringify(marker)},'orphan effect'),600);
    setInterval(()=>{},1000);process.send('ready');`;
  const leaf = `import {spawn} from 'node:child_process';
    import {parentAdmission} from ${JSON.stringify(url)};
    const control=parentAdmission();
    ${slowAbort ? "control.signal.addEventListener('abort',()=>{const until=Date.now()+900;while(Date.now()<until){}});" : ''}
    const command=spawn(process.execPath,['-e',${JSON.stringify(command)}],{stdio:['ignore','ignore','ignore','ipc']});
    command.once('message',()=>${nested ? "console.log(JSON.stringify({kind:'event',event:{kind:'ready',pid:command.pid,workerPid:process.pid}}))" : "process.send({kind:'ready',pid:command.pid})"});
    // Represents a pending third-party operation with no cancellation support.
    setInterval(()=>{},1000);`;
  const source = nested ? `import {parentAdmission,runNestedProcess} from ${JSON.stringify(url)};
    const control=parentAdmission();
    await runNestedProcess({args:['--input-type=module','-e',${JSON.stringify(leaf)}],
      signal:control.signal,timeoutMs:10000,publish:event=>process.send(event)});` : leaf;
  const child = spawnNestedWorker(['--input-type=module','-e',source], process.env);
  const exited = once(child, 'exit');
  let commandPid, workerPid;
  t.after(async () => {
    signalNestedWorker(child, 'SIGKILL');
    if (workerPid) signalNestedWorker({pid:workerPid},'SIGKILL');
    if (commandPid) { try { process.kill(commandPid, 'SIGKILL'); } catch (e) { if (e.code !== 'ESRCH') throw e; } }
    await exited;
    await rm(folder,{recursive:true,force:true});
  });
  const ready = await once(child, 'message',{signal:AbortSignal.timeout(3000)});
  commandPid = ready[0].pid;
  workerPid = ready[0].workerPid;
  assert.equal(ready[0].kind, 'ready');
  child.disconnect();
  const result = await Promise.race([exited.then(() => 'exited'), delay(1000).then(() => 'still-running')]);
  assert.equal(result,'exited','IPC disconnect must stop work without waiting for its AbortSignal acknowledgement');
  await delay(700);
  await assert.rejects(readFile(marker),{code:'ENOENT'},'an orphan must not continue writing');
});
