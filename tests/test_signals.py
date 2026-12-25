#!/usr/bin/python3

import os
import pathlib
import signal
import subprocess
import tempfile
import time
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
MANAGER = ROOT / "root/usr/libexec/warp-manager"
RUNNER = ROOT / "root/usr/libexec/warp-awg-runner"
API = ROOT / "root/usr/libexec/warp-api"


class SignalExitTests(unittest.TestCase):
    def test_manager_releases_lock_and_exits_on_sigterm(self):
        with tempfile.TemporaryDirectory(prefix="warp-signal-") as directory:
            work = pathlib.Path(directory)
            state = work / "state"
            state.mkdir()
            lock = work / "manager.lock"
            ready = work / "ready"
            continued = work / "continued"
            temp_batch = state / "temp.batch"

            preamble = MANAGER.read_text(encoding="utf-8").split(
                '\ncase "${1:-}" in\n', 1
            )[0]
            script = work / "harness.sh"
            script.write_text(
                preamble
                + """
LOCK_DIR="$WARP_LOCK_DIR"
mkdir -p "$LOCK_DIR"
printf '%s\\n' "$$" > "$LOCK_DIR/pid"
lock_held=1
temp_batch="$WARP_STATE_DIR/temp.batch"
: > "$temp_batch"
: > "$WARP_TEST_READY"
sleep 30
: > "$WARP_TEST_CONTINUED"
""",
                encoding="utf-8",
            )

            env = os.environ.copy()
            env.update(
                {
                    "WARP_STATE_DIR": str(state),
                    "WARP_LOCK_DIR": str(lock),
                    "WARP_FORCE_START_FILE": str(work / "force-start"),
                    "WARP_TEST_READY": str(ready),
                    "WARP_TEST_CONTINUED": str(continued),
                }
            )
            process = subprocess.Popen(["sh", str(script)], env=env, start_new_session=True)
            try:
                for _ in range(100):
                    if ready.exists():
                        break
                    if process.poll() is not None:
                        self.fail("manager harness exited before signal")
                    time.sleep(0.02)
                self.assertTrue(ready.exists(), "manager harness did not start")
                os.killpg(process.pid, signal.SIGTERM)
                returncode = process.wait(timeout=3)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

            self.assertEqual(returncode, 143)
            self.assertFalse(continued.exists(), "manager continued after SIGTERM")
            self.assertFalse(lock.exists(), "manager lock was not released")
            self.assertFalse(temp_batch.exists(), "temporary file was not cleaned")

    def test_all_signal_handlers_exit_after_cleanup(self):
        for path in (MANAGER, RUNNER, API):
            text = path.read_text(encoding="utf-8")
            self.assertIn("on_signal()", text, path)
            self.assertIn("trap cleanup EXIT", text, path)
            self.assertIn("trap 'on_signal 143' TERM", text, path)
            self.assertNotIn("trap cleanup EXIT HUP INT TERM", text, path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
