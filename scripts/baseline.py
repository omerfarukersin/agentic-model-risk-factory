"""Freeze, verify and triangulate legacy-model baselines (spec 02 §4.2 and §4.5).

    uv run python scripts/baseline.py freeze m1 --engine "R 4.6.1 emulation of m1_pd_scorecard.sas"
    uv run python scripts/baseline.py freeze m1 --engine "SAS (ODA)" --run-by "A. Name"
    uv run python scripts/baseline.py verify [m1 ...]      # default: every model with a frozen baseline
    uv run python scripts/baseline.py triangulate m1       # baseline vs a fresh R-twin run (needs Rscript)

freeze       runs the integrity checks (the files exist, the logs are present, and for m1 the baseline agrees
             with the code constants and the prepared data), writes RUNINFO.yaml and SHA256SUMS, and stores
             sha256(SHA256SUMS) as ingest.baseline.digest in model.yaml. A SAS freeze also triangulates
             against the R twin when Rscript is available.
verify       re-hashes every file listed in SHA256SUMS, rejects missing, changed or unlisted files, and checks
             the manifest digest. The parity harness must refuse to run when this fails.
triangulate  compares two baselines row by row, e.g. the SAS ODA export against the R twin.

Diagnostics print to stdout only (the private freeze log). RUNINFO.yaml records facts, never trap-revealing
checks, because the agents can read it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from mrf.schemas import LegacyModelManifest

ROOT = Path(__file__).resolve().parents[1]
LEGACY_DIR = ROOT / "legacy_models"
SUMS = "SHA256SUMS"
RUNINFO = "RUNINFO.yaml"
TWINS = {"m1": "scripts/baselines/m1_twin.R"}  # emulations live outside legacy_models/ (C16)
PROVISIONAL = "provisional baseline from the R twin until the SAS ODA run (D-022)"
SAS_ATTRIBUTION = "M1 outputs were generated using SAS software (SAS OnDemand for Academics)."
STR_DTYPES = {"SPLIT": str, "OBS_MONTH": str, "BAND": str, "DECISION": str, "OVR_CODE": str}


# --------------------------------------------------------------------------------------------- basics
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(model: str, root: Path = LEGACY_DIR) -> tuple[LegacyModelManifest, Path]:
    for path in sorted(root.glob("*/model.yaml")):
        data = yaml.safe_load(path.read_text()) or {}
        if str(data.get("id")) == model:
            return LegacyModelManifest.model_validate(data), path.parent
    raise SystemExit(f"no legacy model with id {model!r} under {root}")


def baseline_dir(manifest: LegacyModelManifest, mdir: Path) -> Path:
    if manifest.ingest.baseline is None:
        raise SystemExit(f"{manifest.id}: model.yaml has no ingest.baseline section")
    return mdir / manifest.ingest.baseline.dir


def baseline_files(bdir: Path) -> list[str]:
    """Every file under baseline/ except SHA256SUMS and hidden files (e.g. .DS_Store), as posix paths."""
    out = []
    for p in bdir.rglob("*"):
        rel = p.relative_to(bdir)
        if p.is_file() and p.name != SUMS and not any(part.startswith(".") for part in rel.parts):
            out.append(rel.as_posix())
    return sorted(out)


def parse_sums(path: Path) -> dict[str, str]:
    """Read `shasum -a 256` output: '<hex>  <path>' (text mode) or '<hex> *<path>' (binary mode)."""
    listed = {}
    for line in path.read_text().splitlines():
        if line.strip():
            digest, rel = line[:64], line[64:].strip().lstrip("*")
            listed[rel] = digest
    return listed


def read_scored(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, keep_default_na=False, na_values=[], dtype=STR_DTYPES)


# --------------------------------------------------------------------------------------------- verify
def verify(model: str) -> list[str]:
    """Problems with a frozen baseline; an empty list means it verifies."""
    manifest, mdir = load_manifest(model)
    bdir = baseline_dir(manifest, mdir)
    sums = bdir / SUMS
    if not sums.exists():
        return [f"{model}: {sums.relative_to(ROOT)} is missing (run freeze)"]
    problems = []
    listed = parse_sums(sums)
    for rel, digest in listed.items():
        path = bdir / rel
        if not path.exists():
            problems.append(f"{model}: listed file missing: {rel}")
        elif sha256_file(path) != digest:
            problems.append(f"{model}: file changed since freeze: {rel}")
    problems += [f"{model}: file not in {SUMS}: {rel}" for rel in baseline_files(bdir) if rel not in listed]
    actual = sha256_file(sums)
    if manifest.ingest.baseline.digest != actual:
        problems.append(
            f"{model}: model.yaml digest {manifest.ingest.baseline.digest} != sha256({SUMS}) {actual}"
        )
    return problems


# --------------------------------------------------------------------------------------------- m1 checks
def m1_characteristics(raw: pd.DataFrame) -> pd.DataFrame:
    """The DATA BASE step of m1_pd_scorecard.sas, used only to check bins.csv against scored.csv."""
    pay = raw[["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]]
    bill2 = raw.BILL_AMT2.where(raw.BILL_AMT2 > 0)
    return pd.DataFrame(
        {
            "DLQ_CUR": raw.PAY_0.clip(lower=0),
            "DLQ_MAX5": pay.iloc[:, 1:].max(axis=1).clip(lower=0),
            "DLQ_CNT6": (pay >= 1).sum(axis=1),
            "REV_CNT6": (pay == 0).sum(axis=1),
            "NOUSE_CNT6": (pay == -2).sum(axis=1),
            "PIF_CNT6": (pay == -1).sum(axis=1),
            "UTIL_M1": raw.BILL_AMT1 / raw.LIMIT_BAL,
            "PAYR_M1": np.where(raw.BILL_AMT2 > 0, raw.PAY_AMT1 / bill2, -1.0),
            "LIMIT_BAL": raw.LIMIT_BAL,
            "PAYAMT_AVG3": (raw.PAY_AMT1 + raw.PAY_AMT2 + raw.PAY_AMT3) / 3,
            "AGE": raw.AGE,
            "BAL_GRW3": (raw.BILL_AMT1 - raw.BILL_AMT4) / raw.LIMIT_BAL,
        }
    )


def _sas_text(manifest: LegacyModelManifest, mdir: Path) -> str:
    return "\n".join((mdir / f).read_text() for f in manifest.ingest.code_files)


def check_m1(manifest: LegacyModelManifest, mdir: Path) -> list[str]:
    """bins.csv and scaling.json against the SAS constants; scored.csv against both and the prepared data."""
    bdir = baseline_dir(manifest, mdir)
    files = manifest.ingest.baseline.files
    p: list[str] = []
    sas = _sas_text(manifest, mdir)
    bins = pd.read_csv(bdir / files["bins"])
    scaling = json.loads((bdir / files["scaling"]).read_text())
    scored = read_scored(bdir / files["scored"])
    coef = pd.read_csv(bdir / files["coefficients"])
    raw = pd.read_csv(ROOT / manifest.ingest.data[0].path)

    # bins.csv == the %WOE calls in the code
    calls = {v: (e.split(), w.split()) for v, e, w in re.findall(r"%WOE\((\w+),\s*([^,]+),\s*([^)]+)\)", sas)}
    if set(calls) != set(bins.variable):
        p.append(f"bins.csv variables {sorted(set(bins.variable))} != %WOE calls {sorted(calls)}")
    for var, g in bins.groupby("variable", sort=False):
        g = g.sort_values("bin")
        edges, woes = calls.get(var, ([], []))
        if [float(x) for x in g.upper.iloc[:-1]] != [float(x) for x in edges] or [
            float(x) for x in g.woe
        ] != [float(x) for x in woes]:
            p.append(f"bins.csv {var}: edges/WoE differ from m1_woe_bins.sas")

    # scaling.json == the %let constants
    lets = {k: v.strip() for k, v in re.findall(r"(?i)%let\s+(\w+)\s*=\s*([^;]+);", sas)}
    for key, let in (("factor", "FACTOR"), ("offset", "OFFSET"), ("cutoff", "CUTOFF")):
        if float(lets.get(let, "nan")) != float(scaling[key]):
            p.append(f"scaling.json {key}={scaling[key]} != %let {let}={lets.get(let)}")
    if float(lets.get("PMA_F", "nan")) != float(scaling["pma"]["factor"]):
        p.append(f"scaling.json pma.factor != %let PMA_F={lets.get('PMA_F')}")

    # scored.csv rows and keys == the prepared data
    n = manifest.ingest.data[0].rows
    if len(scored) != n or len(raw) != n:
        p.append(f"row counts: scored {len(scored)}, prepared {len(raw)}, manifest {n}")
        return p
    if set(scored.ID) != set(raw.ID):
        p.append("scored.csv IDs differ from the prepared data")
        return p
    raw = raw.set_index("ID").loc[scored.ID.values].reset_index()
    for col in ("SPLIT", "OBS_MONTH", "BAD_FLAG"):
        if not (raw[col].astype(str).values == scored[col].astype(str).values).all():
            p.append(f"scored.csv {col} differs from the prepared data")
    wcols = [f"W_{v}" for v in bins.variable.unique()]
    expected_terms = {"Intercept", *wcols}
    if len(coef) != len(expected_terms) or set(coef.Variable) != expected_terms:
        p.append(f"coefficients.csv terms {sorted(coef.Variable)} != {sorted(expected_terms)}")

    # L0 inputs: bins.csv applied to the prepared data == W_* in scored.csv; n_dev and bad_rate_dev
    ch = m1_characteristics(raw)
    dev = (scored.SPLIT == "DEV").values
    y = scored.BAD_FLAG.values
    for var, g in bins.groupby("variable", sort=False):
        g = g.sort_values("bin")
        idx = np.searchsorted(g.upper.astype(float).values[:-1], ch[var].values, side="right")
        w = g.woe.astype(float).values[idx]
        bad = ~np.isclose(w, scored[f"W_{var}"].values, rtol=0, atol=1e-12)
        if bad.any():
            p.append(f"W_{var}: {int(bad.sum())} rows differ from bins.csv applied to the prepared data")
        for k, row in enumerate(g.itertuples()):
            m = dev & (idx == k)
            if int(m.sum()) != row.n_dev or abs(y[m].mean() - row.bad_rate_dev) > 5e-7:
                p.append(f"bins.csv {var} bin {row.bin}: n_dev/bad_rate_dev differ from the DEV sample")

    # PD_ADJ, SCORE, BAND, DECISION, OVR_CODE recomputed from scaling.json
    pma = scaling["pma"]
    if not np.allclose(np.minimum(scored.PD * pma["factor"], pma["cap"]), scored.PD_ADJ, rtol=0, atol=1e-12):
        p.append("PD_ADJ != min(PD * pma.factor, pma.cap)")
    raw_score = scaling["offset"] + scaling["factor"] * np.log((1 - scored.PD_ADJ) / scored.PD_ADJ)
    score = np.sign(raw_score) * np.floor(np.abs(raw_score) + 0.5)
    tie = np.abs(np.abs(raw_score) % 1 - 0.5) < 1e-9
    off = (score != scored.SCORE) & ~tie
    if off.any():
        p.append(
            f"SCORE differs from scaling.json for {int(off.sum())} rows (ties excluded: {int(tie.sum())})"
        )
    band = np.full(n, "F", dtype=object)
    for b in reversed([b for b in scaling["bands"] if b["min_score"] is not None]):
        band[scored.SCORE.values >= b["min_score"]] = b["band"]
    if (band != scored.BAND.values).any():
        p.append(f"BAND differs from scaling.json bands for {int((band != scored.BAND.values).sum())} rows")
    expected_conditions = [
        "UTIL_M1 >= 1 and DECISION = 'APPROVE'",
        "LIMIT_BAL >= 500000 and DECISION = 'DECLINE' and DLQ_CUR < 2 and SCORE >= CUTOFF - 15",
    ]
    if [o["condition"] for o in scaling["overrides"]] != expected_conditions:
        p.append("scaling.json overrides no longer match the rules this check implements")
    s = scored.SCORE.values
    dec = np.where(s >= scaling["cutoff"], scaling["decision_positive"], scaling["decision_negative"]).astype(
        object
    )
    ovr = np.full(n, "", dtype=object)
    p01 = (ch.UTIL_M1.values >= 1) & (dec == "APPROVE")
    dec[p01], ovr[p01] = "DECLINE", "P01"
    v01 = (
        (raw.LIMIT_BAL.values >= 500000)
        & (dec == "DECLINE")
        & (ch.DLQ_CUR.values < 2)
        & (s >= scaling["cutoff"] - 15)
    )
    dec[v01], ovr[v01] = "APPROVE", "V01"
    if (dec != scored.DECISION.values).any() or (ovr != scored.OVR_CODE.values).any():
        p.append("DECISION/OVR_CODE differ from the cut-off and override rules in scaling.json")

    # score_bands.csv == aggregates of scored.csv
    bands_file = files.get("bands")
    if bands_file:
        got = (
            pd.read_csv(bdir / bands_file, keep_default_na=False)
            .sort_values(["SPLIT", "BAND"])
            .reset_index(drop=True)
        )
        exp = (
            scored.groupby(["SPLIT", "BAND"])
            .agg(
                N=("BAD_FLAG", "size"),
                N_BAD=("BAD_FLAG", "sum"),
                BAD_RATE=("BAD_FLAG", "mean"),
                SCORE_MIN=("SCORE", "min"),
                SCORE_MAX=("SCORE", "max"),
            )
            .reset_index()
        )
        same = (
            len(got) == len(exp)
            and all(
                np.allclose(got[c].astype(float), exp[c].astype(float), rtol=0, atol=1e-12)
                for c in ("N", "N_BAD", "BAD_RATE", "SCORE_MIN", "SCORE_MAX")
            )
            and (got.SPLIT.values == exp.SPLIT.values).all()
            and (got.BAND.values == exp.BAND.values).all()
        )
        if not same:
            p.append("score_bands.csv differs from the aggregates of scored.csv")
    feed = bdir / "ifrs9_pd_feed.csv"
    if feed.exists():
        f = pd.read_csv(feed, dtype={"OBS_MONTH": str})
        if not (
            len(f) == n
            and (f.ID.values == scored.ID.values).all()
            and (f.OBS_MONTH.values == scored.OBS_MONTH.values).all()
            and np.allclose(f.PD_ADJ, scored.PD_ADJ, rtol=0, atol=1e-15)
        ):
            p.append("ifrs9_pd_feed.csv differs from scored.csv (ID, OBS_MONTH, PD_ADJ)")
    return p


CHECKS = {"m1": check_m1}


# --------------------------------------------------------------------------------------------- triangulate
def compare_baselines(a: Path, b: Path, manifest: LegacyModelManifest) -> dict[str, Any]:
    """Row-by-row differences between two baseline folders with the same file layout."""
    files = manifest.ingest.baseline.files
    cols = manifest.ingest.baseline.columns
    out: dict[str, Any] = {}
    ca, cb = pd.read_csv(a / files["coefficients"]), pd.read_csv(b / files["coefficients"])
    c = ca.merge(cb, on="Variable", suffixes=("_a", "_b"))
    out["coef_terms_matched"] = int(len(c))
    out["coef_max_abs_diff"] = float((c.Estimate_a - c.Estimate_b).abs().max())
    sa, sb = read_scored(a / files["scored"]), read_scored(b / files["scored"])
    s = sa.merge(sb, on=cols.get("id", "ID"), suffixes=("_a", "_b"))
    out["rows_matched"] = int(len(s))
    prefix = cols.get("woe_prefix", "W_")
    woe = [col for col in sa.columns if col.startswith(prefix)]
    out["woe_max_abs_diff"] = (
        float(max((s[f"{w}_a"] - s[f"{w}_b"]).abs().max() for w in woe)) if woe else None
    )
    for key in ("linear_predictor", "p_event", "p_event_final"):
        name = cols.get(key)
        if name and f"{name}_a" in s:
            out[f"{name}_max_abs_diff"] = float((s[f"{name}_a"] - s[f"{name}_b"]).abs().max())
    for key in ("score", "band", "decision", "override"):
        name = cols.get(key)
        if name and f"{name}_a" in s:
            out[f"{name}_mismatches"] = int((s[f"{name}_a"].astype(str) != s[f"{name}_b"].astype(str)).sum())
    return out


def run_twin(model: str, manifest: LegacyModelManifest, outdir: Path) -> None:
    if model not in TWINS:
        raise SystemExit(f"{model}: no R twin registered")
    if shutil.which("Rscript") is None:
        raise SystemExit("Rscript is not on PATH")
    subprocess.run(
        ["Rscript", TWINS[model], manifest.ingest.data[0].path, str(outdir)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def triangulate(model: str, against: Path | None = None) -> dict[str, Any]:
    manifest, mdir = load_manifest(model)
    bdir = baseline_dir(manifest, mdir)
    if against is not None:
        return compare_baselines(bdir, against, manifest)
    with tempfile.TemporaryDirectory(prefix=f"{model}_twin_") as tmp:
        run_twin(model, manifest, Path(tmp))
        return compare_baselines(bdir, Path(tmp), manifest)


# --------------------------------------------------------------------------------------------- freeze
def detect_source(bdir: Path) -> str:
    logs = [p for p in (bdir / "logs").glob("*") if p.is_file() and not p.name.startswith(".")]
    twin = [p for p in logs if "twin" in p.name.lower()]
    sas = [p for p in logs if p.suffix == ".log" and "SYSVLONG=" in p.read_text(errors="replace")]
    if twin and sas:
        raise SystemExit("baseline/logs holds both an R-twin log and a SAS log: remove the stale one first")
    return "r_twin" if twin else "sas" if sas else "other"


def engine_version_from_logs(bdir: Path) -> str | None:
    for path in sorted((bdir / "logs").glob("*.log")):
        text = path.read_text(errors="replace")
        if m := re.search(r"SYSVLONG=(\S+)", text):
            return f"SAS {m.group(1)}"
        if m := re.search(r"engine:\s*(R version [^\n]+)", text):
            return m.group(1).strip()
    return None


def update_manifest_digest(mdir: Path, digest: str) -> None:
    path = mdir / "model.yaml"
    lines = path.read_text().splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if re.match(r"\s+digest:", line)]
    if len(hits) != 1:
        raise SystemExit(f"{path}: expected exactly one 'digest:' line, found {len(hits)}")
    m = re.match(r"(\s+digest:\s*)\S*(\s*#.*)?(\r?\n)?$", lines[hits[0]])
    assert m is not None
    comment = f"  {m.group(2).strip()}" if m.group(2) else ""
    lines[hits[0]] = f"{m.group(1)}{digest}{comment}{m.group(3) or ''}"
    path.write_text("".join(lines))


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def _count_rows(path: Path) -> int:
    with path.open("rb") as fh:
        return sum(1 for _ in fh) - 1


def freeze(
    model: str,
    engine: str,
    engine_version: str | None = None,
    run_by: str | None = None,
    status: str | None = None,
) -> str:
    manifest, mdir = load_manifest(model)
    bdir = baseline_dir(manifest, mdir)
    files = manifest.ingest.baseline.files
    missing = [f for f in files.values() if not (bdir / f).exists()]
    if missing:
        raise SystemExit(f"{model}: baseline files missing: {missing}")
    if not any(p.is_file() for p in (bdir / "logs").glob("*")):
        raise SystemExit(f"{model}: baseline/logs/ is empty; add the engine log and listing")
    source = detect_source(bdir)
    problems = CHECKS[model](manifest, mdir) if model in CHECKS else []
    for line in problems:
        print(f"  CHECK FAILED: {line}")
    if problems:
        raise SystemExit(f"{model}: {len(problems)} check(s) failed; nothing frozen")
    print(
        f"[{model}] integrity checks passed ({'model-specific + ' if model in CHECKS else ''}files and logs)"
    )

    if source == "r_twin":
        generated_by, default_status = TWINS[model], PROVISIONAL
        attribution = "Parity is against an R emulation of the SAS program; the SAS run is pending (D-022)."
        precision = "17 significant digits (sprintf %.17g)"
    elif source == "sas":
        generated_by = f"{_rel(mdir)}/{manifest.ingest.entrypoint}"
        default_status = "baseline of record from the SAS OnDemand for Academics run (D-022)"
        attribution, precision = SAS_ATTRIBUTION, "BEST32."
    else:
        generated_by = f"{_rel(mdir)}/{manifest.ingest.entrypoint}"
        default_status, attribution, precision = f"baseline of record: {engine}", None, None

    scored = read_scored(bdir / files["scored"]) if "scored" in files else None
    split_col = manifest.ingest.keys.get("split", "SPLIT")
    # bins.csv and scaling.json are written by the author from the code constants, then checked above
    authored = sorted(files[k] for k in ("bins", "scaling") if k in files)
    outputs = sorted(set(baseline_files(bdir)) - {RUNINFO, *authored})
    newest = max((bdir / f).stat().st_mtime for f in outputs)
    code = [
        {"path": f"{_rel(mdir)}/{f}", "sha256": sha256_file(mdir / f)} for f in manifest.ingest.code_files
    ]
    if source == "r_twin":
        code.append({"path": generated_by, "sha256": sha256_file(ROOT / generated_by)})
    inputs = []
    for d in manifest.ingest.data:
        path = ROOT / d.path
        inputs.append(
            {"path": d.path, "sha256": sha256_file(path), "rows": _count_rows(path)}
            if path.exists()
            else {"path": d.path, "sha256": d.sha256, "rows": d.rows, "present": False}
        )
    info: dict[str, Any] = {
        "model_id": model,
        "status": status or default_status,
        "engine": engine,
        "engine_version": engine_version or engine_version_from_logs(bdir),
        "generated_by": generated_by,
        "run_at": datetime.fromtimestamp(newest, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frozen_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run_by": run_by or "Proofline team, for the parity engineer",
        "inputs": inputs,
        "code": code,
        "engine_outputs": outputs,
        "author_files": authored,
    }
    if scored is not None:
        info["rows"] = {
            "scored": int(len(scored)),
            **{k: int(v) for k, v in scored[split_col].value_counts().sort_index().items()},
        }
    if "coefficients" in files:
        info["coefficients"] = int(len(pd.read_csv(bdir / files["coefficients"])))
    if precision:
        info["export_precision"] = precision
    if attribution:
        info["attribution"] = attribution
    (bdir / RUNINFO).write_text(yaml.safe_dump(info, sort_keys=False, allow_unicode=True, width=110))

    (bdir / SUMS).write_text("".join(f"{sha256_file(bdir / f)}  {f}\n" for f in baseline_files(bdir)))
    digest = sha256_file(bdir / SUMS)
    update_manifest_digest(mdir, digest)
    problems = verify(model)
    if problems:
        raise SystemExit("verify failed right after freeze: " + "; ".join(problems))
    print(f"[{model}] frozen: {len(baseline_files(bdir))} files, digest {digest}")
    if source == "sas" and model in TWINS and shutil.which("Rscript"):
        print(f"[{model}] triangulation against the R twin (private log):")
        for k, v in triangulate(model).items():
            print(f"    {k}: {v}")
    return digest


# --------------------------------------------------------------------------------------------- CLI
def _frozen_models() -> list[str]:
    out = []
    for path in sorted(LEGACY_DIR.glob("*/model.yaml")):
        data = yaml.safe_load(path.read_text()) or {}
        base = (data.get("ingest") or {}).get("baseline") or {}
        if base.get("digest") or (path.parent / base.get("dir", "baseline") / SUMS).exists():
            out.append(str(data["id"]))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Freeze, verify and triangulate legacy-model baselines.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze", help="check, write RUNINFO.yaml and SHA256SUMS, set the manifest digest")
    f.add_argument("model")
    f.add_argument(
        "--engine", required=True, help='e.g. "SAS (ODA)" or "R 4.6.1 emulation of m1_pd_scorecard.sas"'
    )
    f.add_argument("--engine-version", help="default: SYSVLONG or the R version found in baseline/logs")
    f.add_argument("--run-by", help="who ran the engine")
    f.add_argument("--status", help="override the default status line")
    v = sub.add_parser("verify", help="check SHA256SUMS and the manifest digest")
    v.add_argument("models", nargs="*")
    t = sub.add_parser("triangulate", help="compare the baseline with another run (default: the R twin)")
    t.add_argument("model")
    t.add_argument("--against", type=Path, help="another baseline folder (default: a fresh R-twin run)")
    args = ap.parse_args(argv)

    if args.cmd == "freeze":
        freeze(args.model, args.engine, args.engine_version, args.run_by, args.status)
        return 0
    if args.cmd == "triangulate":
        for k, val in triangulate(args.model, args.against).items():
            print(f"{k}: {val}")
        return 0
    models = args.models or _frozen_models()
    failed = False
    for model in models:
        problems = verify(model)
        print(f"[{model}] {'OK' if not problems else 'FAIL'}")
        for line in problems:
            print(f"  {line}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
