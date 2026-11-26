"""Load a frozen legacy baseline (``legacy_models/<id>/baseline/``, spec 02 §2.7 and §4.5).

The loader accepts the SAS ODS ``ParameterEstimates`` export (``Variable, DF, Estimate, StdErr, ...``),
the R twin's export with the same columns, and the generic ``term, estimate, std_error`` layout.
If ``SHA256SUMS`` exists, every listed file is checked and a mismatch raises
:class:`BaselineIntegrityError`: the parity harness refuses to run on a modified baseline.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from mrf.parity.engine import ScoredColumns
from mrf.parity.porter import BinSpec

_TERM_COLS = ("variable", "term", "parameter", "name")
_EST_COLS = ("estimate", "coef", "coefficient", "value")
_SE_COLS = ("stderr", "std_error", "stderror", "se", "std.error")


class BaselineIntegrityError(RuntimeError):
    """SHA256SUMS does not match the baseline files: refuse to run parity."""


@dataclass
class LegacyBaseline:
    dir: Path
    scored: pd.DataFrame
    coefficients: dict[str, float]
    std_errors: dict[str, float]
    columns: ScoredColumns = field(default_factory=ScoredColumns)
    bins: list[BinSpec] | None = None
    r_bins: dict[str, list[tuple[str, float]]] | None = None  # variable -> [(level, woe)], level order
    scaling: dict[str, Any] | None = None
    log_text: str | None = None
    log_name: str | None = None
    integrity: dict[str, Any] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # name -> sha256

    def summary(self) -> dict[str, Any]:
        return {
            "dir": str(self.dir),
            "n_rows": int(len(self.scored)),
            "n_terms": len(self.coefficients),
            "files": self.files,
            "integrity": self.integrity,
            "log": self.log_name,
        }


def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_checksums(base_dir: Path, *, required: bool = False) -> dict[str, Any]:
    """Check ``SHA256SUMS`` (``shasum -a 256`` format). Raises on any mismatch or missing file."""
    sums = base_dir / "SHA256SUMS"
    if not sums.exists():
        if required:
            raise BaselineIntegrityError(f"{sums} is missing: the baseline is not frozen")
        return {"status": "unverified", "reason": "SHA256SUMS not present (baseline not frozen yet)"}
    checked: dict[str, str] = {}
    bad: list[str] = []
    for line in sums.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line.strip())
        if not m:
            continue
        expected, name = m.group(1).lower(), m.group(2).strip()
        path = base_dir / name
        if not path.exists() or sha256_path(path) != expected:
            bad.append(name)
        checked[name] = expected
    if bad:
        raise BaselineIntegrityError(f"SHA256SUMS check failed for: {', '.join(bad)}")
    return {"status": "verified", "files_checked": len(checked), "sha256sums": sha256_path(sums)}


def _pick(cols: list[str], names: tuple[str, ...]) -> str | None:
    low = {c.lower(): c for c in cols}
    for n in names:
        if n in low:
            return low[n]
    return None


def read_coefficients(path: Path) -> tuple[dict[str, float], dict[str, float]]:
    frame = pd.read_csv(path)
    cols = [str(c) for c in frame.columns]
    term, est, se = _pick(cols, _TERM_COLS), _pick(cols, _EST_COLS), _pick(cols, _SE_COLS)
    if term is None or est is None:
        raise ValueError(f"{path}: cannot find term and estimate columns in {cols}")
    coefs = {str(t).strip(): float(v) for t, v in zip(frame[term], frame[est], strict=True)}
    ses: dict[str, float] = {}
    if se is not None:
        ses = {str(t).strip(): float(v) for t, v in zip(frame[term], frame[se], strict=True) if pd.notna(v)}
    return coefs, ses


def _operator_from_inclusivity(text: str) -> str:
    """'lower <= x < upper', '[lo, hi)' or 'right_open' -> IF x < upper; 'x <= upper' or '(lo, hi]' -> <=."""
    t = text.strip().lower()
    m = re.search(r"x\s*(<=|<)\s*upper", t)
    if m:
        return m.group(1)
    if t.endswith("]") or "right_closed" in t or "left_open" in t:
        return "<="
    return "<"


def read_bins(path: Path) -> list[BinSpec] | None:
    """Best-effort parse of bins.csv (variable, bin, lower, upper, inclusivity, woe, ...)."""
    try:
        frame = pd.read_csv(path)
    except (OSError, ValueError):
        return None
    cols = {c.lower(): c for c in frame.columns}
    if not {"variable", "upper", "woe"} <= set(cols):
        return None
    specs: list[BinSpec] = []
    order_col = cols.get("bin")
    for var, grp in frame.groupby(cols["variable"], sort=False):
        g = grp.sort_values(order_col) if order_col else grp
        uppers = pd.to_numeric(g[cols["upper"]], errors="coerce").tolist()
        woes = pd.to_numeric(g[cols["woe"]], errors="coerce").tolist()
        incl = str(g[cols["inclusivity"]].iloc[0]).lower() if "inclusivity" in cols else ""
        op = _operator_from_inclusivity(incl)
        edges = tuple(float(u) for u in uppers[:-1])
        name = str(var).upper()
        specs.append(BinSpec(name, f"W_{name}", edges, tuple(float(w) for w in woes), op, "bins.csv", 0))
    return specs or None


def read_r_bins(path: Path) -> dict[str, list[tuple[str, float]]] | None:
    """bins.csv written by an R scorecard (variable, bin, woe, ...): each variable's levels in file order."""
    try:
        frame = pd.read_csv(path, dtype={"bin": str})
    except (OSError, ValueError):
        return None
    cols = {c.lower(): c for c in frame.columns}
    if not {"variable", "bin", "woe"} <= set(cols) or "upper" in cols:
        return None
    out: dict[str, list[tuple[str, float]]] = {}
    for var, label, woe in zip(frame[cols["variable"]], frame[cols["bin"]], frame[cols["woe"]], strict=True):
        out.setdefault(str(var), []).append((str(label), float(woe)))
    return out or None


def load_baseline(
    base_dir: Path,
    *,
    columns: ScoredColumns | None = None,
    require_checksums: bool = False,
) -> LegacyBaseline:
    """Load coefficients.csv and scored.csv (plus bins.csv, scaling.json and a log when present)."""
    base_dir = Path(base_dir)
    integrity = verify_checksums(base_dir, required=require_checksums)
    coef_path, scored_path = base_dir / "coefficients.csv", base_dir / "scored.csv"
    for p in (coef_path, scored_path):
        if not p.exists():
            raise FileNotFoundError(p)
    coefs, ses = read_coefficients(coef_path)
    scored = pd.read_csv(scored_path, keep_default_na=False, na_values=["", "."])
    files = {p.name: sha256_path(p) for p in (coef_path, scored_path)}
    bins = r_bins = None
    if (base_dir / "bins.csv").exists():
        bins = read_bins(base_dir / "bins.csv")
        r_bins = read_r_bins(base_dir / "bins.csv")
        files["bins.csv"] = sha256_path(base_dir / "bins.csv")
    scaling = None
    if (base_dir / "scaling.json").exists():
        scaling = json.loads((base_dir / "scaling.json").read_text(encoding="utf-8"))
        files["scaling.json"] = sha256_path(base_dir / "scaling.json")
    log_text = log_name = None
    logs = sorted((base_dir / "logs").glob("*.log")) if (base_dir / "logs").is_dir() else []
    if logs:
        log_name = f"logs/{logs[0].name}"
        log_text = logs[0].read_text(encoding="utf-8", errors="replace")
    return LegacyBaseline(
        dir=base_dir,
        scored=scored,
        coefficients=coefs,
        std_errors=ses,
        columns=columns or ScoredColumns(),
        bins=bins,
        r_bins=r_bins,
        scaling=scaling,
        log_text=log_text,
        log_name=log_name,
        integrity=integrity,
        files=files,
    )
