#!/bin/sh

set -eu

root_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

python3 "$root_dir/tests/test_static.py"
python3 "$root_dir/tests/test_scout_flags.py"
python3 "$root_dir/tests/test_quick_scan_flow.py"
"$root_dir/tests/test_api.sh"
"$root_dir/tests/test_watchdog.sh"

printf '%s\n' 'All host tests passed.'
