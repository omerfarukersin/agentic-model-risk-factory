"""Parity engine: compare a rebuilt model with the legacy baseline at L0–L4 (BLUEPRINT C10).

Levels and pass rules come from ``config/parity.yaml`` (approved and hashed at Gate 1):

* **L0** per-row WoE: identical (``atol`` 0.0), with the same record IDs on both sides.
* **L1** coefficients matched by term name: ``|b_rebuilt - b_legacy| <= atol + rtol * |b_legacy|``
  for every term (``numpy.testing.assert_allclose`` semantics, legacy as the reference).
* **L2** P(event) per row: ``max |p_rebuilt - p_legacy| <= atol``.
* **L3** points per row: identical, except listed rounding ties.
* **L4** decisions per row: match rate at least ``min_match_rate`` (1.0), with differences listed.

Rows present on only one side count as mismatches at every row level: parity on "every row" cannot
be claimed when rows are missing. Two missing values compare as equal (the legacy and the rebuild
agree that the value is missing).

``parity.yaml`` does not carry the L3 tie window or the tie cap, so the engine uses the values in
``docs/specs/01-validation-and-ss123.md`` §6 (Run A: unrounded value within 1e-9 of .5; Run B:
within 1e-6; ties at most 0.1% of N) unless ``parity.yaml`` adds ``levels.L3.tie_eps`` or
``levels.L3.max_tie_share``. The loaded values and their source are recorded in ``parity.json``.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel

from mrf.schemas import EvidenceType, ParityLevel, ParityResult, ParityRun, evidence_id

#: Spec 01 §6 L3 tie windows and cap, used when parity.yaml does not define them.
SPEC01_TIE_EPS: dict[ParityRun, float] = {ParityRun.A: 1e-9, ParityRun.B: 1e-6}
SPEC01_MAX_TIE_SHARE = 0.001
#: Cap on per-row ID lists written into ParityResult.details (the counts are always complete).
MAX_LISTED_IDS = 100
LEVEL_METRIC = {
    ParityLevel.L0: "woe_per_row",
    ParityLevel.L1: "coefficients",
    ParityLevel.L2: "probabilities",
    ParityLevel.L3: "points",
    ParityLevel.L4: "decisions",
}
_INTERCEPT_NAMES = {"INTERCEPT", "(INTERCEPT)", "CONST", "_CONST_", "_INTERCEPT_"}


# ------------------------------------------------------------------------------------------------
# Tolerances (config/parity.yaml)
# ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Tolerances:
    l0_atol: float
    l1_rtol: float
    l1_atol: float
    l2_atol: float
    l3_rule: str
    l3_tie_eps: Mapping[ParityRun, float]
    l3_max_tie_share: float
    l4_min_match_rate: float
    run_levels: Mapping[ParityRun, tuple[ParityLevel, ...]]
    max_iterations: int
    detectors_implemented: tuple[str, ...]
    source: str = "config/parity.yaml"
    sha256: str | None = None
    version: int | None = None
    notes: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "sha256": self.sha256,
            "version": self.version,
            "L0": {"rule": "identical", "atol": self.l0_atol},
            "L1": {"rtol": self.l1_rtol, "atol": self.l1_atol},
            "L2": {"atol": self.l2_atol},
            "L3": {
                "rule": self.l3_rule,
                "tie_eps": {run.value: eps for run, eps in self.l3_tie_eps.items()},
                "max_tie_share": self.l3_max_tie_share,
            },
            "L4": {"min_match_rate": self.l4_min_match_rate},
            "runs": {run.value: [lv.value for lv in levels] for run, levels in self.run_levels.items()},
            "max_iterations": self.max_iterations,
            "detectors_implemented": list(self.detectors_implemented),
            "notes": list(self.notes),
        }


def load_tolerances(path: Path | None = None) -> Tolerances:
    """Read ``config/parity.yaml``. Values are used as written; nothing is loosened here."""
    import yaml

    from mrf.config import CONFIG_DIR

    path = path or CONFIG_DIR / "parity.yaml"
    raw_bytes = path.read_bytes()
    cfg = yaml.safe_load(raw_bytes) or {}
    levels = cfg["levels"]
    l3 = levels.get("L3", {})
    notes: list[str] = []
    tie_cfg = l3.get("tie_eps")
    if isinstance(tie_cfg, Mapping):
        tie_eps = {ParityRun(k): float(v) for k, v in tie_cfg.items()}
    elif tie_cfg is not None:
        tie_eps = {run: float(tie_cfg) for run in ParityRun}
    else:
        tie_eps = dict(SPEC01_TIE_EPS)
        notes.append("L3 tie window not in parity.yaml: spec 01 §6 values used (Run A 1e-9, Run B 1e-6)")
    if "max_tie_share" in l3:
        share = float(l3["max_tie_share"])
    else:
        share = SPEC01_MAX_TIE_SHARE
        notes.append("L3 tie cap not in parity.yaml: spec 01 §6 value used (ties at most 0.1% of N)")
    runs = cfg.get("runs", {})
    run_levels = {ParityRun(k): tuple(ParityLevel(lv) for lv in v.get("levels", [])) for k, v in runs.items()}
    return Tolerances(
        l0_atol=float(levels["L0"].get("atol", 0.0)),
        l1_rtol=float(levels["L1"]["rtol"]),
        l1_atol=float(levels["L1"]["atol"]),
        l2_atol=float(levels["L2"]["atol"]),
        l3_rule=str(l3.get("rule", "identical_except_listed_rounding_ties")),
        l3_tie_eps=tie_eps,
        l3_max_tie_share=share,
        l4_min_match_rate=float(levels["L4"].get("min_match_rate", 1.0)),
        run_levels=run_levels,
        max_iterations=int(cfg.get("redevelop", {}).get("max_iterations", 4)),
        detectors_implemented=tuple(cfg.get("detectors_implemented", [])),
        source=str(path),
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
        version=cfg.get("version"),
        notes=tuple(notes),
    )


# ------------------------------------------------------------------------------------------------
# Aligned comparison
# ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ScoredColumns:
    """Column names in scored.csv (the manifest's ``baseline.columns``; spec 02 §5 defaults)."""

    id: str = "ID"
    split: str = "SPLIT"
    linear_predictor: str = "XB"
    p_event: str = "PD"
    p_event_final: str = "PD_ADJ"
    score: str = "SCORE"
    band: str = "BAND"
    decision: str = "DECISION"
    override: str = "OVR_CODE"
    woe_prefix: str = "W_"
    unrounded_suffix: str = "__UNROUNDED"

    @classmethod
    def from_manifest(cls, columns: Mapping[str, str] | None) -> ScoredColumns:
        if not columns:
            return cls()
        known = {k: v for k, v in columns.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def normalize_ids(values: pd.Series | Sequence[Any]) -> pd.Series:
    """Record IDs as strings; integral numbers lose any '.0' so '7' and 7.0 match."""
    s = pd.Series(values).reset_index(drop=True)
    num = pd.to_numeric(s, errors="coerce")
    if len(s) and num.notna().all():
        arr = num.to_numpy(dtype=np.float64)
        if np.all(np.isfinite(arr)) and np.all(arr == np.round(arr)):
            return pd.Series(arr.astype(np.int64).astype(str))
    return s.astype(str).str.strip()


def _column_map(frame: pd.DataFrame) -> dict[str, str]:
    return {str(c).upper(): str(c) for c in frame.columns}


@dataclass
class Comparison:
    """Legacy and rebuilt outputs aligned on the record ID (union of IDs, legacy order first)."""

    run: ParityRun
    columns: ScoredColumns
    ids: np.ndarray
    present_legacy: np.ndarray
    present_rebuilt: np.ndarray
    legacy: pd.DataFrame  # columns upper-cased, index = position in ids
    rebuilt: pd.DataFrame
    woe_columns: list[str]
    legacy_coefficients: dict[str, float] | None = None
    rebuilt_coefficients: dict[str, float] | None = None
    duplicate_ids_legacy: int = 0
    duplicate_ids_rebuilt: int = 0
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.ids)

    @property
    def both(self) -> np.ndarray:
        return self.present_legacy & self.present_rebuilt

    @property
    def missing_in_rebuilt(self) -> np.ndarray:
        return self.present_legacy & ~self.present_rebuilt

    @property
    def extra_in_rebuilt(self) -> np.ndarray:
        return self.present_rebuilt & ~self.present_legacy

    def has(self, side: str, column: str) -> bool:
        frame = self.legacy if side == "legacy" else self.rebuilt
        return column.upper() in frame.columns

    def num(self, side: str, column: str) -> np.ndarray | None:
        frame = self.legacy if side == "legacy" else self.rebuilt
        col = column.upper()
        if col not in frame.columns:
            return None
        return pd.to_numeric(frame[col], errors="coerce").to_numpy(dtype=np.float64)

    def text(self, side: str, column: str) -> np.ndarray | None:
        frame = self.legacy if side == "legacy" else self.rebuilt
        col = column.upper()
        if col not in frame.columns:
            return None
        s = frame[col]
        out = s.astype(object).where(s.notna(), "")
        return np.array([str(x).strip().upper() for x in out], dtype=object)


def build_comparison(
    legacy_scored: pd.DataFrame,
    rebuilt_scored: pd.DataFrame,
    *,
    run: ParityRun,
    columns: ScoredColumns | None = None,
    legacy_coefficients: Mapping[str, float] | None = None,
    rebuilt_coefficients: Mapping[str, float] | None = None,
) -> Comparison:
    columns = columns or ScoredColumns()
    frames = []
    dups = []
    for frame in (legacy_scored, rebuilt_scored):
        cmap = _column_map(frame)
        if columns.id.upper() not in cmap:
            raise KeyError(f"ID column {columns.id!r} is missing from a scored frame")
        f = frame.copy()
        f.columns = [str(c).upper() for c in f.columns]
        f.index = normalize_ids(f[columns.id.upper()]).to_numpy()
        dup = f.index.duplicated(keep="first")
        dups.append(int(dup.sum()))
        frames.append(f[~dup])
    leg, reb = frames
    legacy_ids = set(leg.index)
    extra = [i for i in reb.index if i not in legacy_ids]
    ids = np.array(list(leg.index) + extra, dtype=object)
    union = pd.Index(ids)
    present_l = union.isin(leg.index)
    present_r = union.isin(reb.index)
    leg_al = leg.reindex(ids).reset_index(drop=True)
    reb_al = reb.reindex(ids).reset_index(drop=True)
    prefix = columns.woe_prefix.upper()
    woe = [c for c in leg_al.columns if c.startswith(prefix)]
    return Comparison(
        run=run,
        columns=columns,
        ids=ids,
        present_legacy=present_l,
        present_rebuilt=present_r,
        legacy=leg_al,
        rebuilt=reb_al,
        woe_columns=woe,
        legacy_coefficients=dict(legacy_coefficients) if legacy_coefficients is not None else None,
        rebuilt_coefficients=dict(rebuilt_coefficients) if rebuilt_coefficients is not None else None,
        duplicate_ids_legacy=dups[0],
        duplicate_ids_rebuilt=dups[1],
    )


# ------------------------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------------------------


def jsonable(x: Any) -> Any:
    """Plain JSON types (numpy scalars and arrays converted; non-finite floats become None)."""
    if isinstance(x, Mapping):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, list | tuple | set | np.ndarray):
        return [jsonable(v) for v in x]
    if isinstance(x, np.bool_ | bool):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, float | np.floating):
        v = float(x)
        return v if math.isfinite(v) else None
    if isinstance(x, BaseModel):
        return x.model_dump(mode="json")
    return x


def _listed(ids: np.ndarray, mask: np.ndarray, cap: int = MAX_LISTED_IDS) -> tuple[list[str], bool]:
    picked = [str(i) for i in ids[mask]]
    return picked[:cap], len(picked) > cap


def _equal_num(a: np.ndarray, b: np.ndarray, atol: float) -> np.ndarray:
    both_nan = np.isnan(a) & np.isnan(b)
    with np.errstate(invalid="ignore"):
        close = np.abs(a - b) <= atol if atol > 0 else a == b
    return both_nan | close


def _max_abs(a: np.ndarray, b: np.ndarray, rows: np.ndarray) -> float | None:
    ok = rows & np.isfinite(a) & np.isfinite(b)
    if not ok.any():
        return None
    return float(np.max(np.abs(a[ok] - b[ok])))


def normalize_term(term: str) -> str:
    t = str(term).strip().upper()
    return "INTERCEPT" if t in _INTERCEPT_NAMES else t


def parity_evidence_slug(run: ParityRun, level: ParityLevel | str, iteration: int | None = None) -> str:
    """Evidence slug: ``B-L1`` for the final result, ``B-IT1-L1`` for an earlier iteration."""
    lv = level.value if isinstance(level, ParityLevel) else str(level)
    return f"{run.value}-IT{iteration}-{lv}" if iteration is not None else f"{run.value}-{lv}"


def _eid(run_id: str | None, slug: str | None) -> str | None:
    if run_id is None or slug is None:
        return None
    return evidence_id(run_id, EvidenceType.PAR, slug)


# ------------------------------------------------------------------------------------------------
# Levels
# ------------------------------------------------------------------------------------------------


def compare_l0(cmp: Comparison, tol: Tolerances, *, evidence: str | None = None) -> ParityResult:
    """L0: record IDs and N identical, and every per-row WoE value identical."""
    both = cmp.both
    rows_bad = ~both.copy()
    by_col: dict[str, int] = {}
    missing_cols: list[str] = []
    max_diff: float | None = None
    for col in cmp.woe_columns:
        a = cmp.num("legacy", col)
        b = cmp.num("rebuilt", col)
        if b is None:
            missing_cols.append(col)
            rows_bad |= both
            continue
        eq = _equal_num(a, b, tol.l0_atol)
        bad = both & ~eq
        by_col[col] = int(bad.sum())
        rows_bad |= bad
        d = _max_abs(a, b, both)
        if d is not None:
            max_diff = d if max_diff is None else max(max_diff, d)
    if not cmp.woe_columns:
        rows_bad |= True
    listed, truncated = _listed(cmp.ids, rows_bad)
    dup = cmp.duplicate_ids_legacy + cmp.duplicate_ids_rebuilt
    passed = not rows_bad.any() and not missing_cols and dup == 0 and bool(cmp.woe_columns)
    return ParityResult(
        run=cmp.run,
        level=ParityLevel.L0,
        metric=LEVEL_METRIC[ParityLevel.L0],
        n_compared=cmp.n,
        n_mismatch=int(rows_bad.sum()),
        max_abs_diff=max_diff,
        tolerance_abs=tol.l0_atol,
        passed=passed,
        evidence_id=evidence,
        details=jsonable(
            {
                "rule": "identical",
                "n_legacy": int(cmp.present_legacy.sum()),
                "n_rebuilt": int(cmp.present_rebuilt.sum()),
                "n_missing_in_rebuilt": int(cmp.missing_in_rebuilt.sum()),
                "n_extra_in_rebuilt": int(cmp.extra_in_rebuilt.sum()),
                "n_duplicate_ids": dup,
                "columns_compared": cmp.woe_columns,
                "columns_missing_in_rebuilt": missing_cols,
                "mismatch_by_column": by_col,
                "mismatch_ids": listed,
                "mismatch_ids_truncated": truncated,
            }
        ),
    )


def compare_l1(
    legacy: Mapping[str, float] | None,
    rebuilt: Mapping[str, float] | None,
    tol: Tolerances,
    *,
    run: ParityRun,
    legacy_se: Mapping[str, float] | None = None,
    rebuilt_se: Mapping[str, float] | None = None,
    evidence: str | None = None,
) -> ParityResult:
    """L1: every coefficient, matched by term name, within ``atol + rtol * |legacy|``."""
    legacy = legacy or {}
    rebuilt = rebuilt or {}
    leg = {normalize_term(k): (k, float(v)) for k, v in legacy.items()}
    reb = {normalize_term(k): (k, float(v)) for k, v in rebuilt.items()}
    lse = {normalize_term(k): float(v) for k, v in (legacy_se or {}).items() if v is not None}
    rse = {normalize_term(k): float(v) for k, v in (rebuilt_se or {}).items() if v is not None}
    terms = list(leg) + [t for t in reb if t not in leg]
    rows = []
    n_bad, max_diff, flips = 0, None, 0
    for t in terms:
        if t not in leg or t not in reb:
            n_bad += 1
            rows.append(
                {
                    "term": leg[t][0] if t in leg else reb[t][0],
                    "legacy": leg[t][1] if t in leg else None,
                    "rebuilt": reb[t][1] if t in reb else None,
                    "within": False,
                }
            )
            continue
        lv, rv = leg[t][1], reb[t][1]
        diff = abs(rv - lv)
        allowed = tol.l1_atol + tol.l1_rtol * abs(lv)
        ok = diff <= allowed
        n_bad += 0 if ok else 1
        max_diff = diff if max_diff is None else max(max_diff, diff)
        flips += int(lv != 0 and rv != 0 and np.sign(lv) != np.sign(rv))
        row = {
            "term": leg[t][0],
            "legacy": lv,
            "rebuilt": rv,
            "abs_diff": diff,
            "allowed": allowed,
            "within": ok,
        }
        if t in lse and t in rse:
            row["se_legacy"], row["se_rebuilt"] = lse[t], rse[t]
            row["se_rel_diff"] = abs(rse[t] - lse[t]) / abs(lse[t]) if lse[t] else None
        rows.append(row)
    missing = [leg[t][0] for t in leg if t not in reb]
    extra = [reb[t][0] for t in reb if t not in leg]
    passed = bool(terms) and n_bad == 0
    se_rel = [r["se_rel_diff"] for r in rows if r.get("se_rel_diff") is not None]
    return ParityResult(
        run=run,
        level=ParityLevel.L1,
        metric=LEVEL_METRIC[ParityLevel.L1],
        n_compared=len(terms),
        n_mismatch=n_bad,
        max_abs_diff=max_diff,
        tolerance_abs=tol.l1_atol,
        tolerance_rel=tol.l1_rtol,
        passed=passed,
        evidence_id=evidence,
        details=jsonable(
            {
                "rule": "|b_rebuilt - b_legacy| <= atol + rtol * |b_legacy| for every term",
                "terms": rows,
                "missing_in_rebuilt": missing,
                "extra_in_rebuilt": extra,
                "n_sign_flips": flips,
                "se_max_rel_diff": max(se_rel) if se_rel else None,
                "se_note": "standard errors are reported for information; parity.yaml sets no SE tolerance",
            }
        ),
    )


def compare_l2(cmp: Comparison, tol: Tolerances, *, evidence: str | None = None) -> ParityResult:
    """L2: P(event) per row within ``atol``."""
    col = cmp.columns.p_event
    a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
    details: dict[str, Any] = {
        "column": col,
        "rule": f"|p_rebuilt - p_legacy| <= {tol.l2_atol:g} on every row",
    }
    if a is None or b is None:
        details["error"] = f"column {col} missing on the {'legacy' if a is None else 'rebuilt'} side"
        return ParityResult(
            run=cmp.run,
            level=ParityLevel.L2,
            metric=LEVEL_METRIC[ParityLevel.L2],
            n_compared=cmp.n,
            n_mismatch=cmp.n,
            tolerance_abs=tol.l2_atol,
            passed=False,
            evidence_id=evidence,
            details=jsonable(details),
        )
    both = cmp.both
    ok = both & _equal_num(a, b, tol.l2_atol)
    bad = ~ok
    nan_mismatch = both & (np.isnan(a) ^ np.isnan(b))
    max_diff = _max_abs(a, b, both)
    finite = both & np.isfinite(a) & np.isfinite(b)
    if finite.any():
        d = np.abs(a - b)
        d[~finite] = -1.0
        worst = int(np.argmax(d))
        details["worst_id"] = str(cmp.ids[worst])
        details["mean_abs_diff"] = float(np.mean(np.abs(a[finite] - b[finite])))
    details["n_nan_mismatch"] = int(nan_mismatch.sum())
    details["n_missing_rows"] = int((~both).sum())
    fa, fb = cmp.num("legacy", cmp.columns.p_event_final), cmp.num("rebuilt", cmp.columns.p_event_final)
    if fa is not None and fb is not None:
        details["p_event_final"] = {
            "column": cmp.columns.p_event_final,
            "max_abs_diff": _max_abs(fa, fb, both),
        }
    listed, truncated = _listed(cmp.ids, bad)
    details["mismatch_ids"], details["mismatch_ids_truncated"] = listed, truncated
    return ParityResult(
        run=cmp.run,
        level=ParityLevel.L2,
        metric=LEVEL_METRIC[ParityLevel.L2],
        n_compared=cmp.n,
        n_mismatch=int(bad.sum()),
        max_abs_diff=max_diff,
        tolerance_abs=tol.l2_atol,
        passed=not bad.any(),
        evidence_id=evidence,
        details=jsonable(details),
    )


def tie_mask(unrounded: np.ndarray, eps: float) -> np.ndarray:
    """Rows whose unrounded value lies within ``eps`` of a half-way point (x.5)."""
    with np.errstate(invalid="ignore"):
        frac = unrounded - np.floor(unrounded)
        return np.isfinite(unrounded) & (np.abs(frac - 0.5) <= eps)


def compare_l3(cmp: Comparison, tol: Tolerances, *, evidence: str | None = None) -> ParityResult:
    """L3: points identical, except rounding ties (unrounded value within eps of .5), each listed."""
    col = cmp.columns.score
    eps = float(tol.l3_tie_eps.get(cmp.run, SPEC01_TIE_EPS[cmp.run]))
    a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
    details: dict[str, Any] = {
        "column": col,
        "rule": tol.l3_rule,
        "tie_eps": eps,
        "max_tie_share": tol.l3_max_tie_share,
    }
    if a is None or b is None:
        details["error"] = f"column {col} missing on the {'legacy' if a is None else 'rebuilt'} side"
        return ParityResult(
            run=cmp.run,
            level=ParityLevel.L3,
            metric=LEVEL_METRIC[ParityLevel.L3],
            n_compared=cmp.n,
            n_mismatch=cmp.n,
            passed=False,
            evidence_id=evidence,
            details=jsonable(details),
        )
    both = cmp.both
    mism = ~(both & _equal_num(a, b, 0.0))
    raw_col = col + cmp.columns.unrounded_suffix
    ties = np.zeros(cmp.n, dtype=bool)
    available = []
    for side in ("rebuilt", "legacy"):
        u = cmp.num(side, raw_col)
        if u is not None:
            ties |= tie_mask(u, eps)
            available.append(side)
    tie_mism = mism & ties & both
    non_tie = mism & ~tie_mism
    cap = int(math.floor(tol.l3_max_tie_share * cmp.n))
    passed = not non_tie.any() and int(tie_mism.sum()) <= cap
    diff = b - a
    m_both = mism & both & np.isfinite(diff)
    tie_ids, tie_trunc = _listed(cmp.ids, tie_mism, cap=max(cap, MAX_LISTED_IDS))
    listed, truncated = _listed(cmp.ids, mism)
    details.update(
        {
            "unrounded_available": available,
            "tie_cap": cap,
            "n_ties_listed": int(tie_mism.sum()),
            "tie_ids": tie_ids,
            "tie_ids_truncated": tie_trunc,
            "n_non_tie_mismatch": int(non_tie.sum()),
            "diff_counts": {
                "-1": int((m_both & (diff == -1)).sum()),
                "+1": int((m_both & (diff == 1)).sum()),
                "other": int((m_both & (np.abs(diff) != 1)).sum()),
            },
            "mismatch_ids": listed,
            "mismatch_ids_truncated": truncated,
        }
    )
    return ParityResult(
        run=cmp.run,
        level=ParityLevel.L3,
        metric=LEVEL_METRIC[ParityLevel.L3],
        n_compared=cmp.n,
        n_mismatch=int(mism.sum()),
        max_abs_diff=_max_abs(a, b, both),
        tolerance_abs=0.0,
        passed=passed,
        evidence_id=evidence,
        details=jsonable(details),
    )


class DecisionReversal(BaseModel):
    """How many decisions a rebuild would flip against the legacy model (the demo's consequence)."""

    n_compared: int
    n_reversed: int
    approve_to_decline: int
    decline_to_approve: int
    n_unmatched_rows: int
    share_reversed: float
    positive_label: str
    by_split: dict[str, int] = {}


def decisions_reversed(
    legacy: Comparison | Sequence[Any] | np.ndarray,
    rebuilt: Sequence[Any] | np.ndarray | None = None,
    *,
    positive: str = "APPROVE",
    splits: Sequence[Any] | None = None,
) -> DecisionReversal:
    """Count the rows where the rebuilt decision differs from the legacy decision.

    Pass a :class:`Comparison` (preferred: rows are aligned by ID and split by SPLIT), or two
    aligned sequences of decision labels.
    """
    pos = positive.strip().upper()
    if isinstance(legacy, Comparison):
        cmp = legacy
        a = cmp.text("legacy", cmp.columns.decision)
        b = cmp.text("rebuilt", cmp.columns.decision)
        if a is None or b is None:
            raise KeyError(f"decision column {cmp.columns.decision!r} missing")
        both = cmp.both
        sp = cmp.text("legacy", cmp.columns.split)
    else:
        if rebuilt is None:
            raise ValueError("pass a Comparison, or both legacy and rebuilt decisions")
        a = np.array([str(x).strip().upper() for x in legacy], dtype=object)
        b = np.array([str(x).strip().upper() for x in rebuilt], dtype=object)
        if len(a) != len(b):
            raise ValueError("legacy and rebuilt decisions must be aligned (same length)")
        both = np.ones(len(a), dtype=bool)
        sp = np.array([str(x).strip().upper() for x in splits], dtype=object) if splits is not None else None
    rev = both & (a != b)
    a2d = rev & (a == pos)
    d2a = rev & (b == pos)
    by_split: dict[str, int] = {}
    if sp is not None:
        for s in sorted(set(sp[rev])):
            by_split[str(s)] = int((rev & (sp == s)).sum())
    n = int(both.sum())
    return DecisionReversal(
        n_compared=n,
        n_reversed=int(rev.sum()),
        approve_to_decline=int(a2d.sum()),
        decline_to_approve=int(d2a.sum()),
        n_unmatched_rows=int((~both).sum()),
        share_reversed=float(rev.sum() / n) if n else 0.0,
        positive_label=positive,
        by_split=by_split,
    )


def compare_l4(
    cmp: Comparison, tol: Tolerances, *, positive: str = "APPROVE", evidence: str | None = None
) -> ParityResult:
    """L4: decisions identical on every row (match rate >= min_match_rate), differences listed.

    ``max_abs_diff`` holds the share of rows whose decision differs and ``tolerance_abs`` the share
    allowed (1 - min_match_rate, so 0.0 with parity.yaml as approved).
    """
    col = cmp.columns.decision
    a, b = cmp.text("legacy", col), cmp.text("rebuilt", col)
    if a is None or b is None:
        return ParityResult(
            run=cmp.run,
            level=ParityLevel.L4,
            metric=LEVEL_METRIC[ParityLevel.L4],
            n_compared=cmp.n,
            n_mismatch=cmp.n,
            passed=False,
            evidence_id=evidence,
            details={"error": f"column {col} missing"},
        )
    both = cmp.both
    bad = ~(both & (a == b))
    n_bad = int(bad.sum())
    rate = 1.0 - n_bad / cmp.n if cmp.n else 0.0
    listed, truncated = _listed(cmp.ids, bad)
    details: dict[str, Any] = {
        "column": col,
        "match_rate": rate,
        "min_match_rate": tol.l4_min_match_rate,
        "mismatch_ids": listed,
        "mismatch_ids_truncated": truncated,
        "reversal": decisions_reversed(cmp, positive=positive).model_dump(),
    }
    oa, ob = cmp.text("legacy", cmp.columns.override), cmp.text("rebuilt", cmp.columns.override)
    if oa is not None and ob is not None:
        details["override_code_mismatches"] = int((both & (oa != ob)).sum())
    return ParityResult(
        run=cmp.run,
        level=ParityLevel.L4,
        metric=LEVEL_METRIC[ParityLevel.L4],
        n_compared=cmp.n,
        n_mismatch=n_bad,
        max_abs_diff=float(n_bad / cmp.n) if cmp.n else None,
        tolerance_abs=float(1.0 - tol.l4_min_match_rate),
        passed=bool(cmp.n) and rate >= tol.l4_min_match_rate,
        evidence_id=evidence,
        details=jsonable(details),
    )


def evaluate(
    cmp: Comparison,
    tol: Tolerances,
    *,
    levels: Sequence[ParityLevel] | None = None,
    run_id: str | None = None,
    iteration: int | None = None,
    positive: str = "APPROVE",
    legacy_se: Mapping[str, float] | None = None,
    rebuilt_se: Mapping[str, float] | None = None,
) -> list[ParityResult]:
    """Run the levels configured for this run (parity.yaml ``runs.<A|B>.levels``) in order."""
    levels = list(levels) if levels is not None else list(tol.run_levels.get(cmp.run, tuple(ParityLevel)))
    out: list[ParityResult] = []
    for lv in levels:
        ev = _eid(run_id, parity_evidence_slug(cmp.run, lv, iteration))
        if lv is ParityLevel.L0:
            out.append(compare_l0(cmp, tol, evidence=ev))
        elif lv is ParityLevel.L1:
            out.append(
                compare_l1(
                    cmp.legacy_coefficients,
                    cmp.rebuilt_coefficients,
                    tol,
                    run=cmp.run,
                    legacy_se=legacy_se,
                    rebuilt_se=rebuilt_se,
                    evidence=ev,
                )
            )
        elif lv is ParityLevel.L2:
            out.append(compare_l2(cmp, tol, evidence=ev))
        elif lv is ParityLevel.L3:
            out.append(compare_l3(cmp, tol, evidence=ev))
        elif lv is ParityLevel.L4:
            out.append(compare_l4(cmp, tol, positive=positive, evidence=ev))
    return out


def run_status(results: Sequence[ParityResult]) -> str:
    """``PASS`` when every evaluated level passed, else ``FAIL`` (spec 01 §6; PASS-EXPLAINED needs a human)."""
    return "PASS" if results and all(r.passed for r in results) else "FAIL"
