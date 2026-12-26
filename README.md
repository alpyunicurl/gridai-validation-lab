# GridAI Validation Lab

A compact, reproducible benchmark for auditing reduced-order synthetic battery-inverter models in power-system research. It compares grid-forming (GFM) and grid-following (GFL) behavior and exposes test-coverage limitations useful for responsible AI-assisted engineering.

**Status:** Initial MIT-licensed research preview (December 2026). No hardware validation, field measurements, protection setting recommendations, institutional endorsement or commercial suitability is claimed. All system parameters and traces are synthetic. Do not use this code to operate, certify or design real power equipment.

## Why this project

AI-assisted engineering review needs executable evidence, negative results, reproducible baselines, and tests that detect errors instead of accepting plausible explanations. This project provides a small, inspectable starting point. The V4 simulation source is retained unchanged from the audited pilot; this preview adds documentation, a focused governor test, and GitHub Actions CI with source-integrity verification.

## Run locally

Tested with Python 3.12.16, NumPy 2.3.5 and SciPy 1.17.0.

```sh
python -m pip install -r requirements.txt
python v4/contracts.py --out results/contracts
python tests/test_governor.py
python v4/run.py --output results/matrix --workers 2
```

Choose a new output folder for the full matrix. The matrix is slower than the component tests. Example CSV and JSON outputs are archived in `examples/`; compare numeric results using the stated tolerances rather than demanding bitwise equality across platforms.

For a manual clean-run workflow on Linux with two pinned/reported revisions and downloadable evidence, see [Manual alpha matrix](docs/ALPHA_MATRIX.md).

### Check a fresh run against the archived gates

From the repository root, run:

```sh
python tools/check_reproduction.py results/matrix
python tests/test_reproduction.py
```

The first command checks all 410 (case, mode, test) keys in `validation.csv` against the archived thresholds, regardless of row order. It also checks that `summary.csv` contains the same 18 distinct case/mode pairs, computes the full-turn flag from each finite, nonnegative `max_abs_angle_drift_rad` (≥ 2π), and compares these flags with both `status.json` and the archive. The expected flag is `limited_GFM`, not `limited_GFL`. A failed gate, missing or inconsistent flag, or invalid input returns exit code 1. The second command includes a regression that removes the flag while leaving all 410 numerical gate rows unchanged. Both use only the Python standard library.

For [independent reproduction reports](https://github.com/alpyunicurl/gridai-validation-lab/issues/1), include the simulation revision, OS, architecture, dependency versions, commands and any failing keys. To test the original alpha, run the checker from this newer checkout against the alpha run's output directory. A pass establishes the archived gate bounds and angle-drift classifications, not equality of drift magnitudes, equivalence of time-series traces, independent reproduction, or physical stability.

## Existing pilot evidence and local reproduction

- Nine paired synthetic cases: 18 primary runs and 36 additional solver runs.
- 410/410 numerical checks and 55/55 original component checks passed locally. The fresh full matrix reproduced all three archived summary/validation/status files byte-for-byte.
- The 16 known targeted mutations were detected by tests developed with prior knowledge of those mutations; this is not a blind generalization result.
- An additional independently introduced governor-gain mutation escaped all 55 original tests. This preview adds a narrow, explicit regression test for that known gap.
- Severe current saturation produced about 27.46 radians of relative-angle drift for limited GFM. Numerical test success is not stability certification.

## Structure

- `v4/` — preserved synthetic model, nine-pair runner, and component contracts.
- `tests/` — new explicit governor equation regression.
- `examples/` — selected original numerical summaries and targeted mutation record.
- `docs/METHOD_TR.md` — original model assumptions, units and limitations.
- `docs/RESEARCH_PLAN.md` — proposed research and future work.
- [Held-out detection protocol v1](docs/HELD_OUT_PROTOCOL_V1.md) — case eligibility, blind review, scoring command and reporting rules. No held-out evaluation has been run.
- [Inspect AI rehearsal](docs/REHEARSAL.md) — optional harness that practices the review procedure on already public mutations. Its outputs are not held-out results.

## Contributing and license

The project is licensed under the [MIT License](LICENSE). Third-party dependencies retain their respective licenses. Contributions and independent reproductions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). This is a newly released research project; external adoption has not yet been established. Independent reproduction, issue reports and substantive contributions are welcome.

The prior research audit and code revisions were assisted by ChatGPT/Codex and Astra. Human review and responsibility remain with the project owner.
