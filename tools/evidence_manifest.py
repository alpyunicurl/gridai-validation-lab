"""Create and verify a portable alpha evidence bundle (not an execution attestation)."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

FORMAT = "gridai-alpha-evidence-v1"
ALPHA_SHA = "755935a4fca463b39081655c992346f266764ba9"
RESULT_FILES = ("summary.csv", "validation.csv", "status.json",
                "config.json", "solver_stats.csv")
LOG_FILES = ("run.log", "simulation.log", "audit.log")
FILES = RESULT_FILES + LOG_FILES
MANIFEST = "manifest.json"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or non-regular file: {path}")
    data = path.read_bytes()
    if not data:
        raise ValueError(f"empty file: {path}")
    return data


def log_revisions(raw):
    """Extract only the required unique revision and successful-exit fields."""
    fields = {}
    required = {"alpha_sha", "checker_sha", "exit_code"}
    for line in raw.decode("utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key in required:
            if key in fields:
                raise ValueError(f"duplicate run.log field: {key}")
            fields[key] = value
    if set(fields) != required:
        raise ValueError("run.log must record alpha_sha, checker_sha and exit_code")
    if fields["alpha_sha"] != ALPHA_SHA:
        raise ValueError("run.log does not identify the frozen alpha revision")
    if not re.fullmatch(r"[0-9a-f]{40}", fields["checker_sha"]):
        raise ValueError("run.log checker_sha must be a full lowercase commit SHA")
    if fields["exit_code"] != "0":
        raise ValueError("run.log does not report a successful exit")
    return fields["alpha_sha"], fields["checker_sha"]


def unique_object(items):
    out = {}
    for key, value in items:
        if key in out:
            raise ValueError(f"duplicate manifest key: {key}")
        out[key] = value
    return out


def create(results, logs, out):
    """Copy the fixed evidence files, hashing the exact bytes written."""
    contents = {name: read_file(results / name) for name in RESULT_FILES}
    contents.update({name: read_file(logs / name) for name in LOG_FILES})
    alpha, checker = log_revisions(contents["run.log"])
    manifest = {
        "format": FORMAT,
        "alpha_sha": alpha,
        "checker_sha": checker,
        "files": {name: sha256(raw) for name, raw in contents.items()},
    }
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.mkdir()  # never replace or merge an earlier bundle
    for name, data in contents.items():
        (out / name).write_bytes(data)
    # Write manifest last: an interrupted creation cannot claim completeness.
    with (out / MANIFEST).open("xb") as stream:
        stream.write(raw)
    return sha256(raw)


def verify(bundle, expected_sha256=None):
    """Check fixed coverage, exact bytes and declared revisions, read-only."""
    raw = read_file(bundle / MANIFEST)
    manifest_sha256 = sha256(raw)
    if expected_sha256 is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
            raise ValueError("expected manifest SHA-256 must have 64 hexadecimal digits")
        if manifest_sha256 != expected_sha256.lower():
            raise ValueError("manifest SHA-256 does not match the supplied digest")
    manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if (not isinstance(manifest, dict)
            or set(manifest) != {"format", "alpha_sha", "checker_sha", "files"}
            or manifest["format"] != FORMAT):
        raise ValueError("unsupported or malformed evidence manifest")
    digests = manifest["files"]
    if not isinstance(digests, dict) or set(digests) != set(FILES):
        raise ValueError("manifest must identify exactly the eight fixed evidence files")
    entries = {p.name for p in bundle.iterdir()}
    if entries != set(FILES) | {MANIFEST}:
        raise ValueError("bundle files are missing or unexpected")
    for name in FILES:
        digest = digests[name]
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"invalid SHA-256 for {name}")
        data = read_file(bundle / name)
        if sha256(data) != digest:
            raise ValueError(f"SHA-256 mismatch for {name}")
        if name == "run.log":
            alpha, checker = log_revisions(data)
            if manifest["alpha_sha"] != alpha or manifest["checker_sha"] != checker:
                raise ValueError("manifest revisions disagree with run.log")
    return manifest_sha256


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("create", help="copy successful run evidence to a new directory")
    pack.add_argument("results", type=Path)
    pack.add_argument("logs", type=Path)
    pack.add_argument("out", type=Path)
    check = commands.add_parser("verify", help="check a bundle without changing it")
    check.add_argument("bundle", type=Path)
    check.add_argument("--expected-sha256", help="independently recorded manifest digest")
    args = parser.parse_args()
    try:
        if args.command == "create":
            digest = create(args.results, args.logs, args.out)
            print(f"Created {len(FILES)}-file evidence bundle")
        else:
            digest = verify(args.bundle, args.expected_sha256)
            print(f"Verified {len(FILES)} evidence files (byte integrity only)")
        print(f"manifest_sha256={digest}")
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot process evidence: {error}")
