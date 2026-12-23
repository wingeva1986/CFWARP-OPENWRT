#!/usr/bin/env python3
"""Regression tests for the two-round, non-overlapping fast scan."""

import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANAGER = ROOT / "root/usr/libexec/warp-manager"


class QuickScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MANAGER.read_text()

    def test_manager_shell_syntax(self):
        result = subprocess.run(["sh", "-n", str(MANAGER)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def awk_program(self):
        start = self.source.index("make_quick_targets()")
        end = self.source.index("\nscan_candidate()", start)
        function = self.source[start:end]
        marker = 'awk -v seed="$seed" \''
        awk_start = function.index(marker) + len(marker)
        awk_end = function.index("\n\t' ", awk_start)
        return function[awk_start:awk_end]

    def generate(self, program, seen_file, seed, history_file=None, now=None):
        args = ["awk", "-v", f"seed={seed}", program, str(seen_file)]
        if history_file is not None:
            args.extend([str(history_file), str(now)])
        result = subprocess.run(args, capture_output=True, text=True, check=True)
        return result.stdout.strip().split(",")

    def test_three_targets_per_round_and_no_overlap(self):
        program = self.awk_program()
        with tempfile.TemporaryDirectory() as directory:
            seen = pathlib.Path(directory) / "seen.txt"
            seen.write_text("")
            first = self.generate(program, seen, 12345)
            self.assertEqual(len(first), 3)
            expected = ("8.35.211.", "8.39.125.", "8.47.69.")
            for candidate, prefix in zip(first, expected):
                self.assertTrue(candidate.startswith(prefix), candidate)
                self.assertTrue(candidate.endswith("/32"), candidate)
                host = int(candidate.rsplit(".", 1)[1].split("/", 1)[0])
                self.assertGreaterEqual(host, 1)
                self.assertLessEqual(host, 254)

            seen.write_text("".join(item.removesuffix("/32") + "\n" for item in first))
            second = self.generate(program, seen, 98765)
            self.assertEqual(len(second), 3)
            self.assertTrue(set(first).isdisjoint(second))
            for candidate, prefix in zip(second, expected):
                self.assertTrue(candidate.startswith(prefix), candidate)

    def test_recent_repeatable_durable_history_is_exploited(self):
        program = self.awk_program()
        now = 2000000000
        with tempfile.TemporaryDirectory() as directory:
            seen = pathlib.Path(directory) / "seen.txt"
            history = pathlib.Path(directory) / "history.tsv"
            seen.write_text("")
            rows = []
            expected = []
            for network, host in (("8.35.211", 11), ("8.39.125", 22), ("8.47.69", 33)):
                ip = f"{network}.{host}"
                expected.append(ip + "/32")
                row = f"{now}\t{ip}\t{ip}:2408\ttrue\ttrue\t20\t30\t0.0\ttrue\tUS\tSJC\tUS"
                rows.extend([row, row])
            history.write_text("\n".join(rows) + "\n")
            # Exercise multiple deterministic seeds: each network must
            # eventually exploit its repeatably durable historical candidate.
            selected_history = set()
            for seed in range(1, 51):
                selected_history.update(
                    self.generate(program, seen, seed, history, now)
                )
            self.assertTrue(set(expected).issubset(selected_history))

    def full_awk_program(self):
        start = self.source.index("make_full_scan_targets() {")
        end = self.source.index("scan_candidate() {", start)
        function = self.source[start:end]
        marker = 'awk -v seed="$seed" \''
        awk_start = function.index(marker) + len(marker)
        awk_end = function.index("\n\t' \"$seen_file\"", awk_start)
        return function[awk_start:awk_end]

    def generate_full(self, program, seen_file, history_file, now, base, seed=12345):
        result = subprocess.run(
            ["awk", "-v", f"seed={seed}", program, str(seen_file),
             str(history_file), str(now), str(base)],
            capture_output=True, text=True, check=True,
        )
        return result.stdout.strip().split(",")

    def test_full_scan_adapts_sample_count_per_network(self):
        program = self.full_awk_program()
        now = 2000000000
        networks = [
            "8.6.112", "8.34.70", "8.34.146", "8.35.211",
            "8.39.125", "8.39.204", "8.39.214", "8.47.69",
            "162.159.192", "162.159.195", "188.114.96",
            "188.114.97", "188.114.98", "188.114.99",
        ]
        with tempfile.TemporaryDirectory() as directory:
            seen = pathlib.Path(directory) / "seen.txt"
            history = pathlib.Path(directory) / "history.tsv"
            seen.write_text("8.35.211.1\n")
            rows = []
            # Eight durable observations make this network reliable enough
            # to spend one fewer probe; four observations with one success
            # make the next network deserving of one additional probe.
            for host in (10, 10, 11, 12, 13, 14, 15, 16):
                ip = f"8.6.112.{host}"
                rows.append(f"{now}\t{ip}\t{ip}:2408\ttrue\ttrue\t20\t30\t0.0\ttrue\tUS\tSJC\tUS")
            for host, ok in ((10, True), (11, False), (12, False), (13, False)):
                ip = f"8.34.70.{host}"
                flag = "true" if ok else "false"
                rows.append(f"{now}\t{ip}\t{ip}:2408\t{flag}\t{flag}\t20\t30\t0.0\ttrue\tUS\tSJC\tUS")
            history.write_text("\n".join(rows) + "\n")
            targets = self.generate_full(program, seen, history, now, 3)
            self.assertEqual(len(targets), 42)
            self.assertEqual(len(set(targets)), 42)
            self.assertNotIn("8.35.211.1/32", targets)
            counts = {
                network: sum(target.startswith(network + ".") for target in targets)
                for network in networks
            }
            self.assertEqual(counts["8.6.112"], 2)
            self.assertEqual(counts["8.34.70"], 4)
            for network in networks[2:]:
                self.assertEqual(counts[network], 3)

    def test_full_scan_maximum_budget_excludes_fast_round_addresses(self):
        program = self.full_awk_program()
        now = 2000000000
        with tempfile.TemporaryDirectory() as directory:
            seen = pathlib.Path(directory) / "seen.txt"
            history = pathlib.Path(directory) / "history.tsv"
            excluded = [
                "8.35.211.1", "8.35.211.2",
                "8.39.125.3", "8.39.125.4",
                "8.47.69.5", "8.47.69.6",
            ]
            seen.write_text("\n".join(excluded) + "\n")
            history.write_text("")
            targets = self.generate_full(program, seen, history, now, 256)
            self.assertEqual(len(targets), 3584 - len(excluded))
            self.assertEqual(len(set(targets)), len(targets))
            self.assertTrue(set(ip + "/32" for ip in excluded).isdisjoint(targets))
            self.assertLess(len(",".join(targets).encode()), 100000)

    def test_scan_flow_has_two_fast_rounds_before_full_scan(self):
        start = self.source.index("scan_candidate()")
        end = self.source.index("\nprepare_tunnel_config()", start)
        flow = self.source[start:end]
        self.assertEqual(flow.count('run_endpoint_scan 1 "$quick_targets"'), 2)
        full_scan = flow.rindex('run_endpoint_scan 1 "$full_targets"')
        self.assertLess(flow.index("Fast endpoint scan round 1"), full_scan)
        self.assertLess(flow.index("Fast endpoint scan round 2"), full_scan)


    def test_candidate_metrics_and_bounded_history_are_wired(self):
        manager = self.source
        patch = (ROOT / "warp-warpscout/patches/160-candidate-metrics.patch").read_text()
        flags_patch = (ROOT / "warp-warpscout/patches/110-minimal-helper.patch").read_text()
        self.assertIn('"metrics"', flags_patch)
        self.assertIn("writeMetricsFile", patch)
        self.assertIn("result.durable", patch)
        self.assertIn("record_candidate_metrics", manager)
        self.assertIn("tail -n 4096", manager)
        self.assertIn("chmod 600 \"$temp_history_trim\"", manager)
        self.assertIn("age > 604800", manager)
        self.assertIn("successes[ip] < 2", manager)
        self.assertIn("(successes[ip] + 1) / (observations[ip] + 2)", manager)
        self.assertIn("rand() < 0.5", manager)
        self.assertIn('set -- "$@" --metrics "$temp_metrics"', manager)
        self.assertIn("SCOUT_METRICS_SUPPORTED", manager)
        self.assertIn('make_quick_targets "$temp_optimize_seen" 3', manager)
        self.assertIn('optimize_targets="$optimize_targets,$current_ip/32"', manager)
        scan_start = manager.index("run_endpoint_scan() {")
        scan_end = manager.index("accept_scanned_candidate() {", scan_start)
        scan = manager[scan_start:scan_end]
        self.assertLess(scan.index('if [ -s "$temp_metrics" ]'), scan.index('[ "$scan_rc" -eq 0 ]'))
        self.assertIn('"$temp_metrics.tmp"', scan)

    def test_requested_fast_subnets_are_the_only_fast_subnets(self):
        self.assertIn(
            "SCOUT_FAST_TARGETS='8.35.211.0/24,8.39.125.0/24,8.47.69.0/24'",
            self.source,
        )
        self.assertNotIn("162.159.192.0/24", self.source)
        self.assertNotIn("188.114.96.0/24", self.source)
        self.assertNotIn("188.114.97.0/24", self.source)


if __name__ == "__main__":
    unittest.main()
