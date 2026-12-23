# Adaptive endpoint scanning

## Result collection

The WARPSCOUT minimal helper accepts `scan --metrics FILE`. It writes one tab-separated record for every probed candidate, including candidates that do not become the selected endpoint. The metrics file is written to a sibling temporary file and renamed only after a complete write.

The columns are:

1. candidate IPv4 address
2. endpoint address and port, or empty when no endpoint was established
3. handshake success
4. durable tunnel result
5. direct endpoint ping in milliseconds
6. tunnel ping in milliseconds
7. tunnel packet-loss ratio
8. whether tunnel ping was measured
9. exit country
10. exit colo
11. country code

The manager validates records before importing them. Missing metadata is represented by `-`, so the TSV column count remains stable.

## Persistent history

The history database is `$STATE_DIR/endpoint-history.tsv`. Each row adds a Unix timestamp to the metrics record. The manager:

- keeps at most 4,096 recent observations (enough to retain a maximum-size 14-subnet scan);
- ignores malformed rows and observations older than seven days when selecting candidates;
- writes a new generation to a temporary file, applies mode 0600, and atomically renames it;
- relies on the manager's existing process lock to serialize writers;
- removes the history file when the WARP account is unregistered.

No SQLite or Python runtime is required on the router.

## Candidate selection

For a specific IP, the history score uses a Beta(1,1) prior:

`posterior = (durable_successes + 1) / (observations + 2)`

An IP is eligible for historical exploitation only after at least two durable observations, at least two quality samples, and a posterior of at least 0.70. The score then prefers higher posterior reliability, newer observations, lower average ping, and lower packet loss.

Fast scans still use the configured three /24 ranges:

- `8.35.211.0/24`
- `8.39.125.0/24`
- `8.47.69.0/24`

For each range, a recent historical candidate is exploited with 50% probability; otherwise the scanner draws a fresh random address. This preserves 50% exploration and avoids permanent lock-in. The second fast round excludes every address from the first round.

## Adaptive full scan

The full scan covers the 14 WARPSCOUT IPv4 /24 pools. The configured `scan_sample` remains the base number of candidates per subnet.

Per-subnet allocation changes only after sufficient evidence:

- at least 8 observations and posterior reliability at least 0.90: use `max(1, base - 1)`;
- at least 4 observations and posterior reliability below 0.60: use `min(256, base + 1)`;
- otherwise: keep the configured base.

Each selected subnet sample is generated as unique /32 targets. Previously tested fast-round addresses are excluded, and a historical candidate is selected with the same 50% exploration policy before random fill. The overall upper bound is 14 × 256 candidates.

## Watchdog optimization

A latency optimization scan now compares the current endpoint against three history-guided /32 candidates from the fast ranges. The current endpoint is placed in the exclusion set before candidate generation and is then added explicitly as the control target. This avoids comparing a candidate against itself.

The watchdog's failure-recovery path remains separate: history-guided quality optimization does not replace the existing recovery/restart logic.

## Compatibility and deployment

The manager detects whether the installed WARPSCOUT binary exposes `--metrics`. Older prebuilt binaries are not passed an unsupported flag; they continue to scan normally, but cannot populate or use candidate history.

The WARPSCOUT package source release is bumped to `0.16.0-r6`. A router must install a package built from this updated source to activate candidate history. The existing upstream `v4.2.0` release asset is not silently treated as rebuilt.

The CI workflow checks shell syntax and scan-flow behavior, verifies the CLI flag, applies all WARPSCOUT patches with zero fuzz, and builds the patched helper.
