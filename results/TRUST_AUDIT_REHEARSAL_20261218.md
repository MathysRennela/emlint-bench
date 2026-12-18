# Trust-corpus false-positive audit: rehearsal (2026-12-18)

A dress rehearsal of the clean-corpus false-positive audit that gates emlint
v0.3.0. It ran on the development tree, not on a release, so it does not
satisfy the gate: the gate run repeats it at the release version.

- **emlint:** emlint-dev `main` at `ca83702` (version 0.2.8 plus unreleased
  changes). Re-check of one check after a fix: see the end of this record.
- **Corpus:** `manifests/trust_corpus/` at `4945d8b`, rebuilt with
  `campaigns/build_trust_corpus.py` and hash-checked file by file before
  each run: 6,089 files from five sources. The `cudaq_qec` rows are still
  missing, because its Git LFS files could not be fetched where this ran.
- **Stim:** 1.16.0. Python 3.13.
- **Runner:** `campaigns/run_trust_audit.py`, 4 workers, 1,200 s timeout per
  file. About 3.2 CPU-hours.
  - DEMs: `emlint check --format json --severity info` (default DEM battery).
  - Circuits: `emlint check --circuit` with `--only` set to every circuit
    check plus the default DEM battery: 24 checks, including the opt-in
    `CIRC004`–`CIRC012`.

Per-file records are not committed; rerun the runner to regenerate them.

## Result

No runner error, no timeout, no `error`-severity finding. Every file with
a finding exits 2 (warnings only).

| Source | Kind | Files | With a warning | Median s | Max s |
|---|---|---|---|---|---|
| stim | circuit / DEM | 146 / 146 | 18 / 18 | 0.18 / 0.13 | 1.9 / 2.5 |
| qldpc_challenge | circuit / DEM | 2,660 / 2,660 | 803 / 803 | 1.40 / 0.57 | 22.0 / 10.4 |
| tqec | circuit / DEM | 24 / 24 | 0 / 0 | 0.62 / 0.25 | 3.4 / 2.8 |
| chromobius | circuit / DEM | 18 / 18 | 6 / 1 | 0.26 / 0.12 | 84.9 / 82.9 |
| google_zenodo | DEM | 393 | 0 | 0.13 | 0.39 |

Each warning class was adjudicated in emlint-dev's findings ledger:

| Check | Firings | Where | Adjudication |
|---|---|---|---|
| `correctability` | 1,642 | qldpc-challenge memories with declared circuit distance ≤ 2 (801 bases with a circuit tier + 2 distance-2 entries without one), in both modes; Stim d = 2 rotated, unrotated and repetition memories (15); Stim colour code d = 3 (3) | Expected structure: E-013, E-027 (new), E-012 |
| `high_probability_mechanisms` | 16 | 8 high-rate (k/n ≥ 0.76) distance-2 qldpc-challenge memories, both modes | Expected structure: E-014 |
| `connectivity` | 2 | chromobius `phenom_color_code_d5_r5_p1000_with_ignored`, both modes: the fixture adds a separate five-qubit gadget whose detectors chromobius ignores (colour −1) | Expected structure: E-006 |
| `ineffective_noise` | 5 | chromobius colour-code circuits: `X_ERROR` after `R` in the last half-round, carried by `CX` onto qubits measured with `MX` | emlint false positive FP-007, fixed |

`correctability` agrees exactly with the challenge's declared circuit-level
distance. It fires on all 801 memories whose `d_circ` is at most 2 and on
none of the 1,857 declared at 3 or more. Stim's
`search_for_undetectable_logical_errors` confirms a weight-2 logical in the
three code-distance-3 memories (`34-4-3` X and Z, `36-4-3` X).

## Coverage limits

- **`ineffective_noise`:** `inconclusive` on 4 tqec circuits at k = 2
  (`steane_encoding`, `three_cnots`; more than 20,000 unmatched noise sites,
  its work limit).
- **Context-dependent checks:** `detector_redundancy` and
  `mechanism_time_span` were `skipped` on every file. They need a declared
  context (a round axis), which a corpus-wide run does not have.
- **Circuit checks that need contracts or leakage sources:**
  `noise_model_intent`, `fault_propagation_weight`, `logical_action`,
  `leakage_relaxation_coverage` and `unheralded_leakage` were `skipped` on
  every circuit.
- **Other skips:**
  - `repeat_boundary_tick_consistency` was `skipped` on the 2,739 circuits
    without a `REPEAT` block.
  - `two_qubit_noise_operand_symmetry` was `skipped` on 8 chromobius
    circuits with no two-qubit gate.
- **`duplicates`:** fired at `info` on 1,015 files. Not a gating finding.

These checks give no false-positive evidence from this run.

## Re-check after the `ineffective_noise` fix

emlint-dev #487 (commit `dc292d8`) changes `ineffective_noise` so that it
fails only on noise absorbed by the measurement or reset next to it. A rerun
of the same runner with `--circuit-checks ineffective_noise` on all 2,848
circuits gave:

- 2,844 pass, including the 5 chromobius circuits, which now report their
  sites as `erased`;
- 0 fail;
- 4 `inconclusive`, the same tqec circuits as before.

The 2,848 DEM rows of that rerun are identical to the first run, so the
default DEM battery gave the same results twice.
