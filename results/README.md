# Results

Historical campaign outputs: run logs, per-artifact check reports,
simulation records, adjudications, and final reports.

## Index

| File | Date | Campaign / producer | Status |
|---|---|---|---|
| `RUN_LOG.jsonl` | 2026-08-19 → 2026-09-03 (per-row timestamps) | Append-only log; one record per command across all campaigns | frozen record; append-only |
| `FINAL_REPORT_PILOT_20260819.md` | 2026-08-19 | Local pilot corpus + mutation campaign (`run_campaign.py`, `run_smoke.py`); emlint 0.2.0 | superseded by `FINAL_REPORT_2026-08-19.md` |
| `FINAL_REPORT_2026-08-19.md` | 2026-08-19 | Milestone rollup: pilot, QECirc, TQEC, clifft studies | shipped with emlint v0.2.x evidence |
| `RESULTS.md` | 2026-08-19 → 2026-09-03 | Validation workflow phases 0–7 | `EXECUTED`; external-validity claims bounded |
| `ADJUDICATION.md` | 2026-08-23 → 2026-09-03 | Living adjudication ledger for all campaigns | adjudicated; some rows `PENDING_HUMAN_REVIEW` |
| `TQEC_DUPLICATES_ADJUDICATION_20260903.json` | 2026-09-03 | TQEC 0.2.0 pinned campaign (`run_tqec_campaign.py`) | evidence for the `duplicates` class |
| `GROSS_QUITS_MATCHED_20260901.json` | 2026-09-01 | Gross/BB QUITS-vs-frontier matched comparison (`run_gross_quits_matched_20260901.py`) | Q102 `duplicates` pending review |
| `PREVIEW_TQEC_QECIRC_RERUN_20260819.json` | ≤ 2026-08-19 (dated by first citation in `FINAL_REPORT_2026-08-19.md`) | TQEC/QECirc rerun preview (`run_preview_integration.py`, not migrated — reads private inputs) | preview appendix |
| `QECIRC_CORPUS_NOTE_20260901.md` | 2026-09-01 | QECirc selected-circuit mining (`campaigns/qecirc_mine.py`) | empirical corpus interpretation; not a proof |
| `ECOSYSTEM_SURVEY_20260901.md` | 2026-09-01 | Crawler-axis survey of research `.stim`/`.dem` sources (manual) | frontier ingested; rest deferred |
| `CANDIDATE_PATCHWORK_20261016.md` | 2026-10-16 | Patchwork lattice-surgery compiler (paper triage, no campaign; arXiv:2610.22112) | candidate source; deferred — tool unreleased |
| `raw/pecos_stim_differential_{stim,pecos,pecos_d5}.dem` | 2026-09-12 | stim-vs-PECOS differential experiments (`campaigns/pecos_stim_differential.py`, `campaigns/pecos_stim_same_circuit_differential.py`) | phase-1 discrepancy adjudicated; phase-2 same-circuit sweep |
| `raw/demo_corpus_verification_20260912.json` | 2026-09-12 | IEEE-demo corpus build (`campaigns/build_demo_corpus.py`) | 48 artifacts verified, 0 failures |
| `raw/demo_exitcodes_20260912.json` | 2026-09-12 | CLI exit-code verification over the demo corpus (`campaigns/verify_demo_exit_codes.py`) | 0/1/2 contract holds; exit 3 never occurs |
| `raw/demo_perf_20260912.json` + `DEMO_BENCHMARKS_20260912.md` | 2026-09-12 | Performance refresh (SPRINT Day 5; `campaigns/measure_demo_performance.py`) | d=7 suite 33 ms; per-DEM median 2.7 ms |
| `SCALERQEC_INGEST_20261207.md` + `.json` | 2026-12-07 | ScaLERQEC bundled-circuit producer audit (`campaigns/run_scaler_ingest_20261207.py`; manifest `manifests/SCALERQEC_MANIFEST.jsonl`) | first-pass adjudicated; producer-audit only, not promotion evidence |
| `QLIFF_INGEST_20261218.md` + `.json` | 2026-12-18 | qliff 1.0.0 producer ingest (`campaigns/run_qliff_ingest_20261218.py`): the first non-Pauli (untwirled) DEM baselines, plus a Stim same-circuit differential; `workloads/qliff/corpus_meta.json` pins each DEM by sha256; the DEMs are git-ignored and rebuilt with `--verify` | adjudicated: 25 clean, and the repetition X-basis DEM001 is EXPECTED STRUCTURE (emlint-dev ledger E-026); producer-audit only, not promotion evidence |
| `QLIFF_WIDEN_20261218.md` + `.json` | 2026-12-18 | qliff corpus widening (`campaigns/run_qliff_widen_20261218.py`): ten more code families, 14 noise pieces, 11 more Stim families, and a producer-consistency gate (DEM-predicted against producer-sampled detector rates); `workloads/qliff/widen_20261218/corpus_meta.json` pins each DEM by sha256; the DEMs are git-ignored and rebuilt with `--verify` | 137 kept of 153; leakage/loss omission adjudicated; 4 coherent entries excluded unadjudicated; qliff 6.6.6 color `correctability` adjudicated EXPECTED STRUCTURE (emlint-dev ledger E-028); producer-audit only |
| `redteam/noise_placement_20261217/` | 2026-12-17 | Red-team lane reports for the noise-placement circuit checks (emlint-dev PR #481; adjudications stay in emlint-dev) | frozen record |
| `raw/` | per campaign | Per-artifact check (`*.emlint.json`) and simulation (`*.simulation.json`) outputs; see `RUN_LOG.jsonl` for the row-to-file map | frozen record |

## Conventions for new results files

1. **Name files with a `_YYYYMMDD` suffix** matching the date of the run that
   produced them. Never reuse an existing dated filename; never overwrite a
   historical file.
2. **Every narrative file starts with a provenance header** (blockquote,
   `**Provenance**`) recording: Date, Campaign, Producer (script + invocation),
   Environment (emlint/stim/decoder/python versions), Evidence (artifact paths
   inside this repository), and relationship to other reports (supersedes /
   superseded by).
3. `RUN_LOG.jsonl` is append-only: one row per command, timestamped, with
   input hashes. Machine artifacts (`*.emlint.json`, `*.simulation.json`) are
   never edited after the run.
4. Findings from other projects are adjudicated in `ADJUDICATION.md`; the
   authoritative findings ledger lives in the emlint development repository
   (private).

References to `CORPUS_MANIFEST.jsonl` / `MUTATION_MANIFEST.jsonl` point to the
pinned validation corpus in the emlint development repository (private,
hash-pinned); all evidence here remains verifiable from the recorded hashes.
