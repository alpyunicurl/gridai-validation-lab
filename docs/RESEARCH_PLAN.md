# Proposed independent evaluation (not yet executed)

**Question:** How reliably do language models detect and repair scientific software defects, and how much does structured evidence-based review improve performance compared with unstructured review?

Use the synthetic battery-inverter benchmark as a controlled engineering domain. Freeze a version, independently predefine a hidden suite of new benign scientific-code mutations and matched clean cases, and predefine the scoring rubric. Evaluate candidate fixes in an isolated, deterministic environment with no access to real grid data, control systems, protected systems, or production devices.

Compare model-only review with a structured review that requires explicit assumptions, unit/physics checks and test-backed verification. Randomize presentation order, separate development and held-out tasks, record model snapshots, prompts, seeds where available, token consumption and wall time. Do not give the model held-out tests. Evaluate detection, repair correctness, false positives, unsupported claims, regression rate and cost, with paired uncertainty intervals. Report adverse results and protocol deviations as well as aggregate scores.

A previously missed governor-gain mutation is a motivating example (0.09 vs 0.045 pu/s at the recorded probe). As this issue is now known, it may be a development regression only; it must not count as a held-out result.

The proposed grant would support actual new model evaluations; existing numerical simulations alone do not establish AI reliability, superiority, or field readiness.

The first phase now has a [preregistered detection-only protocol](HELD_OUT_PROTOCOL_V1.md). It fixes the baseline, twelve matched pairs and reporting rules before case construction. It does not execute the broader repair or comparative study.
