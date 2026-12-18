"""Widen the qliff corpus: more code families, more noise pieces, more Stim families.

Follows `run_qliff_ingest_20261218.py` (same pin: qliff 1.0.0, repo commit
951aaf8) and reuses its helpers. Read that script's docstring first.

New in this campaign: a fourth intake gate, **producer consistency**.

- Under DEM semantics (independent mechanisms), each detector fires with
  probability (1 - prod(1 - 2 p_m)) / 2 over the mechanisms m that touch it,
  and each observable likewise.
- The gate compares those predictions with qliff's own sampler on the same
  noisy circuit (CONSISTENCY_SHOTS shots).
- It fails when any detector or observable is more than Z_MAX standard errors
  off, or when the per-shot total of detection events is. The variance of
  the total is the empirical one, because detectors are correlated.
- Rates are weighted by `shots.weights`. A channel sampled exactly, such as
  GAD with exact=True, returns quasi-probability shots with signed weights;
  an unweighted mean of them is biased. A first version of this gate used
  unweighted means and wrongly flagged GAD as a sampler defect. The weighted
  rates match the DEM and an independent density-matrix calculation.

A failure means the DEM and the producer's sampler disagree, not which one is
wrong. Each failure class is adjudicated against an independent oracle
(ADJUDICATIONS). The class is applied only while the gate's verdict matches
the adjudicated one, so drift is never relabelled silently.

- `leakage` and `loss`: **the DEM omits the noise**. `dem()` returns a model
  bit-identical to the no-leakage baseline, with no `Unsupported` and no
  warning, while the sampler shows 3.6x (leakage) and 9.5x (loss) more
  detection events. These DEMs are not written to the corpus.

Tiers:
- A2: new code families x the first campaign's three noise models.
- A3: new noise pieces on rotated surface d=3, d=5 and 6.6.6 color d=3.
- B2: more `stim.Circuit.generated` families translated into qliff.
  `C_XYZ` is rewritten as `S_DAG` then `H`, an exact identity checked with
  Stim tableaux. `relate` runs against the original family circuit.

Outputs:
- `workloads/qliff/widen_20261218/`: the DEMs, the Stim circuits and
  `corpus_meta.json`. Only `corpus_meta.json` is committed; the DEMs and
  circuits are regenerable and git-ignored (`--verify` rebuilds them);
- `results/QLIFF_WIDEN_20261218.json`;
- rows appended to `results/RUN_LOG.jsonl`.

Usage: python -I campaigns/run_qliff_widen_20261218.py [--verify | --compact-existing]
(needs qliff==1.0.0). --verify rebuilds the DEMs, which are not committed, and
checks each against corpus_meta.json; --compact-existing rewrites an old
results JSON in the compact layout.
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import stim

sys.path.insert(0, str(Path(__file__).resolve().parent))

import emlint  # noqa: E402
import qliff.codes as C  # noqa: E402
import qliff.noise as N  # noqa: E402
from run_qliff_ingest_20261218 import (  # noqa: E402
    COMMIT,
    LICENSE,
    PACKAGE_VERSION,
    PAPER,
    REPO_URL,
    dem_with_warnings,
    environment,
    not_passed,
    relate_passed,
    results_of,
    sha256,
    to_qliff,
)

BENCH_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = BENCH_ROOT / "workloads" / "qliff" / "widen_20261218"
RESULT_JSON = BENCH_ROOT / "results" / "QLIFF_WIDEN_20261218.json"
RUN_LOG = BENCH_ROOT / "results" / "RUN_LOG.jsonl"
CAMPAIGN = "qliff-widen-20261218"
P = 1e-3
SHOTS = 500
CONSISTENCY_SHOTS = 20_000
Z_MAX = 5.0
SEED = 20261218

_REP4 = np.array([[1, 1, 0, 0], [0, 1, 1, 0], [0, 0, 1, 1]])
CODES_A2 = {
    "toric_d3_r3": (lambda: C.toric(3), "toric code d=3 (2 logical qubits)"),
    "bacon_shor_d3_r3": (lambda: C.bacon_shor(3), "Bacon-Shor [[9,1,3]]"),
    "bacon_shor_d5_r3": (lambda: C.bacon_shor(5), "Bacon-Shor [[25,1,5]]"),
    "hgp_rep4_r3": (
        lambda: C.hypergraph_product(_REP4),
        "hypergraph product of the length-4 repetition code",
    ),
    "triangular_d3_r3": (
        lambda: C.triangular(3),
        "surface code on a triangular torus d=3",
    ),
    "kagome_d3_r3": (
        lambda: C.kagome(3),
        "kagome code d=3 (triangular, checks swapped)",
    ),
    "hex_color_d3_r3": (lambda: C.hex_color(3), "6.6.6 color code on a torus d=3"),
    "cdsc_d3_r3": (lambda: C.cdsc(3), "Clifford-deformed surface code d=3 (xzzx)"),
    "cdsc_d5_r3": (lambda: C.cdsc(5), "Clifford-deformed surface code d=5 (xzzx)"),
    "bb_gross_r3": (
        lambda: C.bivariate_bicycle(12, 6),
        "bivariate-bicycle gross code [[144,12,12]]",
    ),
}
NOISE_A2 = {
    "pauli": (
        lambda: N.Depolarize(P) + N.Readout(P),
        "Depolarize(1e-3) + Readout(1e-3)",
    ),
    "readout_asym": (
        lambda: N.Depolarize(P) + N.Readout(0.002, 0.01),
        "Depolarize(1e-3) + Readout(p01=0.002, p10=0.01)",
    ),
    "damping": (
        lambda: N.Depolarize(P) + N.AD(t1=100e-6, tphi=80e-6),
        "Depolarize(1e-3) + AD(t1=100e-6, tphi=80e-6)",
    ),
}
# The gross code's DEMs are about 0.9 MB each, so it gets the control and one
# non-Pauli model only.
A2_SKIP = {("bb_gross_r3", "readout_asym")}

CODES_A3 = {
    "surface_d3_r3": (
        lambda: C.surface(3).memory(rounds=3),
        "rotated surface code d=3",
    ),
    "surface_d5_r5": (
        lambda: C.surface(5).memory(rounds=5),
        "rotated surface code d=5",
    ),
    "hex_color_d3_r3": (
        lambda: C.hex_color(3).memory(rounds=3),
        "6.6.6 color code on a torus d=3",
    ),
}
NOISE_A3 = {
    "crosstalk": (
        lambda: N.Depolarize(P) + N.Crosstalk(P),
        "Depolarize(1e-3) + Crosstalk(1e-3, ZZ)",
    ),
    "drift": (
        lambda: N.Depolarize(P) + N.Drift(0.5),
        "Depolarize(1e-3) + Drift(0.5, linear)",
    ),
    "gad": (
        lambda: N.Depolarize(P) + N.GAD(P, p=0.9),
        "Depolarize(1e-3) + GAD(1e-3, p=0.9, exact)",
    ),
    "reset_fail": (
        lambda: N.Depolarize(P) + N.Reset(0.002, 0.01),
        "Depolarize(1e-3) + Reset(0.002, 0.01)",
    ),
    "si1000": (lambda: N.SI1000(P), "SI1000(1e-3)"),
    "off": (lambda: N.Depolarize(P) + N.Off(P), "Depolarize(1e-3) + Off(1e-3)"),
    "dephase_t2": (
        lambda: N.Depolarize(P) + N.Dephase(t2=50e-6),
        "Depolarize(1e-3) + Dephase(t2=50e-6)",
    ),
    "coupler": (
        lambda: N.Depolarize(P) + N.Coupler(P, 1e-6, xx=0.5, zz=0.5),
        "Depolarize(1e-3) + Coupler(1e-3, memory=1e-6, xx=0.5, zz=0.5)",
    ),
    "zz": (lambda: N.Depolarize(P) + N.ZZ(1e5), "Depolarize(1e-3) + ZZ(zeta=1e5)"),
    "stark": (
        lambda: N.Depolarize(P) + N.Stark(0.05),
        "Depolarize(1e-3) + Stark(0.05)",
    ),
    "detune": (
        lambda: N.Depolarize(P) + N.Detune(1e5),
        "Depolarize(1e-3) + Detune(sigma=1e5)",
    ),
    "turn": (
        lambda: N.Depolarize(P) + N.Turn(0.03, "X"),
        "Depolarize(1e-3) + Turn(0.03, X)",
    ),
    "leakage": (
        lambda: N.Depolarize(P) + N.Leakage(P),
        "Depolarize(1e-3) + Leakage(1e-3)",
    ),
    "loss": (lambda: N.Depolarize(P) + N.Loss(P), "Depolarize(1e-3) + Loss(1e-3)"),
}

DIFFERENTIAL = [
    ("repetition_code:memory", 3),
    ("repetition_code:memory", 5),
    ("repetition_code:memory", 7),
    ("surface_code:unrotated_memory_x", 3),
    ("surface_code:unrotated_memory_z", 3),
    ("surface_code:unrotated_memory_x", 5),
    ("surface_code:unrotated_memory_z", 5),
    ("surface_code:rotated_memory_x", 7),
    ("surface_code:rotated_memory_z", 7),
    ("color_code:memory_xyz", 3),
    ("color_code:memory_xyz", 5),
]

# Consistency-gate failures, adjudicated against an independent oracle (see the
# module docstring). keep: whether the DEM is written to the corpus.
ADJUDICATIONS = {
    "leakage": {
        "verdict": "dem_omits_noise",
        "keep": False,
        "note": (
            "dem() returns a model bit-identical to the no-leakage baseline, with "
            "no Unsupported and no warning, while qliff's sampler shows the noise "
            "(surface d=3 Z, Leakage(1e-2): detection rate 0.0081 -> 0.0289). "
            "The DEM silently omits leakage; not written to the corpus."
        ),
    },
    "loss": {
        "verdict": "dem_omits_noise",
        "keep": False,
        "note": (
            "dem() returns a model bit-identical to the no-loss baseline, with no "
            "Unsupported and no warning, while qliff's sampler shows the noise "
            "(surface d=3 Z, Loss(1e-2): detection rate 0.0081 -> 0.0771). The "
            "DEM silently omits atom loss; not written to the corpus."
        ),
    },
}


# Consistency failures seen on the first run with no oracle to say which side is
# wrong. All are coherent pieces, which qliff's DEM prices as an incoherent
# approximation (paper: interference kept to fourth order). Excluded from the
# corpus. Any inconsistency outside this set fails the run.
EXPECTED_INCONSISTENT = {
    "noise_surface_d5_r5_x_zz",
    "noise_hex_color_d3_r3_x_zz",
    "noise_hex_color_d3_r3_z_stark",
    "noise_hex_color_d3_r3_x_turn",
}
COHERENT = {"zz", "stark", "detune", "turn"}
COHERENT_NOTE = (
    "Coherent noise piece: qliff's DEM is an incoherent approximation of it "
    "(interference kept to fourth order). This entry agrees with qliff's "
    "sampler within 5 standard errors at 20000 shots; the same family of "
    "pieces fails that gate on some other code and basis combinations of this "
    "campaign (see EXPECTED_INCONSISTENT)."
)


def predicted(dem: Any) -> tuple[np.ndarray, np.ndarray]:
    """Per-detector and per-observable firing probability under independent mechanisms."""
    ld = np.zeros(dem.num_detectors)
    lo = np.zeros(dem.num_observables)
    for p, ds, os in dem.mechanisms:
        if p <= 0:
            continue
        w = np.log(abs(1.0 - 2.0 * p)) if p != 0.5 else -np.inf
        for d in ds:
            ld[d] += w
        for o in os:
            lo[o] += w
    return (1 - np.exp(ld)) / 2, (1 - np.exp(lo)) / 2


def consistency(circuit: Any, dem: Any) -> dict[str, Any]:
    """Compare DEM-predicted rates with qliff's sampler.

    A channel sampled exactly (for example GAD with exact=True) returns
    quasi-probability shots with signed weights (`shots.weighted`). The rates
    and their variances are then weighted means; an unweighted mean of such
    shots is biased.
    """
    qd, qo = predicted(dem)
    shots = circuit.sample(CONSISTENCY_SHOTS, seed=SEED)
    w = np.asarray(shots.weights, dtype=float)
    wd = w[:, None] * shots.detectors
    wo = w[:, None] * shots.observables
    od, oo = wd.mean(0), wo.mean(0)

    def z(wx: np.ndarray, o: np.ndarray, q: np.ndarray) -> np.ndarray:
        var = np.maximum((wx**2).mean(0) - o**2, q * (1 - q))
        sd = np.sqrt(np.maximum(var, 1 / CONSISTENCY_SHOTS) / CONSISTENCY_SHOTS)
        return (o - q) / sd

    zd, zo = z(wd, od, qd), z(wo, oo, qo)
    total = w * shots.detectors.sum(1)
    agg = (total.mean() - qd.sum()) / max(
        total.std(ddof=1) / np.sqrt(CONSISTENCY_SHOTS), 1e-12
    )
    out = {
        "shots": CONSISTENCY_SHOTS,
        "seed": SEED,
        "signed_weights": bool(shots.weighted),
        "max_abs_z_detector": float(np.abs(zd).max()) if len(zd) else 0.0,
        "max_abs_z_observable": float(np.abs(zo).max()) if len(zo) else 0.0,
        "aggregate_z": float(agg),
        "relative_deviation": float(od.sum() / qd.sum() - 1) if qd.sum() > 0 else None,
    }
    out["passed"] = (
        max(
            out["max_abs_z_detector"],
            out["max_abs_z_observable"],
            abs(out["aggregate_z"]),
        )
        <= Z_MAX
    )
    return out


def native(
    tier: str,
    code_id: str,
    memory: Any,
    description: str,
    noise_id: str,
    noise: Any,
    spec: str,
) -> list[dict]:
    rows = []
    for basis in ("X", "Z"):
        bare = memory[basis]
        s = bare.sample(SHOTS, seed=SEED)
        events, flips = int(s.detectors.sum()), int(s.observables.sum())
        entry_id = f"{tier}_{code_id}_{basis.lower()}_{noise_id}"
        noisy = bare.noise(noise())
        dem, warns = dem_with_warnings(noisy)
        cons = consistency(noisy, dem)
        adj = ADJUDICATIONS.get(noise_id)
        structural_ok = events == 0 and flips == 0 and len(dem.gauge) == 0 and not warns
        if cons["passed"]:
            status = "unexpected_consistency_pass" if adj else "consistent"
            keep = structural_ok and not adj
        else:
            status = (
                adj["verdict"]
                if adj
                else (
                    "inconsistent_excluded"
                    if entry_id in EXPECTED_INCONSISTENT
                    else "inconsistent_unadjudicated"
                )
            )
            keep = structural_ok and bool(adj and adj["keep"])
        row: dict[str, Any] = {
            "id": entry_id,
            "tier": tier,
            "code": code_id,
            "basis": basis,
            "noise_id": noise_id,
            "noise": spec,
            "description": description,
            "gates": {
                "noiseless_detection_events": events,
                "noiseless_observable_flips": flips,
                "gauge_detectors": [int(g) for g in dem.gauge],
                "qliff_warnings": warns,
                "consistency": cons,
            },
            "consistency_status": status,
            "kept": keep,
            "mechanisms": len(dem),
            "detectors": dem.num_detectors,
            "observables": dem.num_observables,
            "max_degree": dem.max_degree(),
        }
        if keep:
            text = dem.text()
            path = OUT_DIR / f"{entry_id}.dem"
            path.write_text(text, encoding="utf-8")
            report = emlint.check(stim.DetectorErrorModel(text))
            row.update(
                file=str(path.relative_to(BENCH_ROOT)),
                dem_sha256=sha256(text.encode()),
                emlint_not_passed=not_passed(report),
                emlint_results=results_of(report),
            )
        rows.append(row)
        print(
            entry_id,
            status,
            "kept" if keep else "not kept",
            row.get("emlint_not_passed", ""),
            flush=True,
        )
    return rows


def rewrite_for_qliff(circuit: stim.Circuit) -> stim.Circuit:
    """Rewrite gates qliff lacks into ones it has, exactly.

    - C_XYZ becomes S_DAG then H, and C_ZYX becomes H then S (checked with
      stim.Tableau).
    - MY(p) becomes Z_ERROR(p), then S_DAG H M H S: rotate the Y basis to Z,
      read, and rotate back. A Z error flips a Y reading.

    The caller asserts that Stim's DEM is unchanged by the rewrite.
    """
    out = stim.Circuit()
    for op in circuit.flattened():
        t = op.targets_copy()
        if op.name == "C_XYZ":
            out.append("S_DAG", t)
            out.append("H", t)
        elif op.name == "C_ZYX":
            out.append("H", t)
            out.append("S", t)
        elif op.name == "MY":
            args = op.gate_args_copy()
            if args and args[0] > 0:
                out.append("Z_ERROR", t, args[0])
            for g in ("S_DAG", "H"):
                out.append(g, t)
            out.append("M", t)
            for g in ("H", "S"):
                out.append(g, t)
        else:
            out.append(op)
    return out


def canonical(dem: stim.DetectorErrorModel) -> dict:
    out: dict = {}
    for inst in dem.flattened():
        if inst.type != "error":
            continue
        d, o = set(), set()
        for t in inst.targets_copy():
            if t.is_relative_detector_id():
                d ^= {t.val}
            elif t.is_logical_observable_id():
                o ^= {t.val}
        k = (tuple(sorted(d)), tuple(sorted(o)))
        p, q = inst.args_copy()[0], out.get(k, 0.0)
        out[k] = q + p - 2 * q * p
    return out


def differential() -> list[dict]:
    rows = []
    for task, d in DIFFERENTIAL:
        circuit = stim.Circuit.generated(
            task,
            distance=d,
            rounds=d,
            after_clifford_depolarization=P,
            before_round_data_depolarization=P,
            before_measure_flip_probability=P,
            after_reset_flip_probability=P,
        )
        rewritten = rewrite_for_qliff(circuit)
        a, b = canonical(circuit.detector_error_model()), canonical(
            rewritten.detector_error_model()
        )
        if set(a) != set(b) or any(abs(a[k] - b[k]) > 1e-12 for k in a):
            raise AssertionError(f"rewrite changed Stim's DEM for {task} d={d}")
        family = task.split(":")[0] + "_" + task.split(":")[1]
        entry_id = f"differential_{family}_d{d}_r{d}"
        dem, warns = dem_with_warnings(to_qliff(rewritten))
        text = dem.text()
        (OUT_DIR / f"{entry_id}.stim").write_text(str(circuit), encoding="utf-8")
        path = OUT_DIR / f"{entry_id}.qliff.dem"
        path.write_text(text, encoding="utf-8")
        qdem = stim.DetectorErrorModel(text)
        derived = {"relation_intent": "derived"}
        relation = {
            "support_faithful": relate_passed(
                qdem, circuit, context={"relation_intent": "support_faithful"}
            ),
        }
        for k in (0.5, 0.4):
            relation[f"derived_relative_{k}p"] = relate_passed(
                qdem,
                circuit,
                context=derived,
                probability_tolerance=k * P,
                probability_tolerance_mode="relative",
            )
        report = emlint.check(qdem)
        expected = (
            relation["support_faithful"]["all_passed"]
            and relation["derived_relative_0.5p"]["all_passed"]
        )
        rows.append(
            {
                "id": entry_id,
                "tier": "differential",
                "stim_task": task,
                "distance": d,
                "rounds": d,
                "p": P,
                "rewritten_for_qliff": sorted(
                    {op.name for op in circuit.flattened()} & {"C_XYZ", "C_ZYX", "MY"}
                ),
                "file": str(path.relative_to(BENCH_ROOT)),
                "dem_sha256": sha256(text.encode()),
                "circuit_sha256": sha256(str(circuit).encode()),
                "mechanisms": len(dem),
                "qliff_warnings": warns,
                "relate": relation,
                "relate_as_expected": expected,
                "emlint_not_passed": not_passed(report),
                "emlint_results": results_of(report),
                "kept": True,
            }
        )
        print(
            entry_id,
            {k: v["all_passed"] for k, v in relation.items()},
            not_passed(report),
            flush=True,
        )
    return rows


# Human adjudications of emlint findings on kept entries, keyed by id prefix.
# Applied only while the failing verdicts are exactly the adjudicated ones.
FINDING_ADJUDICATIONS: dict[str, dict[str, Any]] = {
    "native_hex_color_d3_r3_": {
        "verdicts": ["correctability:verdict"],
        "adjudication": "expected_structure",
        "ledger": "emlint-dev notes/audits/FINDINGS_LEDGER.md E-028",
        "note": (
            "qliff's 6.6.6 color code d=3 has circuit distance <= 2 (a weight-2 "
            "undetectable-logical witness against d=3): the hook pattern of E-012 "
            "in qliff's own circuit. Adjudicated EXPECTED STRUCTURE by the "
            "maintainer, 2026-12-18."
        ),
    },
    "noise_hex_color_d3_r3_": {
        "verdicts": ["correctability:verdict"],
        "adjudication": "expected_structure",
        "ledger": "emlint-dev notes/audits/FINDINGS_LEDGER.md E-028",
        "note": (
            "qliff's 6.6.6 color code d=3 has circuit distance <= 2 (a weight-2 "
            "undetectable-logical witness against d=3): the hook pattern of E-012 "
            "in qliff's own circuit. Adjudicated EXPECTED STRUCTURE by the "
            "maintainer, 2026-12-18."
        ),
    },
    "differential_color_code_memory_xyz_d3_": {
        "verdicts": ["correctability:verdict"],
        "adjudication": "expected_structure",
        "ledger": "emlint-dev notes/audits/FINDINGS_LEDGER.md E-012",
        "note": (
            "Stim's color_code:memory_xyz has circuit distance about (d+1)/2 "
            "(hook errors from one ancilla per plaquette); qliff's translation "
            "of the same circuit carries the same structure, as it should."
        ),
    },
}


def corpus_meta(rows: list[dict]) -> dict[str, Any]:
    meta = {}
    for r in rows:
        if not r["kept"]:
            continue
        clean = all(s.endswith(":skipped") for s in r["emlint_not_passed"])
        if r["tier"] == "differential":
            description = f"{r['stim_task']} d={r['distance']} r={r['rounds']} p={r['p']}, translated into qliff"
        else:
            description = f"{r['description']}, {r['basis']} memory, noise {r['noise']}"
        entry = {
            "file": r["file"],
            "compiler": "qliff",
            "compiler_version": PACKAGE_VERSION,
            "compiler_commit": COMMIT,
            "circuit_description": description,
            "known_correct": True,
            "expected_result": "all_pass" if clean else "pending_adjudication",
            "bug_class_exercised": None,
            "adjudication": "clean" if clean else None,
            "dem_sha256": r["dem_sha256"],
        }
        adj = ADJUDICATIONS.get(r.get("noise_id", ""))
        if adj and r.get("consistency_status") == adj["verdict"]:
            entry["note"] = adj["note"]
        if r.get("noise_id") in COHERENT:
            entry["note"] = COHERENT_NOTE
        verdicts = sorted(s for s in r["emlint_not_passed"] if s.endswith(":verdict"))
        fa = next(
            (v for k, v in FINDING_ADJUDICATIONS.items() if r["id"].startswith(k)), None
        )
        if fa and not clean and verdicts == fa["verdicts"]:
            entry.update(
                expected_result="known_findings",
                adjudication=fa["adjudication"],
                ledger=fa["ledger"],
                note=(entry.get("note", "") + " " + fa["note"]).strip(),
            )
        meta[r["id"]] = entry
    return meta


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = environment()
    if env["qliff"] != PACKAGE_VERSION:
        print(
            f"expected qliff {PACKAGE_VERSION}, found {env['qliff']}", file=sys.stderr
        )
        return 3
    warnings.simplefilter("ignore", RuntimeWarning)
    start = time.perf_counter()
    rows: list[dict] = []
    for code_id, (build, description) in CODES_A2.items():
        memory = build().memory(rounds=3)
        for noise_id, (noise, spec) in NOISE_A2.items():
            if (code_id, noise_id) in A2_SKIP:
                continue
            rows += native(
                "native", code_id, memory, description, noise_id, noise, spec
            )
    for code_id, (build, description) in CODES_A3.items():
        memory = build()
        for noise_id, (noise, spec) in NOISE_A3.items():
            rows += native("noise", code_id, memory, description, noise_id, noise, spec)
    rows += differential()
    wall = time.perf_counter() - start
    write_meta(OUT_DIR / "corpus_meta.json", corpus_meta(rows))
    report = {
        "campaign": CAMPAIGN,
        "purpose": "producer audit and corpus intake; not input to check promotion",
        "source": {
            "repo": REPO_URL,
            "commit": COMMIT,
            "package": f"qliff=={PACKAGE_VERSION}",
            "license": LICENSE,
            "paper": PAPER,
            "code_executed": True,
        },
        "environment": env,
        "p": P,
        "shots_per_noiseless_gate": SHOTS,
        "consistency": {"shots": CONSISTENCY_SHOTS, "seed": SEED, "z_max": Z_MAX},
        "wall_seconds": wall,
        "cases": rows,
    }
    write_report(RESULT_JSON, compact_report(report))
    with RUN_LOG.open("a", encoding="utf-8") as log:
        for r in rows:
            if not r["kept"]:
                continue
            log.write(
                json.dumps(
                    {
                        "id": f"{CAMPAIGN}-{r['id']}",
                        "command": f"campaigns/run_qliff_widen_20261218.py: {r['tier']}",
                        "environment": env,
                        "input_hashes": {"dem": r["dem_sha256"]},
                        "emlint_not_passed": r["emlint_not_passed"],
                        "timestamp": "20261218",
                        "complete": True,
                        "stdout_path": str(RESULT_JSON.relative_to(BENCH_ROOT)),
                    }
                )
                + "\n"
            )
    kept = sum(r["kept"] for r in rows)
    unadjudicated = [
        r["id"]
        for r in rows
        if r.get("consistency_status")
        in ("inconsistent_unadjudicated", "unexpected_consistency_pass")
    ]
    findings = [
        r["id"]
        for r in rows
        if r["kept"] and not all(s.endswith(":skipped") for s in r["emlint_not_passed"])
    ]
    print(
        f"{len(rows)} entries, {kept} kept, {len(unadjudicated)} unadjudicated consistency results, {len(findings)} with emlint findings"
    )
    for i in unadjudicated:
        print("  consistency:", i)
    for i in findings:
        print("  finding:", i)
    return 1 if unadjudicated else 0


def write_meta(path: Path, meta: dict[str, Any]) -> None:
    """corpus_meta.json with one entry per line, to keep the committed file small."""
    lines = ",\n".join(
        f"  {json.dumps(k)}: {json.dumps(v, separators=(',', ':'), ensure_ascii=False)}"
        for k, v in meta.items()
    )
    path.write_text("{\n" + lines + "\n}\n", encoding="utf-8")


def compact_report(report: dict[str, Any]) -> dict[str, Any]:
    """Keep non-passing check results in full. A pass keeps its name, status
    and severity. A skip points into a shared `skip_reasons` table."""
    reasons: dict[str, str] = {}
    keys: dict[str, str] = {}

    def record(r: dict[str, Any]) -> dict[str, Any]:
        if r.get("passed"):
            return {k: r[k] for k in ("name", "status", "severity")}
        if r.get("status") == "skipped":
            msg = r.get("message") or ""
            if msg not in keys:
                keys[msg] = f"s{len(keys)}"
                reasons[keys[msg]] = msg
            return {"name": r["name"], "status": "skipped", "reason": keys[msg]}
        return r

    out = dict(report)
    out["cases"] = [
        (
            {**c, "emlint_results": [record(r) for r in c["emlint_results"]]}
            if "emlint_results" in c
            else c
        )
        for c in report["cases"]
    ]
    out["skip_reasons"] = reasons
    return out


def write_report(path: Path, report: dict[str, Any]) -> None:
    """The header indented, then one case per line."""
    head = {k: v for k, v in report.items() if k != "cases"}
    text = json.dumps(head, indent=1)[:-2]
    lines = ",\n".join(
        json.dumps(c, separators=(",", ":"), ensure_ascii=False)
        for c in report["cases"]
    )
    path.write_text(f'{text},\n "cases": [\n{lines}\n ]\n}}\n', encoding="utf-8")


def compact_existing() -> int:
    """Rewrite RESULT_JSON in the compact layout, recording the sha256 it came from."""
    raw = RESULT_JSON.read_bytes()
    report = json.loads(raw)
    if "skip_reasons" in report:
        print("already compact")
        return 0
    report["compacted_from"] = sha256(raw)
    write_report(RESULT_JSON, compact_report(report))
    print(f"compacted {len(raw)} -> {RESULT_JSON.stat().st_size} bytes")
    return 0


def verify() -> int:
    """Rebuild every DEM in corpus_meta.json (and the differential Stim
    circuits) into OUT_DIR, and check each DEM against its recorded sha256.
    The DEMs are not committed; this is how a reader gets them back."""
    meta = json.loads((OUT_DIR / "corpus_meta.json").read_text(encoding="utf-8"))
    warnings.simplefilter("ignore")
    built: dict[str, str] = {}

    def keep(entry_id: str, text: str) -> None:
        if entry_id in meta:
            (BENCH_ROOT / meta[entry_id]["file"]).write_text(text, encoding="utf-8")
            built[entry_id] = sha256(text.encode())

    for tier, codes, noises, skip, wrap in (
        ("native", CODES_A2, NOISE_A2, A2_SKIP, lambda m: m.memory(rounds=3)),
        ("noise", CODES_A3, NOISE_A3, set(), lambda m: m),
    ):
        for code_id, (build, _) in codes.items():
            memory = wrap(build())
            for noise_id, (noise, _) in noises.items():
                if (code_id, noise_id) in skip:
                    continue
                for basis in ("X", "Z"):
                    entry_id = f"{tier}_{code_id}_{basis.lower()}_{noise_id}"
                    if entry_id in meta:
                        keep(entry_id, memory[basis].noise(noise()).dem().text())
    for task, d in DIFFERENTIAL:
        circuit = stim.Circuit.generated(
            task,
            distance=d,
            rounds=d,
            after_clifford_depolarization=P,
            before_round_data_depolarization=P,
            before_measure_flip_probability=P,
            after_reset_flip_probability=P,
        )
        family = task.split(":")[0] + "_" + task.split(":")[1]
        entry_id = f"differential_{family}_d{d}_r{d}"
        (OUT_DIR / f"{entry_id}.stim").write_text(str(circuit), encoding="utf-8")
        keep(entry_id, to_qliff(rewrite_for_qliff(circuit)).dem().text())
    missing = sorted(set(meta) - set(built))
    wrong = sorted(k for k in built if built[k] != meta[k]["dem_sha256"])
    print(
        f"{len(built)} of {len(meta)} DEMs rebuilt; {len(wrong)} hash mismatches; {len(missing)} missing"
    )
    for k in wrong + missing:
        print("  ", k)
    return 0 if not wrong and not missing else 1


if __name__ == "__main__":
    if "--verify" in sys.argv[1:]:
        sys.exit(verify())
    if "--compact-existing" in sys.argv[1:]:
        sys.exit(compact_existing())
    sys.exit(main())
