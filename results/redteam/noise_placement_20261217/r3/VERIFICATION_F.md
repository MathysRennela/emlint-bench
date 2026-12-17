# VERIFICATION_F — critic F, fresh verification of the r3 fixes

- Lanes: correctness, boundary, artifact, evidence (narrow: the r3 fixes)
- Target: commit `ab44d85` (`experimental/noise_placement.py`,
  `tests/experimental/test_noise_placement.py`); reviewed read-only.
- Tools: project venv Python, Stim 1.16.0, pytest; my own scripts from `LANE_F.md` in the
  session scratchpad (`/tmp/claude-0/s/139079981371/scratchpad/redteam_F/`, not in the
  repository), each process under a 3 GB address-space limit.
- Evidence: **REPRODUCED** = deterministic minimal circuit; **EMPIRICAL** = fuzz counts.
  No result here is a proof.

## Status of the LANE_F findings

| LANE_F ID | Status | Evidence |
|---|---|---|
| F-01 repeated qubit in `E` products | **resolved** | All `LANE_F` circuits now give the physically right verdict (`E X0 Z0`: pass; `E X0 X0`: absorbed; Bell `E X0 Z0 Z1`: pass), plus `E X0 X1 X0 Z1 Z1`, `E X0 X0 Y0`, `ELSE_CORRELATED_ERROR Z0 Z0`, `REPEAT 3 { E Y0 Y0 }` (REPRODUCED). Fuzz with repeated-qubit products: 0 false fails vs physics over 30,000 circuits (before the fix: 9 in 5,000) |
| F-02 `MY q q` | **resolved** | `RX 0; Z_ERROR 0; H_YZ 0; MY 0 0; M 0` and the `MY !0 0` variant now fail (absorbed), as the physical oracle and the in-test oracle say (REPRODUCED). Fuzz with 20 % repeated-target measurements: 0 disagreements with the in-test oracle over 30,000 circuits (before: 1 in 20,000) |
| F-03 per-site memory | **resolved** (memory); time cost moved, see V-02 | 100,000 unseen pairs: `inconclusive` in 5.4 s, 167 MB (was 19 s, 1.4 GB); 2,500,000 pairs: `inconclusive` in 3.1 s, peak 1,076 MB; 1,000,000 DEM-carried sites: pass in 42 s, 1,157 MB; 1,000,001: `inconclusive` in 0.6 s; 500,000 DEM-carried `DEPOLARIZE2` pairs: 34 s, 911 MB |
| F-04 in-test oracle | **resolved** | 0 oracle exceptions (was 778 from sweep-controlled gates) and 0 disagreements over 30,000 exact-mode circuits with sweep, repeated products and `MY q q`; `pytest -W error tests/experimental/test_noise_placement.py`: 86 passed. I did not rerun the hypothesis property at the author's 4,000-example scale |

## New findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| V-01 | all-identity rule `experimental/noise_placement.py:735-740` vs the docstring's `trailing` class (`:799-804`), property (`:835`) and failure message (`:1014`) | `R 0; E(0.1) X0 X0` (no later measurement), and `R 0; E(0.1) X0 X0; R 0; M 0` | fail against the docstring: both are reported **absorbed** (check fails). The docstring's `trailing` definition (no measurement follows, or the next operation on every qubit the terms act on is a reset, vacuous for an empty support) and the property `… ∨ trailing(s) ∨ …` say they should pass. The failure message also says "although their qubits are used later", which is false here. The verdict is physically accurate: the site changes nothing. The code follows the adjudicated rule "an all-identity site is never inert", which is not stated in the docstring | code and documentation disagree on a narrow input | non-blocking | REPRODUCED | `v_toys.py` cases 6-7 |
| V-02 | new product multiplication `experimental/noise_placement.py:317` (`stim.PauliString(t.value + 1)`) under the new 20,000-unseen-site cap | 20,000 unseen `E(0.01) X<q> Z<q-k>` sites, each followed by `H q`, then `M q` | fail (time): q = 10,000,000 takes 198 s (531 MB); the same circuit with q = 20 takes 4.6 s. `_site_terms` allocates a Pauli string as long as the largest qubit index for every target: 4.5 ms per call at q = 10,000,000, called twice per unseen site. Stim allows indices up to 16,777,215, so the worst case inside the documented limits is about 5 minutes. The verdict is correct | time bound not held for large qubit indices; not a wrong verdict | non-blocking | REPRODUCED | `v_perf.py BIGQ 20000` vs `v_perf.py BIGQ 20000 20` |
| V-03 | `_count_sites` `experimental/noise_placement.py:280` | 2,500,000-pair `DEPOLARIZE2` in one instruction | `len(item.target_groups())` builds every group as Python objects just to count them; peak 1,076 MB before rejection (3.1 s). Inside the 3 GB limit, and the circuit text itself is large | budget cost of the guard itself | note | REPRODUCED | `v_perf.py B 2500000` |

### V-01 body

attack → identity products where nothing observes the qubit later.
result → **fail** (vs docstring): `check_ineffective_noise(stim.Circuit("R 0\nE(0.1) X0 X0"))`
→ `verdict, passed=False`, `ineffective = ['E(0.1) X0 X0']`. The in-test oracle agrees with
the code (it implements the same rule), so the property test cannot see this.
verdict → choose one: state in the docstring (class list and property) that a site whose
every term is the identity is always `absorbed`, and reword the failure message for that
case; or let the vacuous `trailing` rule apply (pass). Either is fine physically. This is
the maintainer's decision.

### V-02 body

attack → `python v_perf.py BIGQ 20000` (scratch script; the circuit is built in a loop:
`c.append("E", [stim.target_x(q), stim.target_z(q - 1 - i % 7)], 0.01); c.append("H", [q])`,
then `M q`).
result → **fail** (time): 198.4 s at q = 10,000,000, 4.6 s at q = 20; direct timing of
`npl._site_terms` on one such site: 4.5 ms per call.
verdict → proposed fix: multiply letters per qubit with a small dict of x/z bits
(`{q: (x, z)}`, xor per target, drop (0, 0)), or build `stim.PauliString` only over the
distinct qubits of the product after relabelling; cache the terms per site instead of
calling `_site_terms` twice.

## Fuzz re-run at ab44d85 (EMPIRICAL)

Same physical oracle and generator as `LANE_F.md`, now with repeated-qubit `E` /
`ELSE_CORRELATED_ERROR` products and 20 % repeated-target measurements (`MY 0 0`,
`M !3 3`, …) enabled, alongside sparse qubits, inverted targets, `M(p)`, feedback, sweep,
`MPAD`, pair measurements, all channel types and nested `REPEAT`.

| Run | Circuits (verdicts) | Sites | Absorbed reports | False fail vs physics | Silent pass (forced mode) | DEM-carried site physically absorbed | Trailing site physically effective | In-test oracle disagreements / errors | Uncaught exceptions |
|---|---|---|---|---|---|---|---|---|---|
| exact, seeds 0-29,999 | 30,000 (26,691) | 60,303 | 15,851 | 0 | — | 0 | 0 | 0 / 0 | 0 |
| exact + detectors, seeds 0-29,999 | 30,000 (26,691) | 60,303 | 15,851 | 0 | — | 0 (4,983 carried, all effective) | 0 | 0 / 0 | 0 |
| forced first/last, seeds 0-19,999 | 20,000 (13,354; 4,430 inconclusive) | 27,985 | 7,130 agree + 6 extra | 6 extra | 0 | — | 0 | n/a | 0 |
| forced first/last + detectors | 20,000 (14,230; 3,554 inconclusive) | 30,188 | 7,130 agree + 3 extra | 3 extra (subset of the above) | 0 | 0 | 0 | n/a | 0 |

All forced-mode extra failures (seeds 3739, 5492, 6727, 12397, 13876) were checked per
occurrence with the physical oracle: each site has its effect only at occurrences other
than the very first and the very last (for example `[F, T, T, F, T, T, F, F, F]`), so
they come from the documented first/last approximation, not from the r3 changes.

New code paths attacked without a break:
- product multiplication: 12 hand-written products (repeated letters, three-fold
  repeats, mixed qubits, inside `REPEAT`, in `ELSE_CORRELATED_ERROR`, with a detector)
  all match physics;
- all-identity rule: in exact and forced first/last mode the identity site is absorbed
  (never `unclassified`, never inert); see V-01 for the documentation mismatch;
- qubit deduplication in `_frame_clearing`: `MY 0 0`, `MY !0 0` and repeated `M`/`MX`/`MR*`
  in the fuzz, with no disagreement;
- `_count_sites` and the caps: exact boundary 1,000,000 → verdict, 1,000,001 →
  `inconclusive`; unseen cap triggers at 100,000 unseen; zero-rate channels are counted
  by `_count_sites` but not tagged (the count only ever overestimates, so the cap is
  conservative).

## Capabilities lacked

- The physical oracle samples the noise-free record span (4,000 shots) instead of
  computing it exactly; this can only hide a false fail.
- I did not rerun the hypothesis property at 4,000 examples or the corpus and benchmark
  in `emlint-bench`; those numbers in `ADJUDICATION.md` are the author's.
- The V-02 worst case at qubit index 16,777,215 is an estimate (about 5 minutes), not run.

Summary: 0 blocking, 2 non-blocking (V-01, V-02), 1 note (V-03); F-01, F-02, F-04
resolved, F-03 resolved for memory (time cost moved to V-02).
