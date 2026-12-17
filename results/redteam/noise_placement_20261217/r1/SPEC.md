# SPEC — noise-placement circuit checks, red-team run r1

Date: 2026-12-17
Run id: `2026-12-17-r1`
Review root: `notes/redteam/2026-12-17-noise-placement/`
Target commit: `ae53fe4` on `claude/gracious-ptolemy-v5gn9j` (draft PR #481).
Environment: Stim 1.16.0, Python 3.13, native pytest available.

## Target files (read-only during attack collection)

- `experimental/noise_placement.py` — `check_ineffective_noise`,
  `check_two_qubit_noise_pair_alignment` and helpers.
- `tests/experimental/test_noise_placement.py`
- `notes/design/checks/INEFFECTIVE_NOISE_SCOPE.md`,
  `notes/design/checks/TWO_QUBIT_NOISE_PAIR_ALIGNMENT_SCOPE.md`
- `experimental/CHANGELOG.md` (the noise_placement entry),
  `notes/audits/FINDINGS_LEDGER.md` (E-025 and the 2026-12-16 run section)
- Shared helpers they import: `emlint/circuits/_common.py`.

## Claims under attack (verify, do not trust)

1. `ineffective_noise` fails exactly on positive-rate noise sites that are
   *absorbed* (change no measurement statistics) and whose qubits are used
   later; it never fails on a site that has an effect on a detector or
   observable (false fail) and never passes a circuit with such an absorbed
   site (false pass), within its documented scope.
2. The `trailing` and `unread` classes are computed correctly, including in
   and across `REPEAT` blocks (nested too), and only ever remove sites from
   the failure list when they really are trailing / unread.
3. Noise site enumeration is complete: every noise channel kind Stim supports
   (single/two-qubit Pauli, depolarizing, `PAULI_CHANNEL_*`, `E` /
   `ELSE_CORRELATED_ERROR`, heralded channels, noisy measurements `M(p)`,
   `MPP(p)`, `MPAD(p)`, `MXX(p)` etc.) is either a site or documented as not one.
   Re-tagging must not change the circuit's semantics (e.g. `ELSE` chains,
   measurement record order).
4. `two_qubit_noise_pair_alignment` fails exactly on positive-rate
   `DEPOLARIZE2` / `PAULI_CHANNEL_2` pairs that no non-noise operation group
   of the same `TICK` layer covers; never fails on an aligned pair.
5. Status semantics: `skipped` / `inconclusive` / `verdict` are used as the
   docstrings say; severity is `warning` on every path; failing verdicts
   carry non-None `counter_example` and `counter_example_data` naming the
   offending instruction and location.
6. Robustness: no crash or silent wrong answer on malformed, huge, deeply
   nested, feedback (`rec`), sweep-bit, tagged, gauge-detector, or empty
   circuits; documented size limits hold.
7. Evidence claims in the scope notes, changelog and ledger are supported by
   reproducible runs at the stated scope, labelled EMPIRICAL, and not
   generalised beyond it.

## Acceptance criteria

`converged` requires every lane below to have run with native tooling, no
unresolved blocking finding (false pass, false fail, crash, evidence
mismatch), and fresh verification after adjudication.

## Lanes and assignment

| Critic | Lanes | Output file |
|---|---|---|
| A | correctness, boundary — `ineffective_noise` | `LANE_A_INEFFECTIVE.md` |
| B | correctness, boundary — `two_qubit_noise_pair_alignment` | `LANE_B_PAIR.md` |
| C | artifact, coverage, interface, evidence, scope — both | `LANE_C_AUDIT.md` |

Critics see this spec and the target files only, not each other's output.
The author's own stress tests (oracle comparison, scaling) and metrics
benchmark run in parallel and are recorded separately in `ARTIFACT_AUDIT.md`.

## Exclusions and budget

- Not in scope: registered production checks other than as comparison.
- Scratch scripts go under the session scratchpad, never inside the repo.
- Budget: each critic about 1–2 hours of tool time.
