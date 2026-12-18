# Trust-audit corpus

The clean input set for emlint's clean-corpus false-positive audit: public
circuits and DEMs from six sources, none of which any emlint check should
fail. Every source is pinned by tool version or commit, and every file the
builder emits is pinned by SHA-256.

| File | Contents |
|---|---|
| `SOURCES.json` | Each source's URL, pin, licence, generation parameters and file counts. |
| `FILES.jsonl` | One row per emitted file, sorted by `id`. |

The files themselves are not committed. `campaigns/build_trust_corpus.py`
regenerates or re-fetches them into `workloads/trust_corpus/<source>/`
(git-ignored), with upstream checkouts and the Zenodo archive cached in
`.cache/trust_corpus/` (git-ignored).

## Sources

| Source | Pin | Emitted |
|---|---|---|
| `stim` | Stim 1.16.0 | Six generator tasks (rotated and unrotated surface memory X and Z, repetition memory, colour `memory_xyz`); distances 2 to 7 (odd only for the colour code); rounds 1, 2, d−1, d and 3d (at least 2 for the colour code); all four generator noise parameters at 0.001. |
| `qldpc_challenge` | unitaryfoundation/qldpc-challenge `84b29761ed1f` | Every `circuits/*/memory_{x,z}.stim`. |
| `tqec` | tqec 0.2.0 | Six gallery block graphs (`memory`, `stability`, `cnot`, `move_rotation`, `steane_encoding`, `three_cnots`), observable basis Z and X, k = 1 and 2, `NoiseModel.uniform_depolarizing(0.001)`. `cz` is left out: its block graph has open ports, and tqec 0.2.0 compiles it only after `fill_ports`, which would make it a different circuit. |
| `chromobius` | quantumlib/chromobius v1.1.1 | Every `test_data/**/*.stim`. |
| `cudaq_qec` | NVIDIA/cudaqx tag 0.9.1 (`cudaq-qec` 0.9.1) | `assets/benchmarks/bb{72,144,288}_memory_Z.stim`. |
| `google_zenodo` | Zenodo record 6804040, archive MD5 `a7fd8b48…` | Every `.dem` in the archive: per experiment, the circuit DEM and the two data-fitted DEMs (`pij_from_even_for_odd`, `pij_from_odd_for_even`). |

Every circuit is emitted with the DEM that Stim 1.16.0 derives from it
(`<name>.dem` beside it): `decompose_errors=True` where Stim can decompose
the errors, `decompose_errors=False` otherwise. The DEM's row records which
(`decomposed`) and names its circuit (`derived_from`).

## Status

`cudaq_qec` has no rows yet. Its three circuits are Git LFS objects, and the
environment that built this manifest could not fetch LFS content. `SOURCES.json`
pins their content hashes (the LFS oids), and the builder refuses any other
bytes. On a machine with ordinary GitHub access, add them with:

    uv run --no-project --python 3.12 --with stim==1.16.0 --with tqec==0.2.0 \
        python campaigns/build_trust_corpus.py --write-manifest --only cudaq_qec

## Rows

Each row of `FILES.jsonl` has:

- `id`: `<source>/<path>`, the path under `workloads/trust_corpus/`;
- `source` and `kind` (`circuit` or `dem`);
- `origin` (generated circuits only): the generator parameters as JSON;
  for upstream files the path under the source is the upstream path;
- `sha256` and `bytes`: the emitted bytes;
- `fingerprint`: SHA-256 of Stim 1.16.0's re-serialisation of the parsed
  file, which does not depend on whitespace, comments or the platform that
  formatted the floats;
- `detectors` and `observables`;
- for derived DEMs, `derived_from` and `decomposed`.

## Rebuilding and verifying

From the benchmark root:

    uv run --no-project --python 3.12 --with stim==1.16.0 --with tqec==0.2.0 \
        python campaigns/build_trust_corpus.py --verify

`--verify` rebuilds every file and compares it with its row. A file whose
bytes differ but whose fingerprint matches is reported separately from one
whose content differs. `--only <source> ...` restricts either mode to the
named sources; `--write-manifest --only ...` replaces only those sources'
rows.

## Licences

All sources are Apache-2.0 except `google_zenodo`, which is CC-BY-4.0:
Google Quantum AI, data for "Suppressing quantum errors by scaling a surface
code logical qubit", Zenodo, doi:10.5281/zenodo.6804040. Nothing from the
sources is redistributed here; the manifest holds only hashes, counts and
paths.

## What goes back to emlint-dev

Only the audit's summary: the false-positive tally for each check family and
the firing distribution, as one dated checkpoint entry. Adjudication of
individual findings stays with the audit.
