# Lane B — correctness and boundary: `two_qubit_noise_pair_alignment`

- Run: `2026-12-17-r1` (see `SPEC.md` in this directory), critic B.
- Lanes: correctness, boundary.
- Target: `experimental/noise_placement.py` at commit `ae53fe4`
  (`check_two_qubit_noise_pair_alignment`, `_qubit_pairs`,
  `_interacting_pairs`, `_is_qubit_like`; imports from
  `emlint/circuits/_common.py`). Reviewed source files were read-only.
- Tools: Stim 1.16.0, Python 3.13 from `.venv`, native pytest
  (`tests/experimental/test_noise_placement.py -k pair`: 11 passed). Scratch
  scripts are in `/tmp/claude-0/s/139079981371/scratchpad/redteam_B/`
  (`probe.py`, `edge.py`, `fuzz.py`, `wide.py`). They are not in the repository,
  so the `verification` column gives the minimal circuit inline.
- Unavailable capability: `stimcirq` / `cirq` are not installed, so B-03 is
  argued from how moment-based producers write noise, not run.

## Summary

There is no false pass or false fail against claim 4 as stated ("fails exactly
on positive-rate `DEPOLARIZE2` / `PAULI_CHANNEL_2` pairs that no non-noise
operation group of the same `TICK` layer covers"). The independent oracle
agrees with the check on 13,000 random circuits. The findings are one
non-blocking robustness defect (B-01) and several non-blocking points or notes
about scope and documentation.

## Findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| B-01 | claim 6, size limit; `experimental/noise_placement.py:452-454`, `:461-471`, `:520` | few instructions with very many targets | fail: a 3,000-instruction circuit takes 59 s and builds 10,000,000 `misaligned` dicts; the 1,000,000-instruction guard does not fire | accepted | non-blocking | `wide.py` | single example at 2 sizes (1 M and 10 M pairs, time is linear) |
| B-02 | claim 4, scope; `experimental/noise_placement.py:399-411`, scope note "Limits of the evidence" | permuted pair inside the support of a weight-4 `MPP` | pass (no flag): `MPP X0*X1*X2*X3` + `DEPOLARIZE2 0 2 1 3` is accepted | accepted (scope note incomplete) | non-blocking | `edge.py` | single example |
| B-03 | claim 4, false fail by design; docstring `:441-443`, scope open question 2 | noise in its own `TICK` layer after the gate (moment-based producers) | fail on every pair | documented; impact unmeasured | note | none | argument (stimcirq not available) plus single toy |
| B-04 | defect family, not claim 4; `:461-471` | noise pair duplicated onto one gate pair, other gate pair left noiseless | pass, and `two_qubit_noise_operand_symmetry` passes too | accepted as a family gap | note | `edge.py` | single example |
| B-05 | claim 5, counter-example; `:464-471`, `:487`, `:510-512` | tagged noise and noise inside `REPEAT` | tag dropped from the label; location only as flattened index and flattened layer | accepted | note | `probe.py`, `edge.py` | single example |
| B-06 | claim 4 scope; `:56`, docstring `:443-444` | `II_ERROR(p) 0 2` (two-qubit channel, Stim ≥ 1.15) | ignored silently, and not listed as excluded | accepted (documentation) | note | `probe.py` | single example |
| B-07 | claim 6, malformed input; `emlint/circuits/_common.py:24-28` | unparsable string `"NOT A GATE 0"` | `skipped` with message "unsupported input type: str" | accepted (misleading message, shared helper) | note | `edge.py` | single example |

### B-01 — the size guard counts instructions, not targets

Attack: the guard `_expansion_too_large` (`:452`) limits flattened
*instructions* to 1,000,000. The work in the main loop and in `close_layer`,
and the size of `counter_example_data["misaligned"]` (`:520`), grow with
flattened *targets*. One dict is stored per misaligned pair, with no cap.

```
REPEAT 1000 {
CX 0 1 2 3 ... 19998 19999          # 10,000 pairs
DEPOLARIZE2(0.01) 1 2 3 4 ... 19999 20000   # partner shifted by one
TICK
}
```

Result: **fail** (cost). There are 3,000 flattened instructions, so the guard
passes. The check runs for 59.3 s (36.2 s when every pair is aligned) and
returns `failed` with 10,000,000 entries in `counter_example_data`. With 100
repetitions it takes 5.1 s. During the 1,000-repetition run the sandbox's
out-of-memory killer ended a process. That may or may not have been this run,
so it is not attributed firmly. The answer is never wrong, so this is not a
silent wrong answer. But SPEC claim 6 ("documented size limits hold") does not
hold for wide instructions.

Verdict: accepted, non-blocking.

Fix (not applied): guard on the repeat-weighted target count, as well as or
instead of the instruction count. For example, sum `len(targets_copy())` times
the repeat count without flattening, and return `inconclusive` above a limit
such as 10,000,000. Store at most a bounded number of misaligned entries in
`counter_example_data`, for example `max(max_shown, 1000)`, and keep the full
count in a separate field.

Verify:
`PYTHONPATH=. .venv/bin/python /tmp/claude-0/s/139079981371/scratchpad/redteam_B/wide.py 100 10000`
(the script builds the circuit above with `reps` and `w` as arguments; use
small values, because 1000 × 10000 uses several GB).

### B-02 — Pauli products of high weight accept every pair in their support

Attack: `_interacting_pairs` (`:405-410`) adds all w(w−1)/2 pairs of a
weight-w `MPP` / `SPP` group.

```
MPP X0*X1*X2*X3
DEPOLARIZE2(0.01) 0 2 1 3
TICK
```

Result: **pass** (no flag). Any permutation of noise pairs inside the support
of one product passes. The docstring says "a Pauli product of any weight", so
this is the intended behaviour. But a weight-w product makes the check blind
inside its support, and the scope note's "Limits of the evidence" does not say
so. The limit applies to circuits that measure stabilisers with `MPP` and model
the noise with `DEPOLARIZE2`, which is the `bacon_shor` corpus case that drove
this design.

Verdict: accepted as a documentation gap, non-blocking. No pairing is
canonical for an `MPP`, so the check cannot do better without a profile.

Fix (not applied): add a line to the scope note and the docstring: "inside the
support of a Pauli product of weight > 2 every pair is accepted, so
permutations within it are not detected".

Verify: run the circuit above with
`check_two_qubit_noise_pair_alignment(stim.Circuit(...)).passed` and expect
`True`.

### B-03 — noise written one `TICK` layer after its gate

Attack: moment-based producers place gate noise in a separate moment. A cirq
`NoiseModel.noisy_moment` that returns `[moment, noise_moment]` does this, and
stimcirq writes a `TICK` between moments. The result is:

```
CX 0 1
TICK
DEPOLARIZE2(0.01) 0 1
TICK
```

Result: **fail** on every pair (toy run: flagged in layer 1). This is
flagged by design (docstring `:442-443`) and listed as open question 2 in the
scope note. How often it happens in real producer output was not measured.
stimcirq is not installed here, and the 711-circuit corpus result (0 fails)
suggests the corpus has no such producer.

Verdict: documented false fail, note. It bears on open question 2. If the
maintainer allows the adjacent layer, the cost is a weaker check: a permuted
pair could then match a gate one layer away.

Verify: run the circuit above and expect `passed=False`.

### B-04 — duplicated noise pair, other gate pair left noiseless

Attack:

```
CX 0 1 2 3
DEPOLARIZE2(0.01) 0 1 0 1
TICK
```

Result: **pass**. `two_qubit_noise_operand_symmetry` also passes: qubits 2
and 3 both carry no noise, so they are symmetric. This is not a violation of
claim 4, which only asks that every noise pair is covered. It is the converse
direction of the same index bug (`pairs[0]` reused). No opt-in check without a
contract catches it. `noise_model_intent` with a declared profile was not
run on it.

Verdict: accepted as a gap in the defect family, note.

Fix (not applied): record it in the scope note. Optionally add a converse
mode that flags a two-qubit gate pair with no two-qubit noise, but only in
layers where some other gate pair carries two-qubit noise. This keeps
noiseless circuits and noiseless layers quiet.

Verify: run the circuit above through both checks and expect both to give
`passed=True`.

### B-05 — counter-example location and tags

Attack: `DEPOLARIZE2[crosstalk](0.01) 0 2` next to `CX 0 1`, and a
misplaced pair inside `REPEAT 3 { CX 0 1 / TICK / DEPOLARIZE2(0.01) 0 1 }`.

Result: the label (`:487`) is `DEPOLARIZE2(0.01) 0 2`, so the tag is lost.
The location is "TICK layer 3 (flattened instruction 8)" (`:510-512`), which
the user cannot map back to the `REPEAT` body. `ineffective_noise` reports
an instruction path (`instruction 0 (REPEAT 3) > instruction 2`). The
counter-example is non-None and names the pair, so claim 5 holds in its
letter.

Verdict: accepted, note (interface; lane C may cover it too).

Fix (not applied): carry the original tag in the label and data. Report the
nested instruction path the same way `_tag_sites` does, by walking the
unflattened circuit with a layer counter that is multiplied over repeats.

### B-06 — `II_ERROR` is not checked and not listed

Attack: `II_ERROR(0.1) 0 2` (two-qubit, `is_noisy_gate`, Stim ≥ 1.15).
Result: ignored, as `_TWO_QUBIT_NOISE` (`:56`) shows. It is also excluded from
`layer_gates`, so it matches nothing. Stim gives it no Pauli effect, so the DEM
is unaffected. But a custom simulator can give a tagged `II_ERROR[...]`
a meaning, such as leakage. The docstring (`:443-444`) lists `E` /
`CORRELATED_ERROR` as unchecked but does not mention `II_ERROR`.

Verdict: accepted as documentation, note. Fix: name `II_ERROR` (and
`ELSE_CORRELATED_ERROR`) in the docstring's scope paragraph.

### B-07 — unparsable text input is reported as an unsupported type

Attack: `check_two_qubit_noise_pair_alignment("NOT A GATE 0")`.
Result: `skipped`, `counter_example='unsupported input type: str'`.
`_as_circuit` (`emlint/circuits/_common.py:24-28`) swallows the Stim parse
error. The status is honest (not a pass), but the message is wrong: `str` is
a supported type. The behaviour is shared by every circuit check.

Verdict: accepted, note, outside this check's own code. Fix: keep the parse
error and report "could not parse circuit text: ...".

## Attacks that did not break the check

Evidence is a single toy example per line unless marked otherwise. Scripts:
`probe.py`, `edge.py`.

- **Independent oracle fuzz (13,000 random circuits; EMPIRICAL, fuzz).**
  `fuzz.py` re-parses `str(circuit.flattened())` as text. It splits two-qubit
  gates into consecutive token pairs, skipping `rec` / `sweep` controls, and
  splits `MPP` / `SPP` / `SPP_DAG` products on `*`. It takes no data from
  `target_groups()`. Generator: 5 qubits; nested `REPEAT` (depth ≤ 2); random
  `TICK`s; every non-annotation gate in `stim.gate_data()`; inverted targets
  on measurements; `rec` / `sweep` controls; noisy measurements; `MPAD`; `E`;
  `HERALDED_*`; zero and positive rates; `PAULI_CHANNEL_2` with sparse
  entries; and aligned noise pairs (gate pair, either order, before or after
  the gate). Seeds 1 / 2 / 3 with 3,000 / 5,000 / 5,000 circuits, 0
  mismatches in status, and 0 mismatches in the exact set of
  `(layer, flat_index, pair)` of misaligned entries. Outcomes: 2,088 pass,
  6,416 fail, 4,496 skipped. Caveat: the oracle encodes the reviewer's own
  reading of the property. It is independent code, not an independent
  specification.
  Command: `cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python /tmp/claude-0/s/139079981371/scratchpad/redteam_B/fuzz.py 5000 2`.
- **False-pass vectors that are correctly rejected (the pair is flagged):**
  `MPAD 0 1` (singleton target groups); `OBSERVABLE_INCLUDE(0) X0 X1` and
  `QUBIT_COORDS` (excluded at `:490`); `CX rec[-1] 1` and `CX sweep[0] 1`
  against noise on `0 1`; `HERALDED_ERASE 0 1`, `E(0.1) X0 X1` and
  `II_ERROR 0 1` as would-be gates (noise is excluded); `MPP X0*X1 Z2*Z3`
  against `1 2` (product groups are kept apart); `MR 0 1`, `H 0 1`
  (single-qubit gates with many targets).
- **False-fail vectors that are correctly accepted:** `MXX(0.01) !0 1`,
  `MZZ !0 !1`, `MPP !X0*Z1` (inverted targets count as qubits), `SPP
  X0*X1*X2` against `0 2`, `II 0 1`, noise before the gate in the same layer,
  reversed pair order, and a `REPEAT` body with `TICK` at the end.
- **`REPEAT` seam:** `REPEAT 3 { CX 0 1 / TICK / DEPOLARIZE2 0 1 }` flags
  only the last iteration's pair. The first two match the next iteration's
  `CX` in the same flattened layer, which is correct under the layer
  definition.
- **Zero rates:** a `PAULI_CHANNEL_2` with all zeros, or with `-0.0`, is
  skipped. A single positive entry counts.
- **Malformed noise targets:** Stim rejects `DEPOLARIZE2` with `!`, `rec`,
  `sweep`, Pauli targets, an odd target count, `*`, or a duplicate pair. It
  does so both from text and through `stim.CircuitInstruction` from Python,
  so `_qubit_pairs` cannot drop a pair silently.
- **Status and severity:** empty circuit, `TICK` only, no two-qubit noise
  → `skipped`. Severity is `warning` on every path seen. `max_shown` of 0,
  −1, `True`, 1.5, `None` or `"3"` → `skipped` "invalid max_shown"; 10⁹
  works; `max_shown=2` truncates to "(and 28 more)". `None`, `int`, `bytes`
  and `DetectorErrorModel` inputs → `skipped`.
- **Size guard boundary:** `REPEAT 333333 { CX 0 1 / DEPOLARIZE2 0 1 / TICK }`
  (999,999 flattened instructions) → passed in 3.3 s.
  `REPEAT 333334` (1,000,002) → `inconclusive` in 0.00 s.

## Capabilities lacking

- `stimcirq` / `cirq` are not installed, so B-03 was not checked against real
  producer output.
- `noise_model_intent` with a full declared contract was not run on B-04.
- The memory ceiling for B-01 was not measured, to avoid another
  out-of-memory kill in the shared sandbox.

Summary: 0 blocking, 2 non-blocking (B-01, B-02), 5 notes (B-03 to B-07);
output `notes/redteam/2026-12-17-noise-placement/2026-12-17-r1/LANE_B_PAIR.md`.
