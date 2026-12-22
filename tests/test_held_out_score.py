"""CLI plumbing tests with invented verdicts, not reviewer or benchmark results."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "tools" / "score_held_out.py"
HEADER = ["pair_id", "family", "mutant_outcome", "control_outcome"]


def fixture():
    return [[f"{family}-{i}", family, mutant, control]
            for family in ("units", "state", "events")
            for i, (mutant, control) in enumerate([
                ("localized", "no_flag"), ("localized", "flag"),
                ("other_flag", "no_flag"), ("no_answer", "no_answer"),
            ])]


def run_cli(rows, header=HEADER):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "adjudicated.csv"
        with path.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(header)
            writer.writerows(rows)
        return subprocess.run([sys.executable, str(CLI), str(path)],
                              capture_output=True, text=True, check=False)


class HeldOutCLI(unittest.TestCase):
    def test_primary_paired_and_abstention_counts(self):
        proc = run_cli(reversed(fixture()))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        counts = report["counts"]
        self.assertEqual(counts, {
            "pairs": 12, "pair_both_correct": 3, "mutant_localized": 6,
            "mutant_other_flag": 3, "mutant_no_flag": 0, "mutant_no_answer": 3,
            "control_flag": 3, "control_no_flag": 6, "control_no_answer": 3,
        })
        self.assertTrue(all(c["pair_both_correct"] == 1 for c in report["by_family"].values()))
        self.assertEqual(report["wilson95"]["mutant_localized"], [0.253782, 0.746218])

    def test_zero_and_all_interval_endpoints(self):
        rows = [[i, f, "localized", "flag"] for i, f, _, _ in fixture()]
        proc = run_cli(rows)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        intervals = json.loads(proc.stdout)["wilson95"]
        self.assertEqual(intervals["mutant_localized"], [0.757506, 1.0])
        self.assertEqual(intervals["pair_both_correct"], [0.0, 0.242494])

    def test_rejects_partial_ambiguous_or_unbalanced_data(self):
        for name, column, value in [
            ("duplicate", 0, "units-1"), ("padded", 0, " id"),
            ("empty", 0, ""), ("unknown family", 1, "new"),
            ("wrong allocation", 1, "events"), ("mutant verdict", 2, "flag"),
            ("control verdict", 3, "localized"),
        ]:
            with self.subTest(name=name):
                rows = fixture()
                rows[0][column] = value
                self.assert_rejected(run_cli(rows))
        self.assert_rejected(run_cli(fixture()[:-1]))
        self.assert_rejected(run_cli(fixture(), header=list(reversed(HEADER))))
        self.assert_rejected(run_cli([["bad", "units"]] + fixture()))

    def assert_rejected(self, proc):
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Cannot score:", proc.stderr)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
