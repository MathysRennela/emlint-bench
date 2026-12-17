# Lane C audit — artifact, coverage, interface, evidence, scope

Run `2026-12-17-r1`, critic C. Target commit `ae53fe4`
(`experimental/noise_placement.py`: `check_ineffective_noise`,
`check_two_qubit_noise_pair_alignment`). Reviewed files were read-only; every
script lives under `/tmp/claude-0/s/139079981371/scratchpad/redteam_C/`
(written `$S` below). Every result here is a script result (EMPIRICAL), not a
proof.

## Header

- **Lanes:** artifact, coverage, interface, evidence, scope (both checks).
- **Tools:** Stim 1.16.0, Python 3.13 (`.venv`), native pytest, `ty`,
  `black`, PyMatching (from `$S/../pylib`), NumPy. Corpus: `emlint-bench`
  clone at `02a64fc` (untrusted; parsed only by `$S/corpus.py` and
  `$S/corpus2.py` run with `python -I`, the repo on `sys.path` explicitly).
- **Commands run and results:**

| Command | Result |
|---|---|
| `PYTHONPATH=. .venv/bin/python -m pytest -W error -q -p no:cacheprovider tests/experimental/test_noise_placement.py` | 29 passed |
| `.venv/bin/ty check experimental/noise_placement.py tests/experimental/test_noise_placement.py` | All checks passed |
| `.venv/bin/black --check experimental tests` | 257 files unchanged |
| `pytest -W error tests/test_dev_tree_documents.py tests/test_check_docstrings.py tests/test_architecture_boundaries.py tests/experimental` | 1225 passed, 55 skipped |
| `.venv/bin/python $S/mutate.py` (16 mutants of the module vs the test file) | 4 killed, **12 survived** (C-08) |
| `PYTHONPATH=. .venv/bin/python $S/probes.py` (noise kinds, inputs, pair cases, re-tagging invariant) | see C-01, C-04, C-09 |
| `PYTHONPATH=. .venv/bin/python $S/seeded.py` (seeded defects, d=3/5) | see C-02; pair claims held |
| `PYTHONPATH=.:$S/../pylib .venv/bin/python $S/ler.py`, `$S/ler48.py` (200,000 shots × 3 seeds, PyMatching) | see C-02; pair claims held |
| `.venv/bin/python -I $S/corpus.py <bench>` (711 circuits) | counts reproduce exactly; see C-03 |
| `.venv/bin/python -I $S/corpus2.py <bench>` | see C-03, C-12 |
| `PYTHONPATH=. .venv/bin/python $S/battery.py` (DEM battery + circuit checks on seeded circuits) | see C-13 |
| `PYTHONPATH=. .venv/bin/python $S/gens.py` (6 generator tasks × d∈{3,5} × rounds∈{1,2,d} × 15 noise subsets) | 510 circuits, 0 non-pass verdicts, 0 inconclusive, both checks |

## Findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| C-01 | Re-tagging preserves semantics (SPEC claim 3); `experimental/noise_placement.py:153-166` | split of `MPP(p)` into target groups | `MPP(p) X0*X1` re-emitted as `MPP(p) X0 X1` (combiners lost): measurement count changes, records shift; one false pass, wrong `inconclusive` on 2 corpus circuits | fail — accepted defect | blocking | `$S/probes.py` P5; inline repro below | native, reproduced |
| C-02 | Seeded wrong-basis evidence: `INEFFECTIVE_NOISE_SCOPE.md:47,49`, docstring `noise_placement.py:231-234`, `experimental/CHANGELOG.md:24-26` | re-run "all pre-measurement X_ERROR rewritten" at d=5, p=0.003 | full rewrite = 73 sites, p_L 0.0026–0.0028 vs 0.0032–0.0034 (≈ −20 %, ≥ 3σ per seed); the stated 48 sites / 0.00293 match an ancilla-only (`MR`) rewrite | fail — claim mislabelled | blocking (evidence mismatch) | `$S/seeded.py`, `$S/ler.py`, `$S/ler48.py` | native, 3 seeds |
| C-03 | "2 inconclusive (Bacon–Shor gauge detectors: Stim refuses the DEM)": `INEFFECTIVE_NOISE_SCOPE.md:51`, `FINDINGS_LEDGER.md:915-916` | build the real DEM of both circuits | Stim builds both real DEMs; the refusal is of the check's rewritten circuit (C-01) | fail — contradicted | blocking (evidence mismatch) | `$S/corpus.py`, inline repro (C-01) | native |
| C-04 | Site enumeration (SPEC claim 3); docstring `noise_placement.py:236-240`; `_is_noise_site` `:93-100` | positive-rate `I_ERROR` / `II_ERROR` | flagged `absorbed` (fails), also when tagged `I_ERROR[leak](0.1)`; shipped `emlint/circuits/noise.py:157` and `faults.py:574` treat them as no-effect by design | fail — false fail, undocumented | blocking (false fail) | `$S/probes.py` P4 | native |
| C-05 | `hint` `noise_placement.py:372-376` | does "a noisy measurement whose record no detector or observable uses" ever fail? | no: such a site is classified `unread` and passes (`R 0 / MR(0.1) 0 / M 0 / DETECTOR rec[-1]`) | fail — misleading hint | non-blocking | `$S/probes.py` P4 "MR(p) unread" | native |
| C-06 | fail message on the unclassified path, `noise_placement.py:357-360` | >1,000,000 flattened instructions with a trailing site | trailing `DEPOLARIZE1` fails under the text "change no … measurement statistics although their qubits are used later", which was not verified | fail — message overclaims | non-blocking | inline repro below | native |
| C-07 | `unread` definition, docstring `:248-251`, scope note `:40` | site whose flips land on records that detectors do read but cancel | `RX 0 1 / E(0.1) Z0 Z1 / MPP X0*X1 / DETECTOR rec[-1] / MX 0 1 / DETECTOR rec[-1] rec[-2]` passes as `unread` though both flipped records are read | fail — wording ≠ implementation | non-blocking | inline repro below | native |
| C-08 | Test file kills the module's behaviours | 16 textual mutants | 12 survive, incl. a mutant that turns the unclassified path into a silent pass | fail — coverage gap | non-blocking | `$S/mutate.py` | native |
| C-09 | Interface: pair-check counter-example | misaligned pair inside `REPEAT` | reported once per iteration with a flattened index, not the source path; `pairs` counts iterations | fail — inconsistent with `ineffective_noise` | non-blocking | `$S/probes.py` P9 "REPEAT with TICK" | native |
| C-10 | Public-facing text | grep for `notes/` paths | module docstring `noise_placement.py:18,20-21` cites `notes/` paths; acceptable while `experimental/` is not synced (`release.sh:212-286`), must go on promotion | note | note | grep | native |
| C-11 | Registration readiness | list what registering in `CIRCUIT_CHECKS` needs; run generic-test probes | generic skip/severity/rule-ID probes would pass; several gates not met yet | note | note | `$S/probes.py` P6/P7 | native |
| C-12 | E-025 text, `FINDINGS_LEDGER.md:600` | list the 30 flagged sites | 15 at top-level instruction 441, 15 at instruction 529 (REPEAT 2) > instruction 4; qubits 78–81, 89–92, 100–106 | fail — imprecise | note | `$S/corpus2.py` | native; sampling claim not re-run |
| C-13 | "Default battery on the seeded circuit … only the arity warning", `INEFFECTIVE_NOISE_SCOPE.md:48`; cost lines `:54`, `TWO_QUBIT…_SCOPE.md:50` | run the DEM battery and every circuit check except `noise_model_intent` / `logical_action` | substance holds (nothing separates seeded from correct); residual finding is `duplicates` (info) on a decomposed DEM, not arity; pair max cost 0.22 s vs 0.16 s stated | note — DEM construction unstated | note | `$S/battery.py`, `$S/corpus.py` | native |

## Finding bodies

### C-01 — `MPP(p)` loses its Pauli-product combiners when tagged (blocking)

**Attack.** `_tag_sites` re-emits each target group of a noisy measurement as
its own instruction: `stim.CircuitInstruction(item.name, group, args, tag=tag)`
with `group = list(g) for g in item.target_groups()`
(`experimental/noise_placement.py:155-166`). For `MPP`, `target_groups()`
returns `[X0, X1]` without the combiner, so `MPP(0.1) X0*X1` becomes
`MPP(0.1) X0 X1`: two single-qubit measurements.

**Result (fail).**

```
RX 0 1 2 / MPP(0.1) X0*X1 X1*X2 / MX 0 1 2  ->  tagged: MPP[...-0](0.1) X0 X1 / MPP[...-1](0.1) X1 X2
num_measurements: original 5, tagged 7
```

- False pass: `RX 0 1 / E(0.1) Z0 Z1 / MPP(0.01) X0*X1 / DETECTOR rec[-1] / R 0 1 / X_ERROR(0.1) 0 1 / M 0 1 / DETECTOR rec[-1] / DETECTOR rec[-2]`
  **passes**. The same circuit with a noiseless `MPP X0*X1` correctly
  **fails** on `E(0.1) Z0 Z1 at instruction 1`. Adding a measurement-flip rate
  to the `MPP` switches the verdict.
- Wrong `inconclusive`: `R 0 1 / H 0 / CX 0 1 / MPP(0.01) X0*X1 / DETECTOR rec[-1]`
  has the real DEM `error(0.01) D0`, but the check reports "Stim could not
  build the DEM: … non-deterministic detectors" (the split `X1` alone is
  random). The same happens on both corpus circuits
  `issue146/bacon_shor_d3_{x,z}.stim`, the only corpus files with a noisy
  `MPP` (`$S/corpus2.py`).
- The DEM-equality invariant (tagged circuit without tags vs original) holds
  on the generated surface, color and repetition circuits and on an `E` /
  `ELSE` chain, so the defect is specific to products (`MPP`). `MXX` / `MZZ`
  are unaffected (pair targets need no combiner).

**Verdict.** Accepted defect: a false pass and a wrong status. No test covers
`MPP(p)`.

**Reproduce.** `cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python $S/probes.py` (P5), plus the inline circuits above via `check_ineffective_noise(stim.Circuit(text))`.

**Proposed fix.** Rebuild each `MPP` group with `stim.target_combiner()`
between its Pauli targets before re-emitting. Add an invariant test over every
noise kind (`M(p)`, `MPP(p)` with products, `MPAD(p)`, `MXX(p)`, heralded
channels, `E`/`ELSE`): the tagged circuit has the same `num_measurements` and,
with tags removed, the same DEM as the input. Then re-run the corpus (C-03).

### C-02 — the d=5 wrong-basis evidence does not match "all pre-measurement X_ERROR" (blocking, evidence)

**Attack.** Re-create the seeded defect as stated: d=5 rotated surface-code
Z memory, p=0.003 on all four generator parameters, rounds = 5 (not stated;
the only value that reproduces 1953 mechanisms), every pre-measurement
`X_ERROR` rewritten as `Z_ERROR` with the test's own regex.

**Result (fail).**

| Rewrite | Sites flagged | p_L, seeds 1/2/3 (200,000 shots, PyMatching) |
|---|---|---|
| none (correct) | — | 0.00344 / 0.00320 / 0.00334 (σ ≈ 0.00013) |
| all pre-measurement `X_ERROR` (the stated defect; same regex as the d=3 test) | **73** (24 + 24 ancilla, 25 data) | 0.00275 / 0.00271 / 0.00262 |
| only the `X_ERROR` before `MR` (ancillas) | **48** | 0.00304 / 0.00293 / 0.00294 |

The stated "48 sites" and "0.00293" are the ancilla-only rewrite (seed 2
reproduces 0.00293 exactly). The full rewrite moves p_L by about −20 %, three
or more standard errors per seed, so "a simulation cannot tell the two apart at
that budget" (docstring `:233-234`) does not hold for the defect as described.
The scope note also pairs "48 of 48 at d=5" (ancilla-only) with "25 of 25 at
d=3 (test)" (full rewrite, data included): two different defects. The DEM
size (1953, distance 5, unchanged) reproduces for both.

**Verdict.** Claim mislabelled. The numbers are real but belong to a narrower
defect than the text names.

**Reproduce.** `PYTHONPATH=. .venv/bin/python $S/seeded.py`;
`PYTHONPATH=.:$S/../pylib .venv/bin/python $S/ler.py` and `$S/ler48.py`.

**Proposed fix.** Either say "every `X_ERROR` before an ancilla `MR`
(48 sites)" in the scope note, the docstring and the changelog, or switch to
the full rewrite and quote 73 sites and about −20 %. State rounds = 5 and the
seed count. Drop or qualify "cannot tell the two apart".

### C-03 — Bacon–Shor inconclusives are caused by the check, not by gauge detectors (blocking, evidence)

**Attack.** Build the real DEM of both `issue146/bacon_shor_d3_*` circuits
with the check's own options (`approximate_disjoint_errors=True`,
`decompose_errors=False`).

**Result (fail).** Both real DEMs build. The check is `inconclusive` only
because its tagged copy splits `MPP(p) X0*X6`, which makes detectors random
(C-01). The corpus counts otherwise reproduce exactly: `ineffective_noise`
694 pass / 14 skipped / 2 inconclusive / 1 fail; pair alignment 652 pass /
59 skipped / 0 fail.

**Verdict.** The stated cause is contradicted. The two circuits have no
verdict yet.

**Reproduce.** `.venv/bin/python -I $S/corpus.py <bench>` and the Bacon–Shor
loop in the C-01 session (`stim.Circuit(text).detector_error_model(...)`
succeeds).

**Proposed fix.** After C-01, re-run the corpus. Replace the parenthetical in
the scope note, the ledger section and the changelog with the new outcome.

### C-04 — `I_ERROR` / `II_ERROR` with a positive rate fail as absorbed (blocking, false fail)

**Attack.** Feed each Stim noise kind as a single site (`$S/probes.py` P4).

**Result (fail).** `R 0 / I_ERROR(0.1) 0 / X_ERROR(0.1) 0 / M 0 / DETECTOR rec[-1]`
fails on `I_ERROR(0.1) 0`. The same happens for `II_ERROR(0.1) 0 1` and for the
tag-carrying form `I_ERROR[leak](0.1) 0`. Stim defines these channels as the
identity: they never act, and are used to carry tags for custom noise. The
shipped circuit checks already treat them as having no effect
(`emlint/circuits/noise.py:157` `_noise_has_effect`, `faults.py:574`). The
docstring's site list (`:236-240`) does not mention them. None in the corpus.

**Verdict.** A false fail by the SPEC's definition (the site is not a
placement defect) and a site kind left undocumented (SPEC claim 3).

**Reproduce.** `PYTHONPATH=. .venv/bin/python $S/probes.py` (P4 rows
`I_ERROR*`, `II_ERROR*`).

**Proposed fix.** In `_is_noise_site` or `_tag_sites`, treat `I_ERROR` /
`II_ERROR` like zero-rate channels: skip them and count them separately
(`identity_instructions`). Document this in the docstring, and add a test.

### C-05 — the hint names a cause that cannot fail (non-blocking)

**Attack.** Does the hint's "a noisy measurement whose record no detector or
observable uses" ever produce a failure?

**Result (fail).** No. A noisy measurement's flip moves its own raw record, so
the probe always classifies it `unread`, which passes (`R 0 / MR(0.1) 0 / M 0 / DETECTOR rec[-1]` → passed). It can fail only on the unclassified path.

**Verdict.** The hint is misleading.

**Reproduce.** `$S/probes.py` P4 row "MR(p) unread".

**Proposed fix.** Drop the clause, or move it to a separate hint shown only
when `classified` is false.

### C-06 — the unclassified-path message asserts what it did not check (non-blocking)

**Attack.** `R 0 1 / REPEAT 300000 { Z_ERROR(0.01) 0 / X_ERROR(0.01) 0 / MR 0 / DETECTOR rec[-1] } / X_ERROR(0.1) 1 / M 1 / DETECTOR rec[-1] / DEPOLARIZE1(0.1) 1`
(1.2 M flattened instructions).

**Result (fail).** `verdict`, `classified: False`, 2 of 4 sites listed,
including the trailing `DEPOLARIZE1(0.1) 1 at instruction 5`, under the
headline "they change no detector, no observable and no measurement statistics
although their qubits are used later". The parenthetical says classification
was skipped. The headline still states as fact two properties nobody checked.
The behaviour (fail, not pass) matches the docstring, and it is not silent.

**Verdict.** The wording overclaims. The behaviour is acceptable.

**Reproduce.** Inline in the session: `check_ineffective_noise(stim.Circuit(text))` (0.9 s).

**Proposed fix.** When `classified` is false, say "change no detector and no
observable; whether they act after the qubits' last use or only on unread
records was not checked".

### C-07 — `unread` is wider than its definition (non-blocking)

**Attack.** A weight-2 error whose two record flips cancel in every detector
that reads them.

**Result (fail).** `RX 0 1 / E(0.1) Z0 Z1 / MPP X0*X1 / DETECTOR rec[-1] / MX 0 1 / DETECTOR rec[-1] rec[-2]`:
the DEM has no error, yet the check passes and counts the site as
"only flip[s] measurement results no detector or observable reads". Both
flipped `MX` records are read by `D1`. The implementation
(`_record_moving_tags`, `:201-223`) accepts any site that flips any raw
record. The joint distribution of raw records does change, so "absorbed" is
correctly not claimed. The text of the `unread` class is what is wrong.

**Verdict.** Wording and implementation disagree. Whether such sites should
fail is a lane-A/maintainer question.

**Reproduce.** Inline in the session (the "noiseless MPP (control)" circuit
of the first C-01 probe).

**Proposed fix.** Reword to "flips at least one raw measurement result but no
detector or observable (no record, or flips that cancel in every detector)",
in the docstring, the message and the scope note. Optionally list these sites
in `counter_example_data` on a pass.

### C-08 — 12 of 16 mutants survive the test file (non-blocking, coverage)

**Attack.** `$S/mutate.py` copies the module to `$S/mut/<name>/`, applies one
textual change, and runs the repo test file against the copy.

**Result (fail).** Killed: Pauli targets not counted as uses, noisy
measurements not sites, `max_shown` ignored (ineffective), layer gates not
reset. **Survived:**

| Mutant | Behaviour left untested |
|---|---|
| `unclassified_counts_as_trailing` | size-limit path turned into a **silent pass**; no test reaches the >1 M or probe-refused path, and `classified: False` is never asserted |
| `probe_none_counts_unread` | same, for the probe-refused branch |
| `ineff_no_size_guard_trailing` | the size guard of `_trailing_sites` |
| `trailing_any_occurrence` | `REPEAT` rule "trailing only when every occurrence is" (behaviour is correct today: `$S/probes.py` P1) |
| `unsplit_empty` | `E` / `ELSE` with several targets kept whole |
| `skip_stim_check` | Stim < 1.15 `skipped` path (works under monkeypatch, `$S/probes.py` P7) |
| `pc2_not_checked` | `PAULI_CHANNEL_2` in the pair check (works today: P9) |
| `products_weight2_only` | Pauli products of weight > 2 (`MPP X0*X1*X2*X3`, works today) |
| `pair_repeat_not_flattened` | pair check inside `REPEAT` (seeded test asserts only `misaligned == pairs > 0`) |
| `heralded_not_noise_in_pair_gates` | noise instructions (`E X0 X1`, heralded) must not count as gates |
| `pair_max_shown_ignored` | pair-check truncation |
| `zero_rate_count_off` | `zero_rate_instructions` counter |

Also untested, though correct in probes: `max_shown` validation, `str` and
`CircuitContext` inputs, an unparsable string, a DEM input, the empty circuit,
nested-`REPEAT` locations, heralded channels, `M(p)` / `MX(p)` / `MPP(p)` /
`MPAD(p)` / `MXX(p)` sites, feedback and sweep controls in the pair check,
`I_ERROR` (C-04), and the re-tagging invariant (C-01).

**Verdict.** Accepted coverage gap. The unclassified-path mutant is the most
serious: an incompleteness path that could turn silent with no test noticing.

**Reproduce.** `/home/user/emlint-dev/.venv/bin/python $S/mutate.py`.

**Proposed fix.** Add one regression test per surviving mutant. For the
unclassified path, use a cheap >1 M `REPEAT` circuit (0.9 s, C-06) asserting
`classified is False` and that the trailing site is listed, or monkeypatch
`_expansion_too_large`. Add the re-tagging invariant test from C-01.

### C-09 — pair-check counter-examples are per flattened iteration (non-blocking, interface)

**Attack.** A misaligned `DEPOLARIZE2 0 2` in a `REPEAT 3` body.

**Result (fail).** Three entries, each "in TICK layer k (flattened instruction
n)", and `pairs` = 6 for 2 source pairs. `ineffective_noise` reports one site
per source instruction with a `REPEAT` path ("instruction 1 (REPEAT 3) >
instruction 0"). On a permuted d=5 memory, 400 entries come from 80 distinct
source pairs. Readable, but inconsistent between two checks in one module,
and a large `REPEAT` floods the report.

**Verdict.** Interface inconsistency.

**Reproduce.** `$S/probes.py` P9 row "REPEAT with TICK".

**Proposed fix.** Walk the unflattened circuit with the same location path as
`_tag_sites`. Deduplicate by (source location, pair) and report the iteration
count, or at least add the source path next to `flat_index`.

### C-10 — `notes/` paths in the module docstring (note)

`experimental/noise_placement.py:18` (`notes/design/CIRCUIT_OPT_IN_GATES_20261204.md`)
and `:20-21` (the two scope notes) cite dev-only paths. `experimental/` is
never synced (`release.sh:212`, `:262-286`), and other experimental modules
do the same, so this is harmless today. Shipped `emlint/circuits/*.py` contain
no `notes/` path (grep), so these lines must go on promotion. The check
docstrings and the messages themselves are clean (no ledger IDs, no PR
numbers).

### C-11 — what registration in `CIRCUIT_CHECKS` would require (note)

- Spec entries with new rule IDs (`CIRC012`, `CIRC013`) in
  `emlint/circuits/registry.py`, `opt_in=True`, `deterministic=False`. Update
  `tests/test_circuit_checks.py:471` (`len(CIRCUIT_RULE_IDS) == 11`).
- `tests/test_circuit_opt_in_gates.py:206-215`: each opt-in check must be
  enabled by exactly one profile (`emlint/profiles.py`).
- `tests/test_synthetic_bug_corpus.py`: one `_CIRCUIT_BUGS` entry each, with a
  `verdict` failure (`test_every_registered_check_has_a_synthetic_bug`).
- `docs/checks.md` entries. Move the code into `emlint/circuits/` (its
  imports already come from `emlint.circuits._common`), and remove the
  `notes/` paths (C-10).
- CONTRIBUTING gate 1 is not met: both scope notes say "No keep / promote /
  register decision has been asked yet". Gate 6 needs a corpus re-run after
  C-01.
- Generic registry tests would pass as the code stands (probed): non-circuit
  input, unparsable string and `max_shown=0` give `skipped` at `warning`; the
  noise-free probe `M 0 / M 0 / DETECTOR rec[-1] rec[-2]` gives `skipped`.
  Docstrings pass the `tests/test_check_docstrings.py` rules (summary line,
  blank line, sections in order).

### C-12 — E-025 location text (note)

The ledger (`FINDINGS_LEDGER.md:600`) says the 30 sites are "on qubits 78–81
and others at top-level instruction 441". In fact 15 sit at instruction 441
and 15 at `instruction 529 (REPEAT 2) > instruction 4`, on qubits 78–81,
89–92 and 100–106, all `DEPOLARIZE1(0.001)`, out of 4,414 sites (that total
reproduces). The sampling claim (means 0.50–0.51, correlation −0.03) was not
re-run. **Fix:** name both locations.

### C-13 — default-battery wording and cost (note)

On the decomposed DEM of the correct, the 73-site, the 48-site and the
permuted circuits, the only DEM finding is `duplicates` (info), identical on
all four. Every registered circuit check except `noise_model_intent` (needs a
contract) and `logical_action` (needs a declared action) passes on all four.
The substance of `INEFFECTIVE_NOISE_SCOPE.md:48` and
`TWO_QUBIT_NOISE_PAIR_ALIGNMENT_SCOPE.md:45` holds. The "arity warning" named
there presumably comes from an undecomposed DEM, which the note does not
state. Cost on this machine: `ineffective_noise` median 0.11 s, max 2.1 s
(within the claim); pair check median 0.006 s, max **0.22 s** vs 0.16 s stated
(machine noise, wording only). `noise_model_intent` with a full contract was
not re-run. **Fix:** state how the DEM was built and give cost as "about".

## Checked and held

- Artifact: 29 tests pass under `-W error`. `ty` and `black` are clean. The
  changelog's "29 tests" is correct. Neighbouring document, docstring,
  boundary and experimental suites pass (1225 passed).
- Status semantics on every probed path: `skipped` (no noise, zero-rate only,
  non-circuit, unparsable string, DEM input, invalid `max_shown` of 0, −1,
  `True`, 1.5, `"3"`, Stim < 1.15 under monkeypatch, empty circuit);
  `inconclusive` (non-deterministic detector; pair check above 1 M);
  `verdict`. Severity is `warning` on every path. Every failing verdict has a
  non-`None` `counter_example` and `counter_example_data` naming the
  instruction and its location. Truncation works ("(and 13 more)").
- `str` and `CircuitContext`-like inputs give the same result as the circuit.
- Nested `REPEAT` locations ("instruction 1 (REPEAT 2) > instruction 0 (REPEAT 3) > instruction 0").
  The every-occurrence trailing rule holds: a site trailing in the last
  iteration but absorbed in earlier ones fails.
- `E` / `ELSE_CORRELATED_ERROR` chains stay whole. The tagged circuit's DEM
  equals the original's on an `E`/`ELSE` chain and on generated circuits.
- Noise kinds: `X/Y/Z_ERROR`, `DEPOLARIZE1/2`, `PAULI_CHANNEL_1/2`
  (`Z`-only and `ZZ`-only correctly fail), `HERALDED_ERASE`,
  `HERALDED_PAULI_CHANNEL_1`, `M(p)`, `MX(p)`, `MR(p)`, `MXX(p)`, `MZZ(p)`,
  `MPAD(p)` and `MPP(p)` without later records all behave as documented,
  except C-01 and C-04.
- Pair check: `PAULI_CHANNEL_2` misalignment flagged; `SWAP`, `ISWAP`, `CZ`,
  `SPP` and weight-4 `MPP` products accepted; feedback (`CX rec[-1] 1`) and
  sweep (`CX sweep[0] 1`) controls match nothing (as documented); tags
  ignored; `E` crosstalk not checked (as documented); a circuit without
  `TICK` matches globally (documented weakness).
- Generator sweep: 510 Stim-generated circuits, 0 failures and 0
  inconclusive for either check. This supports and extends the "Stim
  generators" rows of both scope notes.
- Pair evidence reproduces: 400 of 400 pairs at d=5; DEM 1953 → 3505;
  p_L 0.01166 / 0.01141 / 0.01131 vs 0.00344 / 0.00320 / 0.00334 (3.4–3.6×);
  correct samples decoded with the permuted DEM 0.00343 vs 0.00344 (seed 1,
  exact).
- Arithmetic of "−8 %, ~1.5σ" is right for the 48-site numbers (C-02 concerns
  what was rewritten, not the arithmetic).
- Corpus counts for both checks reproduce exactly. E-025's count of 30 sites
  out of 4,414 reproduces.
- Every evidence row in both scope notes, the changelog and the ledger section
  is labelled EMPIRICAL. Nothing is labelled PROVEN.

## Summary

4 blocking (C-01 false pass from the `MPP(p)` split; C-02 and C-03 evidence
mismatches; C-04 false fail on `I_ERROR` / `II_ERROR`), 5 non-blocking
(C-05 – C-09), 4 notes (C-10 – C-13).
