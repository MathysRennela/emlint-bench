# Lane D: correctness and boundary, run r2

- Critic: D (independent). Lanes: **correctness**, **boundary**.
- Target: `experimental/noise_placement.py` at commit `28ae50d`
  (`check_ineffective_noise`, `check_two_qubit_noise_pair_alignment`).
- Tools: Stim 1.16.0, Python 3.13, numpy, the repository virtual environment
  (`PYTHONPATH=. .venv/bin/python`). The source files stayed read-only.
- Scripts and raw outputs: `/tmp/claude-0/s/139079981371/scratchpad/redteam_D/`
  (session scratchpad, not durable). The file names are given below.
- Order: attacks were written from the code and docstrings first. The r1
  files were read only afterwards, to re-verify dispositions (section 4).

## Oracles built

- **Physical oracle** (`oracle.py`). For a site, a term P and an occurrence
  o, it builds the noise-free flattened circuit with the Pauli gate P put in
  place of occurrence o. The noise-free records of a stabilizer circuit with
  Pauli feedback are uniform over an affine space r0 + V. V is estimated as
  the span over GF(2) of 512 reference samples XOR sample 0. The term has a
  physical effect iff some sample with P lies outside r0 + V (8 samples
  tested). The oracle only uses Stim's compiled sampler. It does not use the
  check's frame probe, frame clearing or stabilizer test. Limits: V comes
  from sampling, so a term could be wrongly called "no effect" with
  probability about 2^-(512 - rank). It covers measurement records only, so
  the generators avoid `OBSERVABLE_INCLUDE` with Pauli targets.
- **Pair-check oracle** (`fuzz_pair.py`). It reimplements the layer rule on
  `circuit.flattened()`, with every noise instruction tagged by its source
  path, and compares the set of flagged (site, pair) with the check's set.
- **Random circuits.** Four qubits; Clifford gates of one and two qubits;
  `M`/`MX`/`MY`/`MR`/`MRX`/`MRY`, `R`/`RX`/`RY`, `MPP`, feedback
  `CX`/`CY`/`CZ rec[-1]`, `TICK`; `REPEAT` nested up to depth 2 with counts
  1 to 4; sites `X/Y/Z_ERROR`, `DEPOLARIZE1/2`, `PAULI_CHANNEL_1/2`, `E` and
  noisy `M`/`MX`. There are no detectors, so every site misses the DEM and
  goes through the trailing rule and the probe.

## 1. Findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| D-01 | claim 5; `experimental/noise_placement.py:444-445` (`TableauSimulator` with `probe.num_qubits`), `:377-389` and `:437` (dense masks per occurrence), gate `:493-499` | a tiny circuit with one large qubit index; many occurrences on many qubits | 3-line circuit: 20k qubits 500 MB, 40k qubits 1.9 GB, 60k qubits **segfault** under a 3.5 GB cap. 2,000 occurrences × 4,000 qubits: 50 s, quadratic in occurrences | fail: the exact-mode bounds ignore the number of qubits | **blocking** | `bigq.py`, `inject_cost.py` | single examples, scaling measured at 3 to 4 sizes |
| D-02 | claim 1 (completeness); `:325-349` (frames are cleared only at resets), `:457-461` (stabilizer test only on the term as injected); docstring `:653-657`, `:677-680` | Z error right before a measurement that has no reset after it; a term = stabilizer × term with no flip | `H 0; Z_ERROR 0; M 0; H 0; M 0` **passes** (unread). The same circuit with `R 0` after `M 0` **fails** (absorbed). Fuzz: 1,983 sites that have no physical effect were reported `unread`, against 1,468 reported `absorbed` | fail against physical absorption; the docstring definition is kept | non-blocking | `min1.py`, `fuzz1.py exact` | fuzz of 1,800 circuits + 2 minimal examples |
| D-03 | docstring `:481-486`, `:680-685` ("a false fail only for a term that moves a result from a middle iteration alone"); `:536-549` | nested `REPEAT` in first/last mode: injection only at (first, first) and (last, last) | the site has an effect only at (outer iteration 1, inner last iteration); first/last mode reports it **absorbed** (false fail); exact mode passes. Found again by fuzz (seed 2240) | fail: the docstring's bound on false fails is wrong for nested blocks | non-blocking | `nested_fl.py`, `fuzz1.py fl` | 1 constructed example + 1 hit in a fuzz of 1,800 circuits |
| D-04 | claim 5; `:536-549` (`walk` recurses into bodies even when `phases` is empty) | `REPEAT 2` nested d deep, 3 lines inside | probe time 2^d: d=14 0.7 s, d=18 11.8 s; d=30 projects to about 13 h. The 5,000,000-target guard stops only `_reduced_size`/`_trailing_tags`; Stim's DEM build takes 0.07 s | fail: unbounded time from a small input | non-blocking | `deep_prof.py` | measured at d=10/12/14/18 |
| D-05 | claim 5; pair check `:89-110`, `:936` (no exception guard) | `REPEAT 1` nested 1,200 deep | pair check **raises `RecursionError`**; `ineffective_noise` returns `inconclusive` (caught as `RuntimeError`) | fail: crash, not a status | non-blocking | `deep.py 1200 1` | single example |
| D-06 | claim 5; `:736` (Stim DEM build) | `REPEAT 1` nested d deep | Stim's `detector_error_model` time 4^(d/2): d=22 0.6 s, d=28 36 s; `ineffective_noise` hangs at d≥40 | upstream Stim cost passed through unguarded | note | inline commands, section 2 | measured |
| D-07 | claim 2 wording; `:585` (`_is_noise` includes `HERALDED_*`), `:642-645` | heralded channel with a reset or no measurement after it | `HERALDED_ERASE(0.1) 0; R 0; M 0` and `M 0; HERALDED_ERASE(0.1) 1` are counted "nothing observes later", although their own herald record changes | mislabel between two classes that both pass; never a false pass or false fail | note | inline command, section 2 | 3 examples |
| D-08 | `:564-604` (trailing is a syntactic rule) | noise, then a gate or a feedback gate, then a reset | `M 0; X_ERROR 1; CX rec[-1] 1; R 1; M 1` and `H 1; X_ERROR 1; H 1; R 1; M 1` **fail** (absorbed) | correct by the definition (no physical effect), but the same "discarded before a reset" pattern that `trailing` exempts | note | `spot.py` | 3 examples |

No blocking correctness finding: no false fail in exact mode, and no false
pass by the documented definition, over 1,800 random circuits (section 3).

## 2. Finding bodies

### D-01: the work limits ignore the qubit count (blocking)

Attack: exact mode runs a `stim.TableauSimulator` on `probe.num_qubits`
qubits (`:444-445`). A tableau costs O(n²) bits. None of the five gate
conditions (`:493-499`) depends on n. `QUBIT_COORDS` alone makes n large.

```
QUBIT_COORDS(0) 60000
X_ERROR(0.1) 0
M 0
```

Command: `PYTHONPATH=. .venv/bin/python <scratch>/bigq.py N`, run with
`ulimit -v 3500000` for N=40000 and N=60000.

Result (fail): n=5,000 67 MB; 10,000 154 MB; 20,000 500 MB; 40,000 1,888 MB;
60,000 **segmentation fault, exit 139** (the allocation fails inside Stim).
Without a cap, n=100,000 would need about 12 GB. Sparse or offset qubit
numbering (for example 1000·x + y) reaches such indices in a real circuit.

Second shape, inside the same limits: `_inject` builds three dense boolean
masks of size `num_qubits × batch` for **each** occurrence (`:383`). The cost
is O(occurrences × lanes × n). `QUBIT_COORDS(0) n` plus
`REPEAT k { X_ERROR(0.1) 0; M 0 }` (`inject_cost.py k n`) took 1.6 s for
k=500, n=2,000; 6.2 s for k=1,000, n=2,000; 50.5 s for k=2,000, n=4,000. At
the allowed maximum (4,096 lanes, n=50,000) each call allocates about 600 MB
and the total time is hours.

Verdict: claim 5 ("no unbounded memory or time") does not hold. A crash
replaces the `inconclusive` the contract asks for.

Proposed fix (not applied):

1. Add `num_qubits` to the exact gate, for example n² ≤ 2^31 bits for the
   tableau. Outside it, either skip the stabilizer test (and so classify
   `unclassified`, as first/last mode does) or return `inconclusive`.
2. Map the qubits the circuit actually uses onto dense indices.
3. Allocate the injection masks once and clear only the entries that were
   touched.
4. Add a regression test with `QUBIT_COORDS(0) 100000`.

### D-02: sites with no physical effect reported `unread` (non-blocking)

Attack: a term is called harmless only when (a) the term itself, as
injected, is a stabilizer, or (b) its deterministic frame flips no record.
Physically, a term has no effect iff its flip vector lies in the span V of
the noise-free record randomness. Two ways for the two to differ:

1. **Frames are not cleared after a measurement that does not reset.** With
   randomization disabled, `M` keeps the Z component of a frame (checked:
   `probe1.py`, `Z M → +Z`), although after `M` that component is a phase.
   A later basis change makes it flip a random record. Minimal pair
   (`min1.py`):
   - `H 0; Z_ERROR(0.1) 0; M 0; H 0; M 0`: **passed** (`unread`). The
     oracle says no effect.
   - `H 0; Z_ERROR(0.1) 0; M 0; R 0; H 0; M 0`: **failed** (`absorbed`).
   This is the module's target defect (a Z flip written before a Z
   measurement). It is missed whenever the measured qubit is reused without
   a reset and is not in a Z eigenstate at the measurement. An example is
   the first round of a Z-type ancilla in an X-memory experiment that
   measures with `M`.
2. **A term that is a stabilizer times a term that flips nothing.**
   `H 0 1; DEPOLARIZE2(0.1) 0 1; M 0 1`: term `XZ` = `X0` (a stabilizer of
   `|+>`) × `Z1` (absorbed by `M 1`). The physical effect is none, but the
   check says `unread`, so the circuit passes.

Fuzz (`fuzz1.py exact 300 0` and `fuzz1.py exact 1500 1000`, 1,800 circuits):

| class reported | oracle: effect | oracle: no effect |
|---|---|---|
| `absorbed` | 0 | 1,468 |
| `trailing` | 0 | 231 |
| `unread` | 3,404 | 1,983 |

Not every one of the 1,983 is a missed defect. Many are flips of a random
record that nothing reads, which the docstring knowingly counts as `unread`
(`:677-680`).

Verdict: the code matches its own definition. Measured against "changes
nothing at all" (`:653-657`), it is incomplete in a way the docstring does
not state for cases 1 and 2. It is towards passing and only a warning, so it
is non-blocking. It is also not silent: the pass message counts the `unread`
sites.

Proposed fix:

- After each non-resetting measurement in the probe, clear the frame
  component that the measurement makes a phase. In the flip simulator,
  `RX` after `M` keeps X and clears Z; `R` after `MX` keeps Z and clears X.
  For `MY` and `MPP` there is no single-gate equivalent.
- More general: test whether the flip vector lies in the span V (for
  example V from a frame run with stabilizer randomization, or from
  reference samples). Then compare V-membership with the physical oracle.
- At minimum, document cases 1 and 2 in "Unsupported behavior".

### D-03: nested REPEAT in first/last mode, false fail outside the stated bound (non-blocking)

Attack: in `walk`, an inner block run with `phases={"first"}` gets
`{"first"}` in its first iteration and `{}` in its last. So "first" lanes
inject only at (outer first, inner first), and "last" lanes only at
(outer last, inner last). Occurrence (outer first, inner last) is in no
middle iteration, yet it is never injected.

```
REPEAT 3 {
    M 0
    REPEAT 3 {
        R 0
        X_ERROR[s](0.1) 0
    }
}
R 0
M 1
```

Command: `PYTHONPATH=. .venv/bin/python <scratch>/nested_fl.py` (it sets
`_MAX_EXACT_INSTRUCTIONS = 0`).

Result (fail): the oracle finds an effect at occurrences 3 and 6, that is
(outer 1, inner 3) and (outer 2, inner 3). Exact mode passes (`unread`).
First/last mode **fails**: `X_ERROR(0.1) 0 at instruction 0 (REPEAT 3) >
instruction 1 (REPEAT 3) > instruction 1` is reported absorbed. Fuzz in
first/last mode (1,800 circuits, `fuzz1.py fl ...`): 2 false fails. Seed 153
is middle-only, as documented. Seed 2240 has nested effects at (outer 0,
inner 3) among others, which is outside the documented bound.

Verdict: the docstring's claim that a false fail happens only from a middle
iteration alone is wrong for nested blocks. Both modes still never pass a
probed site (first/last mode: 0 passes on probed sites; every pass had only
trailing sites).

Proposed fix: either use lanes keyed by a phase per nesting level (2^depth
lane groups per term, capped) or, in first/last mode, report a no-flip site
inside a nested `REPEAT` with count > 2 as `unclassified` instead of
absorbed. Fix the docstring in both places.

### D-04: exponential time in the first/last walk (non-blocking)

Circuit: `"REPEAT 2 {\n"*d + "CX 0 1\nDEPOLARIZE2(0.1) 0 1\nM 0\n" + "}\n"*d`.
Command: `PYTHONPATH=. .venv/bin/python <scratch>/deep_prof.py d 0`.

Result (fail): `_record_moving_tags` takes 0.7 s at d=14 and 11.8 s at d=18,
with `_trailing_tags` at 6.3 s. The total is 18.2 s for a 40-line input.
`walk` steps through every reduced iteration even after `phases` has become
empty (`:546`, `:549`), so the work is 2^d with no limit. At d=30 that is
about 13 h. Stim's DEM build for the same circuit takes 0.07 s.

Proposed fix: when `phases` is empty (or the body holds no tag that is still
injectable), run the block natively with
`sim.do(CircuitRepeatBlock(count, body.without_noise()))`. Also bound the
first/last walk by `_MAX_TARGETS`.

### D-05: the pair check raises `RecursionError` (non-blocking)

Command: `PYTHONPATH=. .venv/bin/python <scratch>/deep.py 1200 1`
(`REPEAT 1` nested 1,200 deep). The pair check raises `RecursionError:
maximum recursion depth exceeded` from `_reduced_walk`; `ineffective_noise`
returns `inconclusive`. Proposed fix: catch `RecursionError` and return
`inconclusive`, or walk the circuit with an explicit stack.

### D-06: Stim's DEM build is exponential on nested `REPEAT 1` (note)

`stim.Circuit("REPEAT 1 {\n"*d + "CX 0 1\nDEPOLARIZE2(0.1) 0 1\nM 0\n" +
"}\n"*d).detector_error_model()`: d=22 0.57 s, 24 2.27 s, 26 9.0 s,
28 36.2 s. `check_ineffective_noise` at d=40 did not finish in 100 s. This is
upstream behaviour, but the check calls it with no guard. Proposed fix:
flatten `REPEAT 1` blocks before building the DEM, or bound the nesting
depth. Report the cost upstream.

### D-07: a heralded channel counted as "nothing observes later" (note)

```
PYTHONPATH=. .venv/bin/python -c "import stim, experimental.noise_placement as n; print(n.check_ineffective_noise(stim.Circuit('HERALDED_ERASE(0.1) 0\nR 0\nM 0')).message)"
```

The message reports 1 site "that nothing observes later". Same for
`HERALDED_PAULI_CHANNEL_1(0.1,0,0,0) 0; M 1` and `M 0; HERALDED_ERASE(0.1) 1`.
The herald record itself changes, so the literal wording of claim 2 fails.
The verdict is unaffected: both classes pass. Proposed fix: exclude sites
that produce measurements from `inert_at` (`:585`), so that they fall into
the self-moving `unread` class.

### D-08: the trailing rule is syntactic (note)

`M 0; X_ERROR(0.1) 1; CX rec[-1] 1; R 1; M 1`, `H 1; X_ERROR(0.1) 1; H 1;
R 1; M 1` and `X_ERROR(0.1) 0; CX sweep[0] 0; R 0; M 0` all fail as
absorbed. The oracle confirms no effect, so this is right by the definition.
It is still the "idle noise before a reset" pattern that A-11 exempted,
separated from the reset by a gate. Leave as is, or document it. If it
should be exempt, define trailing as "the frame is cleared by a reset
before it reaches any measurement" (computable in the probe). Maintainer
decision.

## 3. Attacks that did NOT break the checks

- **Exact mode, false fail.** 0 of 1,468 `absorbed` reports had a physical
  effect (oracle), over 1,800 random circuits with feedback, `MR`/`MRX`/`MRY`,
  `MPP`, nested `REPEAT`, `E` and two-qubit channels. Evidence: fuzz plus
  the argument that a stabilizer term is a global phase and a frame with no
  flip leaves the record distribution unchanged (frame semantics with Pauli
  feedback; resets trace the qubit out).
- **Frame clearing.** `R` then `RX` clears X, Y and Z frames after every
  reset kind, including `RY`, which leaves a Z frame as Y (`probe1.py`).
  Clearing at a reset is physically right: a reset traces out the qubit. No
  counter-example with `MR`, `MRX`, `MRY`, feedback after `MR`, or sweep
  control.
- **Trailing rule.** 0 of 231 `trailing` sites had a physical effect. A
  two-qubit channel with one qubit reset and the other measured is not
  trailing (`trailing_2q_one_reset`). Feedback after the noise breaks
  trailing.
- **First/last mode never passes a probed site.** 0 of 1,800 circuits; the
  only passes had trailing sites only. A seeded `Z_ERROR` before every
  measurement on d=5, r=10^8 gives `inconclusive` in 0.04 s (probe-bit
  guard).
- **Tagging.** `MPP(0.1) X0*X1 Z2 !Y0*Z1`: the untagged copy equals the
  original. The `E`/`ELSE_CORRELATED_ERROR` chain is kept under different
  tags (DEM probabilities and detector rates identical, 200,000 shots).
  Stim keeps differently tagged errors with equal symptoms as separate DEM
  errors (`probe1.py`). `without_noise` replaces heralded channels by
  `MPAD`, so record indices do not shift. Existing `emlint-noise-site-*`
  tags cannot spoof sites. A fused flattened `REPEAT k { site }` collapses
  to one injection at the same time point, which is equivalent.
- **Pair-check REPEAT reduction.** 13,000 random circuits (`fuzz_pair.py
  3000 0`, `10000 100000`) had **0 mismatches** with the flattened-circuit
  oracle. They covered `TICK` at the start and end of a body, bodies
  without `TICK`, count 1 to 5, nesting to depth 3, `MPP` of weight 3,
  `MXX`/`MZZ`, feedback, zero-rate `DEPOLARIZE2` and `PAULI_CHANNEL_2`.
  Argument: the multiset of layer contents of k ≥ 2 iterations equals that
  of 2 iterations as a set.
- **Pair check at scale.** 1.2M-qubit `CX` plus a rotated `DEPOLARIZE2`:
  5.7 s, 628 MB, 600,000 misaligned counted, list capped. d=5, r=10^8: 0.0 s.
- **Exact mode at the instruction limit** (198,000 to 200,000 flattened
  instructions, 1,000 to 4,000 lanes, few qubits): 4.5 s, about 100 MB.

## 4. r1 dispositions re-verified

| r1 ID | Disposition | Re-verified | Evidence |
|---|---|---|---|
| A-01 = C-01 | product combiners, `_untagged` self-check | held | `MPP(0.1) X0*X1 Z2 !Y0*Z1` untagged copy equal; verdict, not `inconclusive` |
| A-02 | stabilizer test + cleared frames; no absorbed report on an effective site | held for soundness (0 / 1,468); completeness gap D-02 | `fuzz1.py exact` |
| A-03 = S-1 | DEM repeat blocks not unrolled | held | d=5, r=10^8: verdict in 0.03 s |
| A-04 = S-3 | probe memory budget, every Stim error made `inconclusive` | **partly not held**: the probe-bit budget holds, but the tableau and the masks are unbounded in the number of qubits (D-01, segfault) | `bigq.py`, `inject_cost.py` |
| A-05 | fresh tag prefix | held | `existing_prefix_tags` |
| A-06 = C-04 | identity channels are not sites | held | `I_ERROR`/`II_ERROR` only: `skipped` |
| A-07 = S-4 | exact limits, first/last above | held for the instruction and lane bounds; first/last bound wrong for nesting (D-03), time unbounded with deep nesting (D-04) | `nested_fl.py`, `deep_prof.py` |
| A-10 | heralded never absorbed | held (but labelled trailing, D-07) | inline command |
| A-11 | trailing covers no later measurement and next operation a pure reset | held: 0 effective sites labelled trailing | fuzz |
| A-12 / B-01 / C-09 | pair check: REPEAT reduced to two, sites by source location, target guard | held: 0 / 13,000 mismatches; guard works; crash at depth 1,200 (D-05) | `fuzz_pair.py`, `deep.py` |
| C-06 | unclassified never fails | held: first/last-mode no-flip sites fail, flip sites are `unclassified` (`inconclusive`) | `fuzz1.py fl` |

## 5. Capabilities lacked or not used

- No proof. The soundness of exact mode rests on the frame-semantics
  argument plus fuzz. The oracle's span V is estimated from samples, not
  computed symbolically.
- I had no oracle independent of the check's own frame code for the
  docstring definition, as opposed to physical absorption. So D-02 counts
  cannot separate "random flip read by nothing" (documented) from cases 1
  and 2 (undocumented).
- I did not test circuits with `OBSERVABLE_INCLUDE` Pauli targets,
  `SPP`/`SPP_DAG` sites, `MPAD(p)` beyond one example, or Stim < 1.15.
- I did not run the memory cases above 60,000 qubits or the d=30 hang to
  completion, to respect the shared-machine memory and time limits. Those
  figures are projections.
- Mutation testing and the benchmark are lane E's, not reviewed here.

Summary: 1 blocking (D-01), 4 non-blocking (D-02, D-03, D-04, D-05),
3 notes (D-06, D-07, D-08). Output:
`notes/redteam/2026-12-17-noise-placement/2026-12-17-r2/LANE_D_CORRECTNESS.md`.
