# qliff producer ingest (2026-12-18)

> **Provenance**
> - **Date:** 2026-12-18
> - **Campaign:** qliff ingest. It is a producer audit and corpus intake.
>   **It is not input to any check-promotion decision.**
> - **Source:**
>   - qliff, https://github.com/plutoniumm/qliff, reviewed at commit
>     `951aaf82f781ef0c834644c231cdee6a0cd5a382` (MIT).
>   - Executed from the PyPI wheel `qliff==1.0.0`. At that commit the
>     repository's `Cargo.toml` reads `1.0.0-rc.1`, so the wheel is the pin.
>   - Paper: Seksaria and Prabhakar, "A Clifford simulator for quantum error
>     correction under non-Pauli device noise", arXiv:2612.26838v1.
> - **Producer:** `python -I campaigns/run_qliff_ingest_20261218.py` (wall time
>   about 1 s).
> - **Environment:** emlint dev tree at
>   `27516206fc71d5f22b9cc2d0ed7df77f14f70ba2` (pyproject version 0.2.8,
>   editable install), qliff 1.0.0, stim 1.16.0, Python 3.12.13, macOS 26.6
>   arm64.
> - **Evidence:**
>   - `workloads/qliff/corpus_meta.json`: the sha256 of each of the 28 DEMs.
>     The DEMs and the 4 Stim circuits (3.3 MB) were committed with this
>     record and **removed from git on 2026-12-18**: they are regenerable and
>     now git-ignored, as the widening campaign's are.
>     `python -I campaigns/run_qliff_ingest_20261218.py --verify` rebuilds
>     them and checks every hash; all 28 rebuilt byte-identical from an
>     empty directory.
>   - `results/QLIFF_INGEST_20261218.json`: every check result.
>   - `results/RUN_LOG.jsonl`: 28 rows appended (`qliff-ingest-20261218-*`).
> - **Relationship:** new campaign; supersedes nothing.
>   - The analysis behind it is in emlint-dev at
>     `notes/design/LESSONS_FROM_QLIFF.md`.
>   - The semantics and timing study is in emlint-dev at `benchmarks/qliff/`.
>   - Nothing was filed upstream.

## Why this source

Every earlier baseline is `stim.Circuit.generated`, which applies a Pauli
twirl by construction. The QuasiStim entry in emlint's ecosystem plan wanted a
first non-Pauli baseline, but its repository was empty when probed.

qliff builds DEMs without a twirl. It prices amplitude damping, asymmetric
readout and reset branches by the noiseless state they meet, to second order
in the rates. It is also an independent producer: its backward sweep is its
own Rust implementation, not a call into Stim.

## Corpus

Tier A (`native`) has 24 DEMs: 4 code families × 2 bases × 3 noise models,
all built by qliff's own code builders. The four families are:

- rotated surface code d = 3, r = 3;
- rotated surface code d = 5, r = 5;
- repetition code d = 5, r = 5;
- qliff's default bivariate-bicycle code, r = 3 (216 detectors, 12
  observables, mechanisms of up to 12 detectors).

The three noise models (p = 1e-3):

| Noise model | Specification |
|---|---|
| `pauli` | `Depolarize(1e-3) + Readout(1e-3)` (control) |
| `readout_asym` | `Depolarize(1e-3) + Readout(p01=0.002, p10=0.01)` |
| `damping` | `Depolarize(1e-3) + AD(t1=100e-6, tphi=80e-6)` |

An entry is kept only if it passes three gates:

- 500 noiseless shots give zero detection events and zero observable flips;
- `dem.gauge` is empty;
- `dem()` raises no warning.

The gauge gate matters because qliff accepts random detectors and can
redefine a detector as a product of others. **All 24 passed.**

Tier B (`differential`) has 4 DEMs: `stim.Circuit.generated`
`rotated_memory_{x,z}` at d ∈ {3, 5}, r = d, with all four noise parameters at
1e-3. Each Stim circuit is translated instruction by instruction into a qliff
circuit, and `emlint.relate` is run against the Stim circuit.

## Results

| Tier | Entries | `emlint.check` |
|---|---|---|
| native: surface (both sizes), bivariate-bicycle, repetition Z | 21 | clean; only `detector_redundancy` and `mechanism_time_span` skip, for want of context |
| native: repetition **X**, all three noise models | 3 | **`detectability` (DEM001, error) fails** on `error(p) L0`; downstream checks are suppressed as `inconclusive` |
| differential | 4 | clean, as above |

The `emlint.relate` results on the differential entries are all as predicted:

| Run | Result on all 4 |
|---|---|
| `relation_intent=support_faithful` | passes: the mechanism supports equal Stim's |
| `derived`, relative tolerance 0.5p | passes |
| `derived`, relative tolerance 0.4p | fails |

qliff adds the branches of a noise channel; Stim splits the channel into
independent mechanisms. Under `DEPOLARIZE2(p)` this puts qliff's rates up to
7p/15 ≈ 0.467p below Stim's (derived). The tolerance bracket above confirms
that bound. The emlint CLI gained `--probability-tolerance` and
`--probability-tolerance-mode` in emlint-dev #485 so that this comparison
can also be run from the command line.

The noise model does not change any verdict. Within each code and basis, the
three DEMs have the same mechanism count and differ only in their rates.

## Adjudication

| Entry | Finding | Analysis | Status |
|---|---|---|---|
| `native_repetition_d5_r5_x_{pauli,readout_asym,damping}` | DEM001 detectability: an observable flip with no detector | In an X-basis repetition memory, every single Z fault on the data flips the X logical while no detector sees it: the code has distance 1 against phase flips. emlint reports a true structural property of the experiment, not a qliff defect. Stim generates only the Z-basis repetition memory, so the corpus has no earlier case of this class. | **EXPECTED STRUCTURE** (maintainer, 2026-12-18): ledger E-026 in emlint-dev. `corpus_meta.json` records `expected_result: known_findings`, `adjudication: expected_structure` |

## Known limits

- qliff's text output drops detector coordinates, so the geometry-dependent
  checks skip on every entry.
- Leakage, coherent rotations and `T` gates have no qliff DEM, since
  `dem()` raises `Unsupported`. The non-Pauli tier therefore covers only
  incoherent non-Pauli noise.
- The rates of qliff's non-Pauli entries have no independent reference. Only
  the Pauli control can be checked against Stim, and only up to the O(p)
  pricing convention above.
