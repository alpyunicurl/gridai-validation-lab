"""Run with python tests/test_reproduction.py (standard library only)."""
import csv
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


if __name__ == "__main__":
    unittest.main()
