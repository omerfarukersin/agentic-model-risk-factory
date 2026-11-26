"""data/prepare_m3.py - ULB credit-card fraud (OpenML 1597 parquet) -> the prepared M3 data and a test sample.

    uv run python data/prepare_m3.py                     # download the pinned parquet if needed, build both outputs
    uv run python data/prepare_m3.py SRC.pq OUT.parquet  # full prepared file   (data/get_data.py, key m3)
    uv run python data/prepare_m3.py SRC.pq OUT.csv      # 5,000-row test sample (data/get_data.py, key m3_sample)

The output type follows the OUT suffix:
    .parquet  data/interim/m3_ulb_fraud.parquet (git-ignored, 73 MB): a byte-identical copy of the verified source,
              written only after the schema checks pass. Its SHA-256 is therefore the source pin. The legacy code
              derives everything else itself (row_id, hour, log_amt and the real-time split).
    .csv      data/prepared/m3_fraud_sample.csv (committed): every fraud (492) plus 4,508 non-frauds drawn without
              replacement with seed 42, kept in source order, Class as 0/1. For fast tests only, never for metrics.

Why the parquet and not fetch_openml(1597): OpenML marks Time as the row identifier and scikit-learn drops row-id
columns, so Time would be lost. The parquet stores Class as the strings '0'/'1'.
Licence: ODbL 1.0 (database) and DbCL 1.0 (contents). The sample is a derivative database, so share-alike applies.
NumPy does not promise identical Generator streams across versions: the committed sample and its SHA-256 are the
sample of record, and writing to the committed path never replaces it with different bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_URL = "https://data.openml.org/datasets/0000/1597/dataset_1597.pq"
RAW_SHA256 = "b7efcb35a428bbe22347a05d2437d9177bab07ce61e51214a17bec584ad9496d"
RAW_PQ = ROOT / "data" / "raw" / "openml_1597" / "dataset_1597.pq"  # same path as get_data.py
FULL_OUTPUT = ROOT / "data" / "interim" / "m3_ulb_fraud.parquet"
SAMPLE_OUTPUT = ROOT / "data" / "prepared" / "m3_fraud_sample.csv"
# Sample of record, written with numpy 2.5.4 and pandas 3.1.1:
SAMPLE_SHA256 = "55361d31ee4a7f41253e0365a4be5e0ccf4f3538fd8d2db8119a558de8c7574d"
SEED = 42
SAMPLE_ROWS = 5000
COLUMNS = ["Time", *[f"V{i}" for i in range(1, 29)], "Amount", "Class"]
N_ROWS, N_FRAUD = 284_807, 492


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_raw() -> Path:
    """Download the pinned parquet into data/raw/openml_1597/ if it is absent (allow a few minutes), then verify it."""
    RAW_PQ.parent.mkdir(parents=True, exist_ok=True)
    if not RAW_PQ.exists():
        print(f"downloading {RAW_URL} (73 MB)")
        part = RAW_PQ.with_name(RAW_PQ.name + ".part")
        with urllib.request.urlopen(RAW_URL, timeout=600) as resp, part.open("wb") as fh:
            shutil.copyfileobj(resp, fh)
        part.replace(RAW_PQ)
    got = sha256_file(RAW_PQ)
    if got != RAW_SHA256:
        raise SystemExit(
            f"openml_1597: sha256 {got} != pinned {RAW_SHA256}; source changed - investigate before use"
        )
    return RAW_PQ


def load_checked(src: Path) -> pd.DataFrame:
    """Read the source parquet and check the facts the legacy model and its documents rely on."""
    df = pd.read_parquet(src)
    assert list(df.columns) == COLUMNS, list(df.columns)
    assert df.shape == (N_ROWS, len(COLUMNS)), df.shape
    cls = df["Class"].astype(str)
    assert set(cls.unique()) == {"0", "1"}, sorted(cls.unique())
    assert int((cls == "1").sum()) == N_FRAUD
    assert df["Time"].min() == 0 and df["Time"].max() == 172_792 and df["Time"].is_monotonic_increasing
    print(
        f"source ok: {N_ROWS} rows, {N_FRAUD} frauds, {int(df.duplicated().sum())} exact duplicate rows,"
        f" {int((df['Amount'] == 0).sum())} zero amounts"
    )
    return df


def build_sample(df: pd.DataFrame) -> bytes:
    """Every fraud plus non-frauds drawn without replacement (seed 42), in source order, as CSV bytes."""
    y = df["Class"].astype(str).astype(int).to_numpy()
    fraud, legit = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    rng = np.random.default_rng(SEED)
    keep = np.sort(np.concatenate([fraud, rng.choice(legit, size=SAMPLE_ROWS - fraud.size, replace=False)]))
    sample = df.iloc[keep].reset_index(drop=True)
    sample["Class"] = y[keep]
    data = sample.to_csv(index=False, lineterminator="\n").encode("utf-8")
    back = pd.read_csv(io.BytesIO(data))  # shortest round-trip float text: the CSV must reproduce every value
    assert back.shape == sample.shape and np.array_equal(back.to_numpy(float), sample.to_numpy(float))
    return data


def write_sample(data: bytes, out: Path) -> int:
    got = hashlib.sha256(data).hexdigest()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.resolve() != SAMPLE_OUTPUT.resolve():
        out.write_bytes(data)
        print(f"wrote {out} ({SAMPLE_ROWS} rows) sha256 {got}")
        return 0
    if got != SAMPLE_SHA256:
        regen = SAMPLE_OUTPUT.with_name(f"{SAMPLE_OUTPUT.stem}.regenerated{SAMPLE_OUTPUT.suffix}")
        regen.write_bytes(data)
        print(
            f"FAIL: regenerated sample sha256 {got} != pinned {SAMPLE_SHA256} (numpy {np.__version__}, pandas"
            f" {pd.__version__}). Kept at {regen} for inspection; the committed file is the sample of record."
        )
        return 1
    if SAMPLE_OUTPUT.exists() and sha256_file(SAMPLE_OUTPUT) == got:
        print(f"reproduced {SAMPLE_OUTPUT} sha256 {got}")
        return 0
    out.write_bytes(data)
    print(f"wrote {SAMPLE_OUTPUT} ({SAMPLE_ROWS} rows) sha256 {got}")
    return 0


def write_full(src: Path, out: Path) -> int:
    """Copy the verified source byte for byte, so the prepared file's SHA-256 is the source pin."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and sha256_file(out) == RAW_SHA256:
        print(f"up to date {out} sha256 {RAW_SHA256}")
        return 0
    part = out.with_name(out.name + ".part")
    shutil.copyfile(src, part)
    got = sha256_file(part)
    if got != RAW_SHA256:
        part.unlink()
        print(f"FAIL: {src} has sha256 {got}, not the pinned {RAW_SHA256}")
        return 1
    part.replace(out)
    print(f"wrote {out} ({N_ROWS} rows) sha256 {got}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Prepare the M3 fraud data (full copy and a 5,000-row test sample)."
    )
    ap.add_argument(
        "src", nargs="?", type=Path, help="dataset_1597.pq (default: download the pinned parquet)"
    )
    ap.add_argument("out", nargs="?", type=Path, help="*.parquet for the full file, *.csv for the sample")
    args = ap.parse_args(argv)
    src = args.src if args.src is not None else fetch_raw()
    df = load_checked(src)
    if args.out is None:
        return max(write_full(src, FULL_OUTPUT), write_sample(build_sample(df), SAMPLE_OUTPUT))
    if args.out.suffix == ".csv":
        return write_sample(build_sample(df), args.out)
    if args.out.suffix in (".parquet", ".pq"):
        return write_full(src, args.out)
    ap.error(f"cannot tell the output type from {args.out.name!r}: use .parquet (full) or .csv (sample)")
    return 2


if __name__ == "__main__":
    sys.exit(main())
