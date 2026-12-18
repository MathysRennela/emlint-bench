# qliff corpus widening (2026-12-18)

> **Provenance**
> - **Date:** 2026-12-18
> - **Campaign:** widening of the qliff ingest
>   (`results/QLIFF_INGEST_20261218.md`). It is a producer audit and corpus
>   intake. **It is not input to any check-promotion decision.**
> - **Source:**
>   - qliff, https://github.com/plutoniumm/qliff, commit
>     `951aaf82f781ef0c834644c231cdee6a0cd5a382` (MIT), executed from the
>     PyPI wheel `qliff==1.0.0`, as in the first ingest.
>   - Paper: arXiv:2612.26838v1.
> - **Producer:** `python -I campaigns/run_qliff_widen_20261218.py` (wall time
>   about 9 s). It reuses the first ingest script's helpers.
> - **Environment:** emlint-dev dev tree
>   `2332adbaff2219038e2e786318eccff70cb28978` (pyproject 0.2.8; emlint-dev
>   `main` after #490), qliff 1.0.0, stim 1.16.0, Python 3.12.13, macOS 26.6
>   arm64.
> - **Evidence:**
>   - `workloads/qliff/widen_20261218/`: 137 DEMs, 11 Stim circuits and
>     `corpus_meta.json`, 10 MB in all. Re-running reproduces the DEM
>     hashes; this was spot-checked on two entries, including the gross
>     code.
>   - `results/QLIFF_WIDEN_20261218.json`: every gate and check result,
>     including the entries that were not kept.
>   - `results/RUN_LOG.jsonl`: 137 rows appended (`qliff-widen-20261218-*`).
> - **Relationship:** extends `QLIFF_INGEST_20261218`; supersedes nothing.

## What is new

**A fourth intake gate: producer consistency.**

- Under DEM semantics (independent mechanisms), each detector and each
  observable has an exact firing probability, `(1 - Π(1 - 2p_m)) / 2` over
  the mechanisms that touch it.
- The gate compares those predictions with qliff's *own* sampler on the same
  noisy circuit: 20,000 shots, seed 20261218.
- It fails at more than 5 standard errors on any detector, any observable, or
  the per-shot total of detection events. The total's variance is empirical,
  because detectors are correlated.
- A failure says the producer contradicts itself, not which side is wrong, so
  every failure class was adjudicated against an oracle (below) or excluded.

**Corpus additions:**

| Tier | Entries | Content |
|---|---|---|
| A2 (`native_*`) | 58 | Ten code families: toric d=3 (2 logicals), Bacon–Shor d=3 and 5, hypergraph product of the length-4 repetition code, triangular d=3, kagome d=3, 6.6.6 color code on a torus d=3 (4 logicals, mechanisms of up to 10 detectors), Clifford-deformed surface code d=3 and 5, and the bivariate-bicycle gross code [[144,12,12]] (13,860 mechanisms). Both bases, under the first ingest's Pauli, asymmetric-readout and damping models. The gross code gets the Pauli and damping models only, for size. |
| A3 (`noise_*`) | 68 kept of 84 | 14 noise pieces on rotated surface d=3, d=5 and 6.6.6 color d=3, both bases: crosstalk, drift, generalized amplitude damping, reset failure, SI1000, gate omission (`Off`), T2 dephasing, coupler excitation, static ZZ, Stark shift, detuning, coherent over-rotation (`Turn`), leakage, atom loss. Each is added to `Depolarize(1e-3)`; SI1000 stands alone. |
| B2 (`differential_*`) | 11 | `stim.Circuit.generated` repetition code d=3/5/7, unrotated surface code X and Z d=3/5, rotated surface code X and Z d=7, and color code `memory_xyz` d=3/5. `C_XYZ` and `MY` are rewritten into gates qliff has, and each rewrite is asserted to leave Stim's own DEM unchanged. |

## Consistency results

| Class | Entries | Producer disagreement | Adjudication | In corpus? |
|---|---|---|---|---|
| Everything not listed below | 120 native and noise entries | within 5 standard errors | consistent | yes |
| `gad`, `GAD(1e-3, p=0.9)` with `exact=True` | 6 (all codes and bases) | sampler is 20–37% above the DEM (aggregate z 16–43) | **sampler defect.** An independent density-matrix replay of qliff's own compiled op sequence, with textbook GAD Kraus operators, reproduces the DEM exactly: on \|+⟩ through H, X, MX both give 0.00595, against the exact sampler's 0.0154 (400k shots). Through H, X⁴, MX: 0.01328 against 0.0365. With `exact=False` the sampler and DEM agree. The fault is in qliff's exact sampler for superposed states (coherences decay too fast); populations agree. | yes, DEM kept, with a note |
| `leakage`, `loss` | 12 | sampler shows 28–43% (leakage) and 113–174% (loss) more detection events | **DEM omits the noise.** `dem()` returns a model bit-identical to the baseline without the piece, with no `Unsupported` and no warning. | no |
| `zz` (surface d=5 X, color X), `stark` (color Z), `turn` (color X) | 4 | +2% to +17% (aggregate z 2.5–19) | **unadjudicated.** These are coherent pieces, which qliff's DEM prices as an incoherent approximation (the paper keeps interference to fourth order), and no small exact oracle was available. The same pieces pass on the other code and basis combinations. | no, excluded; the kept coherent entries carry a note |

The excluded ids are listed in the script (`EXPECTED_INCONSISTENT`). Any
inconsistency outside the adjudicated classes and that list fails the run, as
does an adjudicated class that starts to pass.

## emlint results on the kept DEMs

| Group | Result |
|---|---|
| 109 entries | clean (only context-dependent skips) |
| `differential_color_code_memory_xyz_d3_r3` | `correctability` (warning). This is the ledger's existing **E-012**, EXPECTED STRUCTURE: Stim's color-code circuit has circuit distance about (d+1)/2, and qliff's translation carries the same structure. |
| 27 `native`/`noise` entries on qliff's 6.6.6 color code d=3 (every noise model) | `correctability` (warning) on 3 syndromes. The opt-in `distance` check with `expected_distance=3` finds an undetectable-logical witness of weight 2, so circuit distance ≤ 2 < 3, the same hook pattern as E-012 but on qliff's own circuit. **EXPECTED STRUCTURE** (maintainer, 2026-12-18): emlint-dev ledger **E-027**. `corpus_meta.json` records `expected_result: known_findings`, `adjudication: expected_structure` |

All 11 differentials pass `relate` with `relation_intent=support_faithful`
(equal mechanism supports) and with `derived` at a relative tolerance of 0.5p.
At 0.4p, the repetition-code entries also pass, because the repetition code
relies less on `DEPOLARIZE2`, whose 7p/15 gap sets the bound. The surface and
color entries fail at 0.4p, as in the first ingest.

## Known limits

- The consistency gate resolves about 5 standard errors at 20,000 shots. A
  DEM that passes can still differ from the producer's sampler below that
  resolution, which matters most for the coherent pieces.
- The GAD oracle covers one- and two-qubit circuits. That the multi-qubit GAD
  DEMs are right is an inference from the per-site pricing being verified, not
  a separate check.
- The coordinates of every qliff DEM are lost on qliff's text path, as in the
  first ingest.
