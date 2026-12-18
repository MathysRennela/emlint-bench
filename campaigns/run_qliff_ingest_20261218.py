"""Ingest qliff DEMs into the corpus: a non-Pauli producer and a Stim differential.

Source: qliff 1.0.0 (https://github.com/plutoniumm/qliff, PyPI `qliff`, MIT),
paper arXiv:2612.26838v1 (Seksaria and Prabhakar, 2026). The repository was
reviewed at commit 951aaf8. Its Cargo.toml then read 1.0.0-rc.1, while the
wheel on PyPI reads 1.0.0, so the wheel version is the pin.

Why this source. qliff builds DEMs without a Pauli twirl: it prices amplitude
damping, asymmetric readout and reset branches by the noiseless state they
meet, to second order in the rates. No `stim.Circuit.generated` baseline can
produce such a DEM. qliff is also an independent producer: its backward sweep
is a Rust implementation of its own, not a Stim call.

Tier A (`native`): qliff's own code builders under three noise models.
- `pauli`: Depolarize(1e-3) + Readout(1e-3), the control.
- `readout_asym`: Depolarize(1e-3) + Readout(0.002, 0.01).
- `damping`: Depolarize(1e-3) + AD(t1=100us, tphi=80us).
An entry is kept only if it passes all three gates:
- with no noise, SHOTS shots give zero detection events and zero observable
  flips;
- `dem.gauge` is empty (qliff accepts random detectors and can redefine a
  detector as a product of others; see notes/design/LESSONS_FROM_QLIFF.md in
  emlint);
- `dem()` raises no warning.
Each kept DEM is written as qliff's Stim-format text and run through
`emlint.check`.

Tier B (`differential`): the same `stim.Circuit.generated` circuit goes to both
producers. A Stim circuit becomes a qliff circuit instruction by instruction;
a measurement flip M(p) becomes X_ERROR(p) followed by M, which gives the same
DEM. `emlint.relate` then runs twice.
- Under `relation_intent=support_faithful` it must pass: the mechanism
  supports are equal.
- Under `relation_intent=derived`, with a relative probability tolerance, it
  must pass at 0.5p and fail at 0.4p. qliff adds the branches of a channel
  where Stim makes them independent, which puts its rates up to 7p/15 (derived)
  below Stim's under DEPOLARIZE2(p).

Outputs:
- `workloads/qliff/`: the DEMs, the Stim circuits of tier B, and
  `corpus_meta.json`. Only `corpus_meta.json` is committed; the DEMs and
  circuits are regenerable and git-ignored (`--verify` rebuilds them);
- `results/QLIFF_INGEST_20261218.json`;
- one line per entry appended to `results/RUN_LOG.jsonl`.

Usage: python -I campaigns/run_qliff_ingest_20261218.py [--verify]   (needs qliff==1.0.0)
--verify rebuilds the DEMs and circuits, which are not committed, and checks
each DEM against the sha256 recorded in corpus_meta.json.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import time
import warnings
from pathlib import Path
from typing import Any

import stim

import emlint
import qliff
from qliff import Circuit
from qliff.codes import bivariate_bicycle, repetition, surface
from qliff.noise import AD, Depolarize, Readout

BENCH_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = BENCH_ROOT / "workloads" / "qliff"
RESULT_JSON = BENCH_ROOT / "results" / "QLIFF_INGEST_20261218.json"
RUN_LOG = BENCH_ROOT / "results" / "RUN_LOG.jsonl"
CAMPAIGN = "qliff-ingest-20261218"
REPO_URL = "https://github.com/plutoniumm/qliff"
COMMIT = "951aaf82f781ef0c834644c231cdee6a0cd5a382"
PACKAGE_VERSION = "1.0.0"
PAPER = "arXiv:2612.26838v1"
LICENSE = "MIT"
SHOTS = 500
P = 1e-3

NOISE = {
    "pauli": lambda: Depolarize(P) + Readout(P),
    "readout_asym": lambda: Depolarize(P) + Readout(0.002, 0.01),
    "damping": lambda: Depolarize(P) + AD(t1=100e-6, tphi=80e-6),
}
NOISE_SPEC = {
    "pauli": "Depolarize(1e-3) + Readout(1e-3)",
    "readout_asym": "Depolarize(1e-3) + Readout(p01=0.002, p10=0.01)",
    "damping": "Depolarize(1e-3) + AD(t1=100e-6, tphi=80e-6)",
}
CODES = {
    "surface_d3_r3": (lambda: surface(3).memory(rounds=3), "rotated surface code d=3"),
    "surface_d5_r5": (lambda: surface(5).memory(rounds=5), "rotated surface code d=5"),
    "repetition_d5_r5": (lambda: repetition(5).memory(rounds=5), "repetition code d=5"),
    "bb_default_r3": (
        lambda: bivariate_bicycle().memory(rounds=3),
        "qliff's default bivariate-bicycle code",
    ),
}
DIFFERENTIAL = [
    ("surface_code:rotated_memory_x", 3),
    ("surface_code:rotated_memory_z", 3),
    ("surface_code:rotated_memory_x", 5),
    ("surface_code:rotated_memory_z", 5),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def environment() -> dict[str, Any]:
    from importlib.metadata import version

    module_dir = Path(emlint.__file__).resolve().parent
    git = ["git", "-C", str(module_dir)]
    head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True)
    dirty = subprocess.run(
        [*git, "status", "--porcelain"], capture_output=True, text=True
    )
    tree = (
        f"dev tree {head.stdout.strip()}"
        + (" (uncommitted changes)" if dirty.stdout.strip() else "")
        if head.returncode == 0
        else "installed release"
    )
    return {
        "emlint": tree,
        "emlint_pyproject_version": version("emlint"),
        "emlint_module": str(module_dir / "__init__.py"),
        "qliff": getattr(qliff, "__version__", "?"),
        "stim": stim.__version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
    }


def results_of(report: Any) -> list[dict[str, Any]]:
    return [
        {
            "name": r.name,
            "passed": r.passed,
            "status": r.status,
            "severity": r.severity,
            "message": r.message,
        }
        for r in report.results
    ]


def not_passed(report: Any) -> list[str]:
    return sorted(f"{r.name}:{r.status}" for r in report.results if not r.passed)


def dem_with_warnings(circuit: Any) -> tuple[Any, list[str]]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        dem = circuit.dem()
    return dem, [str(w.message) for w in caught]


# ---------------------------------------------------------------- tier A


def native_entries() -> list[dict[str, Any]]:
    out = []
    for code_id, (build, description) in CODES.items():
        memory = build()
        for basis in ("X", "Z"):
            bare = memory[basis]
            shots = bare.sample(SHOTS, seed=20261218)
            noiseless_events = int(shots.detectors.sum())
            noiseless_flips = int(shots.observables.sum())
            for noise_id, noise in NOISE.items():
                entry_id = f"native_{code_id}_{basis.lower()}_{noise_id}"
                dem, warns = dem_with_warnings(bare.noise(noise()))
                gates = {
                    "noiseless_detection_events": noiseless_events,
                    "noiseless_observable_flips": noiseless_flips,
                    "gauge_detectors": [int(g) for g in dem.gauge],
                    "qliff_warnings": warns,
                }
                kept = (
                    noiseless_events == 0
                    and noiseless_flips == 0
                    and len(dem.gauge) == 0
                    and not warns
                )
                record: dict[str, Any] = {
                    "id": entry_id,
                    "tier": "native",
                    "code": code_id,
                    "basis": basis,
                    "noise": NOISE_SPEC[noise_id],
                    "gates": gates,
                    "kept": kept,
                }
                if kept:
                    text = dem.text()
                    path = OUT_DIR / f"{entry_id}.dem"
                    path.write_text(text, encoding="utf-8")
                    t = time.perf_counter()
                    report = emlint.check(stim.DetectorErrorModel(text))
                    record.update(
                        file=str(path.relative_to(BENCH_ROOT)),
                        dem_sha256=sha256(text.encode()),
                        mechanisms=len(dem),
                        detectors=dem.num_detectors,
                        observables=dem.num_observables,
                        max_degree=dem.max_degree(),
                        emlint_seconds=time.perf_counter() - t,
                        emlint_not_passed=not_passed(report),
                        emlint_results=results_of(report),
                        description=description,
                    )
                out.append(record)
                print(
                    entry_id,
                    "kept" if kept else "DROPPED",
                    record.get("emlint_not_passed"),
                )
    return out


# ---------------------------------------------------------------- tier B

_PASS = {"H", "S", "S_DAG", "X", "Y", "Z", "CX", "CNOT", "CZ", "SWAP"}
_NOISE = {"X_ERROR", "Y_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2"}
_SKIP = {"TICK", "QUBIT_COORDS", "SHIFT_COORDS"}


def to_qliff(circuit: stim.Circuit) -> Circuit:
    """Translate the Pauli subset that `stim.Circuit.generated` emits."""
    c = Circuit(circuit.num_qubits)
    nrec = 0
    for op in circuit.flattened():
        name, args = op.name, op.gate_args_copy()
        qs = [t.value for t in op.targets_copy() if t.is_qubit_target]
        if name in _SKIP:
            continue
        if name in _PASS:
            c.append(name, qs)
        elif name in _NOISE:
            if args[0] > 0:
                step = 2 if name == "DEPOLARIZE2" else len(qs)
                for i in range(0, len(qs), step):
                    c.append(name, qs[i : i + step], args[0])
        elif name in ("R", "RZ"):
            c.append("R", qs)
        elif name == "RX":
            c.append("R", qs).append("H", qs)
        elif name in ("M", "MZ", "MX", "MR", "MRZ", "MRX"):
            x = name in ("MX", "MRX")
            if args and args[0] > 0:
                c.append("Z_ERROR" if x else "X_ERROR", qs, args[0])
            if name in ("M", "MZ", "MX"):
                c.append("MX" if x else "M", qs)
            elif x:
                c.append("H", qs).append("MR", qs).append("H", qs)
            else:
                c.append("MR", qs)
            nrec += len(qs)
        elif name == "DETECTOR":
            c.detector(*[nrec + t.value for t in op.targets_copy()])
        elif name == "OBSERVABLE_INCLUDE":
            c.observable(int(args[0]), *[nrec + t.value for t in op.targets_copy()])
        else:
            raise ValueError(f"untranslatable instruction: {name}")
    if c.num_measurements != circuit.num_measurements:
        raise ValueError("measurement count changed in translation")
    return c


def relate_passed(
    dem: stim.DetectorErrorModel, circuit: stim.Circuit, **kw: Any
) -> dict:
    report = emlint.relate(dem, circuit, **kw)
    return {"all_passed": report.all_passed(), "not_passed": not_passed(report)}


def differential_entries() -> list[dict[str, Any]]:
    out = []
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
        entry_id = f"differential_{task.split(':')[1]}_d{d}_r{d}"
        dem, warns = dem_with_warnings(to_qliff(circuit))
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
            "derived_relative_0.5p": relate_passed(
                qdem,
                circuit,
                context=derived,
                probability_tolerance=0.5 * P,
                probability_tolerance_mode="relative",
            ),
            "derived_relative_0.4p": relate_passed(
                qdem,
                circuit,
                context=derived,
                probability_tolerance=0.4 * P,
                probability_tolerance_mode="relative",
            ),
        }
        expected = (
            relation["support_faithful"]["all_passed"]
            and relation["derived_relative_0.5p"]["all_passed"]
            and not relation["derived_relative_0.4p"]["all_passed"]
        )
        report = emlint.check(qdem)
        record = {
            "id": entry_id,
            "tier": "differential",
            "stim_task": task,
            "distance": d,
            "rounds": d,
            "p": P,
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
        out.append(record)
        print(entry_id, "relate as expected" if expected else "RELATE UNEXPECTED")
    return out


# ---------------------------------------------------------------- main


# Human adjudications, keyed by id prefix. A label applies only while the
# observed failing verdicts are exactly the adjudicated ones. Otherwise the
# entry falls back to pending_adjudication, so drift is never labelled
# silently.
ADJUDICATIONS = {
    "native_repetition_d5_r5_x_": {
        "verdicts": ["detectability:verdict"],
        "adjudication": "expected_structure",
        "ledger": "emlint-dev notes/audits/FINDINGS_LEDGER.md E-026",
        "note": (
            "detectability (DEM001, error) fails on `error(p) L0`: in an X-basis "
            "repetition memory, every single Z fault on the data flips the X "
            "logical and no detector, since the code has distance 1 against "
            "phase flips. This is a true structural property of the experiment, "
            "not a qliff defect. Adjudicated EXPECTED STRUCTURE by the "
            "maintainer, 2026-12-18."
        ),
    },
}


def corpus_meta(rows: list[dict[str, Any]]) -> dict[str, Any]:
    meta = {}
    for r in rows:
        if not r["kept"]:
            continue
        clean = not r["emlint_not_passed"] or all(
            s.endswith(":skipped") for s in r["emlint_not_passed"]
        )
        description = (
            f"{r['description']}, {r['basis']} memory, noise {r['noise']}"
            if r["tier"] == "native"
            else f"{r['stim_task']} d={r['distance']} r={r['rounds']} p={r['p']}, "
            "translated into qliff"
        )
        meta[r["id"]] = {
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
        adj = next((v for k, v in ADJUDICATIONS.items() if r["id"].startswith(k)), None)
        verdicts = sorted(s for s in r["emlint_not_passed"] if s.endswith(":verdict"))
        if adj and not clean and verdicts == adj["verdicts"]:
            meta[r["id"]].update(
                expected_result="known_findings",
                adjudication=adj["adjudication"],
                ledger=adj["ledger"],
                note=adj["note"],
            )
    return meta


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = environment()
    if env["qliff"] != PACKAGE_VERSION:
        print(
            f"expected qliff {PACKAGE_VERSION}, found {env['qliff']}", file=sys.stderr
        )
        return 3
    start = time.perf_counter()
    rows = native_entries() + differential_entries()
    wall = time.perf_counter() - start
    (OUT_DIR / "corpus_meta.json").write_text(
        json.dumps(corpus_meta(rows), indent=2) + "\n", encoding="utf-8"
    )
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
        "shots_per_gate": SHOTS,
        "wall_seconds": wall,
        "cases": rows,
    }
    RESULT_JSON.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    with RUN_LOG.open("a", encoding="utf-8") as log:
        for r in rows:
            if not r["kept"]:
                continue
            log.write(
                json.dumps(
                    {
                        "id": f"{CAMPAIGN}-{r['id']}",
                        "command": f"campaigns/run_qliff_ingest_20261218.py: {r['tier']}",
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
    dropped = [r["id"] for r in rows if not r["kept"]]
    bad = [
        r["id"]
        for r in rows
        if r["tier"] == "differential" and not r["relate_as_expected"]
    ]
    print(
        f"{len(rows) - len(dropped)} kept, {len(dropped)} dropped, {len(bad)} unexpected relate"
    )
    return 1 if bad else 0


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

    for code_id, (build, _) in CODES.items():
        memory = build()
        for basis in ("X", "Z"):
            for noise_id, noise in NOISE.items():
                entry_id = f"native_{code_id}_{basis.lower()}_{noise_id}"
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
        entry_id = f"differential_{task.split(':')[1]}_d{d}_r{d}"
        (OUT_DIR / f"{entry_id}.stim").write_text(str(circuit), encoding="utf-8")
        keep(entry_id, to_qliff(circuit).dem().text())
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
    sys.exit(main())
