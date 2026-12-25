#!/usr/bin/python3

import json
import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
MANAGER = ROOT / "root/usr/libexec/warp-manager"


class StatusErrorTests(unittest.TestCase):
    def run_status(self, directory: pathlib.Path, tun_up: bool) -> dict:
        state = directory / "state"
        state.mkdir()
        (state / "awg-account.json").write_text("{}", encoding="utf-8")
        (state / "last_error").write_text("scout_download_failed\n", encoding="utf-8")

        sys_net = directory / "sys"
        iface_dir = sys_net / "warp"
        iface_dir.mkdir(parents=True)
        if tun_up:
            (iface_dir / "tun_flags").write_text("0x1002\n", encoding="utf-8")

        awgctl = directory / "awgctl"
        awgctl.write_text(
            """#!/bin/sh
case "$3" in
last_handshake_time_sec) printf '%s\\n' 1700000000 ;;
rx_bytes) printf '%s\\n' 100 ;;
tx_bytes) printf '%s\\n' 200 ;;
*) exit 1 ;;
esac
""",
            encoding="utf-8",
        )
        awgctl.chmod(0o755)

        preamble = MANAGER.read_text(encoding="utf-8").split(
            '\ncase "${1:-}" in\n', 1
        )[0]
        harness = directory / "harness.sh"
        harness.write_text(
            preamble
            + """
validate_settings() {
    CFG_ACTUAL=warp
    CFG_INTERFACE=warp
    CFG_BACKEND=amneziawg
    CFG_UPSTREAM=
}
account_valid() { return 0; }
awg_config_valid() { return 0; }
interface_owned() { return 0; }
AWG_ENDPOINT='1.2.3.4:2408'
do_status
""",
            encoding="utf-8",
        )

        env = os.environ.copy()
        env.update(
            {
                "WARP_STATE_DIR": str(state),
                "WARP_LOCK_DIR": str(directory / "no-lock"),
                "WARP_AWG_CTL_BIN": str(awgctl),
                "WARP_SYS_CLASS_NET": str(sys_net),
                "WARP_LATENCY_FILE": str(directory / "no-latency"),
            }
        )
        result = subprocess.run(
            ["sh", str(harness)], env=env, text=True, capture_output=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_running_interface_keeps_interface_up_despite_historical_error(self):
        with tempfile.TemporaryDirectory(prefix="warp-status-up-") as directory:
            status = self.run_status(pathlib.Path(directory), tun_up=True)
            self.assertEqual(status["state"], "interface_up")
            self.assertTrue(status["up"])
            self.assertEqual(status["error_code"], "scout_download_failed")

    def test_missing_tun_still_reports_error_with_historical_error(self):
        with tempfile.TemporaryDirectory(prefix="warp-status-down-") as directory:
            status = self.run_status(pathlib.Path(directory), tun_up=False)
            self.assertEqual(status["state"], "error")
            self.assertFalse(status["up"])
            self.assertEqual(status["error_code"], "scout_download_failed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
