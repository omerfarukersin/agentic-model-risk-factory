"""Shared helpers for the metric toolkit: input checks, rank statistics, bootstrap, binning, result building.

Conventions (spec 01 §5): y = 1 means default; PD = P(y = 1); a higher score means lower risk.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from mrf.metrics import rag as _rag
from mrf.schemas import RAG, MetricResult, Split

ArrayLike = np.ndarray | pd.Series | Sequence[float] | Sequence[int] | Sequence[bool]

# --------------------------------------------------------------------------------------------
# Input checks
# --------------------------------------------------------------------------------------------


def float_array(x: ArrayLike, name: str) -> np.ndarray:
    """A 1-D float64 copy of x; pandas NA becomes NaN."""
    try:
        arr = pd.Series(x).astype("float64").to_numpy(copy=True)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be numeric") from exc
    if arr.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    return arr


def as_binary(y: ArrayLike, name: str = "y_true") -> np.ndarray:
    """0/1 int8 array. For outcomes, 1 means default; for decisions, 1 means approve."""
    arr = float_array(y, name)
    if np.isnan(arr).any():
        raise ValueError(f"{name} contains missing values")
    if not np.isin(arr, (0.0, 1.0)).all():
        raise ValueError(f"{name} must contain only 0 and 1")
    return arr.astype(np.int8)


def as_prob(p: ArrayLike, name: str = "pd") -> np.ndarray:
    """Finite probabilities in [0, 1]."""
    arr = float_array(p, name)
    if not np.isfinite(arr).all():
        raise ValueError(f"{name} contains missing or infinite values")
    if (arr < 0).any() or (arr > 1).any():
        raise ValueError(f"{name} must lie in [0, 1]")
    return arr


def as_score(s: ArrayLike, name: str = "y_score") -> np.ndarray:
    arr = float_array(s, name)
    if not np.isfinite(arr).all():
        raise ValueError(f"{name} contains missing or infinite values")
    return arr


def same_length(**arrays: np.ndarray) -> int:
    lengths = {k: len(v) for k, v in arrays.items()}
    if len(set(lengths.values())) != 1:
        raise ValueError(f"inputs must have the same length: {lengths}")
    n = next(iter(lengths.values()))
    if n == 0:
        raise ValueError("inputs are empty")
    return n


def need_both_classes(y: np.ndarray, name: str = "y_true") -> None:
    if y.sum() == 0 or y.sum() == y.size:
        raise ValueError(f"{name} needs both defaults (1) and non-defaults (0)")


def coerce_split(split: Split | str | None) -> Split | None:
    if split is None:
        return None
    return Split(str(split).lower()) if not isinstance(split, Split) else split


# --------------------------------------------------------------------------------------------
# Rank statistics
# --------------------------------------------------------------------------------------------


def auc(y: np.ndarray, s: np.ndarray) -> float:
    """AUC = P(score of a default > score of a non-default), ties counted as 1/2 (Mann-Whitney U / n1 n0)."""
    n1 = int(y.sum())
    n0 = y.size - n1
    if n1 == 0 or n0 == 0:
        return math.nan
    ranks = rankdata(s)
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def ks(y: np.ndarray, s: np.ndarray) -> float:
    """KS = max over thresholds of abs(F_default(s) - F_non-default(s)), the two-sample KS statistic."""
    n1 = int(y.sum())
    n0 = y.size - n1
    if n1 == 0 or n0 == 0:
        return math.nan
    order = np.argsort(s, kind="mergesort")
    s_sorted, y_sorted = s[order], y[order]
    cum1 = np.cumsum(y_sorted)
    cum0 = np.arange(1, y.size + 1) - cum1
    block_end = np.r_[s_sorted[1:] != s_sorted[:-1], True]
    return float(np.max(np.abs(cum1[block_end] / n1 - cum0[block_end] / n0)))


class SortedScores:
    """Scores sorted once, so a bootstrap resample (given as row counts) costs O(n) for AUC and KS.

    `rows` restricts the scorer to a subset (e.g. one fairness group); counts are always indexed by the
    global row number, so one count vector per resample serves every scorer.
    """

    def __init__(self, y: np.ndarray, s: np.ndarray, rows: np.ndarray | None = None) -> None:
        rows = np.arange(y.size) if rows is None else np.asarray(rows)
        order = np.argsort(s[rows], kind="mergesort")
        self.rows = rows[order]
        self.y = y[self.rows].astype(float)
        sorted_s = s[self.rows]
        self.starts = (
            np.r_[0, np.flatnonzero(sorted_s[1:] != sorted_s[:-1]) + 1] if rows.size else np.zeros(1, int)
        )

    def auc_ks(self, counts: np.ndarray) -> tuple[float, float]:
        """Weighted AUC (ties count 1/2) and KS for row weights `counts` (a resample's multiplicities)."""
        if self.rows.size == 0:
            return math.nan, math.nan
        w = counts[self.rows]
        pos = np.add.reduceat(w * self.y, self.starts)
        neg = np.add.reduceat(w * (1.0 - self.y), self.starts)
        n_pos, n_neg = pos.sum(), neg.sum()
        if n_pos == 0 or n_neg == 0:
            return math.nan, math.nan
        neg_below = np.cumsum(neg) - neg
        auc_value = (np.dot(pos, neg_below) + 0.5 * np.dot(pos, neg)) / (n_pos * n_neg)
        ks_value = np.max(np.abs(np.cumsum(pos) / n_pos - np.cumsum(neg) / n_neg))
        return float(auc_value), float(ks_value)

    def auc(self, counts: np.ndarray) -> float:
        return self.auc_ks(counts)[0]


def resample_counts(idx: np.ndarray, n: int) -> np.ndarray:
    """Row multiplicities of one bootstrap resample."""
    return np.bincount(idx, minlength=n).astype(float)


# --------------------------------------------------------------------------------------------
# Bootstrap (spec 01 §5: B = 1,000, seed 42, percentile 95%)
# --------------------------------------------------------------------------------------------


def bootstrap_indices(strata: np.ndarray | None, n: int, n_boot: int, seed: int) -> Iterator[np.ndarray]:
    """Resample row indices with replacement, keeping every stratum's size fixed."""
    rng = np.random.default_rng(seed)
    if strata is None:
        groups = [np.arange(n)]
    else:
        codes, _ = pd.factorize(pd.Series(strata), sort=True)
        groups = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
    for _ in range(n_boot):
        yield np.concatenate([g[rng.integers(0, g.size, size=g.size)] for g in groups])


def percentile_ci(stats: Sequence[float] | np.ndarray, level: float) -> tuple[float | None, float | None]:
    arr = np.asarray(stats, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return None, None
    tail = 100.0 * (1.0 - level) / 2.0
    lo, hi = np.percentile(arr, [tail, 100.0 - tail])
    return float(lo), float(hi)


def bootstrap_info(n_boot: int, seed: int, level: float, strata: str, n_failed: int = 0) -> dict[str, Any]:
    info: dict[str, Any] = {
        "n_resamples": n_boot,
        "seed": seed,
        "ci_level": level,
        "method": "percentile",
        "strata": strata,
    }
    if n_failed:
        info["n_resamples_not_computable"] = n_failed
    return info


# --------------------------------------------------------------------------------------------
# Binning
# --------------------------------------------------------------------------------------------


def quantile_edges(x: np.ndarray, n_bins: int) -> np.ndarray:
    """Inner quantile edges of the finite values of x (duplicates dropped)."""
    finite = x[np.isfinite(x)]
    if finite.size == 0:
        return np.array([], dtype=float)
    return np.unique(np.quantile(finite, np.linspace(0.0, 1.0, n_bins + 1)[1:-1]))


def assign_bins(x: np.ndarray, edges: Sequence[float] | np.ndarray) -> np.ndarray:
    """Right-open bins, like a SAS 'IF x < edge' chain: bin 0 is x < e1, bin k is x >= e_k. NaN -> -1."""
    e = np.asarray(edges, dtype=float)
    if e.size and np.any(np.diff(e) <= 0):
        raise ValueError("bin edges must be strictly increasing")
    out = np.searchsorted(e, x, side="right")
    out[np.isnan(x)] = -1
    return out


def edge_labels(edges: Sequence[float] | np.ndarray) -> list[str]:
    e = [f"{v:.6g}" for v in edges]
    if not e:
        return ["all"]
    return [f"< {e[0]}"] + [f"[{a}, {b})" for a, b in zip(e[:-1], e[1:], strict=True)] + [f">= {e[-1]}"]


def is_categorical(x: pd.Series | np.ndarray, max_levels: int | None = None) -> bool:
    """Non-numeric, or numeric with few distinct values (binned by value rather than by deciles)."""
    s = pd.Series(x)
    if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return True
    limit = int(_rag.convention("categorical_max_levels")["value"]) if max_levels is None else max_levels
    return s.nunique(dropna=True) <= limit


def category_codes(reference: pd.Series, *others: pd.Series) -> tuple[list[np.ndarray], list[str]]:
    """Integer codes over the categories of `reference` (in sorted order), then any unseen ones; NaN -> 'missing'."""
    ref = pd.Series(reference).reset_index(drop=True)
    rest = [pd.Series(o).reset_index(drop=True) for o in others]
    labels: list[str] = []

    def key(v: Any) -> str:
        if pd.isna(v):
            return "missing"
        if isinstance(v, float | np.floating) and float(v).is_integer():
            return str(int(v))
        return str(v)

    seen = sorted({key(v) for v in ref}, key=_natural_key)
    labels.extend(seen)
    for o in rest:
        for k in sorted({key(v) for v in o} - set(labels), key=_natural_key):
            labels.append(k)
    index = {lab: i for i, lab in enumerate(labels)}
    codes = [np.array([index[key(v)] for v in s], dtype=np.int64) for s in (ref, *rest)]
    return codes, labels


def _natural_key(label: str) -> tuple[int, float, str]:
    try:
        return (0, float(label), label)
    except ValueError:
        return (1, 0.0, label)


def bin_samples(
    reference: pd.Series | np.ndarray,
    *others: pd.Series | np.ndarray,
    spec: Sequence[float] | str | None,
    n_bins: int,
) -> tuple[list[np.ndarray], list[str], str]:
    """Bin codes 0..k-1 for the reference sample and any others, the bin labels, and how they were binned.

    spec: edges (right-open bins, as in a SAS 'IF x < edge' chain), 'categorical' (by value), 'deciles'
    (quantiles of the reference), or None (by value if discrete, else deciles). Missing values get their
    own 'missing' bin.
    """
    if isinstance(spec, str) and spec not in ("categorical", "deciles"):
        raise ValueError(f"unknown binning {spec!r}: use edges, 'categorical' or 'deciles'")
    ref = pd.Series(np.asarray(reference)).reset_index(drop=True)
    rest = [pd.Series(np.asarray(o)).reset_index(drop=True) for o in others]
    if spec == "categorical" or (spec is None and is_categorical(ref)):
        codes, labels = category_codes(ref, *rest)
        return codes, labels, "by value"
    arrays = [float_array(s, "characteristic") for s in (ref, *rest)]
    if spec is None or spec == "deciles":
        edges = quantile_edges(arrays[0], n_bins)
        how = f"{n_bins}-quantile edges of the reference sample"
    else:
        edges = np.asarray(spec, dtype=float)
        how = "caller-supplied edges (right-open bins)"
    labels = edge_labels(edges)
    codes = [assign_bins(a, edges) for a in arrays]
    if any((c < 0).any() for c in codes):
        codes = [np.where(c < 0, len(labels), c) for c in codes]
        labels = [*labels, "missing"]
    return codes, labels, how


# --------------------------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------------------------

_SLUG_SUBS = (("<=", "le"), (">=", "ge"), ("<", "lt"), (">", "gt"), ("+", "plus"), ("=", "-"))
_SLUG_BAD = re.compile(r"[^A-Za-z0-9_.:#\-]+")


def result_key(metric_id: str, quantity: str, split: Split | None, group: str | None) -> str:
    """A stable, evidence-slug-safe key for one result, e.g. 'FAIR-04.air.AGE_BAND-lt25.holdout'."""
    parts = [metric_id, quantity] + ([group] if group else []) + ([split.value] if split else [])
    text = ".".join(parts)
    for old, new in _SLUG_SUBS:
        text = text.replace(old, new)
    return _SLUG_BAD.sub("_", text).strip("_.")


def to_py(obj: Any) -> Any:
    """JSON-safe copy: numpy scalars and arrays to Python types, non-finite floats to None."""
    if isinstance(obj, Mapping):
        return {str(k): to_py(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple | set | frozenset):
        return [to_py(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_py(v) for v in obj.tolist()]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, Split | RAG):
        return obj.value
    return obj


def finite_or_none(x: float | None) -> float | None:
    if x is None:
        return None
    f = float(x)
    return f if math.isfinite(f) else None


def make_result(
    *,
    metric_id: str,
    name: str,
    model_key: str,
    split: Split | None,
    quantity: str,
    value: float | None,
    ci: tuple[float | None, float | None] = (None, None),
    rating: _rag.Rating | RAG = RAG.NA,
    threshold_ref: str | None = None,
    group: str | None = None,
    group_kind: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> MetricResult:
    rating_obj = rating if isinstance(rating, _rag.Rating) else _rag.Rating(rating)
    d: dict[str, Any] = {"quantity": quantity}
    if group_kind:
        d["group_kind"] = group_kind
    if threshold_ref:
        d["thresholds"] = _rag.bands(threshold_ref)
    if rating_obj.note:
        d["rag_note"] = rating_obj.note
    if rating_obj.inconclusive:
        d["inconclusive"] = True
    d.update(details or {})
    d["result_key"] = result_key(metric_id, quantity, split, group)
    return MetricResult(
        metric_id=metric_id,
        name=name,
        model_key=model_key,
        split=split,
        group=group,
        value=finite_or_none(value),
        ci_low=finite_or_none(ci[0]),
        ci_high=finite_or_none(ci[1]),
        rag=rating_obj.rag,
        threshold_ref=threshold_ref,
        details=to_py(d),
    )
