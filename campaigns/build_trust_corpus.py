"""Build or verify the trust-audit corpus (six public sources, pinned).

The corpus is the clean input set for emlint's v0.2.9 false-positive audit:
public circuits and DEMs that no emlint check should fail. Every source is
pinned by tool version or commit, and every file this script emits is pinned
by SHA-256 in ``manifests/trust_corpus/FILES.jsonl``. The files themselves are
not committed: this script regenerates or re-fetches them into
``workloads/trust_corpus/`` (git-ignored).

Sources (``manifests/trust_corpus/SOURCES.json`` records the exact pins):

- ``stim``: Stim 1.16.0 built-in generators, six tasks, capped sweep.
- ``qldpc_challenge``: unitaryfoundation/qldpc-challenge at a pinned commit,
  every ``circuits/*/memory_{x,z}.stim``.
- ``tqec``: tqec 0.2.0 gallery block graphs compiled at k = 1 and 2.
- ``chromobius``: quantumlib/chromobius v1.1.1, every ``test_data/**/*.stim``.
- ``cudaq_qec``: NVIDIA/cudaqx tag 0.9.1 (``cudaq-qec`` 0.9.1),
  ``assets/benchmarks/bb{72,144,288}_memory_Z.stim``.
- ``google_zenodo``: Zenodo record 6804040 (Google, "Suppressing quantum
  errors by scaling a surface code logical qubit"), every ``.dem`` in the
  archive.

For every circuit, the DEM Stim 1.16.0 derives from it is emitted beside it
(``<name>.dem``): ``decompose_errors=True`` where Stim can decompose, else
``decompose_errors=False``; the row records which.

Each row carries the byte SHA-256 and a semantic fingerprint (SHA-256 of
Stim's own re-serialisation of the parsed file). ``--verify`` compares bytes
first and, on a byte mismatch, the fingerprint, so a platform difference in
float formatting is told apart from a different file.

Usage, from the benchmark root:

    uv run --no-project --python 3.12 --with stim==1.16.0 --with tqec==0.2.0 \\
        python campaigns/build_trust_corpus.py --verify
    uv run ... python campaigns/build_trust_corpus.py --write-manifest
    uv run ... python campaigns/build_trust_corpus.py --verify --only stim tqec

Upstream checkouts and the Zenodo archive are cached in ``--cache``
(default ``.cache/trust_corpus/``, git-ignored).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import stim

BENCH_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_DIR = BENCH_ROOT / "manifests" / "trust_corpus"
SOURCES_PATH = MANIFEST_DIR / "SOURCES.json"
FILES_PATH = MANIFEST_DIR / "FILES.jsonl"
DEFAULT_OUT = BENCH_ROOT / "workloads" / "trust_corpus"
DEFAULT_CACHE = BENCH_ROOT / ".cache" / "trust_corpus"

STIM_VERSION = "1.16.0"
TQEC_VERSION = "0.2.0"

STIM_TASKS = (
    "surface_code:rotated_memory_x",
    "surface_code:rotated_memory_z",
    "surface_code:unrotated_memory_x",
    "surface_code:unrotated_memory_z",
    "repetition_code:memory",
    "color_code:memory_xyz",
)
STIM_DISTANCES = (2, 3, 4, 5, 6, 7)
STIM_NOISE = {
    "after_clifford_depolarization": 0.001,
    "after_reset_flip_probability": 0.001,
    "before_measure_flip_probability": 0.001,
    "before_round_data_depolarization": 0.001,
}

TQEC_GALLERY = (
    "memory",
    "stability",
    "cnot",
    "move_rotation",
    "steane_encoding",
    "three_cnots",
)
TQEC_EXCLUDED = {
    "cz": "the gallery block graph has open ports; tqec 0.2.0 refuses to "
    "compile it without fill_ports, which would make it a different circuit",
}
TQEC_BASES = ("Z", "X")
TQEC_KS = (1, 2)
TQEC_NOISE = 0.001

SOURCES: dict[str, dict] = {
    "stim": {
        "description": "Stim built-in generators, capped sweep",
        "url": "https://github.com/quantumlib/Stim",
        "pin": {"stim": STIM_VERSION},
        "license": "Apache-2.0",
        "parameters": {
            "tasks": list(STIM_TASKS),
            "distances": list(STIM_DISTANCES),
            "distances_note": "color_code:memory_xyz uses the odd distances only",
            "rounds": "1, 2, d-1, d, 3d (deduplicated; at least 1, at least 2 for the colour code)",
            "noise": STIM_NOISE,
        },
    },
    "qldpc_challenge": {
        "description": "qldpc-challenge memory circuits",
        "url": "https://github.com/unitaryfoundation/qldpc-challenge",
        "pin": {"commit": "84b29761ed1f925b73d7eeea653a2d732f96c719"},
        "license": "Apache-2.0",
        "parameters": {"glob": "circuits/*/memory_{x,z}.stim"},
    },
    "tqec": {
        "description": "tqec gallery block graphs compiled to circuits",
        "url": "https://github.com/tqec/tqec",
        "pin": {"tqec": TQEC_VERSION, "stim": STIM_VERSION},
        "license": "Apache-2.0",
        "parameters": {
            "gallery": list(TQEC_GALLERY),
            "excluded": TQEC_EXCLUDED,
            "observable_basis": list(TQEC_BASES),
            "k": list(TQEC_KS),
            "noise": f"NoiseModel.uniform_depolarizing({TQEC_NOISE})",
            "generate_stim_circuit": {"do_not_use_database": True},
        },
    },
    "chromobius": {
        "description": "chromobius decoder test data",
        "url": "https://github.com/quantumlib/chromobius",
        "pin": {"tag": "v1.1.1", "commit": "efae0325e4a8fc13be981434d38e499aa06b989f"},
        "license": "Apache-2.0",
        "parameters": {"glob": "test_data/**/*.stim"},
    },
    "cudaq_qec": {
        "description": "cudaq-qec bivariate-bicycle memory benchmarks",
        "url": "https://github.com/NVIDIA/cudaqx",
        "pin": {
            "package": "cudaq-qec 0.9.1",
            "tag": "0.9.1",
            "commit": "83e53fdf06335728a86a39638a7bc6d646c8bacc",
            # The circuits are Git LFS objects; these are their LFS oids,
            # which are the SHA-256 of the file contents.
            "lfs_sha256": {
                "assets/benchmarks/bb72_memory_Z.stim": "d66b882c453c311ab38b2c3691007735760a460dbc1374932ee6ef0b6ebc6299",
                "assets/benchmarks/bb144_memory_Z.stim": "f566311964759e944f539fa1f536c348a4c82c6ac0fbe6522133edfd420b9545",
                "assets/benchmarks/bb288_memory_Z.stim": "4c5b1529953632e9e895e2bb217edd9b6c6a775e0c88d71e1727f36a3979134a",
            },
        },
        "license": "Apache-2.0",
        "parameters": {"glob": "assets/benchmarks/bb{72,144,288}_memory_Z.stim"},
    },
    "google_zenodo": {
        "description": 'Google, data for "Suppressing quantum errors by '
        'scaling a surface code logical qubit"',
        "url": "https://zenodo.org/records/6804040",
        "pin": {
            "doi": "10.5281/zenodo.6804040",
            "file": "google_qec3v5_experiment_data.zip",
            "md5": "a7fd8b481c3087090093106382dc217d",
            "bytes": 315490804,
        },
        "license": "CC-BY-4.0",
        "parameters": {"members": "every *.dem in the archive"},
    },
}


@dataclass(frozen=True)
class Emitted:
    """One file the corpus emits: its path under the source and its bytes."""

    path: str
    data: bytes
    kind: str  # "circuit" or "dem"
    origin: str | None = None  # generator parameters; None for upstream files
    derived_from: str | None = None
    decomposed: bool | None = None


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def with_dem(path: str, data: bytes, origin: str | None = None) -> Iterator[Emitted]:
    """Yield a circuit and the DEM Stim derives from it."""
    yield Emitted(path, data, "circuit", origin=origin)
    circuit = stim.Circuit(data.decode())
    try:
        dem = circuit.detector_error_model(decompose_errors=True)
        decomposed = True
    except ValueError:
        dem = circuit.detector_error_model(decompose_errors=False)
        decomposed = False
    dem_path = path.rsplit(".", 1)[0] + ".dem"
    yield Emitted(
        dem_path,
        (str(dem) + "\n").encode(),
        "dem",
        derived_from=path,
        decomposed=decomposed,
    )


# --- fetching ---------------------------------------------------------------


def git_checkout(url: str, commit: str, dest: Path, sparse: list[str]) -> Path:
    """A blob-filtered, sparse checkout of ``commit`` in ``dest``."""
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "clone",
                "-q",
                "--filter=blob:none",
                "--no-checkout",
                url,
                str(dest),
            ],
            check=True,
        )
    subprocess.run(
        ["git", "-C", str(dest), "sparse-checkout", "set", "--no-cone", *sparse],
        check=True,
    )
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", commit], check=True)
    head = subprocess.run(
        ["git", "-C", str(dest), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != commit:
        raise RuntimeError(f"{url}: checked out {head}, expected {commit}")
    return dest


def download(url: str, dest: Path, md5: str) -> Path:
    if not dest.exists() or hashlib.md5(dest.read_bytes()).hexdigest() != md5:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(url) as response, tmp.open("wb") as out:
            shutil.copyfileobj(response, out)
        tmp.replace(dest)
    got = hashlib.md5(dest.read_bytes()).hexdigest()
    if got != md5:
        raise RuntimeError(f"{url}: md5 {got}, expected {md5}")
    return dest


# --- sources ----------------------------------------------------------------


def stim_rounds(task: str, d: int) -> list[int]:
    # Stim's colour-code generator needs at least two rounds.
    least = 2 if task == "color_code:memory_xyz" else 1
    return sorted({r for r in (1, 2, d - 1, d, 3 * d) if r >= least})


def build_stim(cache: Path) -> Iterator[Emitted]:
    for task in STIM_TASKS:
        distances = [
            d for d in STIM_DISTANCES if task != "color_code:memory_xyz" or d % 2
        ]
        for d in distances:
            for r in stim_rounds(task, d):
                circuit = stim.Circuit.generated(
                    task, distance=d, rounds=r, **STIM_NOISE
                )
                name = f"{task.replace(':', '__')}_d{d}_r{r}.stim"
                origin = json.dumps(
                    {"task": task, "distance": d, "rounds": r}, sort_keys=True
                )
                yield from with_dem(name, (str(circuit) + "\n").encode(), origin)


def build_qldpc(cache: Path) -> Iterator[Emitted]:
    pin = SOURCES["qldpc_challenge"]["pin"]["commit"]
    repo = git_checkout(
        SOURCES["qldpc_challenge"]["url"],
        pin,
        cache / "qldpc-challenge",
        ["/circuits/*/memory_x.stim", "/circuits/*/memory_z.stim"],
    )
    for path in sorted((repo / "circuits").glob("*/memory_[xz].stim")):
        rel = path.relative_to(repo).as_posix()
        yield from with_dem(rel, path.read_bytes())


def build_tqec(cache: Path) -> Iterator[Emitted]:
    import tqec
    import tqec.gallery
    from tqec import Basis, NoiseModel, compile_block_graph

    version = getattr(tqec, "__version__", None)
    if version is None:
        from importlib.metadata import version as dist_version

        version = dist_version("tqec")
    if version != TQEC_VERSION:
        raise RuntimeError(f"tqec {version} installed, the corpus pins {TQEC_VERSION}")
    for name in TQEC_GALLERY:
        for basis in TQEC_BASES:
            graph = getattr(tqec.gallery, name)(Basis[basis])
            for k in TQEC_KS:
                circuit = compile_block_graph(graph).generate_stim_circuit(
                    k,
                    noise_model=NoiseModel.uniform_depolarizing(TQEC_NOISE),
                    do_not_use_database=True,
                )
                rel = f"{name}_{basis.lower()}_k{k}.stim"
                origin = json.dumps(
                    {"gallery": name, "observable_basis": basis, "k": k}, sort_keys=True
                )
                yield from with_dem(rel, (str(circuit) + "\n").encode(), origin)


def build_chromobius(cache: Path) -> Iterator[Emitted]:
    pin = SOURCES["chromobius"]["pin"]["commit"]
    repo = git_checkout(
        SOURCES["chromobius"]["url"], pin, cache / "chromobius", ["/test_data/"]
    )
    for path in sorted((repo / "test_data").rglob("*.stim")):
        rel = path.relative_to(repo).as_posix()
        yield from with_dem(rel, path.read_bytes())


def build_cudaq(cache: Path) -> Iterator[Emitted]:
    pin = SOURCES["cudaq_qec"]["pin"]["commit"]
    names = [f"assets/benchmarks/bb{n}_memory_Z.stim" for n in (72, 144, 288)]
    repo = git_checkout(
        SOURCES["cudaq_qec"]["url"], pin, cache / "cudaqx", ["/" + n for n in names]
    )
    subprocess.run(
        ["git", "-C", str(repo), "lfs", "pull", "--include", ",".join(names)],
        check=False,
    )
    lfs = SOURCES["cudaq_qec"]["pin"]["lfs_sha256"]
    for rel in names:
        data = (repo / rel).read_bytes()
        if sha256(data) != lfs[rel]:
            raise RuntimeError(
                f"cudaq_qec: {rel} is not the pinned Git LFS object (an LFS pointer "
                "means `git lfs pull` could not fetch it; it needs ordinary GitHub access)"
            )
        yield from with_dem(rel, data)


def build_google(cache: Path) -> Iterator[Emitted]:
    pin = SOURCES["google_zenodo"]["pin"]
    archive = download(
        "https://zenodo.org/api/records/6804040/files/" + pin["file"] + "/content",
        cache / pin["file"],
        pin["md5"],
    )
    with zipfile.ZipFile(archive) as zf:
        for member in sorted(zf.namelist()):
            if member.endswith(".dem"):
                yield Emitted(member, zf.read(member), "dem")


BUILDERS: dict[str, Callable[[Path], Iterator[Emitted]]] = {
    "stim": build_stim,
    "qldpc_challenge": build_qldpc,
    "tqec": build_tqec,
    "chromobius": build_chromobius,
    "cudaq_qec": build_cudaq,
    "google_zenodo": build_google,
}


# --- rows -------------------------------------------------------------------


def row_for(source: str, e: Emitted) -> dict:
    parsed = (
        stim.Circuit(e.data.decode())
        if e.kind == "circuit"
        else stim.DetectorErrorModel(e.data.decode())
    )
    row = {
        "id": f"{source}/{e.path}",
        "source": source,
        "kind": e.kind,
        "sha256": sha256(e.data),
        "fingerprint": sha256(str(parsed).encode()),
        "bytes": len(e.data),
        "detectors": parsed.num_detectors,
        "observables": parsed.num_observables,
    }
    if e.origin is not None:
        row["origin"] = e.origin
    if e.derived_from is not None:
        row["derived_from"] = f"{source}/{e.derived_from}"
        row["decomposed"] = e.decomposed
    return row


def build(sources: list[str], out: Path, cache: Path) -> list[dict]:
    if stim.__version__ != STIM_VERSION:
        raise RuntimeError(
            f"stim {stim.__version__} installed, the corpus pins {STIM_VERSION}"
        )
    rows = []
    for source in sources:
        count = 0
        for e in BUILDERS[source](cache):
            target = out / source / e.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(e.data)
            rows.append(row_for(source, e))
            count += 1
        print(f"{source}: {count} files", file=sys.stderr)
    return rows


def compare(expected: list[dict], got: list[dict]) -> list[str]:
    want = {r["id"]: r for r in expected}
    have = {r["id"]: r for r in got}
    problems = []
    for rid in sorted(want.keys() - have.keys()):
        problems.append(f"missing: {rid}")
    for rid in sorted(have.keys() - want.keys()):
        problems.append(f"unexpected: {rid}")
    for rid in sorted(want.keys() & have.keys()):
        a, b = want[rid], have[rid]
        if a["sha256"] == b["sha256"]:
            continue
        if a["fingerprint"] == b["fingerprint"]:
            problems.append(f"bytes differ, same parsed content: {rid}")
        else:
            problems.append(f"different content: {rid}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--verify", action="store_true", help="rebuild and compare with the manifest"
    )
    mode.add_argument(
        "--write-manifest", action="store_true", help="rebuild and rewrite the manifest"
    )
    parser.add_argument(
        "--only", nargs="+", choices=list(BUILDERS), help="restrict to these sources"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args()

    sources = args.only or list(BUILDERS)
    rows = build(sources, args.out, args.cache)

    if args.write_manifest:
        # With --only, the named sources' rows are replaced and the others kept.
        if args.only and FILES_PATH.exists():
            kept = [json.loads(line) for line in FILES_PATH.read_text().splitlines()]
            rows += [r for r in kept if r["source"] not in sources]
        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        counts = {s: {"circuit": 0, "dem": 0} for s in BUILDERS}
        for r in rows:
            counts[r["source"]][r["kind"]] += 1
        sources_doc = {
            "schema": 1,
            "builder": "campaigns/build_trust_corpus.py",
            "stim": STIM_VERSION,
            "sources": {s: SOURCES[s] | {"files": counts[s]} for s in BUILDERS},
        }
        SOURCES_PATH.write_text(
            json.dumps(sources_doc, indent=2, sort_keys=True) + "\n"
        )
        with FILES_PATH.open("w") as f:
            for r in sorted(rows, key=lambda r: r["id"]):
                f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")
        print(
            f"wrote {len(rows)} rows to {FILES_PATH.relative_to(BENCH_ROOT)}",
            file=sys.stderr,
        )
        return 0

    expected = [json.loads(line) for line in FILES_PATH.read_text().splitlines()]
    expected = [r for r in expected if r["source"] in sources]
    problems = compare(expected, rows)
    for p in problems[:50]:
        print(p)
    if len(problems) > 50:
        print(f"... and {len(problems) - 50} more")
    print(f"verified {len(rows)} files: {len(problems)} problems", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
