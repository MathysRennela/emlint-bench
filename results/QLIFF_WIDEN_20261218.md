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
>   `956ae7df769aa0e89cbede9590f836a728f4c22c` (pyproject 0.2.8; emlint-dev
>   `main` after #492), qliff 1.0.0, stim 1.16.0, Python 3.12.13, macOS 26.6
>   arm64.
> - **Evidence:**
>   - `workloads/qliff/widen_20261218/corpus_meta.json`: the sha256 of each
>     of the 137 DEMs. **The DEMs and the 11 Stim circuits (10 MB) are not
>     committed**; they are regenerable and git-ignored.
>     `python -I campaigns/run_qliff_widen_20261218.py --verify` rebuilds
>     them in about 5 s and checks every hash. All 137 rebuilt
>     byte-identical, and a corrupted hash is reported as a mismatch.
>   - `results/QLIFF_WIDEN_20261218.json`: every gate and check result,
>     including the entries that were not kept, in a compact layout.
>     Non-passing results are in full; passes keep name, status and
>     severity; skips point into a shared `skip_reasons` table; one case per
>     line. The original 590 KB file's sha256 is kept in `compacted_from`.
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
- Rates and variances are weighted by `shots.weights`. GAD with
  `exact=True` samples by quasi-probability, giving shots with signed weights
  (±1.02), and an unweighted mean of those is biased.
- A failure says the producer contradicts itself, not which side is wrong, so
  every failure class was adjudicated against an oracle (below) or excluded.

**Correction (2026-12-18, before merge).** A first version of this gate took
unweighted means. It flagged GAD as a "sampler defect": the DEM was 20–37%
below the sampler, and a density-matrix replay agreed with the DEM. Weighted,
the sampler agrees with both. On |+⟩ through H, X, MX it gives
0.00573 ± 0.0002 against the density matrix's 0.00595, and on the surface code
d=3 it is within 0.1% of the DEM. There is no qliff defect. The six GAD
entries now pass the gate as ordinary consistent entries.

**Corpus additions:**

| Tier | Entries | Content |
|---|---|---|
| A2 (`native_*`) | 58 | Ten code families: toric d=3 (2 logicals), Bacon–Shor d=3 and 5, hypergraph product of the length-4 repetition code, triangular d=3, kagome d=3, 6.6.6 color code on a torus d=3 (4 logicals, mechanisms of up to 10 detectors), Clifford-deformed surface code d=3 and 5, and the bivariate-bicycle gross code [[144,12,12]] (13,860 mechanisms). Both bases, under the first ingest's Pauli, asymmetric-readout and damping models. The gross code gets the Pauli and damping models only, for size. |
| A3 (`noise_*`) | 68 kept of 84 | 14 noise pieces on rotated surface d=3, d=5 and 6.6.6 color d=3, both bases: crosstalk, drift, generalized amplitude damping, reset failure, SI1000, gate omission (`Off`), T2 dephasing, coupler excitation, static ZZ, Stark shift, detuning, coherent over-rotation (`Turn`), leakage, atom loss. Each is added to `Depolarize(1e-3)`; SI1000 stands alone. |
| B2 (`differential_*`) | 11 | `stim.Circuit.generated` repetition code d=3/5/7, unrotated surface code X and Z d=3/5, rotated surface code X and Z d=7, and color code `memory_xyz` d=3/5. `C_XYZ` and `MY` are rewritten into gates qliff has, and each rewrite is asserted to leave Stim's own DEM unchanged. |

## Consistency results

| Class | Entries | Producer disagreement | Adjudication | In corpus? |
|---|---|---|---|---|
| Everything not listed below | 126 native and noise entries, including the 6 GAD entries | within 5 standard errors | consistent | yes |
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
| 27 `native`/`noise` entries on qliff's 6.6.6 color code d=3 (every noise model) | `correctability` (warning) on 3 syndromes. The opt-in `distance` check with `expected_distance=3` finds an undetectable-logical witness of weight 2, so circuit distance ≤ 2 < 3, the same hook pattern as E-012 but on qliff's own circuit. **EXPECTED STRUCTURE** (maintainer, 2026-12-18): emlint-dev ledger **E-028**. `corpus_meta.json` records `expected_result: known_findings`, `adjudication: expected_structure` |

All 11 differentials pass `relate` with `relation_intent=support_faithful`
(equal mechanism supports) and with `derived` at a relative tolerance of 0.5p.
At 0.4p, the repetition-code entries also pass, because the repetition code
relies less on `DEPOLARIZE2`, whose 7p/15 gap sets the bound. The surface and
color entries fail at 0.4p, as in the first ingest.

## Known limits

- The consistency gate resolves about 5 standard errors at 20,000 shots. A
  DEM that passes can still differ from the producer's sampler below that
  resolution, which matters most for the coherent pieces.
- The coordinates of every qliff DEM are lost on qliff's text path, as in the
  first ingest.
