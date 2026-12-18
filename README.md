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
- `docs/RESEARCH_PLAN.md` — proposed blinded evaluation design and future work.

## Contributing and license

The project is licensed under the [MIT License](LICENSE). Third-party dependencies retain their respective licenses. Contributions and independent reproductions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). This is a newly released research project; external adoption has not yet been established. Independent reproduction, issue reports and substantive contributions are welcome.

The prior research audit and code revisions were assisted by ChatGPT/Codex and Astra. Human review and responsibility remain with the project owner.
