"""Run with python tests/test_reproduction.py (standard library only)."""
import csv
import hashlib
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


class EvidenceCliTests(unittest.TestCase):
    """Exercise exact-byte packaging without claiming that fixtures are fresh runs."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.results = self.root / "results"
        self.logs = self.root / "logs"
        self.bundle = self.root / "bundle"
        self.results.mkdir()
        self.logs.mkdir()
        for name in ("summary.csv", "validation.csv", "status.json"):
            shutil.copyfile(REFERENCE.parent / name, self.results / name)
        # Fixture metadata and logs, not an actual execution record.
        (self.results / "config.json").write_text('{"fixture":true}')
        (self.results / "solver_stats.csv").write_text("fixture,1\n")
        (self.logs / "run.log").write_text(
            "alpha_sha=755935a4fca463b39081655c992346f266764ba9\n"
            "checker_sha=f009c8d22b2845c7670d1298756089b905d0b0f3\n"
            "exit_code=0\n")
        (self.logs / "simulation.log").write_text("synthetic fixture\n")
        (self.logs / "audit.log").write_text("synthetic fixture\n")

    def cli(self, *args, code=0, message=None):
        proc = subprocess.run(
            [sys.executable, str(REFERENCE.parents[1] / "tools/evidence_manifest.py"),
             *map(str, args)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        if message:
            self.assertIn(message, proc.stdout + proc.stderr)
        if code:
            self.assertEqual(proc.stdout, "")
        return proc.stdout

    def create(self):
        output = self.cli("create", self.results, self.logs, self.bundle,
                          message="Created 8-file")
        digest = hashlib.sha256((self.bundle / "manifest.json").read_bytes()).hexdigest()
        self.assertIn(f"manifest_sha256={digest}", output)
        return digest

    def test_portable_bundle_and_archive_check(self):
        digest = self.create()
        manifest = json.loads((self.bundle / "manifest.json").read_bytes())
        sources = list(self.results.iterdir()) + list(self.logs.iterdir())
        self.assertEqual(len(sources), 8)
        self.assertEqual(set(manifest["files"]), {p.name for p in sources})
        for path in sources:
            self.assertEqual((self.bundle / path.name).read_bytes(), path.read_bytes())
            self.assertEqual(manifest["files"][path.name], hashlib.sha256(path.read_bytes()).hexdigest())
        moved = self.root / "moved"
        self.bundle.rename(moved)
        self.cli("verify", moved, "--expected-sha256", digest.upper(), message="Verified 8")
        proc = subprocess.run(
            [sys.executable, str(REFERENCE.parents[1] / "tools/check_reproduction.py"), str(moved)],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("limited_GFM", proc.stdout)

    def test_tampered_and_missing_evidence(self):
        self.create()
        manifest = json.loads((self.bundle / "manifest.json").read_bytes())
        for name in manifest["files"]:
            path = self.bundle / name
            original = path.read_bytes()
            with self.subTest(name=name, failure="tampered"):
                path.write_bytes(original + b" ")
                self.cli("verify", self.bundle, code=1, message=f"SHA-256 mismatch for {name}")
            with self.subTest(name=name, failure="missing"):
                path.unlink()
                self.cli("verify", self.bundle, code=1, message="missing or unexpected")
            path.write_bytes(original)
        self.cli("verify", self.bundle, message="Verified 8")

    def test_manifest_coverage_revisions_and_anchor(self):
        digest = self.create()
        path = self.bundle / "manifest.json"
        raw = path.read_bytes()
        manifest = json.loads(raw)
        self.cli("verify", self.bundle, "--expected-sha256", "0" * 64,
                 code=1, message="does not match the supplied digest")
        self.cli("verify", self.bundle, "--expected-sha256", "bad",
                 code=1, message="64 hexadecimal digits")
        path.write_bytes(raw + b" ")
        self.cli("verify", self.bundle, "--expected-sha256", digest,
                 code=1, message="does not match the supplied digest")
        variants = [
            ({**manifest, "files": {k: v for k, v in manifest["files"].items()
                                    if k != "audit.log"}}, "exactly the eight"),
            ({**manifest, "files": {**manifest["files"], "../escape": "0" * 64}},
             "exactly the eight"),
            ({**manifest, "files": {**manifest["files"], "audit.log": "x"}},
             "invalid SHA-256"),
            ({**manifest, "checker_sha": "0" * 40}, "revisions disagree"),
        ]
        for value, reason in variants:
            path.write_text(json.dumps(value))
            self.cli("verify", self.bundle, code=1, message=reason)
        path.write_text('{"format":"x","format":"y"}')
        self.cli("verify", self.bundle, code=1, message="duplicate manifest key")
        path.write_bytes(raw)
        extra = self.bundle / "extra"
        extra.touch()
        self.cli("verify", self.bundle, code=1, message="missing or unexpected")
        extra.unlink()
        # A replacement manifest plus matching changed bytes is self-consistent,
        # but cannot match the independently retained original digest.
        changed = self.bundle / "summary.csv"
        changed.write_bytes(changed.read_bytes() + b" ")
        manifest["files"]["summary.csv"] = hashlib.sha256(changed.read_bytes()).hexdigest()
        path.write_text(json.dumps(manifest))
        self.cli("verify", self.bundle, message="byte integrity only")
        self.cli("verify", self.bundle, "--expected-sha256", digest,
                 code=1, message="does not match the supplied digest")

    def test_create_refuses_incomplete_failed_or_existing_bundle(self):
        log = self.logs / "run.log"
        original = log.read_bytes()
        for changed, reason in [
            (original.replace(b"exit_code=0", b"exit_code=1"), "successful exit"),
            (original + b"exit_code=0\n", "duplicate run.log"),
            (original.replace(b"alpha_sha=7559", b"alpha_sha=0000"), "frozen alpha"),
        ]:
            log.write_bytes(changed)
            self.cli("create", self.results, self.logs, self.bundle, code=1, message=reason)
            self.assertFalse(self.bundle.exists())
        log.write_bytes(original)
        file = self.results / "solver_stats.csv"
        contents = file.read_bytes()
        file.unlink()
        self.cli("create", self.results, self.logs, self.bundle, code=1, message="non-regular file")
        self.assertFalse(self.bundle.exists())
        file.write_bytes(contents)
        self.create()
        raw = (self.bundle / "manifest.json").read_bytes()
        self.cli("create", self.results, self.logs, self.bundle, code=1)
        self.assertEqual((self.bundle / "manifest.json").read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
