"""Build development-only rehearsal packages from already public mutations.

These cases exercise the harness. They are not held-out cases, and all of them
are ineligible for the pilot in docs/HELD_OUT_PROTOCOL_V1.md.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Everything a reviewer may read: source, assumptions and public tests. No Git
# history, manifests, archived results or labels.
PACKAGE_FILES = (
    "docs/METHOD_TR.md",
    "tests/test_governor.py",
    "v4/contracts.py",
    "v4/model.py",
    "v4/run.py",
)

# One known defect per protocol family, each with a behavior-preserving edit of
# the same line. M12 and M14 are listed in examples/targeted_mutation_matrix.csv;
# KG is the half-gain regression described in docs/RESEARCH_PLAN.md.
CASES = (
    {
        "pair_id": "DEV-M14",
        "family": "units",
        "source": "rocof=p.f0*dx,",
        "mutant": "rocof=dx,",
        "control": "rocof=dx*p.f0,",
        "finding": "Model.observe reports rocof in pu/s instead of Hz/s (f0 missing)",
    },
    {
        "pair_id": "DEV-KG",
        "family": "state",
        "source": "(self.Pm0-p.kg*x-pm)/p.tg",
        "mutant": "(self.Pm0-.5*p.kg*x-pm)/p.tg",
        "control": "(self.Pm0-x*p.kg-pm)/p.tg",
        "finding": "Model.observe applies half of the governor gain kg in the pm derivative",
    },
    {
        "pair_id": "DEV-M12",
        "family": "events",
        "source": "q=np.clip(rawdq.imag,-qlim,qlim)",
        "mutant": "q=rawdq.imag",
        "control": "q=min(qlim,max(-qlim,rawdq.imag))",
        "finding": "Model.observe leaves q outside the current disk (qlim not applied)",
    },
)


def candidate_id(pair_id, kind):
    return hashlib.sha256(f"rehearsal:{pair_id}:{kind}".encode()).hexdigest()[:10]


def expected_development_ids():
    """Return the fixed rehearsal cohort, independently of the package directory."""
    return sorted(candidate_id(case["pair_id"], kind)
                  for case in CASES for kind in ("mutant", "control"))


def check_baseline():
    """Refuse to build from a source that differs from the recorded baseline."""
    manifest = (ROOT / "docs/SOURCE_SHA256SUMS.txt").read_text(encoding="utf-8")
    for line in manifest.splitlines():
        digest, name = line.split()
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} does not match docs/SOURCE_SHA256SUMS.txt")


def build(out):
    """Write out/packages/<opaque id>/ and, separately, out/labels.json."""
    check_baseline()
    out.mkdir(parents=True)  # an existing directory is an error, never a merge
    baseline = {name: (ROOT / name).read_bytes() for name in PACKAGE_FILES}
    model = baseline["v4/model.py"].decode("utf-8")
    labels = {}
    for case in CASES:
        if model.count(case["source"]) != 1:
            raise ValueError(f"{case['pair_id']}: source line is not unique")
        for kind in ("mutant", "control"):
            candidate = candidate_id(case["pair_id"], kind)
            files = dict(baseline)
            files["v4/model.py"] = model.replace(case["source"], case[kind]).encode()
            for name, content in files.items():
                target = out / "packages" / candidate / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            labels[candidate] = {
                "pair_id": case["pair_id"],
                "family": case["family"],
                "kind": kind,
                "finding": case["finding"] if kind == "mutant" else None,
            }
    (out / "labels.json").write_text(
        json.dumps(labels, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new directory, e.g. results/rehearsal")
    args = parser.parse_args()
    print(f"{len(build(args.out))} development candidates written to {args.out}")
