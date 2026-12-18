"""Run emlint over the trust-audit corpus and tally what fires.

The clean-corpus false-positive audit: every DEM in
``manifests/trust_corpus/FILES.jsonl`` goes through ``emlint check`` (the
default DEM battery), and every circuit through ``emlint check --circuit``
(the default circuit battery composed with the DEM battery on its derived
DEM; ``--circuit-checks`` widens it, for example to every circuit check). Both run with ``--severity info --format json``, so the record holds
every result, not only the gating ones.

A file is checked against its manifest hash before it is run; a missing or
changed file is an error, so the audit never runs on a corpus it cannot
name. Build the corpus first with ``campaigns/build_trust_corpus.py``.

Adjudication is not automated: this script records what fired, and each
distinct finding is adjudicated in emlint-dev's findings ledger.

Usage, from the benchmark root:

    python campaigns/run_trust_audit.py --emlint /path/to/venv/bin/emlint \\
        --out results/.tmp/trust_audit
    python campaigns/run_trust_audit.py ... --only stim tqec --workers 3

Writes ``rows.jsonl`` (one record per file, every non-passing result) and
``summary.json`` to ``--out``.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BENCH_ROOT = Path(__file__).resolve().parent.parent
FILES_PATH = BENCH_ROOT / "manifests" / "trust_corpus" / "FILES.jsonl"
CORPUS = BENCH_ROOT / "workloads" / "trust_corpus"


def run_one(emlint: str, row: dict, timeout: float, circuit_checks: str | None) -> dict:
    path = CORPUS / row["id"]
    record = {"id": row["id"], "source": row["source"], "kind": row["kind"]}
    if (
        not path.exists()
        or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]
    ):
        record["error"] = "file missing or not the manifest's bytes"
        return record
    cmd = [emlint, "check", "--format", "json", "--severity", "info"]
    if row["kind"] == "circuit":
        cmd.append("--circuit")
        if circuit_checks:
            cmd += ["--only", circuit_checks]
    cmd.append(str(path))
    start = time.perf_counter()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        record["error"] = f"timeout after {timeout:.0f} s"
        record["seconds"] = timeout
        return record
    record["seconds"] = round(time.perf_counter() - start, 3)
    record["exit"] = proc.returncode
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        record["error"] = "no JSON report: " + proc.stderr.strip()[-400:]
        return record
    reports = report if isinstance(report, list) else [report]
    results = [r for rep in reports for r in rep["results"]]
    record["checks"] = len(results)
    record["not_passed"] = [
        {
            "name": r["name"],
            "rule_id": r.get("rule_id"),
            "severity": r["severity"],
            "status": r.get("status"),
            "message": (r.get("message") or "")[:300],
        }
        for r in results
        if not r["passed"]
    ]
    return record


def summarise(records: list[dict]) -> dict:
    by_source = collections.defaultdict(collections.Counter)
    by_check = collections.defaultdict(collections.Counter)
    classes = collections.defaultdict(list)
    for rec in records:
        key = f"{rec['source']}:{rec['kind']}"
        by_source[key]["files"] += 1
        if "error" in rec:
            by_source[key]["errors"] += 1
            continue
        by_source[key][f"exit_{rec['exit']}"] += 1
        for r in rec["not_passed"]:
            status = r["status"] or "verdict"
            if status == "verdict":
                bucket = f"fail_{r['severity']}"
            else:
                bucket = status
            by_check[r["name"]][bucket] += 1
            if status == "verdict" and r["severity"] in ("error", "warning"):
                classes[f"{r['name']} | {rec['source']}:{rec['kind']}"].append(
                    rec["id"]
                )
    return {
        "files": len(records),
        "by_source": {k: dict(v) for k, v in sorted(by_source.items())},
        "by_check": {k: dict(v) for k, v in sorted(by_check.items())},
        "finding_classes": {
            k: {"count": len(v), "examples": v[:5]} for k, v in sorted(classes.items())
        },
        "errors": [r for r in records if "error" in r],
        "slowest": sorted(
            (
                {"id": r["id"], "seconds": r.get("seconds")}
                for r in records
                if "seconds" in r
            ),
            key=lambda r: -r["seconds"],
        )[:10],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--emlint", required=True, help="the emlint executable under test"
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="+", help="restrict to these sources")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument(
        "--circuit-checks",
        help="comma-separated checks for circuits (passed as --only); default: "
        "the default circuit battery composed with the default DEM battery",
    )
    args = parser.parse_args()

    rows = [json.loads(line) for line in FILES_PATH.read_text().splitlines()]
    if args.only:
        rows = [r for r in rows if r["source"] in args.only]
    args.out.mkdir(parents=True, exist_ok=True)
    records = []
    with ThreadPoolExecutor(args.workers) as pool, (args.out / "rows.jsonl").open(
        "w"
    ) as out:
        futures = [
            pool.submit(run_one, args.emlint, row, args.timeout, args.circuit_checks)
            for row in rows
        ]
        for done, future in enumerate(as_completed(futures), 1):
            rec = future.result()
            records.append(rec)
            out.write(json.dumps(rec, sort_keys=True) + "\n")
            out.flush()
            if done % 250 == 0:
                print(f"{done}/{len(rows)}", file=sys.stderr)
    summary = summarise(records)
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    print(
        json.dumps({k: summary[k] for k in ("by_source", "finding_classes")}, indent=1)
    )
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
