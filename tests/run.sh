#!/bin/sh

set -eu

root_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

python3 "$root_dir/tests/test_static.py"
python3 "$root_dir/tests/test_scout_flags.py"
python3 "$root_dir/tests/test_scout_cache.py"
python3 "$root_dir/tests/test_status.py"
python3 "$root_dir/tests/test_signals.py"
python3 "$root_dir/tests/test_rollback_watchdog.py"
"$root_dir/tests/test_api.sh"
"$root_dir/tests/test_watchdog.sh"

printf '%s\n' '所有主机端测试通过。'
