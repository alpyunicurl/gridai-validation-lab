"""CLI plumbing tests with invented verdicts, not reviewer or benchmark results."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "tools" / "score_held_out.py"
HEADER = ["pair_id", "family", "mutant_outcome", "control_outcome"]
ROSTER_HEADER = HEADER[:2]


def fixture():
    return [[f"{family}-{i}", family, mutant, control]
            for family in ("units", "state", "events")
            for i, (mutant, control) in enumerate([
                ("localized", "no_flag"), ("localized", "flag"),
                ("other_flag", "no_flag"), ("no_answer", "no_answer"),
            ])]


def manifest_fixture():
    # Invented metadata only; the real protocol requires a private random nonce.
    return {
        "nonce": "fixture-nonce",
        "pairs": [{"pair_id": pair, "family": family}
                  for pair, family, _, _ in fixture()],
        "other_metadata": {"synthetic_fixture": True},
    }


def manifest_bytes(manifest):
    return json.dumps(manifest).encode("utf-8")


def run_cli(rows, header=HEADER, *, roster=None, roster_header=ROSTER_HEADER,
            manifest=None, expected_sha256=None):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "adjudicated.csv"
        with path.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(header)
            writer.writerows(rows)
        command = [sys.executable, str(CLI), str(path)]
        if roster is not None:
            roster_path = Path(directory) / "roster.csv"
            with roster_path.open("w", encoding="utf-8", newline="") as out:
                writer = csv.writer(out)
                writer.writerow(roster_header)
                writer.writerows(roster)
            command.extend(["--pair-roster", str(roster_path)])
        if manifest is not None:
            manifest_path = Path(directory) / "manifest.json"
            manifest_path.write_bytes(manifest)
            command.extend(["--manifest", str(manifest_path)])
        if expected_sha256 is not None:
            command.extend(["--expected-sha256", expected_sha256])
        return subprocess.run(command, capture_output=True, text=True, check=False)


class HeldOutCLI(unittest.TestCase):
    def test_primary_paired_and_abstention_counts(self):
        proc = run_cli(reversed(fixture()))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertIs(report["roster_checked"], False)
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

    def test_roster_check_accepts_shuffled_rows_and_preserves_scores(self):
        rows = fixture()
        legacy = json.loads(run_cli(rows).stdout)
        roster = [row[:2] for row in reversed(rows)]
        proc = run_cli(rows[4:] + rows[:4], roster=roster)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertIs(report["roster_checked"], True)
        legacy["roster_checked"] = True
        self.assertEqual(report, legacy)

    def test_roster_check_rejects_replaced_id_and_balanced_family_swap(self):
        roster = [row[:2] for row in fixture()]
        for variant in ("replaced ID", "balanced family swap"):
            with self.subTest(variant=variant):
                rows = fixture()
                if variant == "replaced ID":
                    rows[0][0] = "replacement"
                else:
                    rows[0][1], rows[5][1] = rows[5][1], rows[0][1]
                # Both variants still satisfy the legacy shape-only checks.
                self.assertEqual(run_cli(rows).returncode, 0)
                proc = run_cli(rows, roster=roster)
                self.assert_rejected(proc)
                self.assertIn("do not match the supplied roster", proc.stderr)

    def test_rejects_invalid_pair_rosters(self):
        rows = fixture()
        roster = [row[:2] for row in rows]
        for name, column, value in [
            ("duplicate", 0, "units-1"), ("padded ID", 0, " id"),
            ("empty", 0, ""), ("unknown family", 1, "new"),
            ("padded family", 1, "units "), ("wrong allocation", 1, "events"),
        ]:
            with self.subTest(name=name):
                bad = [row[:] for row in roster]
                bad[0][column] = value
                self.assert_rejected(run_cli(rows, roster=bad))
        self.assert_rejected(run_cli(rows, roster=roster[:-1]))
        self.assert_rejected(run_cli(rows, roster=[]))
        self.assert_rejected(run_cli(rows, roster=roster + [["extra", "state"]]))
        self.assert_rejected(run_cli(rows, roster=roster, roster_header=["family", "pair_id"]))
        self.assert_rejected(run_cli(rows, roster=[["bad"]] + roster))
        self.assert_rejected(run_cli(rows, roster=[["bad", "units", "extra"]] + roster))

    def test_missing_roster_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "adjudicated.csv"
            with path.open("w", encoding="utf-8", newline="") as out:
                writer = csv.writer(out)
                writer.writerow(HEADER)
                writer.writerows(fixture())
            proc = subprocess.run(
                [sys.executable, str(CLI), str(path), "--pair-roster",
                 str(Path(directory) / "missing.csv")],
                capture_output=True, text=True, check=False)
            self.assert_rejected(proc)

    def test_manifest_matches_reordered_adjudications(self):
        rows = fixture()
        manifest = manifest_fixture()
        manifest["pairs"].reverse()
        raw = manifest_bytes(manifest)
        digest = hashlib.sha256(raw).hexdigest()
        proc = run_cli(rows[4:] + rows[:4], manifest=raw,
                       expected_sha256=digest.upper())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report.pop("manifest_sha256"), digest)
        legacy = json.loads(run_cli(rows, roster=[row[:2] for row in rows]).stdout)
        self.assertEqual(report, legacy)

    def test_manifest_digest_rejects_changed_bytes_before_parsing(self):
        raw = manifest_bytes(manifest_fixture())
        digest = hashlib.sha256(raw).hexdigest()
        for changed in (raw + b" ", raw.replace(b"fixture-nonce", b"changed-nonce"), b"{"):
            with self.subTest(changed=changed):
                proc = run_cli(fixture(), manifest=changed, expected_sha256=digest)
                self.assert_rejected(proc)
                self.assertIn("manifest SHA-256 does not match", proc.stderr)
        for invalid in ("", "0" * 63, "g" * 64, "0" * 65):
            with self.subTest(invalid=invalid):
                proc = run_cli(fixture(), manifest=raw, expected_sha256=invalid)
                self.assert_rejected(proc)
                self.assertIn("64 hexadecimal digits", proc.stderr)

    def test_manifest_rejects_replaced_id_and_family_swap(self):
        raw = manifest_bytes(manifest_fixture())
        digest = hashlib.sha256(raw).hexdigest()
        for variant in ("replacement ID", "family swap"):
            with self.subTest(variant=variant):
                rows = fixture()
                if variant == "replacement ID":
                    rows[0][0] = "replacement"
                else:
                    rows[0][1], rows[5][1] = rows[5][1], rows[0][1]
                proc = run_cli(rows, manifest=raw, expected_sha256=digest)
                self.assert_rejected(proc)
                self.assertIn("do not match the supplied roster", proc.stderr)

    def test_manifest_rejects_invalid_schema_even_with_matching_digest(self):
        invalid = [
            [], {}, {"nonce": "fixture"}, {"nonce": "fixture", "pairs": {}},
            {**manifest_fixture(), "nonce": ""},
            {**manifest_fixture(), "nonce": 123},
            {**manifest_fixture(), "nonce": " fixture"},
            {**manifest_fixture(), "pairs": manifest_fixture()["pairs"][:-1]},
        ]
        for key, value in (("pair_id", "units-1"), ("pair_id", " id"),
                           ("pair_id", None), ("pair_id", 123),
                           ("family", "unknown"), ("family", []), ("family", "state")):
            manifest = manifest_fixture()
            manifest["pairs"][0][key] = value
            invalid.append(manifest)
        manifest = manifest_fixture()
        manifest["pairs"][0] = "not an object"
        invalid.append(manifest)
        for value in invalid:
            raw = manifest_bytes(value)
            with self.subTest(value=value):
                self.assert_rejected(run_cli(fixture(), manifest=raw,
                                             expected_sha256=hashlib.sha256(raw).hexdigest()))

    def test_manifest_rejects_ambiguous_or_invalid_json_with_matching_digest(self):
        raw = manifest_bytes(manifest_fixture())
        malformed = (
            b"{", b"\\xff", raw.replace(b'"nonce":', b'"nonce": "other", "nonce":', 1),
            raw.replace(b'"pair_id":', b'"pair_id": "other", "pair_id":', 1),
            raw.replace(b'"synthetic_fixture": true', b'"synthetic_fixture": NaN'),
        )
        for variant in malformed:
            with self.subTest(variant=variant):
                self.assert_rejected(run_cli(fixture(), manifest=variant,
                                             expected_sha256=hashlib.sha256(variant).hexdigest()))

    def test_manifest_arguments_must_be_paired_and_exclude_roster(self):
        raw = manifest_bytes(manifest_fixture())
        digest = hashlib.sha256(raw).hexdigest()
        for kwargs in (
            {"manifest": raw}, {"expected_sha256": digest},
            {"manifest": raw, "expected_sha256": digest,
             "roster": [row[:2] for row in fixture()]},
        ):
            proc = run_cli(fixture(), **kwargs)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("error:", proc.stderr)
            self.assertEqual(proc.stdout, "")

    def test_missing_manifest_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "adjudicated.csv"
            with path.open("w", encoding="utf-8", newline="") as out:
                writer = csv.writer(out)
                writer.writerow(HEADER)
                writer.writerows(fixture())
            proc = subprocess.run(
                [sys.executable, str(CLI), str(path), "--manifest",
                 str(Path(directory) / "missing.json"), "--expected-sha256", "0" * 64],
                capture_output=True, text=True, check=False)
            self.assert_rejected(proc)

    def assert_rejected(self, proc):
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Cannot score:", proc.stderr)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
