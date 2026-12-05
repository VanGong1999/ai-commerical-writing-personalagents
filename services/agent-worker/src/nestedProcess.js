import { randomUUID } from 'node:crypto';
import {spawnNestedWorker, signalNestedWorker, watchNestedParent} from './nestedProcessOwnership.js';

export function nestedRunId(parent, depth) {
  return `nested_${parent || 'root'}_${depth}_${randomUUID()}`;
}

export function writeFrame(frame) {
  return new Promise((resolve, reject) => process.stdout.write(JSON.stringify(frame) + '\n',
    error => error ? reject(error) : resolve()));
}

function deadline(value) {
  const n = Number(value);
  if (!Number.isSafeInteger(n) || n < 1 || n > 2147483647) throw new Error('Invalid subagent timeout');
  return n;
}

const MAX_SPEC_BYTES = 4 * 1024 * 1024;
const MAX_FRAME_BYTES = 16 * 1024 * 1024;
function nestedError(code, message) {
  return Object.assign(new Error(message), {code});
}

function checkedSpec(value) {
  let raw;
  try { raw = typeof value === 'string' ? value : JSON.stringify(value); }
  catch { throw nestedError('SUBAGENT_INPUT_INVALID', 'Invalid subagent initialization'); }
  if (typeof raw !== 'string') throw nestedError('SUBAGENT_INPUT_INVALID', 'Invalid subagent initialization');
  if (Buffer.byteLength(raw, 'utf8') > MAX_SPEC_BYTES) {
    throw nestedError('SUBAGENT_INPUT_TOO_LARGE', 'Subagent initialization exceeds 4 MiB; narrow delegated references');
  }
  let spec;
  try { spec = JSON.parse(raw); }
  catch { throw nestedError('SUBAGENT_INPUT_INVALID', 'Invalid subagent initialization JSON'); }
  if (typeof spec?.job?.id !== 'string' || !spec.job.id || typeof spec?.run?.id !== 'string' || !spec.run.id) {
    throw nestedError('SUBAGENT_INPUT_INVALID', 'Subagent initialization requires job.id and run.id');
  }
  return spec;
}

// Environment payloads remain readable for old launchers, but new parents use
// bounded IPC so large references never hit the OS per-environment-value limit.
export async function receiveNestedSpec({channel = process, env = process.env, timeoutMs = 30000} = {}) {
  if (env.NESTED_AGENT_SPEC) return checkedSpec(env.NESTED_AGENT_SPEC);
  if (!channel.connected) throw nestedError('SUBAGENT_START_FAILED', 'missing NESTED_AGENT_SPEC or IPC initialization');
  return new Promise((resolve, reject) => {
    const finish = (error, spec) => {
      clearTimeout(timer);
      channel.removeListener('message', message);
      channel.removeListener('disconnect', disconnected);
      if (error) reject(error); else resolve(spec);
    };
    const disconnected = () => finish(nestedError('SUBAGENT_START_FAILED', 'Subagent initialization channel disconnected'));
    const message = frame => {
      if (frame?.kind === 'control_abort') return finish(nestedError('SUBAGENT_CANCELLED', 'subagent cancelled'));
      if (frame?.kind !== 'init') return;
      try { finish(null, checkedSpec(frame.spec)); } catch (error) { finish(error); }
    };
    const timer = setTimeout(() => finish(nestedError('SUBAGENT_START_FAILED', 'Subagent initialization timeout')), deadline(timeoutMs));
    channel.on('message', message);
    channel.once('disconnect', disconnected);
  });
}

// Inline execution must finish observing cancellation before its terminal
// proof is written. Racing the operation against a timer would leave writes
// running after the parent has already accepted a failed result.
export async function runWithNestedDeadline(operation, {
  signal, timeoutMs = process.env.AGENT_SUBAGENT_TIMEOUT_MS ?? 600000,
} = {}) {
  const timeout = deadline(timeoutMs);
  const controller = new AbortController();
  const abort = () => controller.abort(nestedError('SUBAGENT_CANCELLED', signal?.reason?.message || 'subagent cancelled'));
  if (signal?.aborted) abort();
  signal?.addEventListener('abort', abort, {once:true});
  const timer = setTimeout(() => controller.abort(nestedError('SUBAGENT_TIMEOUT', 'subagent timeout')), timeout);
  try {
    controller.signal.throwIfAborted();
    const result = await operation(controller.signal);
    controller.signal.throwIfAborted();
    return result;
  } catch (error) {
    if (['mutation_result_unknown', 'RUN_STEP_PERSIST_FAILED'].includes(error?.code)) throw error;
    controller.signal.throwIfAborted();
    throw error;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}

// Only the owning worker talks to the lease API. Each descendant relays
// admissions over its direct parent channel, including nested forks.
export function parentAdmission(channel = process, timeoutMs = 30000) {
  const controller = new AbortController();
  const pending = new Map();
  function deny(reason = 'lease_unverified') {
    if (!controller.signal.aborted) controller.abort(new Error(reason));
    for (const settle of pending.values()) settle();
  }
  channel.on('disconnect', () => deny());
  watchNestedParent(channel);
  channel.on('message', frame => {
    if (frame?.kind === 'control_abort') deny(frame.reason);
    if (frame?.kind !== 'admission_result') return;
    const settle = pending.get(frame.id);
    if (!settle) return;
    if (frame.ok !== true) deny(frame.reason);
    else settle();
  });
  function checkAdmission() {
    if (!channel.connected) deny();
    controller.signal.throwIfAborted();
    const id = randomUUID();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => deny(), timeoutMs);
      pending.set(id, () => {
        clearTimeout(timer);
        pending.delete(id);
        if (controller.signal.aborted) reject(controller.signal.reason);
        else resolve();
      });
      try {
        channel.send({kind:'admission', id}, error => { if (error) deny(); });
      } catch { deny(); }
    });
  }
  return {signal:controller.signal, checkAdmission};
}

export async function runNestedProcess({args, env, spec, publish, signal, checkAdmission,
  timeoutMs = process.env.AGENT_SUBAGENT_TIMEOUT_MS ?? 600000, graceMs = 2000}) {
  const timeout = deadline(timeoutMs);
  const grace = deadline(graceMs);
  const initialization = spec === undefined ? undefined : checkedSpec(spec);
  const childEnv = {...(env || process.env)};
  if (initialization) delete childEnv.NESTED_AGENT_SPEC;
  const abortReason = () => signal?.reason?.name === 'AbortError' ? 'subagent cancelled' : signal?.reason?.message || 'subagent cancelled';
  if (signal?.aborted) throw nestedError('SUBAGENT_CANCELLED', abortReason());
  return new Promise((resolve,reject) => {
    const child = spawnNestedWorker(args,childEnv);
    let result, failure, escalation, frameParts = [], frameBytes = 0, stderr = '';
    const signalChild = signal => {
      try { signalNestedWorker(child, signal); }
      catch (error) { failure ??= nestedError('SUBAGENT_TERMINATION_FAILED', error.message); }
    };
    function terminate(reason, code = 'SUBAGENT_START_FAILED') {
      if (escalation) return;
      failure ??= nestedError(code, reason);
      signalChild('SIGTERM');
      escalation = setTimeout(() => signalChild('SIGKILL'),grace);
    }
    const send = frame => {
      if (!child.connected) return;
      try { child.send(frame, error => { if (error) terminate('lease_unverified'); }); }
      catch { terminate('lease_unverified'); }
    };
    if (initialization) child.once('spawn', () => send({kind:'init', spec:initialization}));
    child.on('message', async frame => {
      if (frame?.kind !== 'admission' || typeof frame.id !== 'string') return;
      try {
        if (!checkAdmission || failure) throw failure || new Error('lease_unverified');
        signal?.throwIfAborted();
        await checkAdmission();
        signal?.throwIfAborted();
        if (!failure) send({kind:'admission_result', id:frame.id, ok:true});
      } catch (error) {
        send({kind:'admission_result', id:frame.id, ok:false, reason:error.message});
      }
    });
    const abort = () => {
      if (escalation) return;
      failure = nestedError('SUBAGENT_CANCELLED', abortReason());
      send({kind:'control_abort', reason:failure.message});
      escalation = setTimeout(() => {
        escalation = undefined;
        terminate(failure.message, failure.code);
      }, grace);
    };
    const timer = setTimeout(() => terminate('subagent timeout', 'SUBAGENT_TIMEOUT'),timeout);
    signal?.addEventListener('abort',abort,{once:true});
    child.stdout.setEncoding('utf8').on('data',chunk => {
      if (escalation) return;
      // Keep fragments until a full frame arrives. Repeatedly flattening and
      // scanning an ever-growing string makes large single frames quadratic.
      let start = 0;
      while (start < chunk.length) {
        const newline = chunk.indexOf('\n', start);
        const part = chunk.slice(start, newline < 0 ? chunk.length : newline);
        frameBytes += Buffer.byteLength(part, 'utf8');
        if (frameBytes > MAX_FRAME_BYTES) {
          frameParts = []; frameBytes = 0;
          terminate('Subagent output frame exceeds 16 MiB', 'SUBAGENT_OUTPUT_TOO_LARGE');
          return;
        }
        frameParts.push(part);
        if (newline < 0) break;
        const line = frameParts.join('');
        frameParts = []; frameBytes = 0;
        start = newline + 1;
        let frame;
        try { frame = JSON.parse(line); } catch { continue; }
        if (frame?.kind === 'event') publish?.(frame.event);
        if (frame?.kind === 'result') result = frame.result;
        if (frame?.kind === 'error') failure ??= nestedError(frame.code || 'SUBAGENT_EXECUTION_FAILED', frame.message);
      }
    });
    child.stderr.setEncoding('utf8').on('data', chunk => { stderr = (stderr + chunk).slice(-4096); });
    child.once('error',error => { failure ??= nestedError('SUBAGENT_START_FAILED', error.message); });
    // A command can outlive its launcher and retain its output pipes. Reap on
    // exit, before waiting for close; normal completion also owns its commands.
    child.once('exit', () => signalChild('SIGKILL'));
    child.once('close',code => {
      clearTimeout(timer);
      clearTimeout(escalation);
      signal?.removeEventListener('abort',abort);
      if (failure) reject(failure);
      else if (code !== 0 || result === undefined) reject(nestedError(code !== 0 ? 'SUBAGENT_PROCESS_FAILED' : 'SUBAGENT_RESULT_UNAVAILABLE', `nested worker exited ${code}: ${stderr}`));
      else resolve(result);
    });
  });
}

export function nestedTerminalId(runId) {
  return runId + ':run_end';
}

// The child is already closed. Read the acknowledged outcome before adding
// synthetic evidence for termination that happened outside the child runtime.
export async function confirmNestedTerminal(child, readReplay, append) {
  const replay = await readReplay();
  if (!Array.isArray(replay?.steps)) throw new Error('Cannot confirm child terminal evidence');
  const proof = steps => steps.find(step => step.kind === 'run_end' && step.payload?.child_run_id === child.runId);
  const prior = proof(replay.steps);
  const confirmed = step => ({...child, status:step.payload.status,
    exitReason:step.payload.reason || step.payload.status, errorCode:step.payload.error_code});
  if (prior) return confirmed(prior);
  await append({ child_run_id: child.runId, status: child.status, reason: child.exitReason,
    error_code: child.errorCode,
    event_id: nestedTerminalId(child.runId) });
  const winner = proof((await readReplay())?.steps || []);
  if (!winner) throw new Error('Missing acknowledged child terminal evidence');
  return confirmed(winner);
}
