# Fixture-corpus re-adjudication for emlint 0.2.8 (2026-12-15)

Release gate: the demo and upstream-issue fixture labels are re-adjudicated
against the release under test and stamped with the verifying version.

- emlint: 0.2.8 candidate, emlint-dev `main` at `22d5b7c`; Stim 1.16.0;
  Python 3.13.18; Linux x86_64.
- Comparison baseline: emlint 0.2.7 from PyPI, same Stim and Python.

## Result

- **Demo corpus** (`manifests/demo_manifest.jsonl`, 48 baselines and
  mutants): every `expected_check` still fires; 0 label flips.
  `campaigns/reverify_demo_manifest.py` stamped every row with
  `reverified.emlint = 0.2.8`; `campaigns/verify_demo_exit_codes.py` passes
  (48 checked, 0 failures; `results/raw/demo_exitcodes_20261215.json`).
- **Upstream-issue corpus** (`manifests/upstream_issue_manifest.jsonl`, 7
  rows): `campaigns/build_upstream_issue_corpus.py` verified 6 artifacts with
  0 failures and restamped the rows with 0.2.8
  (`results/raw/upstream_issue_corpus_verification_20261215.json`).

## What changed in the stamps since the 0.2.6 stamps

Both causes shipped in 0.2.7; none is new in 0.2.8:

- A `duplicates` signature collision alone fails at `info`, which is
  exit-neutral and hidden from the default report. The seven
  `duplicate_fault` mutants and four baselines (`d7_r7`, `repetition_d3_r9`,
  `tqec_memory_z_k1`, `tqec_cnot_k1`) now exit 0 instead of 2; `duplicates`
  is recorded under `info_checks` and still catches every `duplicate_fault`
  mutant.
- `aggregate_noise_load` is a deprecated alias and no longer reported
  separately.

The stamps now record `info_checks` next to `failing_checks`, and
`verify_demo_exit_codes.py` compares against the latest `reverified` exit
code instead of the build-time one.

## 0.2.7 against the 0.2.8 candidate, every fixture

| Profile | Fixtures | Changed verdicts | Cause |
|---|---|---|---|
| default | 56 | 0 | — |
| `graphlike` | 69 | 0 | — |
| `strict-dem` | 69 | 60 | `boundary_symmetry` left the profile (60); `connectivity` lowered from `error` to `warning`, so 8 split-graph fixtures exit 2 instead of 1 and the checks after it reach a verdict instead of `inconclusive` |
| `surface-code` | 69 | 59 | `boundary_symmetry` left the profile |

Every change is one of the breaking changes listed for 0.2.8 in the emlint
changelog. The manifests record default-profile labels, so no label changes.
