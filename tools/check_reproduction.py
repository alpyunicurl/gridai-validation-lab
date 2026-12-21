"""Audit V4 numerical gates against the archived case list and thresholds.

Usage: python tools/check_reproduction.py results/matrix
Exit 0 if all gates pass, 1 for a mismatch or unreadable CSV.
This checks gate coverage and numerical bounds, not physical validity.
"""
import argparse
import csv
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="V4 output directory")
    args = parser.parse_args()
    try:
        count = audit(args.directory / "validation.csv")
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f"Audit failed: {exc}")
    print(f"PASS: {count} numerical gates match the archived keys and bounds.")
