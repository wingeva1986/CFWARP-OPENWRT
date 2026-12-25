#!/usr/bin/python3

import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
MANAGER = ROOT / "root/usr/libexec/warp-manager"


class RollbackWatchdogTests(unittest.TestCase):
    def run_rollback(self, directory: pathlib.Path, start_watchdog: int) -> list[str]:
        log = directory / "calls.log"
        script_for = lambda name: directory / name
        commands = {
            "service": (script_for("service"), "service"),
            "watchdog": (script_for("watchdog"), "watchdog"),
            "ubus": (script_for("ubus"), "ubus"),
            "ifup": (script_for("ifup"), "ifup"),
        }
        for path, label in commands.values():
            path.write_text(
                f"#!/bin/sh\nprintf '%s %s\\n' '{label}' \"$*\" >> \"$WARP_TEST_LOG\"\n",
                encoding="utf-8",
            )
            path.chmod(0o755)

        preamble = MANAGER.read_text(encoding="utf-8").split(
            '\ncase "${1:-}" in\n', 1
        )[0]
        harness = directory / "harness.sh"
        harness.write_text(
            preamble
            + f"""
rollback_live_config() {{ return 0; }}
restore_snapshot() {{ return 0; }}
restore_actual_state() {{ return 0; }}
interface_owned() {{ return 0; }}
awg_config_valid() {{ return 0; }}
runtime_restart_service() {{ printf 'warp-restart\\n' >> "$WARP_TEST_LOG"; return 0; }}
CFG_BACKEND=amneziawg
CFG_ACTUAL=warp
START_WATCHDOG={start_watchdog}
rollback_configuration
printf 'rc=%s\\n' "$?"
""",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env.update(
            {
                "WARP_STATE_DIR": str(directory / "state"),
                "WARP_SERVICE_INIT": str(commands["service"][0]),
                "WARP_WATCHDOG_INIT": str(commands["watchdog"][0]),
                "WARP_UBUS_BIN": str(commands["ubus"][0]),
                "WARP_IFUP_BIN": str(commands["ifup"][0]),
                "WARP_TEST_LOG": str(log),
            }
        )
        result = subprocess.run(
            ["sh", str(harness)], env=env, text=True, capture_output=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rc=0", result.stdout)
        return log.read_text(encoding="utf-8").splitlines()

    def test_rollback_starts_watchdog_when_connection_flow_stopped_it(self):
        with tempfile.TemporaryDirectory(prefix="warp-rollback-") as directory:
            calls = self.run_rollback(pathlib.Path(directory), 1)
            self.assertIn("watchdog start", calls)
            self.assertIn("warp-restart", calls)

    def test_rollback_does_not_start_watchdog_for_optimize_flow(self):
        with tempfile.TemporaryDirectory(prefix="warp-rollback-") as directory:
            calls = self.run_rollback(pathlib.Path(directory), 0)
            self.assertNotIn("watchdog start", calls)
            self.assertIn("warp-restart", calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
