# SPEC — noise-placement circuit checks, red-team run r2 (verification)

Date: 2026-12-17
Run id: `2026-12-17-r2`
Review root: `notes/redteam/2026-12-17-noise-placement/`
Target commit: `28ae50d` on `claude/gracious-ptolemy-v5gn9j` (draft PR #481).
Environment: Stim 1.16.0, Python 3.13, native pytest available.

Fresh verification of the code changed after run r1. The r1 lane reports and
adjudication are prior claims, not truth; critics may read them only to
re-verify the dispositions, after forming their own attacks.

## Target files (read-only during attack collection)

- `experimental/noise_placement.py`
- `tests/experimental/test_noise_placement.py`
- `notes/design/checks/INEFFECTIVE_NOISE_SCOPE.md`,
  `notes/design/checks/TWO_QUBIT_NOISE_PAIR_ALIGNMENT_SCOPE.md`
- `benchmarks/noise_placement_impact.py`,
  `benchmarks/NOISE_PLACEMENT_IMPACT_20261217.md`

## Claims under attack

1. `ineffective_noise` fails exactly on *absorbed* sites as its docstring
   defines them (every Pauli term at every occurrence is a stabilizer of the
   noise-free state or flips no record in a noise-free frame cleared at
   resets; not in the DEM; not trailing), never on a site with a physical
   effect, and never passes a circuit holding one (within the documented
   exact mode); the first/last mode above the size limit can only err
   towards failing or `inconclusive`.
2. The `trailing` rule (no later measurement, or next operation on every
   qubit a pure reset or none) never hides a site that could affect a
   measurement.
3. Tagging never changes circuit semantics; the self-check catches it if it
   would.
4. The pair check's REPEAT reduction to two iterations gives the same
   flagged pairs as the unrolled circuit.
5. Status, severity, counter-example and data-cap contracts as documented;
   no crash, no unbounded memory or time on large inputs.
6. The benchmark script implements its pre-registered protocol and the
   summary reports its output faithfully.

## Lanes

| Critic | Lanes | Output |
|---|---|---|
| D | correctness, boundary — both checks, rewritten code paths | `LANE_D_CORRECTNESS.md` |
| E | artifact, coverage (including a mutation run), interface, evidence, scope — both checks and the benchmark | `LANE_E_AUDIT.md` |

Scratch under the session scratchpad only. Budget about 1–2 hours each.
