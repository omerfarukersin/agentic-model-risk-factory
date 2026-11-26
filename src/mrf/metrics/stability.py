"""Stability: STAB-01 PSI on binned scores and STAB-02 CSI on each characteristic's bins (spec 01 §5).

PSI = sum_i (a_i - e_i) ln(a_i / e_i), with e the expected (development) bin shares and a the actual shares.
Scores are always binned first (D-024): continuous values go into development-decile bins (or the caller's
edges), discrete values are binned by value. Bin shares are floored at 1e-4 so an empty bin stays finite.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

import numpy as np
import pandas as pd

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    bin_samples,
    bootstrap_info,
    coerce_split,
    is_categorical,
    make_result,
    percentile_ci,
)
from mrf.schemas import MetricResult, Split

BinSpec = Sequence[float] | Literal["categorical", "deciles"] | None


def psi_from_counts(
    expected_counts: ArrayLike, actual_counts: ArrayLike, floor: float | None = None
) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """PSI from bin counts. Returns (psi, expected shares, actual shares, per-bin contributions)."""
    floor = float(_rag.convention("psi")["floor"]) if floor is None else float(floor)
    e = np.asarray(expected_counts, dtype=float)
    a = np.asarray(actual_counts, dtype=float)
    if e.shape != a.shape or e.ndim != 1:
        raise ValueError("expected and actual counts must be 1-D arrays of the same length")
    if e.sum() <= 0 or a.sum() <= 0:
        raise ValueError("both samples need at least one observation")
    e_share = np.maximum(e / e.sum(), floor)
    a_share = np.maximum(a / a.sum(), floor)
    contrib = (a_share - e_share) * np.log(a_share / e_share)
    return float(contrib.sum()), e / e.sum(), a / a.sum(), contrib


def _psi_with_ci(
    e_codes: np.ndarray, a_codes: np.ndarray, k: int, n_boot: int, seed: int, level: float, floor: float
) -> tuple[float, np.ndarray, np.ndarray, np.ndarray, float | None, float | None]:
    psi, e_share, a_share, contrib = psi_from_counts(
        np.bincount(e_codes, minlength=k), np.bincount(a_codes, minlength=k), floor
    )
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        e_b = e_codes[rng.integers(0, e_codes.size, size=e_codes.size)]
        a_b = a_codes[rng.integers(0, a_codes.size, size=a_codes.size)]
        boots[b] = psi_from_counts(np.bincount(e_b, minlength=k), np.bincount(a_b, minlength=k), floor)[0]
    lo, hi = percentile_ci(boots, level)
    return psi, e_share, a_share, contrib, lo, hi


def _stability_result(
    metric_id: str,
    name: str,
    ref: str,
    quantity: str,
    expected: pd.Series,
    actual: pd.Series,
    spec: BinSpec,
    *,
    model_key: str,
    split: Split | None,
    expected_split: Split | None,
    group: str | None,
    n_boot: int | None,
    seed: int | None,
) -> MetricResult:
    conv = _rag.convention("psi")
    floor, n_bins = float(conv["floor"]), int(conv["n_bins"])
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    (e_codes, a_codes), labels, how = bin_samples(expected, actual, spec=spec, n_bins=n_bins)
    k = len(labels)
    psi, e_share, a_share, contrib, lo, hi = _psi_with_ci(e_codes, a_codes, k, n_boot, seed, level, floor)
    table = [
        {
            "bin": labels[i],
            "expected_share": e_share[i],
            "actual_share": a_share[i],
            "contribution": contrib[i],
        }
        for i in range(k)
    ]
    return make_result(
        metric_id=metric_id,
        name=name,
        model_key=model_key,
        split=split,
        quantity=quantity,
        value=psi,
        ci=(lo, hi),
        rating=_rag.rate(psi, ref),
        threshold_ref=ref,
        group=group,
        group_kind="characteristic" if group else None,
        details={
            "expected_split": expected_split.value if expected_split else None,
            "n_expected": int(e_codes.size),
            "n_actual": int(a_codes.size),
            "binning": how,
            "bins": k,
            "share_floor": floor,
            "table": table,
            "bootstrap": bootstrap_info(n_boot, seed, level, "expected and actual resampled independently"),
            "ci_note": "PSI is biased upwards in small samples, so the bootstrap CI sits above zero even with no shift",
        },
    )


def psi(
    expected: ArrayLike,
    actual: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    expected_split: Split | str | None = Split.DEV,
    edges: Sequence[float] | None = None,
    categorical: bool = False,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """STAB-01: population stability of the score, `expected` (development) against `actual` (`split`).

    Continuous scores use development-decile bins unless `edges` are given; `categorical=True` (or a score
    with few distinct values) bins by value. A bootstrap CI is reported because PSI cut-offs depend on n.
    """
    if edges is not None and categorical:
        raise ValueError("give edges or categorical=True, not both")
    spec: BinSpec = list(edges) if edges is not None else ("categorical" if categorical else None)
    e, a = pd.Series(np.asarray(expected)), pd.Series(np.asarray(actual))
    if spec is None and not is_categorical(e):
        spec = "deciles"
    return [
        _stability_result(
            "STAB-01",
            "Population stability index (score)",
            "STAB-01.psi",
            "psi",
            e,
            a,
            spec,
            model_key=model_key,
            split=coerce_split(split),
            expected_split=coerce_split(expected_split),
            group=None,
            n_boot=n_boot,
            seed=seed,
        )
    ]


def csi(
    expected: pd.DataFrame,
    actual: pd.DataFrame,
    *,
    model_key: str,
    split: Split | str | None,
    expected_split: Split | str | None = Split.DEV,
    bins: Mapping[str, BinSpec] | None = None,
    columns: Sequence[str] | None = None,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """STAB-02: characteristic stability index for each characteristic, on the model's own bins.

    `bins` maps a column to its edges (right-open, as in the legacy code), 'categorical' or 'deciles'.
    Columns without an entry (from `columns`, default: the keys of `bins`, else every shared column) are
    binned by value when discrete (for example WoE columns, where each value is a bin) or by deciles.
    """
    bins = dict(bins or {})
    cols = (
        list(columns) if columns is not None else (list(bins) or [c for c in expected.columns if c in actual])
    )
    missing = [c for c in cols if c not in expected.columns or c not in actual.columns]
    if missing:
        raise KeyError(f"characteristics missing from the samples: {missing}")
    sp, esp = coerce_split(split), coerce_split(expected_split)
    return [
        _stability_result(
            "STAB-02",
            f"Characteristic stability index: {col}",
            "STAB-02.csi",
            "csi",
            expected[col].reset_index(drop=True),
            actual[col].reset_index(drop=True),
            bins.get(col),
            model_key=model_key,
            split=sp,
            expected_split=esp,
            group=str(col),
            n_boot=n_boot,
            seed=seed,
        )
        for col in cols
    ]
