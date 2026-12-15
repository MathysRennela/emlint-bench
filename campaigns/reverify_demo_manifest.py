"""Re-adjudicate the demo corpus labels against the installed emlint.

For every baseline and mutant row of manifests/demo_manifest.jsonl, run
`emlint check` (default profile) and record a `reverified` stamp: the date,
the emlint version and commit, the CLI exit code, the checks that failed at
`warning` or `error` (`failing_checks`) and those that failed at `info`
(`info_checks`, hidden from the default report and exit-neutral). The
artifact hash is checked first. The build-time fields (`verified_exit_code`,
`environment`) are kept as history.

A row is reported as a label flip when its `expected_check` is in neither
list, or a baseline exits other than 0 or 2. The manifest is
rewritten only when no row flips, unless --force is given.

Run (repo root, emlint importable):
    python campaigns/reverify_demo_manifest.py --emlint-commit <sha>
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import stim

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "manifests" / "demo_manifest.jsonl"
KINDS = ("baseline", "baseline_pinned", "mutant")


CLI = (
    "import sys; sys.argv = ['emlint'] + sys.argv[1:]; "
    "from emlint.cli import main; main()"
)


def _run_cli(path: Path) -> tuple[int, list[dict[str, object]]]:
    """Run `emlint check` as verify_demo_exit_codes.py does; info is exit-neutral."""
    spec = importlib.util.find_spec("emlint")
    assert spec is not None and spec.origin is not None, "emlint not importable"
    env = {**os.environ, "PYTHONPATH": str(Path(spec.origin).resolve().parent.parent)}
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            CLI,
            "check",
            "--severity",
            "info",
            "--format",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    return proc.returncode, json.loads(proc.stdout)["results"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--emlint-commit", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    version = importlib.metadata.version("emlint")
    rows = [
        json.loads(line)
        for line in MANIFEST.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    flips: list[str] = []
    for row in rows:
        if row.get("artifact_kind") not in KINDS:
            continue
        path = ROOT / str(row["file"])
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row["dem_sha256"]:
            flips.append(f"{row['file']}: sha256 mismatch")
            continue
        code, results = _run_cli(path)
        failing = sorted(
            r["name"]
            for r in results
            if not r["passed"] and r["severity"] != "info" and r["status"] == "verdict"
        )
        info = sorted(
            r["name"]
            for r in results
            if not r["passed"] and r["severity"] == "info" and r["status"] == "verdict"
        )
        expected = row.get("expected_check")
        if expected is not None and expected not in failing + info:
            flips.append(f"{row['file']}: expected_check {expected} did not fire")
        if row["artifact_kind"] != "mutant" and code not in (0, 2):
            flips.append(f"{row['file']}: baseline exits {code}")
        row["reverified"] = {
            "date": date,
            "emlint": version,
            "emlint_commit": args.emlint_commit,
            "exit_code": code,
            "failing_checks": failing,
            "info_checks": info,
            "stim": stim.__version__,
        }

    for flip in flips:
        print(f"  FLIP {flip}", file=sys.stderr)
    if flips and not args.force:
        print(json.dumps({"flips": len(flips), "manifest_written": False}))
        return 1
    MANIFEST.write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
    )
    print(
        json.dumps({"flips": len(flips), "manifest_written": True, "emlint": version})
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
