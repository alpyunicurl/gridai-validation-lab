"""Audit V4 numerical gates and full-turn angle-drift classifications.

Usage: python tools/check_reproduction.py results/matrix
Exit 0 on a match, 1 for a mismatch or unreadable result file.
This checks gate coverage and numerical bounds, not physical validity.
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[1] / "examples" / "validation.csv"
FIELDS = ["case", "mode", "test", "value", "threshold", "pass_"]


def read_gates(path):
    gates = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != FIELDS:
            raise ValueError(f"{path}: unexpected validation header")
        for row in reader:
            if len(row) != len(FIELDS):
                raise ValueError(f"{path}:{reader.line_num}: malformed row")
            key = tuple(row[:3])
            if key in gates:
                raise ValueError(f"duplicate gate: {key}")
            value, limit = map(float, row[3:5])
            if not math.isfinite(value) or not math.isfinite(limit):
                raise ValueError(f"{key}: non-finite value or threshold")
            if value < 0 or limit < 0:
                raise ValueError(f"{key}: negative value or threshold")
            gates[key] = (value, limit, row[5])
    if not gates:
        raise ValueError(f"{path}: no gates")
    return gates


def audit(path, reference=REFERENCE):
    expected = read_gates(reference)
    actual = read_gates(path)
    errors = []
    for key in sorted(expected.keys() - actual.keys()):
        errors.append(f"missing gate: {key}")
    for key in sorted(actual.keys() - expected.keys()):
        errors.append(f"unexpected gate: {key}")
    for key in sorted(expected.keys() & actual.keys()):
        value, limit, reported = actual[key]
        bound = expected[key][1]
        if limit != bound:
            errors.append(f"{key}: threshold {limit} differs from {bound}")
        if value > bound or reported != "True":
            errors.append(f"{key}: value={value}, maximum={bound}, pass_={reported}")
    if errors:
        raise ValueError("\n".join(errors))
    return len(expected)


def read_drift(path):
    """Read only the classification observable; other summary metrics are not audited."""
    drifts = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        required = ("case", "mode", "max_abs_angle_drift_rad")
        if any(header.count(name) != 1 for name in required):
            raise ValueError(f"{path}: missing or ambiguous summary columns")
        ci, mi, di = (header.index(name) for name in required)
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"{path}:{reader.line_num}: malformed summary row")
            key = (row[ci], row[mi])
            if key in drifts:
                raise ValueError(f"{path}: duplicate summary key: {key}")
            try:
                drift = float(row[di])
            except ValueError as exc:
                raise ValueError(f"{path}: invalid angle drift for {key}") from exc
            if not math.isfinite(drift) or drift < 0:
                raise ValueError(f"{path}: angle drift for {key} must be finite and nonnegative")
            drifts[key] = drift
    return drifts


def read_status(path, n_cases, n_gates):
    with path.open(encoding="utf-8-sig") as stream:
        status = json.load(stream)
    if not isinstance(status, dict):
        raise ValueError(f"{path}: expected a status object")
    counts = {
        "primary_simulations": n_cases,
        "additional_solver_runs": 2 * n_cases,
        "validation_passed": n_gates,
        "validation_total": n_gates,
    }
    for key, expected in counts.items():
        value = status.get(key)
        if type(value) is not int or value != expected:
            raise ValueError(f"{path}: {key} expected {expected}, got {value!r}")
    flags = status.get("angle_drift_flags")
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        raise ValueError(f"{path}: angle_drift_flags must be a list of strings")
    if len(flags) != len(set(flags)):
        raise ValueError(f"{path}: duplicate angle_drift_flags")
    return set(flags)


def checked_flags(directory, keys, n_gates):
    drifts = read_drift(directory / "summary.csv")
    if drifts.keys() != keys:
        raise ValueError(f"{directory}: summary keys differ: missing={sorted(keys - drifts.keys())}, "
                         f"unexpected={sorted(drifts.keys() - keys)}")
    flags = {f"{case}_{mode}" for (case, mode), value in drifts.items() if value >= math.tau}
    reported = read_status(directory / "status.json", len(keys), n_gates)
    if reported != flags:
        raise ValueError(f"{directory}: status flags {sorted(reported)} disagree with "
                         f"summary-derived flags {sorted(flags)}")
    return flags


def audit_directory(directory):
    archive = REFERENCE.parent
    gates = audit(directory / "validation.csv")
    keys = {(case, mode) for case, mode, _ in read_gates(REFERENCE)}
    expected = checked_flags(archive, keys, gates)
    found = checked_flags(directory, keys, gates)
    if found != expected:
        raise ValueError(f"angle-drift classification changed: expected {sorted(expected)}, "
                         f"got {sorted(found)}")
    return gates, len(keys), sorted(found)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="V4 output directory")
    args = parser.parse_args()
    try:
        count, cases, flags = audit_directory(args.directory)
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f"Audit failed: {exc}")
    print(f"PASS: {count} numerical gates; {cases} case/mode drift classifications; "
          f"full-turn flags: {flags}. Numerical archive comparison only.")
