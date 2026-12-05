"""Offline harness regressions: actual OS processes, no model calls."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import psutil
import real_acceptance_processes as process_tools

from real_acceptance_processes import owned_process, clean_environment, validate_usage


class HarnessTests(unittest.TestCase):
    def test_stale_process_identity_never_kills_the_current_owner_of_a_pid(self):
        process = subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
        try:
            identity = process_tools.capture_process_identity(process.pid)
            stale = (identity[0],identity[1]-60)
            self.assertFalse(process_tools.process_identity_alive(stale))
            process_tools.kill_process_identity(stale)
            self.assertIsNone(process.poll(),'A mismatched creation time must protect the live replacement')
            self.assertTrue(process_tools.process_identity_alive(identity))
            process_tools.kill_process_identity(identity)
            process.wait(timeout=5)
            self.assertFalse(process_tools.process_identity_alive(identity))
        finally:
            if process.poll() is None:process.kill()
            process.wait(timeout=5)

    def test_cleanup_reaps_cli_and_terminates_descendant_after_leader_exit(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / 'child.pid'
            child = "import os,signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);open(%r,'w').write(str(os.getpid()));time.sleep(60)" % str(marker)
            parent = "import subprocess,sys;subprocess.Popen([sys.executable,'-c',%r])" % child
            descendant = None
            try:
                with self.assertRaisesRegex(RuntimeError, 'observing failed'):
                    with owned_process([sys.executable, '-c', parent]) as proc:
                        proc.wait(timeout=5)
                        until = time.monotonic()+5
                        while not marker.exists() and time.monotonic()<until:
                            time.sleep(.01)
                        self.assertTrue(marker.exists())
                        descendant = psutil.Process(int(marker.read_text()))
                        raise RuntimeError('observing failed')
                until = time.monotonic()+5
                while descendant.is_running() and descendant.status()!=psutil.STATUS_ZOMBIE and time.monotonic()<until:
                    time.sleep(.01)
                self.assertTrue(not descendant.is_running() or descendant.status()==psutil.STATUS_ZOMBIE)
                self.assertIsNotNone(proc.returncode)
            finally:
                if descendant is not None and descendant.is_running():
                    descendant.kill()

    def test_environment_does_not_reuse_outer_e2e_or_worker_env_controls(self):
        result = clean_environment({'PATH':'ok','E2E_PARENT_RUN_ID':'old','E2E_EXPECT_STALE':'1'}, {'E2E_REPORT':'old','API_BASE':'local'})
        self.assertEqual(result, {'PATH':'ok','API_BASE':'local'})

    def test_actual_usage_requires_model_and_both_receipted_runs(self):
        parent = {'runId':'parent','model':'MiniMax-M3.1-Flash'}
        child = {'runId':'child','model':'MiniMax-M3.1-Flash'}
        for rows in ([], [parent], [parent,dict(child,model='other')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_usage(rows, {'parent','child'})
        validate_usage([parent,child], {'parent','child'})


if __name__ == '__main__':
    unittest.main()
