"""Freeze every raw response of one finished run, before labels are opened."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log

from cases import CASES


def expected_development_ids():
    """Return the frozen rehearsal cohort, independent of the package directory."""
    return sorted(
        hashlib.sha256(f"rehearsal:{case['pair_id']}:{kind}".encode()).hexdigest()[:10]
        for case in CASES for kind in ("mutant", "control")
    )


def suggest(text, stopped):
    """Classify only unambiguous responses; leave the rest to the adjudicator."""
    if stopped or not text.strip():
        return "no_answer"
    if text.strip().strip("*_`.").strip().upper() == "NO FLAG":
        return "no_flag"
    return "needs_adjudication"


def freeze(log_path, packages, out):
    """Write one record per package; refuse partial, repeated or relabeled runs."""
    log = read_eval_log(str(log_path))
    if log.status != "success":
        raise ValueError(f"run did not finish: status is {log.status}")
    expected = expected_development_ids()
    actual = sorted(p.name for p in packages.iterdir() if p.is_dir())
    if actual != expected:
        raise ValueError("package directory must contain the complete development cohort")
    samples = log.samples or []
    if sorted(str(s.id) for s in samples) != expected:
        raise ValueError("the log must contain each package exactly once")
    responses = []
    for s in samples:
        stopped = s.limit.type if s.limit else ("error" if s.error else None)
        responses.append({
            "candidate": s.id,
            "started_at": str(s.started_at),
            "completed_at": str(s.completed_at),
            "wall_time_s": s.total_time,
            "test_runs": s.store.get("test_runs", 0),
            "tokens": sum(u.total_tokens for u in s.model_usage.values()),
            "stopped_by": stopped,
            "suggested": suggest(s.output.completion, stopped),
            "response": s.output.completion,
        })
    report = {
        "model": log.eval.model,
        "task_args": log.eval.task_args,
        "inspect_ai": log.eval.packages.get("inspect_ai"),
        "log_sha256": hashlib.sha256(Path(log_path).read_bytes()).hexdigest(),
        "responses": responses,
    }
    raw = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    with out.open("xb") as stream:  # a frozen file is never overwritten
        stream.write(raw)
    return hashlib.sha256(raw).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, help="Inspect .eval log")
    parser.add_argument("packages", type=Path)
    parser.add_argument("out", type=Path, help="new JSON file")
    args = parser.parse_args()
    try:
        print(freeze(args.log, args.packages, args.out), args.out)
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot freeze: {error}")
