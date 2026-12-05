"""Process ownership and evidence checks for real acceptance scripts."""
from contextlib import contextmanager
import os
import signal
import subprocess
import shutil
from pathlib import Path


def node_binary():
    """Resolve a supported runtime without recording a server-specific path."""
    explicit = os.environ.get('E2E_NODE_BINARY') or os.environ.get('GATE_ENGINE_NODE')
    candidates = [explicit] if explicit else [shutil.which('node')]
    if not explicit:
        candidates.extend(sorted((Path.home() / '.nvm/versions/node').glob('v*/bin/node'), reverse=True))
    for candidate in candidates:
        if not candidate:
            continue
        try:
            result = subprocess.run([str(candidate), '--version'], capture_output=True, text=True, timeout=5, check=True)
            if int(result.stdout.strip().removeprefix('v').split('.')[0]) >= 22:
                return str(Path(candidate).resolve())
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    raise RuntimeError('Node.js 22+ is required; configure E2E_NODE_BINARY or put it on PATH.')


@contextmanager
def owned_process(command, **kwargs):
    """Reap this CLI and kill its private group, including orphaned forks."""
    proc = subprocess.Popen(command, start_new_session=True, **kwargs)
    try:
        yield proc
    finally:
        # The leader may already have exited while descendants still run.
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)


def clean_environment(outer, worker):
    return {k: v for k, v in (dict(outer) | dict(worker)).items()
            if not k.startswith('E2E_')}


def validate_usage(rows, expected_run_ids):
    if (not rows or any(not row.get('model', '').startswith('MiniMax') for row in rows)
            or not expected_run_ids.issubset({row.get('runId') for row in rows})):
        raise ValueError('Expected actual MiniMax usage for every receipted parent and child')


def capture_process_identity(pid):
    """Keep the observed lifetime, rather than a PID that can later be reused."""
    import psutil
    process = psutil.Process(pid)
    return (process.pid, process.create_time())


def _original_process(identity):
    import psutil
    try:
        process = psutil.Process(identity[0])
        if process.create_time() != identity[1] or not process.is_running():
            return None
        if process.status() == psutil.STATUS_ZOMBIE:
            return None
        return process
    except psutil.NoSuchProcess:
        return None


def process_identity_alive(identity):
    return _original_process(identity) is not None


def kill_process_identity(identity):
    import psutil
    process = _original_process(identity)
    if process is not None:
        try:
            # psutil also checks identity again if the PID changes after lookup.
            process.kill()
        except psutil.NoSuchProcess:
            pass
