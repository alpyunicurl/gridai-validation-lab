"""Run with python tests/test_reproduction.py (standard library only)."""
import csv
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_reproduction import REFERENCE, audit


class ReproductionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "validation.csv"
        with REFERENCE.open(newline="", encoding="utf-8") as stream:
            self.rows = list(csv.reader(stream))

    def check(self, rows):
        with self.path.open("w", newline="", encoding="utf-8") as stream:
            csv.writer(stream).writerows(rows)
        return audit(self.path)

    def test_reordered_rows_and_roundoff(self):
        self.rows[1][3] = "1e-16"
        self.assertEqual(self.check(self.rows[:1] + self.rows[:0:-1]), 410)

    def test_coverage(self):
        for rows, reason in [
            (self.rows[:-1], "missing gate"),
            (self.rows + [self.rows[1]], "duplicate gate"),
            (self.rows + [["new"] + self.rows[1][1:]], "unexpected gate"),
            (self.rows[1:], "header"),
            (self.rows + [["broken"]], "malformed row"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.check(rows)

    def test_false_success_and_invalid_values(self):
        for column, value, reason in [
            (3, "1.0", "maximum"),
            (3, "nan", "non-finite"),
            (3, "-1.0", "negative"),
            (4, "-1.0", "negative"),
            (4, "inf", "non-finite"),
            (4, "1.0", "threshold"),
            (5, "False", "pass_"),
        ]:
            row = self.rows[1].copy()
            row[column] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, reason):
                self.check([self.rows[0], row] + self.rows[2:])


class DriftCliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        for name in ("summary.csv", "validation.csv", "status.json"):
            shutil.copyfile(REFERENCE.parent / name, self.directory / name)
        self.summary = self.directory / "summary.csv"
        self.status = self.directory / "status.json"
        with self.summary.open(newline="", encoding="utf-8") as stream:
            self.rows = list(csv.DictReader(stream))

    def write_rows(self, rows):
        with self.summary.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=self.rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    def run_cli(self, code, message):
        cmd = [sys.executable, str(REFERENCE.parents[1] / "tools" / "check_reproduction.py"),
               str(self.directory)]
        result = subprocess.run(cmd, text=True, capture_output=True)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        self.assertIn(message, output)

    def test_archive_and_inclusive_boundary(self):
        self.run_cli(0, "limited_GFM")
        row = next(r for r in self.rows if (r["case"], r["mode"]) == ("limited", "GFM"))
        row["max_abs_angle_drift_rad"] = str(math.tau)
        self.write_rows(reversed(self.rows))
        self.run_cli(0, "18 case/mode drift classifications")

    def test_missing_flag_despite_unchanged_gates(self):
        status = json.loads(self.status.read_text())
        status["angle_drift_flags"] = []
        self.status.write_text(json.dumps(status))
        self.run_cli(1, "summary-derived flags ['limited_GFM']")
        # Editing both files consistently must still fail against the archive.
        row = next(r for r in self.rows if (r["case"], r["mode"]) == ("limited", "GFM"))
        row["max_abs_angle_drift_rad"] = str(math.nextafter(math.tau, 0.0))
        self.write_rows(self.rows)
        self.run_cli(1, "angle-drift classification changed")

    def test_invalid_or_incomplete_summary(self):
        self.write_rows(self.rows[1:])
        self.run_cli(1, "missing=[('no_event', 'GFM')]")
        self.write_rows(self.rows + self.rows[:1])
        self.run_cli(1, "duplicate summary key")
        for value in ("-1", "NaN", "Infinity"):
            with self.subTest(value=value):
                self.rows[0]["max_abs_angle_drift_rad"] = value
                self.write_rows(self.rows)
                self.run_cli(1, "finite and nonnegative")

    def test_status_integrity(self):
        base = json.loads(self.status.read_text())
        for update, message in [
            ({"primary_simulations": 17}, "primary_simulations"),
            ({"validation_total": 409}, "validation_total"),
            ({"angle_drift_flags": ["limited_GFM", "limited_GFM"]}, "duplicate"),
            ({"angle_drift_flags": "limited_GFM"}, "list of strings"),
            ({"angle_drift_flags": ["limited_GFL"]}, "disagree"),
        ]:
            with self.subTest(update=update):
                self.status.write_text(json.dumps({**base, **update}))
                self.run_cli(1, message)


if __name__ == "__main__":
    unittest.main()
