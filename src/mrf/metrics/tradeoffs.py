"""Trade-off analyses: the less-discriminatory refit (spec 03 §3.3) and post-model-adjustment impact (SS1/23 5.1).

Both are information for a human decision, so neither is rated:
- refit_without_feature: refit the logistic model without one input (e.g. W_AGE) and report the Gini cost
  against the change in the approval-rate ratio, as evidence for the s.19 "proportionate means" question.
- pma_impact: decisions and approval rates with and without an overlay (e.g. M1's PD x 1.15).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd
import statsmodels.api as sm

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    SortedScores,
    as_binary,
    as_prob,
    auc,
    bootstrap_indices,
    bootstrap_info,
    coerce_split,
    make_result,
    need_both_classes,
    percentile_ci,
    resample_counts,
    same_length,
)
from mrf.metrics.fairness import _groups, _rates
from mrf.schemas import RAG, MetricResult, Split


def _fit_logit(X: pd.DataFrame, y: np.ndarray) -> tuple[pd.Series, bool]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = sm.Logit(y, sm.add_constant(X.astype(float), has_constant="add")).fit(disp=0, maxiter=100)
    return fit.params, bool(fit.mle_retvals.get("converged", False))


def _predict(params: pd.Series, X: pd.DataFrame) -> np.ndarray:
    design = sm.add_constant(X.astype(float), has_constant="add")[params.index]
    return np.asarray(1.0 / (1.0 + np.exp(-(design.to_numpy() @ params.to_numpy()))), dtype=float)


def approve_lowest_pd(pd_: np.ndarray, approval_rate: float) -> np.ndarray:
    """Approve the lowest-PD share `approval_rate` (ties at the threshold are all approved)."""
    if not 0 < approval_rate <= 1:
        raise ValueError("approval_rate must lie in (0, 1]")
    k = max(1, int(round(approval_rate * pd_.size)))
    threshold = np.partition(pd_, k - 1)[k - 1]
    return (pd_ <= threshold).astype(np.int8)


def _dir(codes: np.ndarray, approve: np.ndarray, elig: list[int], k: int) -> float:
    r = _rates(codes, approve.astype(float), np.ones(approve.size, dtype=bool), k)[elig]
    top = float(np.max(r))
    return float(np.min(r)) / top if top > 0 else float("nan")


def refit_without_feature(
    X_dev: pd.DataFrame,
    y_dev: ArrayLike,
    X_eval: pd.DataFrame,
    y_eval: ArrayLike,
    groups_eval: ArrayLike,
    *,
    feature: str,
    attribute: str,
    model_key: str,
    split: Split | str | None = Split.HOLDOUT,
    approval_rate: float | None = None,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """Refit a statsmodels logit of P(default) with and without `feature` on the development rows, then compare
    on the evaluation rows: Gini, and the approval-rate ratio across `attribute` groups (min / max approval
    rate over groups with n >= 100 and >= 20 defaults). Both models approve the same share (`approval_rate`,
    default: decline the riskiest 20%), so the ratio moves only because the ranking moves.

    Returns [change in Gini, change in approval-rate ratio], both "without minus with", not rated.
    """
    if feature not in X_dev.columns or feature not in X_eval.columns:
        raise KeyError(f"{feature!r} must be a column of X_dev and X_eval")
    cols = list(X_dev.columns)
    reduced = [c for c in cols if c != feature]
    if not reduced:
        raise ValueError("dropping the feature would leave no inputs")
    yd = as_binary(y_dev, "y_dev")
    ye = as_binary(y_eval, "y_eval")
    same_length(y_dev=yd, X_dev=np.empty(len(X_dev)))
    same_length(y_eval=ye, X_eval=np.empty(len(X_eval)))
    need_both_classes(yd, "y_dev")
    need_both_classes(ye, "y_eval")
    rate = (
        float(_rag.convention("fairness")["default_approval_rate"])
        if approval_rate is None
        else float(approval_rate)
    )
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)

    params_full, conv_full = _fit_logit(X_dev[cols], yd)
    params_red, conv_red = _fit_logit(X_dev[reduced], yd)
    Xe = X_eval.reset_index(drop=True)
    p_full, p_red = _predict(params_full, Xe[cols]), _predict(params_red, Xe[reduced])
    a_full, a_red = approve_lowest_pd(p_full, rate), approve_lowest_pd(p_red, rate)

    g = _groups(groups_eval, ye)
    elig = g.eligible_codes()
    gini_full, gini_red = 2 * auc(ye, p_full) - 1, 2 * auc(ye, p_red) - 1
    have_ratio = len(elig) >= 2
    dir_full = _dir(g.codes, a_full, elig, g.k) if have_ratio else float("nan")
    dir_red = _dir(g.codes, a_red, elig, g.k) if have_ratio else float("nan")

    strata = np.where(g.codes >= 0, g.codes * 2 + ye, -1 - ye)
    s_full, s_red = SortedScores(ye, p_full), SortedScores(ye, p_red)
    d_gini, d_dir = [], []
    for idx in bootstrap_indices(strata, strata.size, n_boot, seed):
        w = resample_counts(idx, ye.size)
        d_gini.append(2 * (s_red.auc(w) - s_full.auc(w)))
        if have_ratio:
            d_dir.append(
                _dir(g.codes[idx], a_red[idx], elig, g.k) - _dir(g.codes[idx], a_full[idx], elig, g.k)
            )
    gini_ci = percentile_ci(d_gini, level)
    dir_ci = percentile_ci(d_dir, level) if have_ratio else (None, None)

    everyone = np.ones(ye.size, dtype=bool)
    r_full = _rates(g.codes, a_full.astype(float), everyone, g.k)
    r_red = _rates(g.codes, a_red.astype(float), everyone, g.k)
    common = {
        "feature_dropped": feature,
        "attribute": attribute,
        "method": "statsmodels Logit of P(default), refitted with and without the feature on the development rows",
        "approval_rate_target": rate,
        "approval_rate_with": float(a_full.mean()),
        "approval_rate_without": float(a_red.mean()),
        "gini_with": gini_full,
        "gini_without": gini_red,
        "approval_ratio_with": dir_full,
        "approval_ratio_without": dir_red,
        "approval_rates_by_group": {
            g.labels[i]: {"with": r_full[i], "without": r_red[i]} for i in range(g.k) if g.eligible[i]
        },
        "groups": g.table(),
        "converged": {"with": conv_full, "without": conv_red},
        "coefficients_with": params_full.to_dict(),
        "coefficients_without": params_red.to_dict(),
        "bootstrap": bootstrap_info(n_boot, seed, level, "group x outcome (paired)"),
        "purpose": "Less-discriminatory alternative: evidence for the Equality Act s.19 'proportionate means' question (spec 03 §3.3); a human decides",
    }
    sp = coerce_split(split)
    results = [
        make_result(
            metric_id="FAIR-LDA",
            name=f"Refit without {feature}: change in Gini",
            model_key=model_key,
            split=sp,
            quantity="delta_gini",
            value=gini_red - gini_full,
            ci=gini_ci,
            rating=RAG.NA,
            group=feature,
            group_kind="dropped_feature",
            details=common,
        ),
        make_result(
            metric_id="FAIR-LDA",
            name=f"Refit without {feature}: change in approval-rate ratio by {attribute}",
            model_key=model_key,
            split=sp,
            quantity="delta_approval_ratio",
            value=dir_red - dir_full if have_ratio else None,
            ci=dir_ci,
            rating=RAG.NA,
            group=feature,
            group_kind="dropped_feature",
            details=common
            if have_ratio
            else {**common, "status": "insufficient sample: fewer than two groups"},
        ),
    ]
    return results


def pma_impact(
    pd_raw: ArrayLike,
    *,
    overlay: float | Callable[[np.ndarray], ArrayLike],
    decide: Callable[[np.ndarray], ArrayLike],
    model_key: str,
    split: Split | str | None,
    y_true: ArrayLike | None = None,
    groups: ArrayLike | None = None,
    attribute: str | None = None,
    pd_cap: float = 0.9999,
    pma_id: str = "PMA",
) -> list[MetricResult]:
    """Decisions with and without a post-model adjustment (SS1/23 5.1).

    `overlay` is a multiplicative factor (PD_adj = min(factor x PD, pd_cap), as in M1) or a function from PD
    to adjusted PD. `decide` maps a PD array to approve (1) / decline (0), e.g. score scaling plus cut-off,
    so it can include the model's own rounding and overrides. With `y_true`, also reports the bad rate among
    approved accounts and A/E; with `groups`, approval rates per group.
    Returns [decisions flipped, change in approval rate], not rated.
    """
    p = as_prob(pd_raw, "pd_raw")
    if callable(overlay):
        p_adj = as_prob(overlay(p.copy()), "overlay(pd)")
        overlay_desc = "custom function"
    else:
        p_adj = np.minimum(p * float(overlay), pd_cap)
        overlay_desc = f"PD x {float(overlay):g}, capped at {pd_cap:g}"
    same_length(pd_raw=p, pd_adjusted=p_adj)
    a0 = as_binary(decide(p), "decide(pd)")
    a1 = as_binary(decide(p_adj), "decide(pd adjusted)")
    same_length(pd_raw=p, decisions_without=a0, decisions_with=a1)

    flipped = a0 != a1
    details: dict[str, object] = {
        "pma_id": pma_id,
        "overlay": overlay_desc,
        "n": int(p.size),
        "approval_rate_without": float(a0.mean()),
        "approval_rate_with": float(a1.mean()),
        "approved_without": int(a0.sum()),
        "approved_with": int(a1.sum()),
        "flipped": int(flipped.sum()),
        "approve_to_decline": int(((a0 == 1) & (a1 == 0)).sum()),
        "decline_to_approve": int(((a0 == 0) & (a1 == 1)).sum()),
        "mean_pd_without": float(p.mean()),
        "mean_pd_with": float(p_adj.mean()),
    }
    if y_true is not None:
        y = as_binary(y_true)
        same_length(pd_raw=p, y_true=y)
        details["bad_rate_approved_without"] = float(y[a0 == 1].mean()) if a0.any() else None
        details["bad_rate_approved_with"] = float(y[a1 == 1].mean()) if a1.any() else None
        details["ae_without"] = float(y.sum() / p.sum())
        details["ae_with"] = float(y.sum() / p_adj.sum())
    if groups is not None:
        y_for_groups = as_binary(y_true) if y_true is not None else np.zeros(p.size, dtype=np.int8)
        g = _groups(groups, y_for_groups)
        everyone = np.ones(p.size, dtype=bool)
        r0 = _rates(g.codes, a0.astype(float), everyone, g.k)
        r1 = _rates(g.codes, a1.astype(float), everyone, g.k)
        details["attribute"] = attribute
        details["approval_rates_by_group"] = {
            g.labels[i]: {"n": int(g.n[i]), "without": r0[i], "with": r1[i]} for i in range(g.k)
        }
    sp = coerce_split(split)
    return [
        make_result(
            metric_id="PMA-IMPACT",
            name=f"Decisions flipped by {pma_id}",
            model_key=model_key,
            split=sp,
            quantity="decisions_flipped",
            value=float(flipped.sum()),
            rating=RAG.NA,
            group=pma_id,
            group_kind="pma",
            details=details,
        ),
        make_result(
            metric_id="PMA-IMPACT",
            name=f"Approval-rate change from {pma_id}",
            model_key=model_key,
            split=sp,
            quantity="approval_rate_change",
            value=float(a1.mean() - a0.mean()),
            rating=RAG.NA,
            group=pma_id,
            group_kind="pma",
            details=details,
        ),
    ]
