# Artifact audit — author's stress tests, oracles and benchmark (run r1)

Run `2026-12-17-r1`. Written by the author of the checks, so not an
independent lane; it records what the author ran in parallel with critics
A–C and after adjudication. Every result is EMPIRICAL (script runs at the
stated scope), not a proof. Scripts lived in the session scratchpad
(`stress/`, `fixproto/`, `toys/`), not in the repository; the commands that
matter are reproduced by the committed tests and by
`benchmarks/noise_placement_impact.py`.

## Stress findings on the reviewed commit `ae53fe4`

| ID | attack | result | verdict | severity |
|---|---|---|---|---|
| S-1 | `surface_code:rotated_memory_z` d=5, 10,000 rounds, clean | `ineffective_noise` 25 s: Stim builds the folded DEM in 7 ms, then `dem.flattened()` unrolls 10,000 iterations to collect tags (9.4 s) | fail — accepted (same root cause as A-03) | non-blocking (cost) |
| S-2 | same circuit, `two_qubit_noise_pair_alignment` | 17 s, 800,000 pair occurrences from flattening; inconclusive at 1,000,000 rounds | fail — accepted (with B-01, C-09) | non-blocking |
| S-3 | d=5, 1,000 rounds (24,025 measurements) plus one absorbed site, so the per-record probe runs | process killed for lack of memory; a loop-folding variant of the probe needed 60 s and 12.5 GB | fail — accepted (same family as A-04, A-07) | blocking (crash) |
| S-4 | after the first fix: d=5, 1,000,000 rounds plus one absorbed site | 1.6 GB peak: the flip simulator pads lanes to 256, which the bit budget ignored | fail — accepted | non-blocking |

## Fix verification (after adjudication)

All numbers on the final code of this run, Stim 1.16.0.

| Measure | Result |
|---|---|
| Scaling, clean d=25 r=25 | `ineffective_noise` 0.85 s, pair check 0.04 s |
| Scaling, clean d=5 r=10^4 / 10^6 / 10^8 | 0.03 s each, both checks (REPEAT blocks no longer unrolled) |
| d=5 r=10^5 plus one absorbed site | fails in 0.23 s, 193 MB peak |
| d=5 r=10^6 plus one absorbed site | `inconclusive` in 0.05 s (probe over its memory budget; stated in the message) |
| A-04 shape (10^6 `MR` in a REPEAT plus an absorbed site) | fails in 0.04 s |
| B-01 shape (REPEAT 1000 of a 10,000-pair `CX`, shifted noise) | pair check fails in 0.12 s with 10,000 sites, data capped at 1,000 entries |
| Frame-plus-stabilizer oracle (hand-written Pauli-frame propagation through `PauliString.after`, frame cleared at resets, stabilizer membership by commutation with `canonical_stabilizers()`; shares no code with the check), 5 seeds × 400 random circuits with nested REPEAT, feedback, `MPP`, heralded channels, `E` | 5,603 unmatched sites: 0 false passes, 0 false fails |
| Same oracle with the probe forced into its first/last mode | 0 false passes; 12 false fails of 4,725 sites, all sites whose effect comes from a middle REPEAT iteration only (the documented limit of that mode) |
| Critic A's physical oracle (flip pattern outside the span of sampled noise-free randomness), 2,000 of its generated circuits with random deterministic detectors and observables | 1,993 verdicts, 11,634 sites, 2,193 reported absorbed: **0 reported absorbed sites that the oracle finds effective** |
| Same, sites the physical oracle finds ineffective that the check does not report | 4,869: noise acting only on random outcomes no output reads, or inert before a reset. Not reported by design (the `unread` and `trailing` classes); documented |
| A-02 seeded case (wrong-basis data-qubit reset noise, critic A's script) | flagged on all six Stim bases tried (rotated Z and X d=3/5, repetition d=3/5), for example 9 of 9 sites on the d=3 X memory |
| `emlint-bench` at `02a64fc`, 711 circuits | see the final corpus line in `ADJUDICATION.md` |

## Benchmark

`benchmarks/noise_placement_impact.py` (pre-registered parameters in its
docstring), results in `benchmarks/noise_placement_impact_20261217.json` and
`benchmarks/NOISE_PLACEMENT_IMPACT_20261217.md`.
