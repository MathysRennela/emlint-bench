# ScaLERQEC bundled-circuit producer audit (2026-12-07)

> **Provenance**
> - **Date:** 2026-12-07
> - **Campaign:** ScaLERQEC bundled-circuit ingest, producer audit only (maintainer-approved 2026-12-07). **Not input to any check-promotion decision.**
> - **Source:** ScaLERQEC, https://github.com/yezhuoyang/ScaLERQEC, commit `0babdb7a7171009e8079f68f80ae9ae8eb4c259b` (shallow clone; MIT license verified). Artifact of Ye & Palsberg, "Scalable testing of quantum error correction", arXiv:2602.04921. No ScaLERQEC code was executed; files were read as text and parsed with this environment's stim.
> - **Producer:** `campaigns/run_scaler_ingest_20261207.py --source <ScaLERQEC clone> --emlint-source <emlint-dev> --budget 60 --jobs 3` (wall 507 s).
> - **Environment:** emlint dev tree at `258cb83639392a63b9c25c11ad5524dafa77dcfc` (pyproject version 0.2.7, editable install), stim 1.16.0, Python 3.13.18, Linux x86_64.
> - **Evidence:** `workloads/scalerqec/` (89 circuits, verbatim copies; not committed, as ScaLERQEC's unrolled circuits are about 4 million lines: `git clone https://github.com/yezhuoyang/ScaLERQEC && git -C ScaLERQEC checkout 0babdb7a7171009e8079f68f80ae9ae8eb4c259b`, then the producer command below re-creates them, and the manifest's sha256 values verify each copy), `manifests/SCALERQEC_MANIFEST.jsonl` (sha256 per file, source path, commit, license, declared distance), `results/SCALERQEC_INGEST_20261207.json` (every check result, DEM sha256 per variant; compact layout, 2026-12-08: non-pass verdicts in full, passes as name/status/severity, skips pointing into a shared `skip_reasons` table, one case per line; converted with the script's `--compact-existing`, and the original 2.7 MB output's sha256 is kept in `compacted_from`), 172 rows appended to `results/RUN_LOG.jsonl` (`scaler-ingest-20261207-*`).
> - **Relationship:** new campaign; supersedes nothing. Adjudication below is first-pass; the authoritative findings ledger is in emlint-dev (`notes/audits/FINDINGS_LEDGER.md`). Nothing was filed upstream.

## Corpus

| Item | Count |
|---|---|
| Bundled circuit files found (`stimprograms/**` extensionless Stim text + `example_results/**/*.stim`; no `.dem` files exist) | 98 |
| Ingested (ascending size, cumulative < 50 MB) | **89 files, 49.9 MB** |
| Left out by the 50 MB cap | 9: `square21`, `square23`, `square25`, `surface27`, `surface30`, `hexagon19`, `hexagon21`, `hexagon23`, `hexagon25` (5.0–16.8 MB each) |
| Families | small (toy) 21, repetition 14, surface 12, square 9, hexagon 8, color 7, toric 7, bivariate-bicycle (BB) qLDPC 5, `example_results` 6 (four [[7,1,3]] Steane memory schemes, one StabIR surface d=3, one 3-qubit noise-scaling toy) |

Other formats seen and **not converted** (converting would mean running ScaLERQEC code): 4 `.qstabir` StabIR sources (`example_results/qstabir_noise/*/memory.qstabir`; their compiled circuits are the ingested `circuit.stim`), `.npz` polynomial fits, `.json` result files, Stim strings embedded in `tests/**/*.py` and the two tutorial notebooks.

## Method

Two variants per file:

- **`as_given`** (89): the circuit exactly as bundled. The 83 `stimprograms/` circuits are noiseless (ScaLERQEC injects noise itself), so their DEMs have no error mechanisms and the DEM battery is vacuous on them (reported as `skipped`, not as passes). The 6 `example_results/` circuits carry noise.
- **`sid_p0.001`** (83, noiseless files only): emlint-side re-implementation of ScaLERQEC's documented SID model (`src/scalerqec/QEC/noisemodel.py`, `SIDNoiseModel`: `DEPOLARIZE1(p)` on each involved qubit **before** every gate, reset and measurement), p = 0.001. This is the noise the paper's estimator uses; it was re-implemented from the source text, not run.

Stages, each in its own subprocess with a 60 s wall budget: (1) default DEM battery via `emlint.check` on `detector_error_model(decompose_errors=True)` (falls back to `False`, recorded; needed for all 5 BB circuits); (2) opt-in `distance` with `expected_distance` = the distance in the file name or README table (code distance; refutation only); (3) all 11 registered circuit checks (`emlint.circuits.CIRCUIT_CHECKS`, default and opt-in).

## Counts

| Stage | as_given | sid_p0.001 |
|---|---|---|
| DEM battery exit code 0 / 1 / 2 | 85 / 2 / 2 | 68 / 14 / 1 |
| `distance` run / not run / timeout | 5 / 84 (vacuous DEM or no declared distance) / 0 | 67 / 15 (no declared distance) / **1** (`surface23`) |
| `distance` refuted (verdict) / inconclusive | 3 / 2 | 3 / 64 |
| circuit stage completed | 89 | 83 |

No worker errors or check exceptions. **An inconclusive `distance` is not a certified distance.** Not exercised (`skipped`/`inconclusive`, never counted as pass): `noise_model_intent`, `fault_propagation_weight`, `logical_action`, the two leakage checks and `repeat_boundary_tick_consistency` (no contract / not applicable) on all 172; `detector_redundancy` and `mechanism_time_span` (no declared family expectation / round axis) everywhere; `noiseless_detector_determinism` inconclusive on 13 toy circuits × 2 variants (no multi-record parity).

Stim's own `search_for_undetectable_logical_errors` was used as an independent cross-check for every `distance`/`detectability` firing below; it reproduces each witness weight.

## Firings and first-pass adjudication

43 non-pass verdicts (counted per case × check).

### `two_qubit_noise_operand_symmetry` (warning), 14 firings, sid variant: EMLINT FALSE POSITIVE

`small/{cnot0,cnot1,cnoth0,simple,simpleh,simpleMultiObs}`, `hexagon{3,5,7,9,11,13,15,17}`. Minimal reproduction (the SID form of `small/cnot0`):

```
DEPOLARIZE1(0.001) 0 1
CX 0 1
DEPOLARIZE1(0.001) 0
M 0
```

Reported: "CX 0 1: q0 gets DEPOLARIZE1(0.001), q1 gets none". Both operands do carry noise, placed *before* the gate (the SID convention); the check only looks in a window *after* the gate, so it attributes the next operation's pre-noise on q0 to this CX and sees nothing on q1. The check docstring lists "noise placed before the gate is not attributed to it" as known incompleteness, so this is a documented limit, but a noise-before-gate producer turns it into false-positive warnings (23 400 pairs on `hexagon17`). Opt-in, warning severity.

### `detectability` (error), 11 firings: EXPECTED STRUCTURE (toy circuits)

- sid: `small/{1cnot,1cnot1R,1cnoth,2cnot,2cnot2,2cnot2R,simple,simpleMultiObs,simpleh}`. Example: `small/simple` has `M 0` / `OBSERVABLE_INCLUDE(0) rec[-1]` on an unencoded qubit; SID inserts `DEPOLARIZE1(0.001) 0` before `M 0`, giving `error(0.000666667) L0` with no detector. These are toy circuits "for symbolic analysis and tests" (README), not codes; true positive about the DEM, not a producer defect.
- as_given: `example_results/gate_scaled_noise/circuit_at_reference.stim` (11-line toy: `R 0 1 2`, `S 0`, `DEPOLARIZE1(0.002) 0`, CX fan-out to qubits 1 and 2, `M(0.05)`): `error(0.00400002) L0`, an X on qubit 0 before the fan-out, which copies to all three qubits. This is a demonstration of noise scaling, not a fault-tolerance claim.

### `detectability` (error) + `distance` = 1 (error), `example_results/qstabir_noise/knill/circuit.stim`: GENUINE (possible producer bug), confidence medium

Raw DEM line: `error(0.0361597) L0`. Stim confirms a weight-1 undetectable logical error. `explain_detector_error_model_errors` attributes it to single `DEPOLARIZE2` faults (for example `X12 X7` at instruction 283, `X0 X10` at instruction 203, tick 4) in the encoded-Bell-pair preparation of the Knill scheme. ScaLERQEC labels the scheme "[[7,1,3]] Steane, two rounds, Z memory". Its own `results.json` shows Knill with a logical error rate of 0.136 at p = 0.002, against about 0.02 for the other three schemes, which fits a weight-1 failure. Knill error correction is fault-tolerant only if the Bell pair is verified. This prep has no verification, so the gadget as compiled is not fault-tolerant. The producer may have intended an unverified Knill as a baseline, so this needs maintainer or producer review before it counts as a bug.

### `distance` (error), weight-2 witness, plus `duplicates` (info) and `correctability` (warning), `example_results/gate_scaled_surface/circuit_at_reference.stim` ("StabIR surface d=3, rounds=3"): GENUINE (possible producer schedule defect), confidence medium-high

emlint witness: `error(0.00731863) D1 + error(0.00200671) D1 L0`, whose XOR is L0. Stim agrees at weight 2: `DEPOLARIZE2` `X11 Z4` after instruction 36 (`D1 D5 D6 L0`) plus `Y5 Y12` after instruction 46 (`D1 D5 D6`). The StabIR compilation measures each stabilizer with one ancilla in data reading order (`CX 0 9; CX 1 9; CX 3 9; CX 4 9`, `CX 11 3; CX 11 4; CX 11 6; CX 11 7`, ...), which leaves hook errors parallel to the logical. With the same circuit-level noise class, stim's `surface_code:rotated_memory_{x,z}` at d = 3 has undetectable-logical weight 3. The circuit's circuit-level distance is therefore 2, while it is labelled d = 3. ScaLERQEC's README requires `codedistance` to be the circuit-level distance. The `correctability` firing (18 ambiguous syndromes) has the same root cause. The `duplicates` firing is EXPECTED STRUCTURE (multi-round signature collision).

### `distance` (error), color codes, sid variant: EXPECTED STRUCTURE (circuit distance below code distance), with a producer-claim question

| File | Declared d | emlint witness weight | stim weight |
|---|---|---|---|
| `color3` | 3 | 2 | 2 |
| `color5` | 5 | 3 | 3 |
| `color7` | 7 | 4 | 4 |

Example (`color3`): `error(0.000333445) D1 + error(0.000666667) D1 L0`. That is a single `DEPOLARIZE1` X on qubit 11, plus a single X on qubit 0 before its measurement. Stim's own `color_code:memory_xyz` at d = 3/5/7 has the same reduced weights (2/3/4), both under this SID injection and under its native noise. So the (d+1)/2 pattern is a known property of this extraction style, not a ScaLERQEC-specific defect. Open question for the producer: their benchmark recipe sets `t = (d-1)//2` from the code distance, while the README says `codedistance` must be the circuit-level distance. Related `correctability` warning on `color3` (19 ambiguous syndromes): same root cause, EXPECTED STRUCTURE. `distance` was inconclusive (not refuted) on `color9`–`color15`.

### `distance` (error) + `correctability` (warning), `example_results/qstabir_noise/standard/circuit.stim`: EXPECTED STRUCTURE

Weight-2 witness `error(0.000669799) D1 D4 + error(0.00533333) D1 D4 L0`, confirmed by stim at weight 2. "Standard" is the non-fault-tolerant single-ancilla Steane extraction, the baseline the Shor, flag and Knill schemes are compared against. Shor and flag: `distance` inconclusive, and stim gives weight 3, consistent with d = 3.

### `duplicates` (info), 4 firings (Steane standard, flag, shor; StabIR surface): EXPECTED STRUCTURE

Multi-round signature collisions, for example `D0 D2 L0: p = {0.0013387, 0.0013387}`. These are info-level only.

### `observable_coverage` (error), all 5 BB circuits, sid variant: EXPECTED STRUCTURE (producer-documented annotation scope)

`bbcode_72_12_6` and `bbcode_144_12_12`: 11 of 12 observables uncovered. `bbcode_90_8_10` and `bbcode_108_8_8`: 7 of 8. `bbcode_288_16_18`: 15 of 16. The files declare only `OBSERVABLE_INCLUDE(k-1)`, so Stim allocates k observable slots and k−1 of them are empty. This is a true positive about the DEM. ScaLERQEC documents it in `experiment_results/large_code_validation/audit_discoveries.json` ("The stored files define only OBSERVABLE_INCLUDE(k-1) ... These are X-memory schedules"; the `_z` case names do not describe the basis). As in the earlier corpora, the error-severity failure suppresses the downstream DEM checks as inconclusive, so the BB DEMs got no other DEM-level verdicts.

## Observations (not firings)

- `distance` inconclusive messages on the SID surface circuits report a graph estimate of 2 (for example `surface5`: "the graph value is 2, expected ≥ 5 ... estimate, not a bound"), while stim's undetectable-logical search gives 3 for `surface3` and 5 for `surface5`. The message correctly calls this an estimate. A low estimate on a decomposed DEM may be worth a look in emlint-dev, but it is not a false verdict.
- `surface23` (sid) `distance` hit the 60 s budget and is recorded as `timeout`, not as a pass.
- `noiseless_detector_determinism` passed on every non-toy circuit (both variants), and `record_lookback` and `measurement_coverage` passed everywhere. The bundled annotations are internally consistent.
- `irreducible_hook_excess` passed on all 172 cases, including the StabIR surface circuit whose hook-induced distance loss is adjudicated above. This is within its documented scope ("repeated entangling gates only; CNOT ordering is not assessed"). It is a coverage gap, not a false negative of the check as specified.
