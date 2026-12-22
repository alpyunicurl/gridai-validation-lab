"""Score one complete, post-unblinding held-out pilot v1; no simulation is run."""
import argparse
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

FIELDS = ["pair_id", "family", "mutant_outcome", "control_outcome"]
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


def score(stream):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("expected header: " + ",".join(FIELDS))
    seen = set()
    counts = {f: Counter() for f in FAMILIES}
    for row in reader:
        if len(row) != 4:
            raise ValueError(f"line {reader.line_num}: expected four columns")
        pair, family, mutant, control = row
        if not pair or pair != pair.strip() or pair in seen:
            raise ValueError(f"line {reader.line_num}: empty, padded or duplicate pair ID")
        if family not in counts or mutant not in MUTANT or control not in CONTROL:
            raise ValueError(f"line {reader.line_num}: unsupported family or verdict")
        seen.add(pair)
        c = counts[family]
        c["pairs"] += 1
        c["mutant_" + mutant] += 1
        c["control_" + control] += 1
        c["pair_both_correct"] += int(mutant == "localized" and control == "no_flag")
    if any(c["pairs"] != PER_FAMILY for c in counts.values()):
        raise ValueError("incomplete or unbalanced design: exactly four pairs per family required")
    keys = (["pairs", "pair_both_correct"] + ["mutant_" + v for v in MUTANT]
            + ["control_" + v for v in CONTROL])
    total = sum(counts.values(), Counter())
    n = len(seen)
    return {
        "protocol": "held-out-pilot-v1",
        "counts": {k: total[k] for k in keys},
        "by_family": {f: {k: c[k] for k in keys} for f, c in counts.items()},
        "wilson95": {k: interval(total[k], n) for k in
                     ("mutant_localized", "control_no_flag", "pair_both_correct")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adjudicated_csv", type=Path)
    args = parser.parse_args()
    try:
        with args.adjudicated_csv.open(encoding="utf-8-sig", newline="") as stream:
            print(json.dumps(score(stream), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"Cannot score: {error}")
