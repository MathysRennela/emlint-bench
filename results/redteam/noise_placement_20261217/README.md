# Red-team lane reports: noise-placement circuit checks (2026-12-17)

> **Provenance**
> - **Date:** 2026-12-17 (runs r1, r2, r3).
> - **Campaign:** red-team review (protocol mode) of the circuit checks
>   `ineffective_noise` (shipped as `CIRC012`) and the two-qubit noise
>   pair-alignment rule (folded into `CIRC008`), emlint-dev PR #481.
> - **Producer:** independent critic agents A–F, one lane each, plus the
>   author's stress tests (`r1/ARTIFACT_AUDIT.md`).
> - **Environment:** emlint 0.2.8 development tree, Stim 1.16.0, Python 3.13.
> - **Evidence:** the lane reports in this directory. Reviewed commits:
>   r1 `ae53fe4`, r2 `28ae50d`, r3 `9b1bf03` (verification at `ab44d85`),
>   on emlint-dev branch `claude/gracious-ptolemy-v5gn9j`.
> - **Relationship:** moved out of emlint-dev to keep that PR small. The
>   adjudications (`ADJUDICATION.md` per run), the run state (`CURRENT.md`)
>   and the oracle fuzz scripts stay in emlint-dev under
>   `notes/redteam/2026-12-17-noise-placement/`. Relative links in these
>   reports to `ADJUDICATION.md` or `scripts/` point there.

| Run | File | Contents |
|---|---|---|
| r1 | `SPEC.md` | attack spec and lanes |
| r1 | `LANE_A_INEFFECTIVE.md` | critic A: `ineffective_noise` correctness |
| r1 | `LANE_B_PAIR.md` | critic B: pair-alignment rule |
| r1 | `LANE_C_AUDIT.md` | critic C: tests, claims and artifact audit |
| r1 | `ARTIFACT_AUDIT.md` | author's stress tests and oracles |
| r2 | `SPEC.md`, `LANE_D_CORRECTNESS.md`, `LANE_E_AUDIT.md` | second run: correctness and audit |
| r3 | `SPEC.md`, `LANE_F.md`, `VERIFICATION_F.md` | third run and critic F's verification of the fixes |

Frozen records: never edited after the run.
