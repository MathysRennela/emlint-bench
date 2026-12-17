# Lane E audit — artifact, coverage, interface, evidence, scope (run r2)

Critic E, run `2026-12-17-r2`, target commit `28ae50d`
(`experimental/noise_placement.py`, `tests/experimental/test_noise_placement.py`,
the two scope notes, `benchmarks/noise_placement_impact.py` and its summary
and JSON, the `experimental/CHANGELOG.md` entry, ledger E-025 and the
noise-placement corpus section). Reviewed files were read-only; all scripts
and mutants live in the session scratchpad (`redteam_E/`), none in the
repository. Every result below is a script run at the stated scope
(EMPIRICAL), not a proof.

Tools: Python 3.13.18, Stim 1.16.0, PyMatching 2.4.0 (scratch `pylib`), native
pytest, `ty`, `black`. Capabilities: all lanes run natively; nothing degraded.

| Command | Result |
|---|---|
| `PYTHONPATH=. .venv/bin/python -m pytest -W error -q -p no:cacheprovider tests/experimental/test_noise_placement.py` | 68 passed, 23 s |
| `.venv/bin/ty check experimental/noise_placement.py tests/experimental/test_noise_placement.py` | All checks passed |
| `.venv/bin/black --check .` | 705 files unchanged |
| docstring-format logic of `tests/test_check_docstrings.py` applied to both functions | pass (sections at lines 2/46/50 and 2/24/27, in order) |
| mutation run: 37 textual mutants, each loaded in place of the module by a scratch pytest plugin (`-p mutplug`, `MUTANT_FILE`), 4 in parallel | 19 killed, 18 survived (5 equivalent, 13 real gaps); `M01` killed only by a budget test |
| benchmark re-run `PYTHONPATH=.:<pylib> .venv/bin/python benchmarks/noise_placement_impact.py --out <scratch>` | 35 s; 60 records, **0 differences** from the committed JSON (all fields but the timestamp and wall time) |
| summary vs JSON (script parses all 54 per-pair rows of the summary) | 0 mismatches; tally recomputed: 12/12, 5, IU 5, BU 7 and 18/18, 11, IU 2, BU 5 |
| corpus `emlint-bench` `02a64fc`, 711 `.stim`, `python -I`, 4 workers, 4 GB per worker | `ineffective_noise` 697 passed / 14 skipped; pair check 652 passed / 59 skipped; max 3.8 s / 0.18 s (under parallel load) |
| pair REPEAT reduction vs `flattened()`, 3,000 random circuits with `TICK` and `DEPOLARIZE2` inside nested REPEAT | 1,717 decided, 0 mismatches in status, verdict or flagged pairs |

## Findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| E-01 | claim 5; `CHANGELOG` "memory bounded; `inconclusive`, never a crash"; scope note "Memory is capped"; `_inject` / `inject()` `noise_placement.py:377-392, 521-536` | many unmatched sites, or a large qubit index, on tiny circuits | 300 absorbed `Z_ERROR` on qubits 200,000+: 51 s; on qubits 2,000,000+ with 600 sites: `MemoryError` (uncaught) asking 1.12 GiB per Pauli mask under a 3 GB limit; 1,300 `DEPOLARIZE1` on a 3-instruction circuit: 56 s (400: 1.7 s, 800: 13 s, cubic) | fail | **blocking** (stated contract false: crash and unbounded time inside the budgets) | `toys/t4.py`, `toys/t5.py` | re-run alone, no other load |
| E-02 | test oracle "shares no code with the check" (`test_noise_placement.py:92`), r1 `ARTIFACT_AUDIT.md` oracle row, `CHANGELOG` "independent ... oracle" | read `_oracle_absorbed`; mutate the code it imports | the oracle calls `npl._tag_sites`, `_error_tags`, `_trailing_tags`, `_site_terms`; mutants of `_site_terms` (M06, M07, M09) and of the trailing rule (M18, M21, M37) survive the oracle property | fail | non-blocking (evidence mislabelled; no false verdict found in the code) | `mutation.log`, `diff.py` | each survivor has a distinguishing input on which the unmutated check is right |
| E-03 | claim 2 (trailing rule) test coverage | mutants M18 (drop "no measurement ahead"), M21 (any occurrence instead of all), M37 (any qubit instead of all) | all three survive; distinguishing inputs: `R 0; M 0; DETECTOR rec[-1]; X_ERROR(0.1) 0; H 0` (M18 false fail), `R 0; REPEAT 2 { M 0; Z_ERROR(0.1) 0 }` (M21 false pass), `PAULI_CHANNEL_2` XZ term then `R 0; M 1` (M37 false pass) | fail (coverage) | non-blocking | `diff.py`, `diff3.py` | unmutated code gives the right answer on all three |
| E-04 | claim 1, first/last mode "errs only towards failing or `inconclusive`" (`noise_placement.py:775`) | M24: count a non-exact moving site as `unread` | survives; `RX 0; X_ERROR(0.1) 0; M 0` with the mode forced: original `inconclusive`, mutant **passes** (exact mode fails it). The one guard behind the claim has no test; M15, M16, M36 (first/last walk) also survive | fail (coverage) | non-blocking | `diff.py` | as E-03 |
| E-05 | claim 4 test `test_pair_alignment_reduction_matches_the_flattened_circuit` | M01: reduce REPEAT to one iteration | killed only by `test_pair_alignment_inconclusive_on_huge_circuit` (size budget); with that test deselected 67 pass. `_small_circuits` emits no `TICK` and the noise is appended after the circuit, so every case is one layer; `[0, 1] if ... else [0, 1]` is a dead conditional. Distinguishing input: `CX 2 3; REPEAT 3 { DEPOLARIZE2(0.01) 2 3; TICK; CX 0 1 }; TICK; M 0 1 2 3` | fail (coverage); the code itself held (0 of 3,000) | non-blocking | `diff.py`, `toys/t6.py` | fuzz above |
| E-06 | `test_existing_tags_cannot_spoof_the_site_tags` (r1 A-05) | M23: drop `_fresh_prefix` | survives: the test tags `RX`, whose tag never reaches the DEM or the probe. Real vector: a noise-family instruction that keeps its tag (`I_ERROR`, or any zero-rate channel). `R 0; Z_ERROR(0.1) 0; H 0; I_ERROR[emlint-noise-site-0](0.1) 0; MX 0`: original fails, mutant **passes** | fail (coverage) | non-blocking | `diff2.py` | original correct |
| E-07 | exact probe, one lane per occurrence | M26: probe first occurrence only | survives the 150-example oracle property; `R 0; REPEAT 2 { Z_ERROR(0.1) 0; H 0 }; M 0`: original passes (unread), mutant fails | fail (coverage) | non-blocking | `diff.py` | — |
| E-08 | pair check "non-noise operation" | M33: let noise instructions couple | survives; `E(0.1) X0 X2` in the layer makes `DEPOLARIZE2 0 2` pass under the mutant | fail (coverage) | non-blocking | `diff.py` | — |
| E-09 | `ineffective_noise` docstring: absorbed = "flips no measurement result (a `Z_ERROR` right before a Z-basis measurement)" | qubit reused after `M` without a reset | `R 0 1; H 0; CX 0 1; X_ERROR(0.1) 0; Z_ERROR(0.1) 1; M 1; CX 0 1; M 0 1; DETECTOR ...; H 1; M 1` passes with the `Z_ERROR` counted `unread`: the frame keeps the measured-basis Z component after `M`, `H` turns it into X and it flips a random record. Physically the noise does nothing | fail (scope) — covered only by the generic sentence on random results; the headline example reads unconditional | non-blocking (missed defect, warning-level, documented in general terms) | `toys/t2.py` | — |
| E-10 | pair `Metric moved:` and `CHANGELOG`: "1.8 to 7.5 times ... while every shipped default check passed" | read the JSON | `dem:correctability` (in the default `strict-dem` profile) fails on 3 of the 5 rotated-partner pairs, including the 7.50, 4.54 and 4.64 ratios and both d=3 distance drops; with no shipped default check firing, only d=5: 4.94 and 1.79, one distance drop 5 → 4. The scope note states this correctly | fail (overgeneralised) | non-blocking (public-facing docstring) | JSON | `cmpbench.py` |
| E-11 | ineffective `Metric moved:` "lowered the simulated p_L by 17 to 27 % while every shipped check passed"; `CHANGELOG` "−17 to −27 %" | read the JSON | the range includes the 5 pairs not significant at the pre-registered 1e-3 (p = 2e-3 to 9e-2); significant pairs give 20–26 %. "every shipped check" is false: `noise_model_intent` with the declared profile fails all 12 (the scope note says "default") | fail (evidence) | non-blocking | JSON | `cmpbench.py` |
| E-12 | docstring, `CHANGELOG`: exact "up to 200,000 flattened instructions" | exceed the 4,096-lane limit with no REPEAT | 1,400 unread `DEPOLARIZE1` on a 3-instruction circuit: `inconclusive` (stabilizer test skipped), 1,300: pass. The lane and bit limits switch the mode too, and are not in the public docstring | fail (interface/doc) | non-blocking (not silent) | `toys/t3.py` | — |
| E-13 | benchmark protocol (`noise_placement_impact.py` docstring) | compare protocol with code | docstring: "the four of `impact_battery`"; code runs three (`_impact_battery_mutations` says so), omitting `dropped_tick_fuses_idle` (deltakit#281), the one mutation that targets `TICK` layers, which the pair check relies on. IU / BU are tallied by hand, not by the script. "Pre-registered before any run" cannot be checked: script and results arrived in the same commit | fail (protocol deviation, unstated) | non-blocking | script | re-run reproduces the JSON exactly |
| E-14 | registration gate 8 "Optional dependencies: none" (scope note) | grep `emlint/circuits/` | the module imports `numpy` directly; no shipped circuit module does, and `pyproject.toml` does not declare it (it comes through Stim) | fail (interface) | non-blocking | grep | — |

## Bodies

**E-01.** Attack: an unmatched site at a large qubit index, or many unmatched
sites. → Result (fail): `_inject` (exact mode) and `inject()` (first/last mode)
allocate three dense `num_qubits × batch` boolean masks for every injection,
that is for every tagged occurrence, so time grows as sites × max qubit index ×
lanes and peak memory as max qubit index × lanes. Neither is in a budget: the
probe budget counts only measurement bits; `_MAX_EXACT_LANES` caps lanes but
not qubits. Sparse qubit indices are common (indices built from coordinates).
The 2,000,000 case raises `MemoryError`, which `check_ineffective_noise` does
not catch; with no address-space limit the same input asks for about 3.4 GB
per injection. → Verdict: the claim "memory bounded; `inconclusive`, never a
crash" is false. Proposed fix: remap the probed qubits to a dense range (only
qubits any instruction touches), keep one mask set allocated and clear only
the entries written, or inject with `FlipSimulator`'s per-lane flip setter;
put `num_qubits × lanes` into the budget; turn `MemoryError` into
`inconclusive`. Add a regression test with a large qubit index.

**E-02.** Attack: read the oracle, then run mutants of the helpers it reuses →
Result (fail): the "independent" oracle reuses the site enumeration, the Pauli
terms and the trailing set from the module, so it cannot catch defects there;
6 such mutants survive. → Verdict: the label "shares no code with the check"
(test comment, r1 artifact audit) and "independent" (`CHANGELOG`) are wrong.
Proposed fix: give the oracle its own term table and trailing rule (a dozen
lines each), or relabel it "frame-propagation oracle that reuses the site
enumeration".

**E-03.** Attack: three mutants of the trailing rule → Result (fail): all
survive; each has a three-to-six-line input on which the mutant gives a wrong
verdict (one false fail, two false passes). → Verdict: claim 2 is held by the
code on those inputs but is not pinned by any test. Proposed fix: add the
three inputs as tests.

**E-04.** Attack: mutate the `exact` flag handling and the first/last walk →
Result (fail): M24 turns a forced first/last run from `inconclusive` into a
pass on a site exact mode fails; no test notices. M15 (inject "first" lanes
twice, frames cancel) and M16 / M36 (wrong count of middle iterations)
survive. → Verdict: the safety argument of the large-circuit mode is untested
beyond one absorbed case. Proposed fix: forced-mode tests for an unread site
(must be `inconclusive`, never pass), for `REPEAT 3 { X_ERROR(0.1) 0 }; M 0`
(must not fail), and one where the body changes the frame's basis.

**E-05.** Attack: M01 → Result (fail): the reduction test cannot tell one
iteration from two because its circuits have one layer. My own 3,000-circuit
fuzz with `TICK` and noise inside nested REPEAT found 0 mismatches, so the
code holds at that scope. → Verdict: claim 4 is supported by fuzz here, not by
the committed test. Proposed fix: draw `TICK` and `DEPOLARIZE2` inside the
generated bodies; add the distinguishing input above as a fixed case; drop
the dead conditional.

**E-06.** Attack: disable `_fresh_prefix` → Result (fail): survives, because
the spoof test uses a gate tag. A tagged `I_ERROR` (or a zero-rate channel)
keeps its tag and is counted by `_tag_counts` and the probe, so without the
fresh prefix it injects the site's term at the wrong place and hides an
absorbed site. → Verdict: A-05's fix works, its test does not exercise it.
Proposed fix: use `I_ERROR[<prefix>0]` in the spoof test.

**E-07.** Attack: probe only the first occurrence → Result (fail): survives
150 Hypothesis examples. → Verdict: occurrence-dependent effects in REPEAT are
not pinned. Proposed fix: add the two-iteration `Z_ERROR; H` case.

**E-08.** Attack: let noise couple qubits → Result (fail): survives. →
Verdict: the documented "non-noise operation" rule has no test. Proposed fix:
one test with `E(0.1) X0 X2` in the layer.

**E-09.** Attack: reuse a measured qubit without a reset → Result (fail): the
`Z_ERROR` right before `M 1` is reported `unread`, because with stabilizer
randomization off the flip simulator keeps the Z component after `M`, and
`H 1; M 1` turns it into a flip of a random record. The stabilizer test runs
only at the injection point, where Z is not a stabilizer. → Verdict: within
the docstring's generic limit, but the class description's example suggests
every `Z_ERROR` before an `M` is absorbed; in no-reset (measure-without-reset)
memories it is not. Proposed fix: say so in `Unsupported behavior / scope:`
("a measured qubit reused without a reset keeps its measured-basis frame, so
noise before that measurement can be reported `unread`"), or, in exact mode,
discount a flip when the propagated frame is a stabilizer just before the
measurement it flips.

**E-10, E-11.** Attack: recompute the quoted ranges from the JSON → Result
(fail): the docstring and changelog ranges mix catches by `correctability`
(E-10) and pairs below significance (E-11) into a "nothing else catches it"
statement. → Verdict: overgeneralised public text; the scope notes are
accurate. Proposed text: pair check "on the d=5 Stim memories, where no
shipped default check fails, rotating the partner index raised the simulated
p_L 1.8 to 4.9 times and once lowered the graphlike distance 5 → 4";
ineffective check "lowered the simulated p_L by 20 to 26 % on the five pairs
significant at p < 1e-3, while every shipped default check passed".

**E-12.** Attack: 1,400 sites → Result (fail, not silent): `inconclusive`
although the circuit has no REPEAT. → Verdict: the docstring names one of four
mode switches. Proposed fix: "above 200,000 flattened instructions or 4,096
probe lanes (one per Pauli term and occurrence)".

**E-13.** Attack: compare docstring protocol with `main` → Result (fail): one
pre-registered out-of-scope mutation is missing, without a note; the tally is
manual. → Verdict: protocol deviation; numbers reported are faithful to the
script output (0 mismatches). Proposed fix: either add
`dropped_tick_fuses_idle` (it needs the idle-noise helper of
`impact_battery`) and re-run, or state the omission and reason in the
docstring and summary; compute IU / BU in the script.

**E-14.** Attack: grep → Result (fail): first direct `numpy` import under
`emlint/circuits/` on registration. → Verdict: gate 8 is answered "none" but
`CONTRIBUTING.md` gate 8 asks for packages outside the standard library and
`stim`. Proposed fix: rely on `stim` only (the masks can be built with
`stim`'s flip setters, which also fixes E-01), or declare `numpy` in
`pyproject.toml` and say so in the gate table.

## Mutation table

Harness: scratch plugin replaces `experimental.noise_placement` in
`sys.modules` with the mutant before collection; sanity mutant (`_pass` →
`_fail`) killed. `-x`, full test file per mutant.

| ID | Mutant | Result | Survivor class |
|---|---|---|---|
| M01 | REPEAT reduced to 1 iteration (shared walk) | killed (only by the size-budget test) | real gap (E-05) |
| M02 | `M(0)` counted as a site | survived | near-equivalent: only `zero_rate_instructions` changes |
| M03 | identity channels are sites | killed | — |
| M04 | zero-rate test `any` → `all` | killed | — |
| M05 | `ELSE_CORRELATED_ERROR` split by groups | survived | equivalent (Stim 1.16 gives it one target group) |
| M06 | `DEPOLARIZE1` drops its Z term | survived | real gap (E-02) |
| M07 | `PAULI_CHANNEL_1` keeps zero-rate terms | survived | real gap (E-02) |
| M08 | unknown channel → no terms | survived | equivalent (no Stim 1.16 noise gate reaches it) |
| M09 | two-qubit term qubit order reversed | survived | real gap (E-02) |
| M10 | frame clearing: `R` only | killed | — |
| M11 | frame clearing removed | killed | — |
| M12 | stabilizer test inverted | killed | — |
| M13 | stabilizer test removed | killed | — |
| M14 | exact mode never used | killed | — |
| M15 | first/last: last pass injects "first" lanes | survived | real gap (E-04) |
| M16 | first/last: middle runs `count - 1` | survived | real gap (E-04) |
| M17 | flip bit order big-endian | killed | — |
| M18 | trailing: drop "no measurement ahead" | survived | real gap (E-03) |
| M19 | trailing: untouched qubit default "not reset" | killed | — |
| M20 | trailing: `MR` counts as pure reset | killed | — |
| M21 | trailing: any occurrence suffices | survived | real gap (E-03) |
| M22 | tagging self-check disabled | killed | — |
| M23 | fresh prefix disabled | survived | real gap (E-06) |
| M24 | non-exact moving site counted `unread` | survived | real gap (E-04) |
| M25 | DEM `repeat` blocks not walked for tags | survived | equivalent on Stim 1.16 output (every body tag also appears before the folded block; checked on rotated d=3 r=50) — not guaranteed |
| M26 | exact probe: first occurrence only | survived | real gap (E-07) |
| M27 | data cap removed | killed | — |
| M28 | pair: no layer break at `TICK` | killed | — |
| M29 | pair: product couples first two qubits only | killed | — |
| M30 | pair: zero-rate noise not skipped | killed | — |
| M31 | pair: order-sensitive match | killed | — |
| M32 | pair: dedupe by pair, not location | killed | — |
| M33 | pair: noise instructions couple | survived | real gap (E-08) |
| M34 | noisy measurement / heralded not short-cut | survived | equivalent (the fallback also returns `None`) |
| M35 | exact lane budget 0 | killed | — |
| M36 | first/last: middle iterations skipped | survived | real gap (E-04) |
| M37 | trailing: any qubit instead of every qubit | survived | real gap (E-03) |

Score: 19 killed of 37; of the 18 survivors 5 are equivalent or
near-equivalent (M02, M05, M08, M25, M34), 13 are real gaps; with M01 counted
as a semantic survivor, 14 real gaps.

## What held

- Artifact gates: tests, `ty`, `black` clean; docstring format conforms;
  no `notes/` paths, ledger IDs, PR numbers or dated session evidence in the
  module docstring, check docstrings, messages or hints.
- Status / severity contract: every return path carries `warning`; failures
  carry a hint, non-`None` `counter_example` and JSON-serialisable data capped
  at 1,000 with full counts (killed mutants M27, M30, M32).
- The tagging self-check, reset clearing, stabilizer test, exact-mode budget
  and pair layering are each pinned by at least one killing test.
- Claim 4 (pair reduction): 0 mismatches on 3,000 random circuits with
  `TICK` and two-qubit noise in nested REPEAT (EMPIRICAL).
- Benchmark: deterministic re-run equal to the committed JSON; summary equal
  to the JSON on all 54 rows; tally reproduced. Corpus numbers in the scope
  notes and ledger reproduced exactly.
- Every distinguishing input built for a survivor got the right answer from
  the unmutated code: the gaps are in the tests, not the verdicts.

## Registration: what remains for `CIRCUIT_CHECKS`

Move the two functions under `emlint/circuits/` (no upward imports: the
module imports only `emlint.circuits._common` and `emlint.report`); add two
`CircuitCheckSpec` entries after `logical_action` (`opt_in=True`,
`deterministic=True`, `CIRC012` / `CIRC013` follow the flat registry order);
update `tests/test_circuit_checks.py` (rule-ID count 11 → 13), add synthetic
bug corpus entries, `docs/checks.md` (table and the `CIRC001`–`CIRC011`
ranges at lines 568 and 837), root `CHANGELOG.md`; decide E-14 (`numpy`);
reuse `_ANNOTATIONS` from `_common` instead of the local `_NOT_OPERATIONS`
copy. `tests/test_check_docstrings.py` then covers both automatically (they
already pass its logic). Gate 1 (keep decision) is still the maintainer's.

## r1 dispositions re-verified

| r1 ID | Disposition | Re-verification here |
|---|---|---|
| A-01 = C-01 (MPP split, self-check) | accept | holds: M22 killed; Bacon–Shor corpus circuits pass |
| A-02 (stabilizer test) | accept | holds: M12, M13 killed; residual scope gap E-09 (measurement keeps the frame) |
| A-03 (`_error_tags` without unrolling) | accept | holds on cost (d=5 r=10^8 clean 0.05 s); M25 survives as equivalent on Stim output |
| A-04 / S-3 / S-4 (probe memory) | accept | **partly**: measurement-bit budget holds (d=5 r=10^6 absorbed → `inconclusive` 0.06 s), but mask memory and time are unbounded (E-01) |
| A-05 (fresh prefix) | accept | code holds; its test does not exercise it (E-06) |
| A-06 (identity channels) | accept | holds: M03 killed |
| A-07 (exact-mode limits) | accept | limits exist; public text names only one (E-12) |
| A-08, A-10, A-11 | accept | A-11 trailing rule correct on my inputs; under-tested (E-03) |
| A-12 / B-01 / C-09 (caps, reduction, location) | accept | caps hold (M27, M32 killed); reduction test weak (E-05), code holds by fuzz |
| B-02, B-06 | accept (document) | holds: documented, tested (M29 killed) |
| C-02 (benchmark quoted) | accept | partly: scope notes accurate; docstrings and changelog overstate (E-10, E-11) |
| C-03 (corpus correction) | accept | holds: 697 / 14 / 0 / 0 reproduced |
| C-06 (unclassified never fails on a guess) | accept | holds: `test_inconclusive_when_classification_is_out_of_budget`; the `exact = False` branch is untested (E-04) |
| C-08 (mutation re-run) | to do in r2 | done here: 19 / 37 killed, 13 real gaps |
| C-10 (no `notes/` in module docstring) | accept | holds |
| Oracle rows of r1 `ARTIFACT_AUDIT.md` (5,603 sites, critic A's 11,634, critic B's 13,000) | — | not re-run: scripts were not committed; the committed oracle reuses module code (E-02) |

Status of this lane: `blocking` (E-01).

Summary: 1 blocking (E-01), 13 non-blocking (E-02 to E-14); output
`notes/redteam/2026-12-17-noise-placement/2026-12-17-r2/LANE_E_AUDIT.md`.
