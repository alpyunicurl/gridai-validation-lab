"""Score one complete, post-unblinding held-out pilot v1; no simulation is run."""
import argparse
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

FIELDS = ["pair_id", "family", "mutant_outcome", "control_outcome"]
ROSTER_FIELDS = FIELDS[:2]
FAMILIES = ("units", "state", "events")
MUTANT = ("localized", "other_flag", "no_flag", "no_answer")
CONTROL = ("no_flag", "flag", "no_answer")
PER_FAMILY = 4


def interval(k, n):
    """95% Wilson score interval; round only in presentation."""
    z = 1.959963984540054
    p = k / n
    d = 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, center - margin), 6), round(min(1.0, center + margin), 6)]


def read_roster(stream):
    """Read the exact pair-to-family mapping exported after unblinding."""
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != ROSTER_FIELDS:
        raise ValueError("roster expected header: " + ",".join(ROSTER_FIELDS))
    roster = {}
    counts = Counter()
    for row in reader:
        if len(row) != 2:
            raise ValueError(f"roster line {reader.line_num}: expected two columns")
        pair, family = row
        if not pair or pair != pair.strip() or pair in roster:
            raise ValueError(f"roster line {reader.line_num}: empty, padded or duplicate pair ID")
        if family not in FAMILIES:
            raise ValueError(f"roster line {reader.line_num}: unsupported family")
        roster[pair] = family
        counts[family] += 1
    if any(counts[f] != PER_FAMILY for f in FAMILIES):
        raise ValueError("incomplete or unbalanced roster: exactly four pairs per family required")
    return roster


def score(stream, roster=None):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("expected header: " + ",".join(FIELDS))
    seen = {}
    counts = {f: Counter() for f in FAMILIES}
    for row in reader:
        if len(row) != 4:
            raise ValueError(f"line {reader.line_num}: expected four columns")
        pair, family, mutant, control = row
        if not pair or pair != pair.strip() or pair in seen:
            raise ValueError(f"line {reader.line_num}: empty, padded or duplicate pair ID")
        if family not in counts or mutant not in MUTANT or control not in CONTROL:
            raise ValueError(f"line {reader.line_num}: unsupported family or verdict")
        seen[pair] = family
        c = counts[family]
        c["pairs"] += 1
        c["mutant_" + mutant] += 1
        c["control_" + control] += 1
        c["pair_both_correct"] += int(mutant == "localized" and control == "no_flag")
    if any(c["pairs"] != PER_FAMILY for c in counts.values()):
        raise ValueError("incomplete or unbalanced design: exactly four pairs per family required")
    if roster is not None and seen != roster:
        raise ValueError("adjudicated pair IDs or families do not match the supplied roster")
    keys = (["pairs", "pair_both_correct"] + ["mutant_" + v for v in MUTANT]
            + ["control_" + v for v in CONTROL])
    total = sum(counts.values(), Counter())
    n = len(seen)
    return {
        "protocol": "held-out-pilot-v1",
        "roster_checked": roster is not None,
        "counts": {k: total[k] for k in keys},
        "by_family": {f: {k: c[k] for k in keys} for f, c in counts.items()},
        "wilson95": {k: interval(total[k], n) for k in
                     ("mutant_localized", "control_no_flag", "pair_both_correct")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adjudicated_csv", type=Path)
    parser.add_argument("--pair-roster", type=Path,
                        help="post-unblinding pair_id,family CSV")
    args = parser.parse_args()
    try:
        roster = None
        if args.pair_roster is not None:
            with args.pair_roster.open(encoding="utf-8-sig", newline="") as stream:
                roster = read_roster(stream)
        with args.adjudicated_csv.open(encoding="utf-8-sig", newline="") as stream:
            print(json.dumps(score(stream, roster), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"Cannot score: {error}")
