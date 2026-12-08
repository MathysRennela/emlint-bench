"""Ingest the Stim circuits bundled in ScaLERQEC into emlint-bench and lint them.

Source: ScaLERQEC (https://github.com/yezhuoyang/ScaLERQEC), the artifact of
Ye & Palsberg, "Scalable testing of quantum error correction" (arXiv:2602.04921),
MIT license, shallow clone pinned by commit (COMMIT below). Maintainer-approved
2026-12-07 as PRODUCER-AUDIT evidence only: these results are not input to any
check-promotion decision.

No ScaLERQEC code is executed. Bundled circuit files are read as text, copied
verbatim, and parsed with this environment's stim.

Two variants are linted per bundled circuit:

* ``as_given`` -- the circuit exactly as bundled. The ``stimprograms/`` circuits
  are noiseless (ScaLERQEC applies noise itself), so their DEMs declare no error
  mechanisms and the DEM battery is vacuous on them; the ``example_results/``
  circuits already carry noise.
* ``sid_p0.001`` -- only for noiseless circuits: an emlint-side
  re-implementation of ScaLERQEC's documented uniform single-qubit independent
  depolarizing (SID) model (``src/scalerqec/QEC/noisemodel.py``,
  ``SIDNoiseModel``: ``DEPOLARIZE1(p)`` on each involved qubit before every
  gate, reset and measurement; coalesced two-qubit instructions split per
  pair), at p = 0.001. This is the noise the paper's stratified estimator uses,
  re-implemented from its documentation, not by running it.

Per variant, three stages run in a separate subprocess each with a wall-clock
budget (``--budget``, default 60 s); a stage that exceeds it is recorded as
``timeout``, never as a pass:

1. ``dem_battery`` -- ``emlint.check`` with the default battery on
   ``detector_error_model(decompose_errors=True)`` (falls back to
   ``decompose_errors=False``, recorded, if stim cannot decompose).
2. ``distance`` -- opt-in ``distance`` check with ``expected_distance`` set to
   the distance declared by the file name / ScaLERQEC README table. Refutation
   only: an inconclusive result is never a certified distance. Skipped when no
   distance is declared or the DEM is vacuous.
3. ``circuit`` -- every registered circuit check (``emlint.circuits.CIRCUIT_CHECKS``,
   default and opt-in) on the stim.Circuit, mirroring run_circuit_check_audit.py.

Selection: bundled circuit files in ascending size order while the cumulative
size stays below 50 MB; the rest are recorded as left out.

Usage (from the benchmark root):

    /path/to/python campaigns/run_scaler_ingest_20261207.py \\
        --source /path/to/ScaLERQEC --emlint-source /path/to/emlint-dev

Results layout (``compact_report``): every non-pass verdict keeps its full
record; a pass keeps name, status, passed and severity; an inconclusive or
other non-verdict keeps its message; a skip points into the shared
``skip_reasons`` table. The file stays one JSON object, with one case per line.
``--compact-existing PATH`` rewrites a full report written by an earlier
version of this script into that layout and records the original's sha256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

BENCH_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = BENCH_ROOT / "workloads" / "scalerqec"
MANIFEST_PATH = BENCH_ROOT / "manifests" / "SCALERQEC_MANIFEST.jsonl"
RESULT_JSON = BENCH_ROOT / "results" / "SCALERQEC_INGEST_20261207.json"
RUN_LOG = BENCH_ROOT / "results" / "RUN_LOG.jsonl"

REPO_URL = "https://github.com/yezhuoyang/ScaLERQEC"
COMMIT = "0babdb7a7171009e8079f68f80ae9ae8eb4c259b"
LICENSE = "MIT"
PAPER = "arXiv:2602.04921"
GENERATED = "2026-12-07"
SIZE_CAP_BYTES = 50 * 1024 * 1024
SID_P = 0.001
MAX_DATA_CHARS = 20_000

# Code distance per bundled file, from the ScaLERQEC README table and the
# file names (familyN = distance N; bbcode_n_k_d_roundsR = [[n,k,d]]).
# example_results circuits: per their results.json ("[[7,1,3]] Steane",
# "StabIR surface d=3").
FAMILY_RE = re.compile(r"^(surface|repetition|color|toric|hexagon|square)(\d+)$")
BB_RE = re.compile(r"^bbcode_(\d+)_(\d+)_(\d+)_rounds(\d+)$")
SMALL_RE = re.compile(r"^(surface|repetition)(\d+)r(\d+)$")
EXAMPLE_DISTANCE = {
    "example_results/gate_scaled_surface/circuit_at_reference.stim": (
        3,
        "results.json: StabIR surface d=3, rounds=3",
    ),
    "example_results/qstabir_noise/standard/circuit.stim": (
        3,
        "results.json: [[7,1,3]] Steane, two rounds, Z memory",
    ),
    "example_results/qstabir_noise/flag/circuit.stim": (
        3,
        "results.json: [[7,1,3]] Steane, two rounds, Z memory",
    ),
    "example_results/qstabir_noise/knill/circuit.stim": (
        3,
        "results.json: [[7,1,3]] Steane, two rounds, Z memory",
    ),
    "example_results/qstabir_noise/shor/circuit.stim": (
        3,
        "results.json: [[7,1,3]] Steane, two rounds, Z memory",
    ),
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def declared_distance(rel: str) -> tuple[int | None, str | None]:
    if rel in EXAMPLE_DISTANCE:
        return EXAMPLE_DISTANCE[rel]
    name = Path(rel).name
    if m := FAMILY_RE.match(name):
        return int(m.group(2)), "file name + README table (code distance)"
    if m := BB_RE.match(name):
        return int(m.group(3)), "file name [[n,k,d]] (code distance)"
    if m := SMALL_RE.match(name):
        return int(m.group(2)), "file name (code distance)"
    return None, None


def family_of(rel: str) -> str:
    parts = Path(rel).parts
    if parts[0] == "stimprograms":
        return parts[1]
    return "example_results/" + "/".join(parts[1:-1])


def discover(source: Path) -> list[Path]:
    files = [p for p in (source / "stimprograms").rglob("*") if p.is_file()]
    files += sorted((source / "example_results").rglob("*.stim"))
    files += sorted(source.rglob("*.dem"))
    return sorted(set(files), key=lambda p: (p.stat().st_size, str(p)))


# --------------------------------------------------------------------------
# Worker: one (file, variant, stage) per process, JSON lines on stdout.
# --------------------------------------------------------------------------

_ANNOTATIONS = {
    "DETECTOR",
    "OBSERVABLE_INCLUDE",
    "QUBIT_COORDS",
    "SHIFT_COORDS",
    "TICK",
    "MPAD",
}


def sid_inject(circuit: Any, p: float) -> Any:
    """Emlint-side re-implementation of ScaLERQEC's documented SIDNoiseModel."""
    import stim

    out = stim.Circuit()
    for inst in circuit:
        if isinstance(inst, stim.CircuitRepeatBlock):
            out.append(
                stim.CircuitRepeatBlock(
                    inst.repeat_count, sid_inject(inst.body_copy(), p)
                )
            )
            continue
        name = inst.name
        targets = inst.targets_copy()
        args = inst.gate_args_copy()
        gate = stim.gate_data(name)
        if name in _ANNOTATIONS or (
            gate.is_noisy_gate and not gate.produces_measurements
        ):
            out.append(name, targets, args)
            continue
        stride = 2 if gate.is_two_qubit_gate else 1
        for offset in range(0, len(targets), stride):
            group = targets[offset : offset + stride]
            qubits = [t.value for t in group if t.is_qubit_target]
            if qubits:
                out.append("DEPOLARIZE1", qubits, [p])
            out.append(name, group, args)
    return out


def has_noise(circuit: Any) -> bool:
    import stim

    for inst in circuit.flattened():
        gate = stim.gate_data(inst.name)
        if gate.is_noisy_gate and not gate.produces_measurements:
            return True
        if gate.produces_measurements and any(a > 0 for a in inst.gate_args_copy()):
            return True
    return False


def _emit(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, default=str) + "\n")
    sys.stdout.flush()


def _result_record(r: Any, elapsed: float | None) -> dict[str, Any]:
    data = r.counter_example_data
    data_text = json.dumps(data, default=str) if data is not None else None
    truncated = data_text is not None and len(data_text) > MAX_DATA_CHARS
    return {
        "name": r.name,
        "passed": r.passed,
        "status": r.status,
        "severity": r.severity,
        "message": r.message,
        "counter_example": r.counter_example,
        "counter_example_data": (
            json.loads(data_text) if data_text is not None and not truncated else None
        ),
        "counter_example_data_truncated": truncated,
        "hint": r.hint,
        "elapsed_seconds": elapsed,
    }


def worker(path: Path, variant: str, stage: str, distance: int | None) -> None:
    import stim

    import emlint
    from emlint.checks.registry import ALL_CHECKS

    circuit = stim.Circuit(path.read_text(encoding="utf-8"))
    if variant.startswith("sid_"):
        circuit = sid_inject(circuit, SID_P)
    _emit(
        {
            "kind": "circuit",
            "circuit_sha256": sha256_bytes(str(circuit).encode()),
            "num_qubits": circuit.num_qubits,
            "num_measurements": circuit.num_measurements,
            "num_detectors": circuit.num_detectors,
            "num_observables": circuit.num_observables,
        }
    )
    if stage == "circuit":
        from emlint.circuits import CIRCUIT_CHECKS, OPT_IN_CIRCUIT_CHECKS

        for name, fn in CIRCUIT_CHECKS.items():
            started = time.perf_counter()
            try:
                result = fn(circuit)
            except Exception as ex:  # record, do not hide the other checks
                _emit(
                    {
                        "kind": "check",
                        "name": name,
                        "status": "exception",
                        "error": f"{type(ex).__name__}: {ex}",
                        "opt_in": name in OPT_IN_CIRCUIT_CHECKS,
                        "elapsed_seconds": time.perf_counter() - started,
                    }
                )
                continue
            rec = _result_record(result, time.perf_counter() - started)
            rec["kind"] = "check"
            rec["opt_in"] = name in OPT_IN_CIRCUIT_CHECKS
            _emit(rec)
        _emit({"kind": "done"})
        return

    started = time.perf_counter()
    try:
        dem = circuit.detector_error_model(decompose_errors=True)
        decompose = True
    except Exception as ex:
        dem = circuit.detector_error_model(decompose_errors=False)
        decompose = f"False (decompose_errors=True failed: {type(ex).__name__}: {ex})"
    dem_text = str(dem)
    _emit(
        {
            "kind": "dem",
            "dem_sha256": sha256_bytes(dem_text.encode()),
            "decompose_errors": decompose,
            "num_detectors": dem.num_detectors,
            "num_observables": dem.num_observables,
            "num_error_mechanisms": dem.num_errors,
            "dem_seconds": time.perf_counter() - started,
        }
    )
    if stage == "dem_battery":
        started = time.perf_counter()
        report = emlint.check(dem)
        elapsed = time.perf_counter() - started
        for r in report.results:
            rec = _result_record(r, None)
            rec["kind"] = "check"
            _emit(rec)
        _emit(
            {
                "kind": "done",
                "battery_seconds": elapsed,
                "exit_code": (
                    1 if report.has_errors() else 2 if report.has_warnings() else 0
                ),
            }
        )
    elif stage == "distance":
        started = time.perf_counter()
        report = emlint.check(
            dem,
            checks={"distance": ALL_CHECKS["distance"]},
            context={"expected_distance": distance},
        )
        for r in report.results:
            rec = _result_record(r, time.perf_counter() - started)
            rec["kind"] = "check"
            rec["expected_distance"] = distance
            _emit(rec)
        _emit({"kind": "done"})


def run_stage(
    script: Path,
    path: Path,
    variant: str,
    stage: str,
    distance: int | None,
    budget: float,
    emlint_source: Path,
) -> dict[str, Any]:
    cmd = [
        sys.executable,
        "-I",
        str(script),
        "--worker",
        str(path),
        "--variant",
        variant,
        "--stage",
        stage,
        "--emlint-source",
        str(emlint_source),
    ]
    if distance is not None:
        cmd += ["--distance", str(distance)]
    started = time.perf_counter()
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    timed_out = False
    try:
        out, err = proc.communicate(timeout=budget)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        timed_out = True
    elapsed = time.perf_counter() - started
    lines = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    done = any(line.get("kind") == "done" for line in lines)
    status = (
        "timeout"
        if timed_out
        else "ok" if done and proc.returncode == 0 else "worker_error"
    )
    return {
        "stage": stage,
        "status": status,
        "budget_seconds": budget,
        "elapsed_seconds": elapsed,
        "returncode": proc.returncode,
        "stderr_tail": err[-2000:] if status != "ok" else None,
        "records": lines,
    }


_KEEP_ON_PASS = ("kind", "name", "status", "passed", "severity")


def compact_report(report: dict[str, Any]) -> dict[str, Any]:
    """The results layout described in the module docstring."""
    skip_reasons: list[str] = []
    index: dict[str, int] = {}

    def record(r: dict[str, Any]) -> dict[str, Any]:
        if r.get("kind") != "check":
            return r
        status = r.get("status")
        if status == "verdict" and not r.get("passed"):
            return r
        out = {k: r.get(k) for k in _KEEP_ON_PASS}
        if status == "skipped":
            msg = str(r.get("message"))
            if msg not in index:
                index[msg] = len(skip_reasons)
                skip_reasons.append(msg)
            out["skip_reason"] = index[msg]
        elif status != "verdict":
            out["message"] = r.get("message")
        return out

    cases = [
        {
            **c,
            "stages": {
                k: {**s, "records": [record(r) for r in s.get("records") or []]}
                for k, s in c["stages"].items()
            },
        }
        for c in report["cases"]
    ]
    out = {k: v for k, v in report.items() if k != "cases"}
    out["layout"] = (
        "compact: non-pass verdicts in full; passes keep name/status/passed/"
        "severity; non-verdicts keep their message; skips index skip_reasons"
    )
    out["skip_reasons"] = skip_reasons
    out["cases"] = cases
    return out


def write_report(path: Path, report: dict[str, Any]) -> None:
    """One JSON object; header fields indented, one case per line."""
    head = {k: v for k, v in report.items() if k != "cases"}
    text = json.dumps(head, indent=1, default=str)[:-2]
    lines = [json.dumps(c, separators=(",", ":"), default=str) for c in report["cases"]]
    text += ',\n "cases": [\n' + ",\n".join(lines) + "\n ]\n}\n"
    path.write_text(text, encoding="utf-8")


def compact_existing(path: Path) -> int:
    raw = path.read_bytes()
    report = json.loads(raw)
    if "layout" in report:
        print(f"{path} is already compact")
        return 0
    compact = compact_report(report)
    compact["compacted_from"] = {
        "sha256": sha256_bytes(raw),
        "bytes": len(raw),
        "note": "full output of the 2026-12-07 run, before the compact layout",
    }
    write_report(path, compact)
    assert json.loads(path.read_text(encoding="utf-8"))["cases"]
    print(f"{path}: {len(raw)} -> {path.stat().st_size} bytes")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--emlint-source", type=Path)
    parser.add_argument("--compact-existing", type=Path)
    parser.add_argument("--budget", type=float, default=60.0)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--variant")
    parser.add_argument("--stage")
    parser.add_argument("--distance", type=int)
    args = parser.parse_args()

    if args.compact_existing is not None:
        return compact_existing(args.compact_existing)
    if args.emlint_source is None:
        parser.error("--emlint-source is required for a run")
    if args.worker is not None:
        worker(args.worker, args.variant, args.stage, args.distance)
        return 0

    import stim

    import emlint

    source = args.source.resolve()
    emlint_source = args.emlint_source.resolve()
    emlint_head = subprocess.run(
        ["git", "-C", str(emlint_source), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    source_head = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if source_head != COMMIT:
        raise SystemExit(f"source commit {source_head} != pinned {COMMIT}")
    if not (source / "LICENSE").read_text().startswith("MIT License"):
        raise SystemExit("ScaLERQEC LICENSE is not MIT; approval does not cover it")

    environment = {
        "emlint": "dev tree " + emlint_head,
        "emlint_pyproject_version": re.search(
            r'^version = "([^"]+)"',
            (emlint_source / "pyproject.toml").read_text(),
            re.M,
        ).group(1),
        "emlint_module": str(Path(emlint.__file__).resolve()),
        "stim": stim.__version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
    }

    included: list[Path] = []
    excluded: list[dict[str, Any]] = []
    total = 0
    for p in discover(source):
        size = p.stat().st_size
        rel = str(p.relative_to(source))
        if total + size < SIZE_CAP_BYTES:
            included.append(p)
            total += size
        else:
            excluded.append(
                {"source_path": rel, "bytes": size, "reason": "50 MB corpus cap"}
            )

    script = Path(__file__).resolve()
    entries: list[dict[str, Any]] = []
    for p in included:
        rel = str(p.relative_to(source))
        stem = rel.replace("/", "_")
        if not stem.endswith((".stim", ".dem")):
            stem += ".stim"
        dest = OUT_DIR / stem
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
        data = dest.read_bytes()
        circuit = stim.Circuit(data.decode("utf-8"))
        d, d_src = declared_distance(rel)
        noisy = has_noise(circuit)
        entries.append(
            {
                "id": "scaler_" + Path(stem).stem,
                "file": str(dest.relative_to(BENCH_ROOT)),
                "stim_sha256": sha256_bytes(data),
                "bytes": len(data),
                "source": "ScaLERQEC",
                "repo": REPO_URL,
                "commit": COMMIT,
                "source_path": rel,
                "license": LICENSE,
                "paper": PAPER,
                "generated": GENERATED,
                "family": family_of(rel),
                "declared_distance": d,
                "declared_distance_source": d_src,
                "noise_in_source": noisy,
                "variants": ["as_given"] + ([] if noisy else [f"sid_p{SID_P}"]),
                "purpose": "producer_audit_only (not check-promotion evidence)",
                "expected_result": "pending_adjudication",
                "environment": {
                    "emlint": environment["emlint"],
                    "stim": environment["stim"],
                    "python": environment["python"],
                },
            }
        )

    MANIFEST_PATH.write_text(
        "".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8"
    )

    jobs = []
    for e in entries:
        for variant in e["variants"]:
            for stage in ("dem_battery", "distance", "circuit"):
                jobs.append((e, variant, stage))

    def _run(job: tuple[dict[str, Any], str, str]) -> tuple[str, str, dict]:
        e, variant, stage = job
        res = run_stage(
            script,
            BENCH_ROOT / e["file"],
            variant,
            stage,
            e["declared_distance"],
            args.budget,
            emlint_source,
        )
        print(
            f"{e['id']} {variant} {stage}: {res['status']} "
            f"{res['elapsed_seconds']:.1f}s",
            flush=True,
        )
        return e["id"], variant, res

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        outcomes = list(pool.map(_run, jobs))
    wall = time.perf_counter() - started

    by_case: dict[tuple[str, str], dict[str, Any]] = {}
    for case_id, variant, res in outcomes:
        by_case.setdefault((case_id, variant), {})[res["stage"]] = res

    cases = []
    for e in entries:
        for variant in e["variants"]:
            stages = by_case[(e["id"], variant)]
            # Distance runs only with a declared distance and a non-vacuous DEM.
            dem_rec = next(
                (r for r in stages["dem_battery"]["records"] if r["kind"] == "dem"),
                None,
            )
            if e["declared_distance"] is None:
                stages["distance"] = {
                    "stage": "distance",
                    "status": "not_run",
                    "reason": "no declared distance",
                }
            elif dem_rec is not None and dem_rec["num_error_mechanisms"] == 0:
                stages["distance"] = {
                    "stage": "distance",
                    "status": "not_run",
                    "reason": "vacuous DEM (no error mechanisms)",
                }
            cases.append(
                {"id": e["id"], "file": e["file"], "variant": variant, "stages": stages}
            )

    firings = []
    for c in cases:
        for stage_name, st in c["stages"].items():
            for r in st.get("records", []):
                if r.get("kind") != "check":
                    continue
                if r.get("status") == "exception" or (
                    r.get("status") == "verdict" and not r.get("passed")
                ):
                    firings.append(
                        {
                            "id": c["id"],
                            "variant": c["variant"],
                            "stage": stage_name,
                            "check": r["name"],
                            "status": r["status"],
                            "severity": r.get("severity"),
                            "message": r.get("message") or r.get("error"),
                            "counter_example": r.get("counter_example"),
                        }
                    )

    report = {
        "campaign": "scalerqec-producer-audit-20261207",
        "purpose": "producer audit only; not input to check promotion",
        "source": {
            "repo": REPO_URL,
            "commit": COMMIT,
            "license": LICENSE,
            "paper": PAPER,
            "code_executed": False,
        },
        "environment": environment,
        "budget_seconds_per_stage": args.budget,
        "sid_p": SID_P,
        "size_cap_bytes": SIZE_CAP_BYTES,
        "included_count": len(entries),
        "included_bytes": total,
        "excluded": excluded,
        "wall_seconds": wall,
        "firings": firings,
        "cases": cases,
    }
    write_report(RESULT_JSON, compact_report(report))

    with RUN_LOG.open("a", encoding="utf-8") as log:
        for c in cases:
            e = next(x for x in entries if x["id"] == c["id"])
            battery = c["stages"]["dem_battery"]
            done = next((r for r in battery["records"] if r["kind"] == "done"), {})
            dem_rec = next((r for r in battery["records"] if r["kind"] == "dem"), {})
            log.write(
                json.dumps(
                    {
                        "id": f"scaler-ingest-20261207-{c['id']}-{c['variant']}",
                        "command": (
                            "campaigns/run_scaler_ingest_20261207.py: emlint.check"
                            f"(<{c['id']} {c['variant']} DEM>) + distance + "
                            "circuit checks"
                        ),
                        "environment": environment,
                        "input_hashes": {
                            "stim": e["stim_sha256"],
                            "dem": dem_rec.get("dem_sha256"),
                        },
                        "exit_code": done.get("exit_code"),
                        "stage_status": {
                            k: v["status"] for k, v in c["stages"].items()
                        },
                        "timestamp": "20261207",
                        "complete": all(
                            v["status"] in ("ok", "not_run")
                            for v in c["stages"].values()
                        ),
                        "stdout_path": str(RESULT_JSON.relative_to(BENCH_ROOT)),
                    }
                )
                + "\n"
            )

    print(
        f"files={len(entries)} bytes={total} excluded={len(excluded)} "
        f"cases={len(cases)} firings={len(firings)} wall={wall:.0f}s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
