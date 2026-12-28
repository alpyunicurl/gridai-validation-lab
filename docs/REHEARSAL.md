# Inspect AI rehearsal

**A developer rehearsal, not a held-out evaluation.** This harness practices the review procedure of the [held-out protocol](HELD_OUT_PROTOCOL_V1.md) with [Inspect AI](https://inspect.aisi.org.uk/). Its six candidates come from three defects that are already public in this repository, so a model may have seen them. Do not report its outputs as detection performance. No model has been evaluated with it yet; only a scripted mock model has been run.

## Development cases

| Pair | Family | Known defect | Public source |
|---|---|---|---|
| DEV-M14 | units | RoCoF reported without the `f0` factor | M14 in the [targeted matrix](../examples/targeted_mutation_matrix.csv) |
| DEV-KG | state | Governor gain halved | [Research plan](RESEARCH_PLAN.md) |
| DEV-M12 | events | Reactive current not limited to the current disk | M12 in the targeted matrix |

Each pair has the defect and a behavior-preserving edit of the same line. The edits are reconstructions: `tests/test_rehearsal.py` checks that M14 and M12 trip exactly the detectors on record, that the halved gain trips only the governor test, and that every control passes all public tests. All six are development examples and therefore ineligible for the pilot.

## Run it

From the repository root, with Python 3.12:

```sh
python -m pip install -r rehearsal/requirements.txt
python tests/test_rehearsal.py
python rehearsal/cases.py results/rehearsal
inspect eval rehearsal/task.py -T packages=results/rehearsal/packages -T order_seed=7 --model mockllm/model --log-dir results/rehearsal/logs
python rehearsal/freeze.py results/rehearsal/logs/<run>.eval results/rehearsal/packages results/rehearsal/responses.json
```

`mockllm/model` is a free placeholder that returns a fixed sentence (Inspect downloads a tokenizer file the first time). Replacing it with a real model name needs that provider's package and API key, and **costs money**. Inspect can retry failed API calls and cache or resume runs; decide and record those settings before a real run.

`freeze.py` prints the SHA-256 of the frozen file. Record it, then open `labels.json` and adjudicate by hand.

## What the harness enforces

- The protocol prompt, word for word, with no added system prompt. A test compares the two.
- One fresh conversation per candidate, one attempt, a 20-minute limit and five public test runs.
- Two tools only: read one of five fixed package files, or run one of two fixed public tests. The reviewer cannot run commands, browse, or read other candidates. This is narrower than a general shell.
- Before starting a review, all six expected development candidate IDs, fixed file paths and exact file bytes are checked against the deterministic reconstruction from the public baseline. Missing, unexpected or altered package content (including swapped mutant/control payloads) stops task construction before any model call.
- A recorded random order, set by `order_seed`.
- Labels stay in `labels.json`, outside the packages. The task never reads them, and they do not enter the log.
- No automatic score. `freeze.py` marks only an exact `NO FLAG` as `no_flag`, and an empty, stopped or failed response as `no_answer`. Everything else is `needs_adjudication`. It rechecks all six development package directories, paths and bytes against the reconstruction and the six candidate IDs against the log (even if the same candidate is absent from both), refuses incomplete runs and never overwrites a frozen file.

## What it does not establish

The byte checks establish that the supplied development packages match the deterministic reconstruction at task construction and freeze time; they do not record or attest to the actual bytes staged during inference, nor bind a prior log to a particular package-byte snapshot. Keep packages unchanged throughout a run. Runtime fingerprints are a separate future guard.

Three pairs cannot be scored by `tools/score_held_out.py`, which requires twelve. That is intended. The harness also does not separate the custodian, adjudicator and reviewer, does not seal a manifest, and does not stop someone with access to the machine from reading `labels.json`. For the real pilot, an independent custodian prepares the packages and keeps the labels on another machine; `task.py` needs only the package directory. Its file list and tool limits must be frozen with the protocol revision first.
