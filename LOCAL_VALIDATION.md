# Local pre-release validation

Date: 18 December 2026. Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0. The private preview was extracted into a fresh directory and its full nine-pair synthetic simulation matrix was executed with two workers.

- 18 primary runs and 36 additional solver runs completed.
- 410 / 410 numerical conditions passed.
- The freshly reproduced summary.csv, validation.csv and status.json were byte-identical to the archived examples.
- The negative limited_GFM angle-drift flag remains present. Passing numerical checks does not constitute stability or physical certification.
- Previous local packaging check: 55 / 55 original component checks passed.
- Added explicit governor equation regression: 4 / 4 passed. In a temporary half-gain mutated copy, the new regression correctly failed; this was a known-issue check, not a blinded evaluation.
- SHA-256 values for the three original V4 source files matched their inspection output. Compilation of Python sources succeeded.
- A simple pattern-based scan did not match credentials, email addresses or the employer name in the candidate files. This is not a comprehensive provenance/legal review.

No live network or infrastructure access was used by the simulation. No real-world performance claim is implied.
