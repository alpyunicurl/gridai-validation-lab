# Manual alpha matrix (Linux)

The **Alpha matrix reproduction** workflow runs a clean, author-side simulation only when a maintainer chooses **Actions → Alpha matrix reproduction → Run workflow** on `main`. Pull requests changing the runner perform only a short preflight on archived fixtures, including staged/unstaged tracked-change and stale-output refusal tests; that job is **not** a fresh simulation. The full job is restricted to public repositories on a standard hosted Ubuntu runner. There is no schedule. It needs no secrets beyond a read-only checkout token.

The workflow checks out two distinct revisions: the frozen alpha `755935a4fca463b39081655c992346f266764ba9` for the simulation and the selected workflow revision for the checker. Before running the simulation, it rejects staged or unstaged tracked changes in either checkout and refuses to reuse `results/fresh`. It runs the nine GFM/GFL case pairs with two workers, then checks the resulting `validation.csv`, `summary.csv` and `status.json` against the checker's archive. Dependency installation uses the alpha's pinned requirements. After a successful run, the workflow also creates and verifies a portable hash manifest and evidence directory, `evidence/bundle/`. Manual runs retain the available summary, gate, status, configuration, solver statistics and logs for three days, including partial logs after failure; an incomplete artifact is not a successful run. A hard runner termination may prevent final logs or an upload.

The evidence log records both commit SHAs, the successful tracked-tree checks, OS/kernel/architecture, Python and numerical package versions, UTC times, elapsed seconds and exit code. Check the workflow conclusion **and** the audit log: all 410 gates, all 18 case/mode drift classifications, and the sole full-turn flag `limited_GFM` should match. The checker does not require bitwise-identical values. This is not an external reproduction, hardware validation or evidence of stability.

### Equivalent local run

Start with two clean Linux checkouts (the first at the pinned alpha, the second at the checker revision) and an active Python 3.12 virtual environment. Do not stage or edit tracked files in either checkout. The runner checks normal Git tracked-file status, not untracked or ignored files or the integrity of your Python environment. Use fresh checkouts rather than relying on this guard alone, and avoid changing either checkout during the run. Use a new evidence directory whose parent exists:

```sh
python -m pip install -r /path/to/alpha/requirements.txt
bash /path/to/checker/tools/run_alpha_matrix.sh /path/to/alpha /path/to/checker /path/to/new-evidence
```

The CSV/JSON results stay in the alpha checkout's `results/fresh/`; separate logs go to the new evidence directory. After a successful run, create a portable directory containing the five compact output files, the three run/audit logs, and a versioned SHA-256 manifest:

```sh
python /path/to/checker/tools/evidence_manifest.py create /path/to/alpha/results/fresh /path/to/new-evidence /path/to/new-bundle
python /path/to/checker/tools/evidence_manifest.py verify /path/to/new-bundle
python /path/to/checker/tools/check_reproduction.py /path/to/new-bundle
```

Record the printed `manifest_sha256` separately from the bundle. If you receive a bundle from another run and already have its independently recorded 64-hex manifest digest, pass it to `verify --expected-sha256 DIGEST` (replace DIGEST with that value, not one computed from the newly received file). Creation refuses failed/incomplete runs or an existing destination. Verification requires the exact eight files, checks each byte hash and the declared revision/exit fields from `run.log`, and does not edit the bundle. It does **not** establish that execution occurred, validate the environment or custody, or independently authenticate an unanchored manifest; rewriting both the files and their manifest can pass without a separately recorded digest. A separate numerical check using the disclosed checker revision is still necessary; use the checker revision recorded in the manifest when replaying its numerical gates. Review logs for sensitive local paths before sharing. Use synthetic inputs only; a changed or redacted file is not the original byte-identical evidence.

See [independent reproduction reporting](https://github.com/alpyunicurl/gridai-validation-lab/issues/1) if someone unaffiliated runs the experiment.
