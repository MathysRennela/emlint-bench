# SPEC — noise-placement circuit checks, red-team run r3 (verification of r2)

Date: 2026-12-17
Run id: `2026-12-17-r3`
Review root: `notes/redteam/2026-12-17-noise-placement/`
Target commit: `9b1bf03` on `claude/gracious-ptolemy-v5gn9j` (draft PR #481).

Fresh, independent verification of the code changed in response to run r2
(`2026-12-17-r2/ADJUDICATION.md` lists the changes). Prior lane reports are
claims, not truth; read them only after forming your own attacks.

## Target (read-only during attack collection)

- `experimental/noise_placement.py`, in particular: `_used_qubits`,
  `_densified`, `_remap_target`, `_inlined`, `_frame_clearing` with
  `_MEASURED_BASIS_DROP`, `_inject` (`set_pauli_flip`, the claim that each
  lane is injected at most once from the identity frame), `_check_records`,
  `_record_moving_exact`, `_record_moving_tags` (budgets, first/last walk,
  native skip of phase-less blocks), `_trailing_tags` with `support`, the
  exception handling of both checks, and the pair check's recursion guard.
- `tests/experimental/test_noise_placement.py` (the in-test oracle).
- `notes/redteam/2026-12-17-noise-placement/2026-12-17-r2/scripts/`.

## Claims under attack

1. No false fail and no false pass in exact mode against the docstring's
   definition and against physics (a site reported absorbed never changes
   the distribution of measurement records).
2. Dropping the measured component after `M`/`MX`/`MY` never hides an
   effect (inverted measurements `!`, noisy `M(p)`, measurements followed by
   feedback `CX rec[-1] q`, measurements of qubits in entangled states).
3. Dense renumbering never changes semantics (MPAD values, inverted targets,
   Pauli targets, feedback and sweep targets, pair measurements).
4. The support-based inert rule never calls an observable site inert.
5. First/last mode never passes silently; budgets hold (no crash, bounded
   memory and time); every error path gives `inconclusive`.
6. The in-test oracle is independent of the module and correct.

## Lane

| Critic | Lanes | Output |
|---|---|---|
| F | correctness, boundary, artifact, evidence (narrow: the r2 changes) | `LANE_F.md` |

Scratch under the session scratchpad only. Budget about 1 hour.
