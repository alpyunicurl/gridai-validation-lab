#!/usr/bin/env bash
# Linux: bash tools/run_alpha_matrix.sh ALPHA_CHECKOUT CHECKER_CHECKOUT NEW_EVIDENCE_DIR
set -euo pipefail
if [[ $# != 3 ]]; then
    echo "Usage: $0 ALPHA_CHECKOUT CHECKER_CHECKOUT NEW_EVIDENCE_DIR" >&2
    exit 2
fi
alpha=$(realpath -e -- "$1")
checker=$(realpath -e -- "$2")
evidence=$(realpath -m -- "$3")
mkdir -- "$evidence"  # never reuse an earlier run's evidence
fresh="$alpha/results/fresh"
expected=755935a4fca463b39081655c992346f266764ba9

started=$(date +%s)
finish() {
    rc=$?
    trap - EXIT
    {
        date -u '+end_utc=%FT%TZ'
        printf 'elapsed_seconds=%s\nexit_code=%s\n' "$(($(date +%s) - started))" "$rc"
    } >> "$evidence/run.log"
    exit "$rc"
}
trap finish EXIT
{
    date -u '+start_utc=%FT%TZ'
    printf 'alpha_sha=%s\nchecker_sha=%s\n' "$(git -C "$alpha" rev-parse HEAD)" "$(git -C "$checker" rev-parse HEAD)"
    uname -smr
    python --version
} > "$evidence/run.log"

if [[ $(git -C "$alpha" rev-parse HEAD) != "$expected" ]]; then
    echo "Wrong alpha revision: expected $expected" | tee -a "$evidence/run.log" >&2
    exit 2
fi
# HEAD identifies a revision, but not local modifications of its tracked files.
require_clean_tracked() {
    local checkout=$1 role=$2 changes
    if ! changes=$(git -C "$checkout" status --porcelain=v1 --untracked-files=no --ignore-submodules=none); then
        echo "Cannot inspect tracked state in $role checkout" | tee -a "$evidence/run.log" >&2
        exit 2
    fi
    if [[ -n $changes ]]; then
        echo "Refusing dirty tracked files in $role checkout" | tee -a "$evidence/run.log" >&2
        exit 2
    fi
    printf '%s_tracked_clean=true\n' "$role" >> "$evidence/run.log"
}
require_clean_tracked "$alpha" alpha
require_clean_tracked "$checker" checker

if [[ -e $fresh || -L $fresh ]]; then
    echo "Refusing pre-existing output: $fresh" | tee -a "$evidence/run.log" >&2
    exit 2
fi

python - <<'PY' | tee -a "$evidence/run.log"
from importlib.metadata import version
for package in ("numpy", "scipy", "matplotlib"):
    print(f"{package}={version(package)}")
PY

cd "$alpha"
echo 'python v4/run.py --output results/fresh --workers 2' | tee -a "$evidence/run.log"
python -u v4/run.py --output results/fresh --workers 2 2>&1 | tee "$evidence/simulation.log"
cd "$checker"
printf 'python tools/check_reproduction.py %q\n' "$fresh" | tee -a "$evidence/run.log"
python tools/check_reproduction.py "$fresh" 2>&1 | tee "$evidence/audit.log"
