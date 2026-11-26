"""Download the public source data and build the prepared samples of record (spec 02 §1.2 and §4.1).

    uv run python data/get_data.py               # every registered model whose prepare script exists
    uv run python data/get_data.py m1            # one model
    uv run python data/get_data.py --check       # verify the prepared files that exist (no network)
    uv run python data/get_data.py m1 --rebuild  # re-derive m1 and compare it with the committed file

Raw files go to data/raw/<source>/ (git-ignored) and must match their pinned SHA-256. The prepared files are
the sample of record, because NumPy does not promise identical random streams across versions. A committed
file that matches its pin is never overwritten, and a regenerated file that does not match is kept next to it
for inspection. The registry is data/SOURCES.yaml. The built-in entries below for m2, m3 and m3_sample match
data/prepare_m2.py and data/prepare_m3.py and apply only while SOURCES.yaml has no entry with the same key.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "SOURCES.yaml"
RAW_DIR = ROOT / "data" / "raw"

# Interface of data/prepare_m2.py and data/prepare_m3.py as written by their owner (source pins: spec 02 §1.2;
# output pins: the scripts' samples of record). Used only while data/SOURCES.yaml has no entry with the same key.
DEFAULT_REGISTRY: dict[str, dict[str, dict[str, Any]]] = {
    "sources": {
        "uci_573": {
            "url": "https://archive.ics.uci.edu/static/public/573/south+german+credit+update.zip",
            "sha256": "0b40d40eb7321693d559e247a556f88a6cc8df8489c3cb2ae084db7592584551",
        },
        "openml_1597": {
            "url": "https://data.openml.org/datasets/0000/1597/dataset_1597.pq",  # 73 MB
            "sha256": "b7efcb35a428bbe22347a05d2437d9177bab07ce61e51214a17bec584ad9496d",
        },
    },
    "prepared": {
        "m2": {
            "script": "data/prepare_m2.py",
            "sources": ["uci_573"],
            "inputs": ["data/raw/uci_573/SouthGermanCredit.asc"],
            "output": "data/prepared/m2_south_german_prepared.csv",
            "sha256": "c30ea5742cb2741ffb38a585cb9929614719b5dc2bbd1927811f677a05f6c872",
            "committed": True,
        },
        "m3": {  # byte-identical copy of the verified source; ODbL share-alike, so not committed
            "script": "data/prepare_m3.py",
            "sources": ["openml_1597"],
            "inputs": ["data/raw/openml_1597/dataset_1597.pq"],
            "output": "data/interim/m3_ulb_fraud.parquet",
            "sha256": "b7efcb35a428bbe22347a05d2437d9177bab07ce61e51214a17bec584ad9496d",
            "committed": False,
        },
        "m3_sample": {  # 5,000-row test sample (all frauds), committed
            "script": "data/prepare_m3.py",
            "sources": ["openml_1597"],
            "inputs": ["data/raw/openml_1597/dataset_1597.pq"],
            "output": "data/prepared/m3_fraud_sample.csv",
            "sha256": "55361d31ee4a7f41253e0365a4be5e0ccf4f3538fd8d2db8119a558de8c7574d",
            "committed": True,
        },
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_registry(path: Path = REGISTRY) -> dict[str, dict[str, dict[str, Any]]]:
    """SOURCES.yaml merged over DEFAULT_REGISTRY (SOURCES.yaml wins, key by key)."""
    data = yaml.safe_load(path.read_text()) or {}
    return {
        "sources": {**DEFAULT_REGISTRY["sources"], **(data.get("sources") or {})},
        "prepared": {**DEFAULT_REGISTRY["prepared"], **(data.get("prepared") or {})},
    }


def _safe_extract(archive: Path) -> None:
    target = archive.parent.resolve()
    with zipfile.ZipFile(archive) as zf:
        for member in zf.namelist():
            if not (target / member).resolve().is_relative_to(target):
                raise SystemExit(f"{archive.name}: refusing to extract unsafe path {member!r}")
        zf.extractall(target)


def fetch(key: str, source: dict[str, Any]) -> Path:
    """Download one raw source into data/raw/<key>/ and fail loudly if its bytes have changed."""
    url, pinned = source["url"], source["sha256"]
    dest = RAW_DIR / key / url.rsplit("/", 1)[-1].replace("+", "_")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print(f"  downloading {url}")
        part = dest.with_name(dest.name + ".part")
        with urllib.request.urlopen(url, timeout=300) as resp, part.open("wb") as fh:
            shutil.copyfileobj(resp, fh)
        part.replace(dest)
    got = sha256_file(dest)
    if got != pinned:
        raise SystemExit(f"{key}: sha256 {got} != pinned {pinned}; source changed - investigate before use")
    if dest.suffix == ".zip":
        _safe_extract(dest)
    return dest


def _versions() -> str:
    out = []
    for pkg in ("numpy", "pandas"):
        try:
            out.append(f"{pkg} {version(pkg)}")
        except PackageNotFoundError:
            out.append(f"{pkg} missing")
    return ", ".join(out)


def check(key: str, entry: dict[str, Any]) -> bool:
    """Verify an existing prepared file against its pin, without downloading or running anything."""
    output = ROOT / entry["output"]
    if not (ROOT / entry["script"]).exists():
        print(f"[{key}] {entry['script']} not written yet - skipped")
        return True
    if not output.exists():
        print(f"[{key}] MISSING {entry['output']} (run: uv run python data/get_data.py {key})")
        return not entry.get("committed", False)
    got, pinned = sha256_file(output), entry.get("sha256")
    if pinned and got != pinned:
        print(f"[{key}] FAIL {entry['output']}: sha256 {got} != pinned {pinned}")
        return False
    print(f"[{key}] OK   {entry['output']} sha256 {got}{'' if pinned else ' (no pin)'}")
    return True


def prepare(key: str, entry: dict[str, Any], sources: dict[str, Any], rebuild: bool = False) -> bool:
    """Build one prepared file, or verify the committed one. Returns False on any mismatch."""
    script, output = ROOT / entry["script"], ROOT / entry["output"]
    if not script.exists():
        print(f"[{key}] {entry['script']} not written yet - skipped")
        return True
    if output.exists() and not rebuild:
        return check(key, entry)
    for src in entry.get("sources", []):
        if src not in sources:
            print(f"[{key}] FAIL: source '{src}' is not registered in data/SOURCES.yaml")
            return False
        fetch(src, sources[src])
    output.parent.mkdir(parents=True, exist_ok=True)
    regen = output.with_name(f"{output.stem}.regenerated{output.suffix}")
    cmd = [sys.executable, "-I", entry["script"], *entry["inputs"], str(regen.relative_to(ROOT))]
    print(f"[{key}] running {' '.join(cmd[2:])}", flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)
    got, pinned = sha256_file(regen), entry.get("sha256")
    if pinned and got != pinned:
        print(
            f"[{key}] FAIL: regenerated file has sha256 {got}, pinned {pinned} ({_versions()}).\n"
            f"       Kept at {regen.relative_to(ROOT)} for inspection. The committed file is the sample of"
            f" record: restore it with `git checkout -- {entry['output']}` rather than replacing it."
        )
        return False
    if output.exists():
        same = sha256_file(output) == got
        regen.unlink()
        print(
            f"[{key}] {'reproduced' if same else 'DIFFERS FROM'} committed {entry['output']} (sha256 {got})"
        )
        return same
    regen.replace(output)
    print(f"[{key}] wrote {entry['output']} sha256 {got}")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Download source data and build the prepared samples of record.")
    ap.add_argument("models", nargs="*", help="model keys, e.g. m1 (default: every registered model)")
    ap.add_argument("--check", action="store_true", help="only verify prepared files; no downloads")
    ap.add_argument("--rebuild", action="store_true", help="re-derive and compare with the committed file")
    args = ap.parse_args(argv)
    registry = load_registry()
    keys = args.models or sorted(registry["prepared"])
    ok = True
    for key in keys:
        entry = registry["prepared"].get(key)
        if entry is None:
            print(f"[{key}] unknown model key (registered: {', '.join(sorted(registry['prepared']))})")
            ok = False
        elif args.check:
            ok = check(key, entry) and ok
        else:
            ok = prepare(key, entry, registry["sources"], rebuild=args.rebuild) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
