"""Discrimination: DISC-01 AUC and Gini, DISC-03 KS (spec 01 §5).

Each point estimate is computed two independent ways and the two must agree to 1e-9 (spec 03 C13):
AUC from ranks and from scikit-learn, KS from our CDF sweep and from scipy.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
from scipy.stats import ks_2samp
from sklearn.metrics import roc_auc_score

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    SortedScores,
    as_binary,
    as_score,
    auc,
    bootstrap_indices,
    bootstrap_info,
    coerce_split,
    ks,
    make_result,
    need_both_classes,
    percentile_ci,
    resample_counts,
    same_length,
)
from mrf.schemas import RAG, MetricResult, Split

Portfolio = Literal["behavioural", "application", "fraud"]
CROSS_CHECK_TOL = 1e-9


def _prepare(y_true: ArrayLike, y_score: ArrayLike, higher_is_riskier: bool) -> tuple[np.ndarray, np.ndarray]:
    y = as_binary(y_true)
    s = as_score(y_score)
    same_length(y_true=y, y_score=s)
    need_both_classes(y)
    return y, (s if higher_is_riskier else -s)


def bootstrap_auc_ks(y: np.ndarray, s: np.ndarray, n_boot: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """AUC and KS on each outcome-stratified bootstrap resample (the same resamples for both)."""
    scorer = SortedScores(y, s)
    out = np.array(
        [scorer.auc_ks(resample_counts(i, y.size)) for i in bootstrap_indices(y, y.size, n_boot, seed)]
    )
    return out[:, 0], out[:, 1]


def auc_gini(
    y_true: ArrayLike,
    y_score: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    portfolio: Portfolio = "behavioural",
    higher_is_riskier: bool = True,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """DISC-01: AUC and Gini with an outcome-stratified bootstrap CI.

    `y_score` is a risk score where higher means more likely to default (e.g. PD). Pass a points score
    (higher = safer) with `higher_is_riskier=False`. Returns [AUC (not rated), Gini (rated)].
    """
    y, s = _prepare(y_true, y_score, higher_is_riskier)
    sp = coerce_split(split)
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)

    auc_value = auc(y, s)
    sk_value = float(roc_auc_score(y, s))
    if abs(auc_value - sk_value) > CROSS_CHECK_TOL:
        raise RuntimeError(f"AUC cross-check failed: ranks {auc_value!r} vs scikit-learn {sk_value!r}")
    boots, _ = bootstrap_auc_ks(y, s, n_boot, seed)
    a_lo, a_hi = percentile_ci(boots, level)
    gini = 2 * auc_value - 1
    g_lo = None if a_lo is None else 2 * a_lo - 1
    g_hi = None if a_hi is None else 2 * a_hi - 1

    ref = f"DISC-01.gini.{portfolio}"
    common = {
        "n": int(y.size),
        "n_events": int(y.sum()),
        "event_rate": float(y.mean()),
        "portfolio": portfolio,
        "score_orientation": "higher_is_riskier" if higher_is_riskier else "higher_is_safer",
        "bootstrap": bootstrap_info(n_boot, seed, level, "outcome", int(np.sum(~np.isfinite(boots)))),
        "cross_check": {"implementation": "sklearn.metrics.roc_auc_score", "auc": sk_value},
    }
    return [
        make_result(
            metric_id="DISC-01",
            name="AUC",
            model_key=model_key,
            split=sp,
            quantity="auc",
            value=auc_value,
            ci=(a_lo, a_hi),
            rating=RAG.NA,
            details={**common, "rated_via": "Gini (= 2 x AUC - 1)"},
        ),
        make_result(
            metric_id="DISC-01",
            name="Gini",
            model_key=model_key,
            split=sp,
            quantity="gini",
            value=gini,
            ci=(g_lo, g_hi),
            rating=_rag.rate(gini, ref),
            threshold_ref=ref,
            details={**common, "auc": auc_value},
        ),
    ]


def ks_statistic(
    y_true: ArrayLike,
    y_score: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    higher_is_riskier: bool = True,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """DISC-03: Kolmogorov-Smirnov separation between defaults and non-defaults, with a bootstrap CI."""
    y, s = _prepare(y_true, y_score, higher_is_riskier)
    sp = coerce_split(split)
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)

    value = ks(y, s)
    sp_value = float(ks_2samp(s[y == 1], s[y == 0]).statistic)
    if abs(value - sp_value) > CROSS_CHECK_TOL:
        raise RuntimeError(f"KS cross-check failed: ours {value!r} vs scipy {sp_value!r}")
    _, boots = bootstrap_auc_ks(y, s, n_boot, seed)
    lo, hi = percentile_ci(boots, level)

    ref = "DISC-03.ks"
    return [
        make_result(
            metric_id="DISC-03",
            name="KS statistic",
            model_key=model_key,
            split=sp,
            quantity="ks",
            value=value,
            ci=(lo, hi),
            rating=_rag.rate(value, ref),
            threshold_ref=ref,
            details={
                "n": int(y.size),
                "n_events": int(y.sum()),
                "bootstrap": bootstrap_info(n_boot, seed, level, "outcome", int(np.sum(~np.isfinite(boots)))),
                "cross_check": {"implementation": "scipy.stats.ks_2samp", "ks": sp_value},
            },
        )
    ]
