"""data/prepare_m2.py - UCI 573 (South German Credit) -> data/prepared/m2_south_german_prepared.csv. Seed 42.

    uv run python data/prepare_m2.py                  # download the pinned zip if needed, prepare, check the pin
    uv run python data/prepare_m2.py SRC.asc OUT.csv  # what data/get_data.py runs (it downloads and checks pins)

The source is the zip, because ucimlrepo fails on dataset 573 ("not available for import"). The derivation is
spec 02 Appendix C, unchanged:
    app_id     1..1000 in source order
    bad        1 - kredit (kredit: 1 = good, 0 = bad)
    app_month  SYNTHETIC: uniform over 1973-01..1975-12, the real collection period
    stund      SYNTHETIC LEAK (seeded defect M2-L1): a payment deferral granted during the credit term,
               drawn with probability 0.55 for bad loans and 0.07 for good ones
    split      DEV / HOLDOUT, 70/30 stratified on bad

NumPy does not promise identical Generator streams across versions, so the committed CSV and its SHA-256 are the
sample of record. Writing to the committed path never replaces it with different bytes; a mismatching
regeneration is kept next to it as *.regenerated.csv for inspection.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_URL = "https://archive.ics.uci.edu/static/public/573/south+german+credit+update.zip"
RAW_SHA256 = "0b40d40eb7321693d559e247a556f88a6cc8df8489c3cb2ae084db7592584551"
RAW_ZIP = ROOT / "data" / "raw" / "uci_573" / "south_german_credit_update.zip"  # same path as get_data.py
RAW_MEMBERS = ("SouthGermanCredit.asc", "codetable.txt")
OUTPUT = ROOT / "data" / "prepared" / "m2_south_german_prepared.csv"
# Sample of record, written with numpy 2.5.4 and pandas 3.1.1:
OUTPUT_SHA256 = "c30ea5742cb2741ffb38a585cb9929614719b5dc2bbd1927811f677a05f6c872"
OUTPUT_ROWS = 1000
SEED = 42
HOLDOUT_SHARE = 0.30


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_raw() -> Path:
    """Download the pinned zip into data/raw/uci_573/ if it is absent, verify it and extract the two data files."""
    RAW_ZIP.parent.mkdir(parents=True, exist_ok=True)
    if not RAW_ZIP.exists():
        print(f"downloading {RAW_URL}")
        part = RAW_ZIP.with_name(RAW_ZIP.name + ".part")
        with urllib.request.urlopen(RAW_URL, timeout=300) as resp, part.open("wb") as fh:
            shutil.copyfileobj(resp, fh)
        part.replace(RAW_ZIP)
    got = sha256_file(RAW_ZIP)
    if got != RAW_SHA256:
        raise SystemExit(
            f"uci_573: sha256 {got} != pinned {RAW_SHA256}; source changed - investigate before use"
        )
    with zipfile.ZipFile(RAW_ZIP) as zf:  # named members only, written by basename: no path traversal
        for name in RAW_MEMBERS:
            (RAW_ZIP.parent / name).write_bytes(zf.read(name))
    return RAW_ZIP.parent / RAW_MEMBERS[0]


def prepare(src: Path) -> pd.DataFrame:
    """Spec 02 Appendix C. The order of the random draws is part of the sample of record: do not reorder."""
    d = pd.read_csv(src, sep=r"\s+")
    assert d.shape == (1000, 21), d.shape
    d.insert(0, "app_id", np.arange(1, 1001))
    d["bad"] = 1 - d["kredit"]  # kredit: 1 good, 0 bad
    rng = np.random.default_rng(SEED)
    months = pd.period_range("1973-01", "1975-12", freq="M").astype(str)
    d["app_month"] = rng.choice(months, len(d))  # SYNTHETIC
    p_stund = np.where(d["bad"] == 1, 0.55, 0.07)
    d["stund"] = (rng.random(len(d)) < p_stund).astype(int)  # SYNTHETIC LEAK (M2-L1)
    split = np.array(["DEV"] * len(d), dtype=object)
    for cls in (0, 1):
        idx = rng.permutation(np.where(d["bad"].values == cls)[0])
        split[idx[: int(round(len(idx) * HOLDOUT_SHARE))]] = "HOLDOUT"
    d["split"] = split
    return d


def to_csv_bytes(d: pd.DataFrame) -> bytes:
    return d.to_csv(index=False, lineterminator="\n").encode("utf-8")


def write_output(data: bytes, out: Path) -> int:
    """Write the prepared file. The committed path is only ever written with the pinned bytes."""
    got = hashlib.sha256(data).hexdigest()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.resolve() != OUTPUT.resolve():
        out.write_bytes(data)
        print(f"wrote {out} ({OUTPUT_ROWS} rows) sha256 {got}")
        return 0
    if got != OUTPUT_SHA256:
        regen = OUTPUT.with_name(f"{OUTPUT.stem}.regenerated{OUTPUT.suffix}")
        regen.write_bytes(data)
        print(
            f"FAIL: regenerated sha256 {got} != pinned {OUTPUT_SHA256} (numpy {np.__version__}, pandas"
            f" {pd.__version__}). Kept at {regen} for inspection; the committed file is the sample of record."
        )
        return 1
    if OUTPUT.exists() and sha256_file(OUTPUT) == got:
        print(f"reproduced {OUTPUT} sha256 {got}")
        return 0
    out.write_bytes(data)
    print(f"wrote {OUTPUT} sha256 {got}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prepare the M2 South German Credit sample (seed 42).")
    ap.add_argument(
        "src", nargs="?", type=Path, help="SouthGermanCredit.asc (default: download the pinned zip)"
    )
    ap.add_argument("out", nargs="?", type=Path, default=OUTPUT, help=f"output CSV (default: {OUTPUT})")
    args = ap.parse_args(argv)
    src = args.src if args.src is not None else fetch_raw()
    return write_output(to_csv_bytes(prepare(src)), args.out)


if __name__ == "__main__":
    sys.exit(main())
