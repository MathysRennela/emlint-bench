# Lane A — `ineffective_noise`: correctness and boundary (critic A)

| Field | Value |
|---|---|
| Run | `2026-12-17-r1` (contract: `SPEC.md` in this directory) |
| Lanes | correctness, boundary — `check_ineffective_noise` and helpers `_tag_sites`, `_trailing_sites`, `_record_moving_tags`, `_stim_keeps_tags`, `_error_tags`, plus `emlint/circuits/_common.py` |
| Target commit | `ae53fe4` (`experimental/noise_placement.py`, read-only during the attack) |
| Tools | Stim 1.16.0, Python 3.13, repository `.venv`; native execution of every attack. Independent oracle (below) built on `stim.FlipSimulator` (Pauli-frame injection with `disable_stabilizer_randomization=True`) and `compile_sampler` (noiseless randomness span), not on Stim's DEM error analyser. A second prototype on `stim.TableauSimulator.peek_observable_expectation`. Scratch scripts under the session scratchpad (`redteam_A/`), not in the repository. |
| Capability not available | No access to the `emlint-bench` corpus in this session, so the corpus numbers in the scope note were not re-run. No second Stim version (the Stim < 1.15 `skipped` path was not exercised). `trailing` was checked by argument and by a re-implementation of the same rule, which is not independent. |

## Oracle used for the fuzz

For a circuit, every noise site (same enumeration as `_tag_sites`, but with
`MPP` products kept whole) and every flattened occurrence: inject each Pauli
term with rate > 0 deterministically (`E(1) …`; a noisy measurement as the
same measurement with flip probability 1; a herald as `MPAD(1)`) into the
noiseless circuit, and compute the measurement-flip vector `v` with
`FlipSimulator`. The noiseless circuit's record distribution is uniform on an
affine space `a + S`; `S` is spanned from 400 noiseless samples. A term changes
the joint record distribution iff `v ∉ S`. Site *effective* iff some term of
some occurrence is. Expected verdict: effective ⇒ not failed; not effective
and not trailing ⇒ failed. Limits: `S` is sampled (missing a direction has
probability about 2^-(400−m) for m ≤ 20 records); `ELSE` rate interplay
ignored; circuits with Pauli-target observables excluded; the `trailing` rule
is re-implemented, not independently derived.

Generator: 2–4 qubits, 5–14 operations, resets in X/Y/Z, single- and
two-qubit Cliffords, `M/MX/MY/MR/MRX` (some noisy), `MPP` two-qubit products,
`MXX/MZZ/MYY`, feedback `CX/CZ/CY rec[-k] q`, one-level `REPEAT 2–3`, every
noise channel kind incl. `E`/`ELSE` chains and both heralded channels;
detectors and an observable chosen among record parities that are constant
on 300 noiseless samples.

## Findings

| ID | claim/location | attack | result | verdict | severity | artifact | verification |
|---|---|---|---|---|---|---|---|
| A-01 | Claim 3 (re-tagging preserves semantics); `experimental/noise_placement.py:153-156,166` | noisy `MPP` with a multi-qubit product | `MPP(p) X0*X1` re-emitted as `MPP(p) X0 X1` (two measurements): measurement count changes, detectors read shifted records | fail — accepted | blocking | inline circuits below | single examples + fuzz: 288 of 288 fuzz circuits with a noisy `MPP` change measurement count (0 of 1,212 others); 36 wrong `inconclusive`, 5 false fails, 17 false passes in 2,600 circuits, all gone with combiners kept |
| A-02 | Claim 1 / docstring `:252-257` (absorbed includes "Z_ERROR right after a Z-basis reset" and noise landing only on random, independent outcomes); `_record_moving_tags` `:201-223`, classification `:329-330` | absorbed Pauli whose only frame effect is on a *random* record | Stim's gauge-detector DEM keeps an error that flips a random gauge detector (and tags gauge errors with the tag of a noisy measurement), so the site is classed `unread` and passes. Seeded wrong-basis data-qubit reset noise in rotated surface-code memories is missed entirely | fail — accepted | blocking | inline circuits + seeded generator circuits below | fuzz: 5,547 site-level false passes in 2,600 circuits; seeded: 0 of 9 (X memory, d=3) and 0 of 9 / 0 of 25 data sites (Z memory, d=3 / d=5) flagged |
| A-03 | Claim 6 (documented size limits hold); `_error_tags` `:73-79` called at `:318` before any size guard | `REPEAT 100000000 { X_ERROR(0.1) 0; MR 0; DETECTOR rec[-1] }` (no defect at all) | `dem.flattened()` expands the folded DEM: 1.2 GB / 9 s at 10^7 iterations, process killed by the out-of-memory killer at 10^8 | fail — accepted | blocking | inline | single example, two sizes, plus 10^6 / 4×10^6 DEM-flatten memory scaling |
| A-04 | Claim 6; `_record_moving_tags` `:211-214`, `except ValueError` `:221` | 17,000,001 measurements in 170,003 flattened instructions (below the 1,000,000 limit) with one absorbed site | uncaught `IndexError: Need -16777215 <= lookback <= -1` from `stim.target_rec` after 259 s | fail — accepted | blocking | inline | single example |
| A-05 | `_TAG_PREFIX` `:52`, prefix tests `:190`, `_error_tags` of the probe `:223` | user tag in the check's namespace on a noiseless reset: `RX[emlint-noise-site-0] 1` | Stim tags the reset's gauge error with that tag; absorbed `Z_ERROR` before `M` (site 0) is classed `unread`; false pass | fail — accepted | non-blocking | inline | single example; control without the tag fails correctly |
| A-06 | `_is_noise_site` `:93-100` via `_common._is_noise` `_common.py:229-236` | `I_ERROR(p)` / `II_ERROR(p)` (Stim's deliberate no-op channels, used as tag carriers) | reported as absorbed; the shipped `emlint/circuits/noise.py:156` treats them as having no effect | fail — accepted | non-blocking | inline | single examples |
| A-07 | Cost; `_record_moving_tags` `:212-214` | many measurements, few instructions | one Python `append` per record, one detector per record: 20k records 0.35 s, 200k 3.8 s, 2M 84 s (scope note: max 4 s on the corpus). The 1,000,000-instruction limit does not bound it | fail — accepted | non-blocking | inline | single examples at 4 sizes |
| A-08 | `unread` message `:340-343` and docstring `:248-251` | `E(0.1) X0 X1; M 0 1; DETECTOR rec[-1] rec[-2]` | passes as "only flip measurement results no detector or observable reads", but both records are read by D0 (parity cancels) | wording wrong, verdict fine | note | inline | single example |
| A-09 | `_common._as_circuit` `_common.py:24-28` | unparsable text `"X_ERROR(0.1 0\nM"` | `skipped: expected a stim.Circuit (got str); circuit checks do not accept a DEM` — parse error hidden | message misleading | note | inline | single example |
| A-10 | Coverage of sites | heralded channel with absorbed Pauli part; noisy measurement of a deterministic, unread record | always `unread` (herald / own record flips); the Pauli part of a heralded channel is never judged | by design, undocumented | note | inline | single examples |
| A-11 | `_trailing_sites` `:182-187` | `M 0; DETECTOR rec[-1]; DEPOLARIZE1(0.1) 0; H 0` | fails: a unitary after the last measurement makes the noise non-trailing, although nothing can read it | consistent with the stated property ("used later") | note | inline | single example |
| A-12 | `_fail` data `:362-369` | — | `ineffective`, `trailing`, `unread` lists in `counter_example_data` are unbounded (one dict per site) | size of report data grows with the circuit | note | — | argument |

Totals: 4 blocking (A-01 … A-04), 3 non-blocking (A-05 … A-07), 5 notes.

---

### A-01 — re-tagging splits `MPP` products (semantic change)

**Attack.** `_tag_sites` builds each site from `item.target_groups()`
(`:156`). For `MPP`, Stim's target groups hold the Pauli targets without the
combiner targets, so `stim.CircuitInstruction("MPP", group, args)` (`:166`)
turns one product measurement into one measurement per factor.

```
R 0 1
E(0.1) X0 X1
MPP(0.01) Z0*Z1
DETECTOR rec[-1]
R 0 1
M 0 1
DETECTOR rec[-1]
DETECTOR rec[-2]
```

**Result: fail.** `E(0.1) X0 X1` is absorbed (the product reads only the
parity, then the qubits are reset). The check **passes**; with the noise
removed from the `MPP` (so it is not re-emitted) the same `E` fails
correctly. Further symptoms: `R 0 1; H 0; CX 0 1; MPP(0.01) X0*X1;
DETECTOR rec[-1]` (deterministic) returns `inconclusive: non-deterministic
detectors`; `MPP(0.1) X0*X1 Z2` has 2 measurements, its tagged copy 3.

**Verdict:** accepted defect; false pass, false fail and wrong status.
Fuzz (2,600 circuits): all 288 of 1,500 circuits with a noisy `MPP` change
measurement count, no other instruction kind changed the DEM (DEM text of the
untagged copy equal to the original's); 36 `inconclusive`, 5 false fails, 6
false passes through "seen" and 11 through "unread" — all disappear with the
fix simulated.

**Fix (not applied).** For `MPP` (any instruction whose groups can contain
products), rebuild the group with `stim.target_combiner()` between factors,
or slice `targets_copy()` by group lengths so combiners survive. Add a test
asserting `tagged.num_measurements == circuit.num_measurements` and equal
untagged DEMs.

**Verify.**
```
cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python -c "
import stim
from experimental.noise_placement import check_ineffective_noise as c, _tag_sites
t='R 0 1\nE(0.1) X0 X1\nMPP(0.01) Z0*Z1\nDETECTOR rec[-1]\nR 0 1\nM 0 1\nDETECTOR rec[-1]\nDETECTOR rec[-2]'
print(c(stim.Circuit(t)).passed, c(stim.Circuit(t.replace('MPP(0.01)','MPP'))).passed)
print(_tag_sites(stim.Circuit('MPP(0.1) X0*X1 Z2'),'',[],[0]))"
```
Expected output at `ae53fe4`: `True False`, then two `MPP` lines with `X0 X1`.

### A-02 — random-record flips are classed `unread` (false pass of the target defect)

**Attack.** The per-record probe uses `allow_gauge_detectors=True`. For a
record that is random in the noiseless circuit, Stim emits a gauge error
`error(0.5) D_k` **and keeps** every noise error that flips `D_k`. When the
noisy measurement itself causes the collapse, the gauge error even carries
that site's tag (`R 0; MX[s](0.01) 0; M 0` gives `error[s](0.5) D0 D1`).
`_record_moving_tags` takes any tag that appears as "moves a record".

Minimal circuits (each site absorbed by the docstring's own definition):

```
R 0
Z_ERROR(0.1) 0      # Z on |0>: literally the identity on the state
MX 0
```
```
RX 0
X_ERROR(0.1) 0      # X on |+>
M 0
```

**Result: fail.** Both pass (`1 site(s) that only flip measurement results`).
The docstring lists "a `Z_ERROR` … right after a Z-basis reset" as absorbed.
The treatment is also inconsistent: `R 0; X_ERROR(0.1) 0; MX 0` (same
random outcome, noise not commuting with the collapse point) **fails**, as
does E-025. Which one you get depends on Stim's backward-propagation
order, not on the physics.

Realistic seeded defect — wrong-basis data-qubit reset noise in a
Stim-generated rotated surface-code memory (rewrite the channel right after
the data reset: `RX …; Z_ERROR` → `X_ERROR` in the X memory, `R …; X_ERROR`
→ `Z_ERROR` in the Z memory; all with p = 0.003):

| Circuit | Seeded absorbed sites | Flagged at `ae53fe4` |
|---|---|---|
| rotated X memory d=3, 3 rounds | 9 (data) | **0** (check passes) |
| rotated Z memory d=3, 3 rounds | 9 data + 8 ancilla | 8 (all 9 data sites missed) |
| rotated Z memory d=5, 5 rounds | 25 data + 24 ancilla | 24 (all 25 data sites missed) |

The data sites are hidden because the first-round opposite-type stabilizer
outcomes are random and the probe counts the flip of a random record.

**Verdict:** accepted defect; false pass on the exact defect class the scope
note targets (wrong-basis reset noise). Fuzz: 5,547 site-level false passes
in 2,600 random circuits (14,920 sites), all of the form "every term's flip
vector is nonzero and inside the noiseless randomness span"; no site with a
zero flip vector was ever classed `unread` (0 cases) once A-01 is factored out.

**Fix options (not applied; maintainer choice, because both change the
`unread` contract):**

1. *Span test.* Count a probe error as record-moving only if its detector
   set is outside the GF(2) span of the gauge errors of the noiseless probe
   (noise and flip probabilities stripped, heralds → `MPAD`). Simulated by
   monkeypatch together with the A-01 fix: **0 mismatches** with the oracle
   on 2,600 circuits (15,165 sites), 0 `inconclusive`; seeded table above:
   9/9, 17/17, 49/49 flagged. Cost: the one-round circuits that the
   docstring calls `unread` (first-round ancillas of a one-round memory)
   then fail: Stim rotated Z d=3 rounds=1 → 16 sites, unrotated Z → 24,
   rotated X → 8; the scope note's 12 one-round corpus baselines would
   likely fail too (not re-run).
2. *State test (recommended to evaluate).* A Pauli site is absorbed by the
   state iff every term `P` with rate > 0 has
   `TableauSimulator.peek_observable_expectation(P) = ±1` just before the
   site in every occurrence (stabilizer group up to signs does not depend
   on random outcomes or Pauli feedback). Fail those; report the remaining
   unseen sites that only flip random records as a separate, non-failing
   class. Prototype: flags 17/17 (Z memory) and 9/9 (X memory) seeded
   sites at rounds 1 and 3, 0 sites on the clean generated circuits at
   rounds 1 and 3, and both minimal circuits above. Consequence: E-025 and
   `R 0; X_ERROR(0.1) 0; MX 0` move to the non-failing class. Evidence:
   single examples, not fuzzed.

Either way, the docstring's `absorbed` / `unread` definitions must be
rewritten to match.

**Verify.**
```
cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python -c "
import stim
from experimental.noise_placement import check_ineffective_noise as c
for t in ['R 0\nZ_ERROR(0.1) 0\nMX 0','RX 0\nX_ERROR(0.1) 0\nM 0','R 0\nX_ERROR(0.1) 0\nMX 0']:
    print(repr(t), c(stim.Circuit(t)).passed)
g=stim.Circuit.generated('surface_code:rotated_memory_x',distance=3,rounds=3,after_clifford_depolarization=0.003,before_measure_flip_probability=0.003,after_reset_flip_probability=0.003,before_round_data_depolarization=0.003)
L=str(g.flattened()).splitlines()
L=[l.replace('Z_ERROR','X_ERROR',1) if i and L[i-1].startswith('RX ') and l.startswith('Z_ERROR') else l for i,l in enumerate(L)]
print('seeded X memory passes:', c(stim.Circuit(chr(10).join(L))).passed)"
```
Expected at `ae53fe4`: `True`, `True`, `False`, `seeded X memory passes: True`.

### A-03 — huge `REPEAT` count exhausts memory before any guard

**Attack.** `_error_tags` iterates `dem.flattened()` (`:77`). Stim folds the
loop in the DEM, so the DEM build is instant, but flattening expands every
iteration. The 1,000,000-instruction guard (`_expansion_too_large`) runs only
inside the two classifiers (`:178`, `:209`), after this.

```
R 0
REPEAT 100000000 {
    X_ERROR(0.1) 0
    MR 0
    DETECTOR rec[-1]
}
```

**Result: fail.** At 10^7 iterations the check passes in 9.1 s using 1.2 GB;
at 10^8 the process was killed by the out-of-memory killer (exit 137). The
circuit has no defect at all; the main path alone is affected.

**Verdict:** accepted; crash (uncatchable kill) on a well-formed input,
contrary to claim 6.

**Fix (not applied).** Walk the DEM recursively without flattening (a
`DemRepeatBlock` body has the same tags in every iteration):
`for inst in dem: if isinstance(inst, stim.DemRepeatBlock): recurse(inst.body_copy())`.

**Verify.**
```
cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python -c "
import stim,time,resource
from experimental.noise_placement import check_ineffective_noise as c
t=time.time(); r=c(stim.Circuit('R 0\nREPEAT 10000000 {\nX_ERROR(0.1) 0\nMR 0\nDETECTOR rec[-1]\n}'))
print(r.passed, round(time.time()-t,1),'s', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,'MB')"
```
(Do not run 10^8 in a shared container.)

### A-04 — per-record probe crashes past Stim's lookback limit

**Attack.** The probe appends `DETECTOR rec[-k]` for every k up to
`num_measurements` (`:213-214`). `stim.target_rec` accepts k ≤ 16,777,215 and
raises `IndexError`, which is outside the `try` and not a `ValueError`.

```
R 0
Z_ERROR(0.1) 0
M 0
REPEAT 170000 {
    M 1 2 3 … 100
}
```

**Result: fail.** `IndexError: Need -16777215 <= lookback <= -1`, raised
after 259 s. 170,003 flattened instructions, so the documented limit does not
apply.

**Verdict:** accepted; crash (loud, but after minutes), contrary to claim 6.

**Fix (not applied).** Bound the probe by measurement count (return `None`
above a limit well below 2^24, which also fixes A-07), and catch the error
alongside `ValueError`. Better, build the probe detectors per block inside
the `REPEAT` structure, so lookbacks stay short.

**Verify.** `cd /home/user/emlint-dev && PYTHONPATH=. .venv/bin/python -c "import stim; print(stim.target_rec(-(1<<24)))"`
shows the limit. The full run is single-example evidence (259 s, ~4 GB
virtual limit).

### A-05 — the reserved tag prefix can be spoofed through gauge errors

**Attack.** Stim copies a reset's or measurement's tag onto the gauge error
it creates in the probe.

```
R 0
RX[emlint-noise-site-0] 1
Z_ERROR(0.1) 0
M 0
DETECTOR rec[-1]
M 1
```

**Result: fail.** Passes; the same circuit without the tag fails. Needs a tag
in the check's own namespace, so unlikely by accident (for example a circuit
saved after an earlier tagging pass).

**Verdict:** accepted, non-blocking.

**Fix (not applied).** Clear the tag of every non-site instruction in the
tagged copy (the result already reports original tags), or use a per-call
random prefix. Fix option 1 of A-02 also removes this case.

**Verify.** Replace the text in the A-02 command with the circuit above;
expected `True` (and `False` without `[emlint-noise-site-0]`).

### A-06 — `I_ERROR` / `II_ERROR` reported as absorbed

**Attack.** `R 0; I_ERROR[loss](0.01) 0; X_ERROR(0.1) 0; M 0; DETECTOR rec[-1]`
and `R 0 1; II_ERROR(0.1) 0 1; M 0 1; DETECTOR rec[-1]`.

**Result: fail.** Both fail with "absorbed". `I_ERROR` is Stim's no-op channel
for carrying tags (loss, leakage markers); the shipped circuit layer treats it
as effect-free (`emlint/circuits/noise.py:156`).

**Verdict:** accepted, non-blocking false fail on intentional input.

**Fix (not applied).** Exclude `I_ERROR` / `II_ERROR` from sites (count them
like zero-rate channels).

### A-07 — probe cost grows with the measurement count, not bounded

**Result.** One absorbed site plus `REPEAT n { M 1..100 }`: 20,001 records
0.35 s, 50,001 0.86 s, 200,001 3.8 s, 2,000,001 84 s. Only triggered when at
least one site is unseen. Single examples. **Fix:** as A-04 (measurement-count
limit, then `None` with the existing "not classified" message).

### A-08 … A-12 — notes

- **A-08.** `R 0 1; E(0.1) X0 X1; M 0 1; DETECTOR rec[-1] rec[-2]` passes with
  the message "only flip measurement results no detector or observable
  reads"; D0 reads both. Verdict is right (raw records change); the class
  is "flips records but no detector or observable parity". Reword.
- **A-09.** `check_ineffective_noise("X_ERROR(0.1 0\nM")` →
  `skipped: expected a stim.Circuit (got str); circuit checks do not accept a DEM`.
  Include the parse error for string input (shared helper, so other circuit
  checks too).
- **A-10.** `R 0; HERALDED_PAULI_CHANNEL_1(0,0,0,0.1) 0; M 0; DETECTOR rec[-1]`
  passes (the herald record moves), though its Pauli part is absorbed. A
  noisy measurement can fail only when its record is random. Document that
  heralded and measurement-flip sites are judged by their record only.
- **A-11.** `R 0; M 0; DETECTOR rec[-1]; DEPOLARIZE1(0.1) 0; H 0` fails;
  without the `H` it is `trailing`. Consistent with "used later", but the
  noise is unobservable; consider "no later measurement-producing or
  feedback operation" as the trailing rule.
- **A-12.** `counter_example_data` keeps one dict per site in three lists;
  cap or summarise for large circuits.

## Attacks that did not break the check

| Attack | Result | Evidence |
|---|---|---|
| Two sites with identical symptoms (`X_ERROR(0.1) 0` twice; `X_ERROR(0.1) 0 0`) — does Stim merge tags? | both seen; Stim keeps tagged errors separate | single examples |
| `E` / `ELSE_CORRELATED_ERROR` chain: tag kept per link; `E(0.1) Z0; ELSE(0.2) X0` before `M` | each link has its own tag; only the absorbed head fails | single examples + fuzz |
| Re-tagging of every non-`MPP` instruction kind in the generator (`MXX/MZZ/MYY(p)` pairs, multi-target heralded, `DEPOLARIZE2`/`PAULI_CHANNEL_2` multi-pair, inverted targets) | untagged DEM text identical to the original | fuzz, 1,212 circuits without noisy `MPP` |
| Deterministic noisy measurement on an unread record (`MPAD(0.1)`, `M(0.05)`) | `unread`, correct | single examples (also repo test) |
| Feedback `CX rec[-1] 1` carrying a flip to a later detector | seen, correct | single example + fuzz |
| Sweep bit `CX sweep[0] 0` before an absorbed `Z_ERROR` | absorbed site still fails; sweep target not counted as a qubit use | single example |
| Nested `REPEAT` with an absorbed body site; `REPEAT` site trailing only in the last iteration | fails with location; not misclassed as trailing (needs every occurrence) | single examples |
| Stim's DEM loop folding hiding a tag | none seen | fuzz (`REPEAT 2–3`) and 10^7-iteration example |
| `X_ERROR(0.5)` site | seen | single example |
| Noise right before a reset (`R; X_ERROR; R; M`) | fails (documented cause) | single example |
| Non-deterministic detector in input | `inconclusive`, message from Stim | repo test + fuzz |
| Empty circuit; `max_shown` ∈ {0, −1, True, 1.5} | `skipped` with the right reason; `max_shown = 10^9` fine | single examples |
| Zero-flip-vector (hard-absorbed) site reported as `unread` | 0 cases once A-01 is factored out | fuzz, 2,600 circuits |
| Effective site reported as absorbed, other than through A-01 | 0 cases | fuzz, 2,600 circuits |

## Fuzz summary (EMPIRICAL, seeds 0–2599 of the generator above)

| Build | Circuits | Sites | `inconclusive` | False fail | False pass |
|---|---|---|---|---|---|
| `ae53fe4` as is | 2,600 | 14,920 | 36 (all from A-01) | 5 (A-01) | 5,564 (5,547 A-02, 17 A-01) |
| A-01 fix + A-02 option 1, simulated by monkeypatch | 2,600 | 15,165 | 0 | 0 | 0 |

A script result is evidence at this scope (small random circuits, one Stim
version), not a proof of correctness for the fixed check.

## Summary

4 blocking (A-01 `MPP` split, A-02 random-record false pass incl. seeded
wrong-basis data reset noise, A-03 out-of-memory on huge `REPEAT`, A-04
lookback crash), 3 non-blocking (A-05, A-06, A-07), 5 notes —
`notes/redteam/2026-12-17-noise-placement/2026-12-17-r1/LANE_A_INEFFECTIVE.md`.
