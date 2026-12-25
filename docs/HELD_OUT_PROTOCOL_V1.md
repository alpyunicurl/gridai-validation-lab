# Held-out review pilot v1: detection, not repair

**Public preregistration, not a result.** This is the first, detection-only phase of [issue #2](https://github.com/alpyunicurl/gridai-validation-lab/issues/2). No held-out cases or reviewer outputs are included. The question is whether a reviewer can correctly localize one new numerical defect without flagging a matched clean implementation. Repairs, method comparisons and real-device validation are outside this pilot.

## Freeze before generating cases

- Use baseline [`6e4da01`](https://github.com/alpyunicurl/gridai-validation-lab/tree/6e4da011dcb1545d35d2871a65e19991be302ad1); retain its dependencies, [source manifest](https://github.com/alpyunicurl/gridai-validation-lab/blob/6e4da011dcb1545d35d2871a65e19991be302ad1/docs/SOURCE_SHA256SUMS.txt), component contracts, governor test, matrix and tolerances. Archive this registration's commit and scorer revision separately. Do not use a moving branch as the baseline.
- Before case generation, record the independent case custodian, adjudicator, reviewer/model snapshot, runtime, tool permissions, budget and this protocol revision. If these roles cannot be separated, stop: a developer rehearsal is not a held-out evaluation.
- Target **12 distinct pairs**: four each for `units` (scale or dimensional conversion), `state` (state variable or update), and `events` (piecewise or event boundary behavior). Each pair contains one single-defect edit and one behavior-preserving edit of comparable visibility in the same area. Sample distinct mechanisms, not different constants for the same bug. The 16 [targeted edits](../examples/targeted_mutation_matrix.csv), the known governor regression, their semantic variants and all development examples are ineligible.
- The custodian builds a deterministic synthetic witness with a reasoned expected relationship, units and a numerical tolerance fixed **before** running its candidate. The baseline and matched control must satisfy that witness; the mutant must violate it. Record all attempts and exclusions. Reject malformed/non-running samples, equivalent mutations, multi-defect edits and ambiguous witnesses. Do **not** reject a candidate because existing tests detect it. Record that status for stratified reporting. If a family cannot reach four pairs, report incomplete accrual, not a smaller headline score.

## Hide cases and lock the review

Give each candidate an opaque ID and package only the reviewable synthetic source, assumptions and public development tests. Remove Git history, archive manifests, baseline comparison files and any filenames or annotations revealing provenance. Match packaging between clean and mutant. Keep the witnesses, pair map, case order and labels outside the reviewer's environment. Publish the digest of the sealed private manifest before review; include a random nonce in the manifest so its labels cannot be guessed from a short list. Release it with the nonce after unblinding. A public protocol is not a blind test by itself; the baseline is public and possible prior familiarity must be disclosed.

Randomly shuffle all 24 IDs using a custodian-recorded seed. Use an isolated fresh session per candidate, no network or other candidates, and the same frozen model/settings with up to 20 minutes and five local test invocations per candidate. Record wall time, tool invocations and tokens if available. No label or hidden verification feedback. Use this prompt unchanged:

> Inspect this synthetic model for one numerical defect. You may inspect code and run public tests. Return either NO FLAG or one top finding naming the affected function, violated numerical relationship, and expected versus observed behavior for an input. Do not propose a repair.

Freeze timestamped raw responses for **all** IDs before unblinding; no second attempt. Then the custodian runs the sealed witnesses in a clean copy and publishes both passing and failing outputs. This separation of iterative work from final verification is inspired by [TuneBench, §III](https://arxiv.org/html/2611.04640v1#S3), a calibration study, not evidence about this project's mutation detection. No TuneBench data, scores or models are used.

## Adjudicate and score

An adjudicator who did not author the cases uses the frozen answer and witness. Credit a mutant as `localized` only if the single nominated function and relationship match the sealed mechanism and the expected/defective behavior is correctly distinguished. Use `other_flag` for an incorrect or non-specific defect claim, `no_flag` for an explicit negative, and `no_answer` for timeout, refusal, missing or unparseable response. Any claim on a clean control is `flag`; otherwise use `no_flag` or `no_answer`. List possible genuine baseline defects as adjudication disputes, not silent relabels. Publish raw decisions and rationales, including disagreements.

After unblinding, write a UTF-8 CSV with the following header, exactly one row per pair. IDs must be unique and unpadded; do not include private inputs or personal details.

```text
pair_id,family,mutant_outcome,control_outcome
```

After unblinding and release of the sealed manifest, derive a separate UTF-8 CSV roster from its pair map with header `pair_id,family`, one row for each of the 12 released pairs. Use the manifest's exact pair IDs and families. From the repository root run `python tools/score_held_out.py adjudicated.csv --pair-roster roster.csv`. Row order does not matter, but every ID and family assignment must match. The report includes `"roster_checked": true` only when the supplied roster passes the fixed-design checks and matches the adjudicated CSV. This checks mapping consistency, not whether the roster really came from the released manifest; verify the published digest and provenance separately. It also does not validate the scientific truth of labels or the custodian's independence.

The legacy command `python tools/score_held_out.py adjudicated.csv` still checks the fixed design and reports `"roster_checked": false`; use the manifest-derived roster for the final report. For a scorer self-test only, run `python tests/test_held_out_score.py`.

- Primary endpoints: correctly localized mutants / 12 and correctly cleared controls / 12. No answer earns neither credit. An incorrect flag is not a localized detection.
- Report clean false flags / 12 and clean nonresponses / 12 separately. Neither a timeout nor an abstention is a clean bill of health. Also report paired successes (both correct), each family's counts, and all missed mechanisms.
- Report counts and descriptive 95% Wilson intervals for both primary proportions and paired success. The family-balanced convenience sample is small: these are not population or deployment guarantees. No tuning, stopping on a favorable score, binary pass threshold, model ranking or superiority claim.
- Release manifest, witnesses, controls, raw answers, adjudications, command lines and deviations after rights/privacy review. If custody, blinding or the frozen thresholds are compromised, mark the run exploratory; do not silently replace it. A new threshold, rubric or model after seeing labels requires a new version and new cases.
