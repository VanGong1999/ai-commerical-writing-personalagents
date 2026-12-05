/** Fork lifecycle ownership; this is not isolation from deliberate daemonization. */
import {spawn} from 'node:child_process';

export function spawnNestedWorker(args, env) {
  const grouped = process.platform !== 'win32';
  return spawn(process.execPath, args, {
    env:{...env, XZM_NESTED_PROCESS_GROUP:grouped ? '1' : ''},
    detached:grouped,
    stdio:['ignore', 'pipe', 'pipe', 'ipc'],
  });
}

export function signalNestedWorker(child, signal) {
  if (!child.pid) return;
  if (process.platform === 'win32') { child.kill(signal); return; }
  // The PID is the group leader we spawned, never the owning Worker's group.
  try { process.kill(-child.pid, signal); }
  catch (error) { if (error.code !== 'ESRCH') throw error; }
}

export function watchNestedParent(channel) {
  if (channel !== process || process.env.XZM_NESTED_PROCESS_GROUP !== '1' || process.platform === 'win32') return;
  // A lost owner cannot supervise cooperative cancellation or its escalation.
  // Each managed nested fork owns its own group and receives this IPC event.
  const stop = () => signalNestedWorker({pid:process.pid}, 'SIGKILL');
  // Cooperative AbortSignal subscribers run synchronously and may never return.
  // Owner loss must terminate before invoking any such application handlers.
  if (channel.connected) channel.prependOnceListener('disconnect', stop);
  else stop();
}
