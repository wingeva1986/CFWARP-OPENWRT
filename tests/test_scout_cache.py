#!/usr/bin/python3

import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
MANAGER = ROOT / "root/usr/libexec/warp-manager"
PAYLOAD = b"apk-payload"


class ScannerCacheTests(unittest.TestCase):
    def test_scanner_is_cached_in_state_directory_and_repaired(self):
        sha256 = shutil.which("sha256sum")
        self.assertIsNotNone(sha256)
        payload_sha = hashlib.sha256(PAYLOAD).hexdigest()

        with tempfile.TemporaryDirectory(prefix="warp-scout-cache-") as directory:
            work = pathlib.Path(directory)
            state = work / "state"
            log = work / "backend.log"
            count = work / "curl.count"
            apk = work / "fake-apk"
            curl = work / "fake-curl"

            apk.write_text(
                """#!/bin/sh
if [ "${1:-}" = "--print-arch" ]; then
    printf '%s\\n' aarch64
    exit 0
fi
dest=
while [ "$#" -gt 0 ]; do
    if [ "$1" = "--destination" ]; then
        shift
        dest=${1:-}
    fi
    shift
done
[ -n "$dest" ] || exit 2
mkdir -p "$dest/usr/libexec" || exit 1
printf '%s\\n' '#!/bin/sh' 'echo fake-warpscout' > "$dest/usr/libexec/warp-warpscout"
chmod 755 "$dest/usr/libexec/warp-warpscout"
""",
                encoding="utf-8",
            )
            apk.chmod(0o755)
            curl.write_text(
                """#!/bin/sh
out=
url=
while [ "$#" -gt 0 ]; do
    case "$1" in
        -o) shift; out=${1:-} ;;
        https://*) url=$1 ;;
    esac
    shift
done
[ -n "$out" ] || exit 2
case "$url" in
    */SHA256SUMS)
        printf '%s  %s\n' "$WARP_TEST_PAYLOAD_SHA" 'warp-warpscout-0.16.0-r5-aarch64.apk' > "$out"
        ;;
    *)
        printf '%s' 'apk-payload' > "$out"
        printf '%s\n' x >> "$WARP_TEST_CURL_COUNT"
        ;;
esac
""",
                encoding="utf-8",
            )
            curl.chmod(0o755)

            preamble = MANAGER.read_text(encoding="utf-8").split(
                '\ncase "${1:-}" in\n', 1
            )[0]
            harness = work / "harness.sh"
            harness.write_text(
                preamble
                + """
detect_architecture() { printf '%s\\n' aarch64; }
ensure_scout
first=$SCOUT_BIN
[ -x "$first" ] || exit 3
SCOUT_BIN=
ensure_scout
second=$SCOUT_BIN
printf 'cached_calls=%s\\n' "$(wc -l < "$WARP_TEST_CURL_COUNT")"
printf '%s' broken > "$SCOUT_CACHE_BIN"
SCOUT_BIN=
ensure_scout
third=$SCOUT_BIN
printf 'repaired_calls=%s\\n' "$(wc -l < "$WARP_TEST_CURL_COUNT")"
printf 'paths=%s\\n' "$first|$second|$third"
"""
                .replace("__PAYLOAD_SHA__", payload_sha),
                encoding="utf-8",
            )

            env = os.environ.copy()
            env.update(
                {
                    "WARP_STATE_DIR": str(state),
                    "WARP_BACKEND_LOG": str(log),
                    "WARP_APK_BIN": str(apk),
                    "WARP_CURL_BIN": str(curl),
                    "WARP_SHA256_BIN": sha256,
                    "WARP_SCOUT_INSTALLED_BIN": str(work / "no-installed-scout"),
                    "WARP_TEST_CURL_COUNT": str(count),
                    "WARP_TEST_PAYLOAD_SHA": payload_sha,
                    "WARP_TEST_PAYLOAD_SHA": payload_sha,
                }
            )
            env.pop("WARP_SCOUT_BIN", None)
            env.pop("WARP_SCOUT_CACHE_BIN", None)

            result = subprocess.run(
                ["sh", str(harness)], env=env, text=True, capture_output=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("cached_calls=1", result.stdout)
            self.assertIn("repaired_calls=2", result.stdout)
            expected = f"{state / 'warpscout'}|{state / 'warpscout'}|{state / 'warpscout'}"
            self.assertIn(f"paths={expected}", result.stdout)
            self.assertTrue(os.access(state / "warpscout", os.X_OK))
            meta = (state / "warpscout.meta").read_text(encoding="utf-8").strip().split()
            self.assertEqual(meta[:2], ["0.16.0-r5", "aarch64"])
            self.assertEqual(len(meta), 3)
            self.assertEqual(len(count.read_text(encoding="utf-8").splitlines()), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
