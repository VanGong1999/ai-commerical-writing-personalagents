/** Real-response fault injection: retain the actual API result, then stall its
 * caller without acknowledging cancellation. No model/API response is replaced. */
import {existsSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {api} from '../../services/agent-worker/src/apiClient.js';

const directory = process.env.OWNERSHIP_HELD_DIRECTORY;
if (directory) {
  const original = api.agentChat;
  api.agentChat = async (payload, options = {}) => {
    const actual = await original(payload, options);
    if (!payload.runId?.startsWith('nested_') || existsSync(join(directory,'held.json'))) return actual;
    let command;
    if (process.env.OWNERSHIP_START_COMMAND === '1') {
      const lateMs = process.env.OWNERSHIP_LATE_WRITE_MS === '45000' ? 45000 : 15000;
      const source = `const fs=require('node:fs');process.on('SIGTERM',()=>{});
        setTimeout(()=>fs.writeFileSync(${JSON.stringify(join(directory,'late-write'))},'orphan effect'),${lateMs});
        setInterval(()=>{},1000);process.send('ready');`;
      command = spawn(process.execPath,['-e',source],{stdio:['ignore','ignore','ignore','ipc']});
      await new Promise(resolve => command.once('message',resolve));
    }
    const note = {pid:process.pid,runId:payload.runId,commandPid:command?.pid,
      actualResponseHash:createHash('sha256').update(JSON.stringify(actual)).digest('hex')};
    writeFileSync(join(directory,'held.json'),JSON.stringify(note),{mode:0o600});
    const aborted = () => writeFileSync(join(directory,'abort-observed.json'),JSON.stringify({ignoredAbort:true}),{mode:0o600});
    if (options.signal?.aborted) aborted();
    else options.signal?.addEventListener('abort',aborted,{once:true});
    await new Promise(resolve => {
      const timer = setInterval(() => {
        if (existsSync(join(directory,'release'))) {clearInterval(timer);resolve();}
      },50);
    });
    options.signal?.removeEventListener('abort',aborted);
    return actual;
  };
}
