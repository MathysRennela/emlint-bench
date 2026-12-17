# LANE_F — critic F, run r3 (verification of the r2 changes)

- Lanes: correctness, boundary, artifact, evidence (narrow: the r2 changes listed in `SPEC.md`)
- Target: commit `9b1bf03`, `experimental/noise_placement.py`,
  `tests/experimental/test_noise_placement.py`, `2026-12-17-r2/scripts/`
- Tools: project venv Python with Stim 1.16.0, NumPy, pytest, hypothesis; own scripts
  (physical oracle, random generator, fuzz driver) in the session scratchpad
  (`/tmp/claude-0/s/139079981371/scratchpad/redteam_F/`, not kept in the repository).
  Every process ran under a 3 GB address-space limit (`resource.setrlimit`).
- Source files were read-only for the whole run. Attacks were formed from the code and
  docstrings first; `2026-12-17-r2/ADJUDICATION.md` was read afterwards.
- Evidence labels: **REPRODUCED** = a minimal circuit and command show the behaviour
  deterministically; **EMPIRICAL** = fuzz counts. Nothing in this report is a proof.

## Physical oracle used (critic F, my own code)

A (site, occurrence, Pauli term) **has an effect** iff the term applied deterministically
at that occurrence, written as explicit Pauli gates (so repeated qubits multiply), with
all other noise removed, gives a record sample whose xor with a noise-free sample lies
outside the GF(2) span of noise-free record randomness. The span is estimated from 4,000
noise-free shots of Stim's compiled sampler. A site is physically absorbed iff no
(occurrence, term) has an effect. Sites are split per target group like the module.
Detectors are ignored (records only). It shares no code with the module and uses Stim only
as a sampler. Limitation: a span that sampling under-estimates would make a term look
effective (this can only hide a false fail, not invent one).

## Findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| F-01 | "Every lane is injected at most once and starts from the identity frame, so setting a flip equals multiplying it in" — `experimental/noise_placement.py:477-483` (`_inject`), same overwrite in the stabilizer test `experimental/noise_placement.py:566` | `E` / `ELSE_CORRELATED_ERROR` whose Pauli targets repeat a qubit (`E(0.1) X0 Z0`, `E(0.1) X0 X0`) | fail: the later letter overwrites the earlier one, so `X0 Z0` is probed as `Z0` (not `Y0`) and `X0 X0` as `X0` (not identity). False fail against physics **and** false pass against the docstring | claim 1 broken (both directions) | blocking | minimal circuits below; fuzz: 9 distinct false fails vs physics in 5,000 random circuits with repeated-qubit `E`, 0 without | REPRODUCED + EMPIRICAL |
| F-02 | measured-component drop after `MY` — `experimental/noise_placement.py:339`, applied per instruction at `:377` | `MY` with a repeated target (`MY 0 0`) | fail: the inserted `H_YZ 0 0` applies `H_YZ` twice (identity), so `RX` clears Z instead of Y and turns a gauge `Y` frame into a live `X`; an absorbed site is reported `unread` and the check passes | claim 2 broken (false pass vs the docstring's own definition and vs physics) | blocking | minimal circuit below | REPRODUCED (found by the fuzz cross-check with the in-test oracle, seed 26411) |
| F-03 | "Memory is bounded (2^31 bits of frame state, 20,000,000 simulated instructions)" — docstring `experimental/noise_placement.py:826`; no site-count or lane-count guard before `_tag_sites` (`:219`) and the first/last lane list (`:631`) | one instruction `DEPOLARIZE2(0.1) 0 1 0 1 ...` with N pairs, then `M 0 1` (well inside 5,000,000 targets) | fail (resource): Python-object memory about 10-14 KB per site before any budget applies; N = 100,000: 19 s, 1.4 GB peak RSS; N = 250,000: `MemoryError` under the 3 GB limit, caught as `inconclusive` after 36 s. Without an address-space limit, N = 2,500,000 (5,000,000 targets) would need about 30 GB, so the process would be killed by the operating system instead of returning `inconclusive` | budget claim not held for site-heavy circuits; verdicts stay correct | non-blocking | `perf.py B N` (body below) | REPRODUCED (N ≤ 250,000); extrapolation for 2,500,000 is an estimate, not run |
| F-04 | in-test oracle independence and coverage — `tests/experimental/test_noise_placement.py:221-226` (`_stabilized`), `:1046-1090` (hypothesis strategy) | compare oracle with physics; review strategy | (a) `_stabilized` builds the term with the same overwrite as the module (`pauli[qubit] = letter`), so the oracle shares F-01 in its stabilizer half (`R 0; E(0.1) X0 Z0; M 0`: oracle says absorbed, physics says effective); (b) the oracle raises `ValueError` on sweep-controlled gates (`CX sweep[k] q`, via `PauliString.after`); (c) the hypothesis strategy never generates `MY`, inverted targets, `M(p)`, feedback, sweep, `MPAD`, two-qubit noise channels, `PAULI_CHANNEL_*`, multi-qubit or repeated-qubit `E`, `ELSE_CORRELATED_ERROR`, or sparse qubit indices (qubits are `0..n-1`, so dense renumbering is almost never exercised) | claim 6 partly held: the oracle code is separate from the module, but it is not independent on F-01 and the property test does not reach F-01, F-02 or the renumbering | non-blocking | — | REPRODUCED (a, b); review (c) |
| F-05 | r2 fuzz scripts — `2026-12-17-r2/scripts/gen_random.py:36-37`, `fuzz_against_oracles.py:58-70` | rerun; read generators | (a) `gen_random.py` draws `E` qubits with `rng.sample` (distinct), so the r2 "0 mismatches" and "0 false fails vs physics" counts could not reach F-01; no generator emits `MY q q` (F-02); (b) in forced first/last mode the label `MISMATCHES(false passes if forced)` counts circuits with any missing absorbed site, including `inconclusive` and failing results; the real silent-pass counter is `SILENT_PASS` (0 in my rerun: `GF 1 300` printed 47 "MISMATCHES" and no `SILENT_PASS` key) | artifact supports its stated numbers, but the label overstates and the coverage understates | note | — | rerun `G 1 300` (0/0/0), `GF 1 300`, `cross_physical.py 0 300` (`FALSE_FAIL_vs_physics 0`) |

### F-01 — repeated qubit in a correlated-error term

attack → `E(0.1) X0 Z0` (and `X0 X0`, `Y3 Y3`, `X5 Z0 Z5`): `_site_terms` returns
`((0,'X'),(0,'Z'))`; `_inject` calls `set_pauli_flip` once per letter, and the second call
replaces the first; the stabilizer test sets `pauli[0] = 'X'` then `pauli[0] = 'Z'`.

result → **fail** (exact mode):

```
cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python -c "
import stim, experimental.noise_placement as npl
for t in ['R 0\nE(0.1) X0 Z0\nM 0', 'R 0\nE(0.1) X0 X0\nM 0',
          'R 0 1\nH 0\nCX 0 1\nE(0.1) X0 Z0 Z1\nM 0 1']:
    r = npl.check_ineffective_noise(stim.Circuit(t)); print(repr(t), r.status, r.passed)"
```

- `R 0; E(0.1) X0 Z0; M 0` → `verdict, passed=False` (site reported absorbed). Physically
  X0·Z0 ∝ Y0 flips `M 0` with certainty: a **false fail** against physics. The probe saw
  `Z0`, a stabilizer of |0>.
- `R 0; E(0.1) X0 X0; M 0` → `verdict, passed=True` (site counted `unread`). X0·X0 = I is a
  stabilizer, so the docstring's definition makes it absorbed: a **false pass** against the
  docstring (physics agrees: no effect).
- Bell pair, `E(0.1) X0 Z0 Z1` → false fail (term ∝ Y0 Z1 flips `M 0`).

Fuzz (EMPIRICAL): my generator with repeated qubits allowed in `E`, seeds 0-4,999: 9
distinct sites reported absorbed with a physical effect, every one an `E` with a
repeated qubit (`X5 Z0 Z5`, `X5 Y5`, `X2 Z2`, `Y3 Z3`, `Z1 Z9 Z1`, `X1 X2 Z2`, `X3 Z3`,
`Y1 Z1 Z3`); 79 disagreements with the in-test oracle. With distinct qubits in `E`
(seeds 0-29,999): 0 false fails.

verdict → claim 1 broken in both directions. Stim accepts these instructions and builds
the right DEM for them, so the defect is only in the probe. Proposed fix (not applied):
normalise every term to one letter per qubit before probing (multiply letters: X·Z = Y,
P·P = I, drop identities; a term that becomes empty is a stabilizer, so absorbed), in
`_site_terms` or right before `_inject` and the stabilizer test; or build the term as a
`stim.PauliString` product and inject from its x/z bits. Apply the same fix to the
oracle's `_stabilized`, and add `E(0.1) X0 Z0` / `E(0.1) X0 X0` regression tests.

### F-02 — `MY` with a repeated target

attack → `_frame_clearing` appends `H_YZ q…`, `RX q…`, `H_YZ q…` with the measurement's
target list. With `MY 0 0`, each `H_YZ 0 0` is `H_YZ` twice, which is the identity, so
the `RX` drops the Z component instead of the measured Y component. A `Y` frame (gauge
after `MY`) becomes `X`, which later flips a Z measurement.

result → **fail**:

```
cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python -c "
import stim, experimental.noise_placement as npl
for t in ['RX 0\nZ_ERROR(0.1) 0\nH_YZ 0\nMY 0 0\nM 0', 'RX 0\nZ_ERROR(0.1) 0\nH_YZ 0\nMY 0\nM 0']:
    r = npl.check_ineffective_noise(stim.Circuit(t)); print(repr(t), r.status, r.passed)"
```

`MY 0 0` → `verdict, passed=True` (1 site counted `unread`); the same circuit with `MY 0`
→ `passed=False` (absorbed). The in-test oracle (target by target) and my physical oracle
both find the site absorbed (Z on |+>, mapped to Y by `H_YZ`, commutes with the `MY`
measurement and is gauge afterwards). In first/last mode the same circuit gives
`inconclusive` (no silent pass there).

verdict → claim 2 broken for a repeated target: a false pass of the docstring's own
definition. `M`, `MZ`, `MX` and the reset path are unaffected (`RX`, `R` are idempotent).
Proposed fix: append the drop operations with deduplicated qubits
(`sorted(set(qubits))`), or emit them per target; add `MY 0 0` to the tests.

### F-03 — memory grows with the number of sites before any budget

attack → script `perf.py B N`:

```
c = stim.Circuit(); c.append("DEPOLARIZE2", [0, 1] * N, 0.1); c.append("M", [0, 1])
npl.check_ineffective_noise(c)
```

result → N = 20,000: 3.7 s, 317 MB; N = 100,000: 19.2 s, 1,439 MB (`inconclusive`, sites
undecided); N = 250,000: `MemoryError` caught, `inconclusive`, 36 s, 2,813 MB at the 3 GB
limit. Realistic circuits are fine: flattened rotated surface code d = 25, 25 rounds
(124,299 sites): 17.3 s, 661 MB; d = 15 flattened: 2-4 s, ≤ 128 MB.

verdict → the stated frame-state budget holds, but nothing bounds the per-site Python
objects (site dicts, tagged copies, first/last lane tuples: 30 lanes per `DEPOLARIZE2`
site). Not a wrong verdict. Proposed fix: return `inconclusive` before tagging when the
number of sites (or sites × terms) exceeds a cap, and document it next to the other
limits.

### F-04 — in-test oracle

attack → run `_oracle_absorbed` on the F-01 / F-02 circuits and on 20,000 generated
circuits with sweep targets.

result → (a) shares the F-01 overwrite (`tests/experimental/test_noise_placement.py:225`);
(b) 778 of 17,795 generated circuits made it raise `ValueError: The pauli observable ... is
affected by a controlled operation in 'CX sweep[...]'`; (c) its frame half handles
repeated targets correctly (it caught F-02), but the hypothesis strategy never builds the
features that the r2 changes touch.

verdict → partly held. Proposed fix: multiply letters in `_stabilized`; treat
sweep-controlled gates as no-ops in `_frame_flips`; extend `_small_circuits` with `MY`,
`!` targets, `M(p)`, `CX rec[-k] q`, `MPAD`, two-qubit channels, multi-qubit `E` with
repeats, and sparse qubit indices (for example `q = st.sampled_from([0, 3, 17])`).

## Attacks that did not break the checks (EMPIRICAL unless marked)

My generator: 1-4 qubits drawn from {0, 1, 2, 3, 5, 9, 17} (sparse, so dense renumbering is
non-trivial); single- and two-qubit Cliffords; `M`/`MX`/`MY`/`MR`/`MRX`/`MRY` with 30 %
inverted targets and 20 % `M(p)`; `MXX`/`MYY`/`MZZ`/`MPP`; `MPAD 0/1`; feedback
`CX/CY/CZ rec[-k] q`; `CX sweep[k] q`; resets; `X/Y/Z_ERROR`, `DEPOLARIZE1`,
`PAULI_CHANNEL_1`, `DEPOLARIZE2`, sparse `PAULI_CHANNEL_2`, multi-qubit `E` with optional
`ELSE_CORRELATED_ERROR`; nested `REPEAT` (counts 1, 1, 2, 3; depth ≤ 2); `TICK`. Variant
`D` appends up to 4 deterministic `DETECTOR` / `OBSERVABLE_INCLUDE` lines.
Generator with distinct qubits per `E` term (to isolate F-01):

| Run | Circuits (verdicts) | Sites | Absorbed reports | False fail vs physics | DEM-seen site physically absorbed | Trailing site physically effective | In-test oracle disagreements |
|---|---|---|---|---|---|---|---|
| exact, seeds 0-4,999 | 5,000 (4,438) | 10,169 | 2,556 | 0 | 0 | — | 0 (193 oracle errors, sweep) |
| exact, seeds 10,000-29,999 | 20,000 (17,795) | 40,041 | 10,124 | 0 | 0 | 0 | 1 (= F-02) |
| exact + detectors, seeds 10,000-29,999 | 20,000 (17,795) | 40,041 | 10,124 | 0 | 0 (3,503 DEM-seen effective) | 0 | 1 (= F-02) |
| forced first/last, seeds 10,000-29,999 | 20,000 (13,302; 4,493 inconclusive) | 27,455 | 6,831 agree + 11 extra | 11 extra, all documented (below) | — | 0 | n/a |
| forced first/last + detectors | 20,000 (14,210; 3,585 inconclusive) | 29,765 | 6,831 agree + 1 extra | 1 extra, documented | 0 | 0 | n/a |

- **Claim 2 (measured-component drop)**: 0 false fails over 60,000 exact-mode circuits
  with inverted `M`/`MX`/`MY`, `M(p)`, feedback after measurement and entangled qubits;
  only the repeated-target `MY` case (F-02) breaks.
- **Claim 3 (dense renumbering)**: no false fail or oracle mismatch traceable to
  renumbering across the sparse-qubit runs (MPAD values, `!` targets, Pauli targets in
  `MPP`, feedback and sweep targets, pair measurements). Uncaught exceptions: 0 over
  80,000 checks.
- **Claim 4 (support-based inert rule)**: 0 `trailing` sites with a physical effect over
  the four 20,000-circuit runs (64,745 trailing classifications; the runs share seeds).
- **Claim 5 (first/last mode)**: 0 silent passes over 40,000 forced runs (by construction
  a moved site is `unclassified`, so a pass needs every site DEM-seen, trailing or
  self-recording). All 12 extra failures were checked per occurrence with the physical
  oracle: every one has its effect only at occurrences other than the very first and very
  last (for example `[F, T, F]`, or `[F, F, T, F, F, F]` = inner-last of the outer-first
  iteration) — the documented approximation (r2 D-03).
- **REPEAT 1 inlining vs locations**: locations reported for sites inside `REPEAT 1`
  blocks match the source locations in every agreeing case (the physical oracle keys sites
  by source location).
- **Heralded channels**: `without_noise()` turns `HERALDED_ERASE` into `MPAD 0`, so the
  record count check holds; heralded sites stay `unread`, never absorbed (REPRODUCED).
- **Inverted targets in the drop**: `stim.target_inv(0).is_qubit_target` is `True`, so
  `M !0` gets its measured component dropped (REPRODUCED).
- **Pair-measurement targets on one qubit**: Stim rejects `MXX 0 0`, `DEPOLARIZE2 0 0`,
  `PAULI_CHANNEL_2 … 1 1`, so F-01 cannot arise from two-qubit channels; it is limited to
  `E` / `ELSE_CORRELATED_ERROR`.
- **Scale**: generated surface codes up to d = 25 flattened stay under 20 s and 700 MB.
- `pytest -W error tests/experimental/test_noise_placement.py`: 82 passed.

## r2 dispositions re-verified

| r2 ID | Status | Evidence |
|---|---|---|
| D-01 = E-01 (memory/time) | partly held | dense renumbering and frame budget work (sparse-qubit fuzz, realistic circuits); per-site memory is still unbounded (F-03) |
| D-02 = E-09 (measured-component drop) | held for `M`/`MX`/`MY` with distinct targets; **not held** for `MY q q` | F-02 |
| D-03 (first/last approximation) | held | 12 extra failures over 40,000 forced runs, all middle-occurrence only; 0 silent passes |
| D-05 (Recursion/Memory → inconclusive) | held | `MemoryError` at N = 250,000 became `inconclusive`; `test_deep_nesting_is_inconclusive_not_a_crash` passes |
| D-07 (heralded not inert) | held | 0 heralded sites in `trailing` |
| D-08 (support-based inert rule) | held | 0 trailing sites with a physical effect |
| E-02 (independent oracle) | partly held | separate code, but shares the F-01 overwrite and lacks sweep support; strategy coverage gaps (F-04) |
| E-04 (record-count check) | held | 0 `inconclusive` results in the 45,000 exact-mode runs (so no record-count mismatch); heralds counted correctly |
| M15 ("each lane injected at most once") | held as stated, but the conclusion "setting equals multiplying" fails within one lane for repeated qubits | F-01 |
| r2 fresh verification, "0 absorbed reports on physically effective sites" | held only for its generator (distinct `E` qubits) | F-01, F-05 |

## Capabilities lacked

- No exact (non-sampled) record-distribution oracle: the span of noise-free randomness was
  estimated from 4,000 samples. Under-estimation can only make a term look effective, so
  it can hide a false fail but not create one; the F-01 false fails were also checked by
  hand (Y0 on |0> flips `M 0` with certainty).
- No proof of any claim; all "did not break" counts are EMPIRICAL.
- The F-03 out-of-memory behaviour without a process limit was not run (it would affect
  other processes on the shared machine); the ~30 GB figure is an extrapolation.
- The pair-alignment check was outside this narrow lane except its recursion guard (covered
  by the existing test, which passes).

Summary: 2 blocking (F-01, F-02), 2 non-blocking (F-03, F-04), 1 note (F-05).
