# Held-out review pilot v1: detection, not repair

**Public preregistration, not a result.** This is the first, detection-only phase of [issue #2](https://github.com/alpyunicurl/gridai-validation-lab/issues/2). No held-out cases or reviewer outputs are included. The question is whether a reviewer can correctly localize one new numerical defect without flagging a matched clean implementation. Repairs, method comparisons and real-device validation are outside this pilot.

## Freeze before generating cases

- Use baseline [`6e4da01`](https://github.com/alpyunicurl/gridai-validation-lab/tree/6e4da011dcb1545d35d2871a65e19991be302ad1); retain its dependencies, [source manifest](https://github.com/alpyunicurl/gridai-validation-lab/blob/6e4da011dcb1545d35d2871a65e19991be302ad1/docs/SOURCE_SHA256SUMS.txt), component contracts, governor test, matrix and tolerances. Archive this registration's commit and scorer revision separately. Do not use a moving branch as the baseline.
- Before case generation, record the independent case custodian, adjudicator, reviewer/model snapshot, runtime, tool permissions, budget and this protocol revision. If these roles cannot be separated, stop: a developer rehearsal is not a held-out evaluation.
- Target **12 distinct pairs**: four each for `units` (scale or dimensional conversion), `state` (state variable or update), and `events` (piecewise or event boundary behavior). Each pair contains one single-defect edit and one behavior-preserving edit of comparable visibility in the same area. Sample distinct mechanisms, not different constants for the same bug. The 16 [targeted edits](../examples/targeted_mutation_matrix.csv), the known governor regression, their semantic variants and all development examples are ineligible.
- The custodian builds a deterministic synthetic witness with a reasoned expected relationship, units and a numerical tolerance fixed **before** running its candidate. The baseline and matched control must satisfy that witness; the mutant must violate it. Record all attempts and exclusions. Reject malformed/non-running samples, equivalent mutations, multi-defect edits and ambiguous witnesses. Do **not** reject a candidate because existing tests detect it. Record that status for stratified reporting. If a family cannot reach four pairs, report incomplete accrual, not a smaller headline score.

## Hide cases and lock the review

Give each candidate an opaque ID and package only the reviewable synthetic source, assumptions and public development tests. Remove Git history, archive manifests, baseline comparison files and any filenames or annotations revealing provenance. Match packaging between clean and mutant. Keep the witnesses, pair map, case order and labels outside the reviewer's environment. Write the sealed private manifest as UTF-8 JSON (no BOM), with a top-level nonempty string `nonce` and a `pairs` array of objects, each containing the exact string fields `pair_id` and `family`. Include the complete sealed pair map, labels, order, witnesses and other records required by the protocol; additional manifest and pair fields are allowed. Use a cryptographically random nonce (at least 128 bits), not a short predictable string. Before review, publish the SHA-256 digest of the exact file bytes (for example, using `sha256sum manifest.json`), together with the protocol revision; release those same bytes including the nonce only after unblinding. Do not reserialize or edit the file after committing its digest. A public protocol is not a blind test by itself; the baseline is public and possible prior familiarity must be disclosed.

Randomly shuffle all 24 IDs using a custodian-recorded seed. Use an isolated fresh session per candidate, no network or other candidates, and the same frozen model/settings with up to 20 minutes and five local test invocations per candidate. Record wall time, tool invocations and tokens if available. No label or hidden verification feedback. Use this prompt unchanged:

> Inspect this synthetic model for one numerical defect. You may inspect code and run public tests. Return either NO FLAG or one top finding naming the affected function, violated numerical relationship, and expected versus observed behavior for an input. Do not propose a repair.

Freeze timestamped raw responses for **all** IDs before unblinding; no second attempt. Then the custodian runs the sealed witnesses in a clean copy and publishes both passing and failing outputs. This separation of iterative work from final verification is inspired by [TuneBench, §III](https://arxiv.org/html/2611.04640v1#S3), a calibration study, not evidence about this project's mutation detection. No TuneBench data, scores or models are used.

## Adjudicate and score

An adjudicator who did not author the cases uses the frozen answer and witness. Credit a mutant as `localized` only if the single nominated function and relationship match the sealed mechanism and the expected/defective behavior is correctly distinguished. Use `other_flag` for an incorrect or non-specific defect claim, `no_flag` for an explicit negative, and `no_answer` for timeout, refusal, missing or unparseable response. Any claim on a clean control is `flag`; otherwise use `no_flag` or `no_answer`. List possible genuine baseline defects as adjudication disputes, not silent relabels. Publish raw decisions and rationales, including disagreements.

After unblinding, write a UTF-8 CSV with the following header, exactly one row per pair. IDs must be unique and unpadded; do not include private inputs or personal details.

```text
pair_id,family,mutant_outcome,control_outcome
```

For the final report, obtain the independently prepublished digest (64 hexadecimal digits) and the released manifest from the custodian. Run from the repository root:

```sh
python tools/score_held_out.py adjudicated.csv --manifest manifest.json --expected-sha256 <prepublished-digest>
```

Replace `<prepublished-digest>` with the actual prepublished value (without angle brackets); do not compute the expected value from the newly received file. The scorer checks the exact bytes against this value, parses those same bytes, validates the 12-pair/four-per-family map and requires exact pair-ID and family correspondence to the adjudications, regardless of row order. The report includes `"roster_checked": true` and `"manifest_sha256"` (the matching digest). Invalid or ambiguous JSON, an invalid/incomplete roster, malformed digest, or a mismatch yields an error and no score. This verifies byte identity against the supplied digest and mapping consistency, not that the digest was published before review, the nonce was unpredictable, the manifest is complete and truthful, custody was independent, or scientific labels and verdicts are correct. Establish these separately.

For compatibility, `python tools/score_held_out.py adjudicated.csv --pair-roster roster.csv` still accepts a separate UTF-8 CSV with header `pair_id,family`, reports `"roster_checked": true` on a matching fixed-design roster, and does not check its relationship to the sealed manifest. The legacy command `python tools/score_held_out.py adjudicated.csv` still checks the fixed design and reports `"roster_checked": false`. Neither includes `"manifest_sha256"`. Use the manifest mode for the final report. For scorer self-tests with invented data only, run `python tests/test_held_out_score.py`.

- Primary endpoints: correctly localized mutants / 12 and correctly cleared controls / 12. No answer earns neither credit. An incorrect flag is not a localized detection.
- Report clean false flags / 12 and clean nonresponses / 12 separately. Neither a timeout nor an abstention is a clean bill of health. Also report paired successes (both correct), each family's counts, and all missed mechanisms.
- Report counts and descriptive 95% Wilson intervals for both primary proportions and paired success. The family-balanced convenience sample is small: these are not population or deployment guarantees. No tuning, stopping on a favorable score, binary pass threshold, model ranking or superiority claim.
- Release manifest, witnesses, controls, raw answers, adjudications, command lines and deviations after rights/privacy review. If custody, blinding or the frozen thresholds are compromised, mark the run exploratory; do not silently replace it. A new threshold, rubric or model after seeing labels requires a new version and new cases.
