"""Calibration: CAL-01 Hosmer-Lemeshow (information only), CAL-02 Brier and BSS, CAL-04 Jeffreys test by grade,
CAL-05 calibration-in-the-large (A/E) and calibration slope (spec 01 §5).
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Sequence

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import beta, chi2
from statsmodels.stats.multitest import multipletests

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    as_binary,
    as_prob,
    bootstrap_indices,
    bootstrap_info,
    coerce_split,
    make_result,
    need_both_classes,
    percentile_ci,
    same_length,
)
from mrf.schemas import RAG, MetricResult, Split

INDEPENDENCE_CAVEAT = (
    "Binomial and Jeffreys tests assume independent defaults; under default correlation they are too strict "
    "(they reject a correct PD too often)."
)
HL_CAVEAT = (
    "Hosmer-Lemeshow rejects trivially at large n: small, immaterial miscalibration gives p < 0.01 on tens of "
    "thousands of rows. Reported for information only; read it with CAL-04 and CAL-05 (BLUEPRINT §5)."
)


def _prepare(y_true: ArrayLike, pd_: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
    y = as_binary(y_true)
    p = as_prob(pd_)
    same_length(y_true=y, pd=p)
    return y, p


def _quantile_groups(p: np.ndarray, n_groups: int) -> np.ndarray:
    """Integer group codes 0..g-1 by quantiles of p; tied PDs always share a group (one group if all tie)."""
    if p.size == 0 or np.ptp(p) == 0:
        return np.zeros(p.size, dtype=np.int64)
    codes = np.asarray(pd.qcut(p, q=n_groups, labels=False, duplicates="drop"), dtype=float)
    if np.isnan(codes).any():
        raise RuntimeError("quantile grouping left PDs without a group")
    return codes.astype(np.int64)


# --------------------------------------------------------------------------------------------
# CAL-01 Hosmer-Lemeshow
# --------------------------------------------------------------------------------------------


def hosmer_lemeshow(
    y_true: ArrayLike,
    pd_: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    n_groups: int | None = None,
    in_sample: bool | None = None,
) -> list[MetricResult]:
    """CAL-01: H = sum_g (O_g - E_g)^2 / (E_g (1 - E_g / n_g)) over PD deciles; df = g - 2 in sample, g otherwise.

    Information only (not rated). `in_sample` defaults to True on the dev split.
    """
    y, p = _prepare(y_true, pd_)
    sp = coerce_split(split)
    g_target = int(_rag.convention("hosmer_lemeshow")["n_groups"]) if n_groups is None else int(n_groups)
    in_sample = (sp == Split.DEV) if in_sample is None else in_sample

    codes = _quantile_groups(p, g_target)
    k = int(codes.max()) + 1
    n_g = np.bincount(codes, minlength=k).astype(float)
    o_g = np.bincount(codes, weights=y, minlength=k)
    e_g = np.bincount(codes, weights=p, minlength=k)
    usable = (e_g > 0) & (e_g < n_g)
    stat = float(np.sum((o_g[usable] - e_g[usable]) ** 2 / (e_g[usable] * (1 - e_g[usable] / n_g[usable]))))
    g = int(usable.sum())
    df = g - 2 if in_sample else g
    p_value = float(chi2.sf(stat, df)) if df > 0 else math.nan

    ref = "CAL-01.hl_pvalue"
    table = [
        {"group": i + 1, "n": int(n_g[i]), "observed": int(o_g[i]), "expected": float(e_g[i])}
        for i in range(k)
    ]
    return [
        make_result(
            metric_id="CAL-01",
            name="Hosmer-Lemeshow test (information only)",
            model_key=model_key,
            split=sp,
            quantity="hl_pvalue",
            value=p_value,
            rating=_rag.rate(p_value, ref),
            threshold_ref=ref,
            details={
                "statistic": stat,
                "df": df,
                "groups": g,
                "in_sample": in_sample,
                "n": int(y.size),
                "table": table,
                "informational": True,
                "caveat": HL_CAVEAT,
            },
        )
    ]


# --------------------------------------------------------------------------------------------
# CAL-02 Brier score and Brier skill score
# --------------------------------------------------------------------------------------------


def brier_skill(
    y_true: ArrayLike,
    pd_: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    challenger_bss: float | None = None,
) -> list[MetricResult]:
    """CAL-02: Brier = mean((p - y)^2); BSS = 1 - Brier / (ybar (1 - ybar)).

    BSS <= 0 is Red. With `challenger_bss` (the BENCH-01 challenger's BSS on the same rows), a champion that
    trails by more than the approved gap is Amber. Returns [Brier (not rated), BSS (rated)].
    """
    y, p = _prepare(y_true, pd_)
    need_both_classes(y)
    sp = coerce_split(split)
    brier = float(np.mean((p - y) ** 2))
    base_rate = float(y.mean())
    bss = 1.0 - brier / (base_rate * (1.0 - base_rate))

    ref = "CAL-02.bss"
    rating = _rag.rate(bss, ref)
    extra: dict[str, object] = {"brier": brier, "reference_brier": base_rate * (1 - base_rate)}
    if challenger_bss is not None:
        gap = float(challenger_bss) - bss
        gap_rating = _rag.rate(gap, "CAL-02.bss_gap_vs_challenger")
        extra["challenger"] = {
            "bss": float(challenger_bss),
            "gap": gap,
            "rag": gap_rating.rag.value,
            "threshold_ref": "CAL-02.bss_gap_vs_challenger",
            "thresholds": _rag.bands("CAL-02.bss_gap_vs_challenger"),
        }
        if rating.rag != RAG.RED and gap_rating.rag == RAG.AMBER:
            rating = _rag.Rating(
                RAG.AMBER, "the challenger's BSS beats the champion's by more than the approved gap"
            )
    common = {"n": int(y.size), "n_events": int(y.sum()), "base_rate": base_rate}
    return [
        make_result(
            metric_id="CAL-02",
            name="Brier score",
            model_key=model_key,
            split=sp,
            quantity="brier",
            value=brier,
            rating=RAG.NA,
            details={**common, "rated_via": "Brier skill score"},
        ),
        make_result(
            metric_id="CAL-02",
            name="Brier skill score",
            model_key=model_key,
            split=sp,
            quantity="bss",
            value=bss,
            rating=rating,
            threshold_ref=ref,
            details={**common, **extra},
        ),
    ]


# --------------------------------------------------------------------------------------------
# CAL-04 Jeffreys test
# --------------------------------------------------------------------------------------------


def make_grades(
    pd_: ArrayLike,
    *,
    n_bins: int | None = None,
    min_expected_defaults: float | None = None,
    min_expected_nondefaults: float | None = None,
) -> np.ndarray:
    """Grades 1..k (1 = lowest PD): adjacent PD-quantile bins merged until each has enough expected defaults
    and expected non-defaults (spec 01 §5). PD quantiles are score quantiles in reverse, so these are the
    adjacent score deciles of the spec. A short last run is merged into the grade before it.
    """
    conv = _rag.convention("grades")
    p = as_prob(pd_)
    n_bins = int(conv["initial_bins"]) if n_bins is None else int(n_bins)
    min_d = (
        float(conv["min_expected_defaults"])
        if min_expected_defaults is None
        else float(min_expected_defaults)
    )
    min_n = (
        float(conv["min_expected_nondefaults"])
        if min_expected_nondefaults is None
        else float(min_expected_nondefaults)
    )
    initial = _quantile_groups(p, n_bins)
    k = int(initial.max()) + 1
    exp_d = np.bincount(initial, weights=p, minlength=k)
    exp_n = np.bincount(initial, weights=1 - p, minlength=k)
    groups: list[list[int]] = []
    current: list[int] = []
    acc_d = acc_n = 0.0
    for b in range(k):
        current.append(b)
        acc_d += exp_d[b]
        acc_n += exp_n[b]
        if acc_d >= min_d and acc_n >= min_n:
            groups.append(current)
            current, acc_d, acc_n = [], 0.0, 0.0
    if current:
        if groups:
            groups[-1].extend(current)
        else:
            groups.append(current)
    mapping = np.empty(k, dtype=np.int64)
    for g, members in enumerate(groups, start=1):
        mapping[members] = g
    return mapping[initial]


def jeffreys_interval(defaults: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Equal-tailed Jeffreys interval for a default rate: Beta(D + 1/2, N - D + 1/2) quantiles."""
    if n <= 0 or not 0 <= defaults <= n:
        raise ValueError("need 0 <= defaults <= n and n > 0")
    tail = (1.0 - level) / 2.0
    a, b = defaults + 0.5, n - defaults + 0.5
    return float(beta.ppf(tail, a, b)), float(beta.ppf(1.0 - tail, a, b))


def jeffreys_pvalue(defaults: int, n: int, pd_mean: float) -> float:
    """ECB 2019 §2.5.3.1: p = Beta_cdf(PD; D + 1/2, N - D + 1/2). H0: the PD is not lower than the true
    default rate; a small p means the PD underestimates risk."""
    if n <= 0 or not 0 <= defaults <= n:
        raise ValueError("need 0 <= defaults <= n and n > 0")
    return float(beta.cdf(pd_mean, defaults + 0.5, n - defaults + 0.5))


def jeffreys_test(
    y_true: ArrayLike,
    pd_: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    grades: ArrayLike | Sequence[str] | None = None,
) -> list[MetricResult]:
    """CAL-04: Jeffreys test for the portfolio and for each grade (Holm-adjusted across grades).

    `grades` gives a grade or band label per row (e.g. score bands A-F). Without it, grades come from
    make_grades(). Returns [section summary, portfolio, grade 1, ..., grade k] with grades ordered by mean PD.
    """
    y, p = _prepare(y_true, pd_)
    sp = coerce_split(split)
    level = float(_rag.convention("bootstrap")["ci_level"])
    if grades is None:
        codes = make_grades(p)
        labels_arr = np.array([f"G{c}" for c in codes], dtype=object)
        grade_source = "PD quantiles merged to >= 10 expected defaults and non-defaults"
    else:
        labels_arr = pd.Series(grades).astype(str).to_numpy(dtype=object)
        if labels_arr.size != y.size:
            raise ValueError("grades must have one label per row")
        grade_source = "caller-supplied grades or bands"

    ref = "CAL-04.jeffreys_pvalue"
    frame = pd.DataFrame({"g": labels_arr, "y": y, "p": p})
    stats = frame.groupby("g", sort=False).agg(n=("y", "size"), d=("y", "sum"), pd_mean=("p", "mean"))
    stats = stats.sort_values("pd_mean", kind="mergesort")
    raw = np.array([jeffreys_pvalue(int(r.d), int(r.n), float(r.pd_mean)) for r in stats.itertuples()])
    adjusted = multipletests(raw, method="holm")[1] if raw.size > 1 else raw

    n_all, d_all, pd_all = int(y.size), int(y.sum()), float(p.mean())
    p_port = jeffreys_pvalue(d_all, n_all, pd_all)
    port_rating = _rag.rate(p_port, ref)
    lo, hi = jeffreys_interval(d_all, n_all, level)
    portfolio = make_result(
        metric_id="CAL-04",
        name="Jeffreys test: portfolio",
        model_key=model_key,
        split=sp,
        quantity="jeffreys_pvalue",
        value=p_port,
        rating=port_rating,
        threshold_ref=ref,
        group="portfolio",
        group_kind="portfolio",
        details={
            "n": n_all,
            "defaults": d_all,
            "observed_dr": d_all / n_all,
            "mean_pd": pd_all,
            "dr_jeffreys_interval": [lo, hi],
            "caveat": INDEPENDENCE_CAVEAT,
        },
    )

    grade_results: list[MetricResult] = []
    grade_rags: list[RAG] = []
    for (label, row), p_raw, p_adj in zip(stats.iterrows(), raw, adjusted, strict=True):
        n_g, d_g = int(row["n"]), int(row["d"])
        g_lo, g_hi = jeffreys_interval(d_g, n_g, level)
        rating = _rag.rate(float(p_adj), ref)
        grade_rags.append(rating.rag)
        grade_results.append(
            make_result(
                metric_id="CAL-04",
                name=f"Jeffreys test: grade {label}",
                model_key=model_key,
                split=sp,
                quantity="jeffreys_pvalue",
                value=float(p_adj),
                rating=rating,
                threshold_ref=ref,
                group=str(label),
                group_kind="grade",
                details={
                    "n": n_g,
                    "defaults": d_g,
                    "observed_dr": d_g / n_g,
                    "mean_pd": float(row["pd_mean"]),
                    "p_value_raw": float(p_raw),
                    "p_value_holm": float(p_adj),
                    "dr_jeffreys_interval": [g_lo, g_hi],
                },
            )
        )

    red_min = int(_rag.threshold("CAL-04.section")["red_min_red_grades"])
    n_red = sum(r == RAG.RED for r in grade_rags)
    if port_rating.rag == RAG.RED or n_red >= red_min:
        section = RAG.RED
    elif any(r in (RAG.AMBER, RAG.RED) for r in [*grade_rags, port_rating.rag]):
        section = RAG.AMBER
    else:
        section = RAG.GREEN
    summary = make_result(
        metric_id="CAL-04",
        name="Jeffreys test: section summary",
        model_key=model_key,
        split=sp,
        quantity="red_grades",
        value=float(n_red),
        rating=section,
        threshold_ref="CAL-04.section",
        details={
            "grades": len(grade_results),
            "grade_source": grade_source,
            "grades_by_rag": {
                r.value: sum(g == r for g in grade_rags) for r in (RAG.GREEN, RAG.AMBER, RAG.RED)
            },
            "portfolio_p_value": p_port,
            "portfolio_rag": port_rating.rag.value,
            "caveat": INDEPENDENCE_CAVEAT,
        },
    )
    return [summary, portfolio, *grade_results]


# --------------------------------------------------------------------------------------------
# CAL-05 calibration-in-the-large and calibration slope
# --------------------------------------------------------------------------------------------


def calibration_in_the_large(
    y_true: ArrayLike,
    pd_: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """CAL-05: A/E = observed default rate / mean PD (simple bootstrap CI), and the calibration slope from a
    binomial GLM of y on logit(PD) (Wald CI). Returns [A/E, slope]."""
    y, p = _prepare(y_true, pd_)
    need_both_classes(y)
    sp = coerce_split(split)
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)

    ae = float(y.sum() / p.sum())
    boots = [y[i].sum() / p[i].sum() for i in bootstrap_indices(None, y.size, n_boot, seed)]
    ae_ci = percentile_ci(boots, level)

    clip = float(_rag.convention("calibration_slope")["pd_clip"])
    pc = np.clip(p, clip, 1 - clip)
    logit = np.log(pc / (1 - pc))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = sm.GLM(y, sm.add_constant(logit, has_constant="add"), family=sm.families.Binomial()).fit()
    intercept, slope = (float(v) for v in fit.params)
    slope_ci = tuple(float(v) for v in fit.conf_int(alpha=1 - level)[1])
    common = {
        "n": int(y.size),
        "n_events": int(y.sum()),
        "observed_dr": float(y.mean()),
        "mean_pd": float(p.mean()),
    }
    return [
        make_result(
            metric_id="CAL-05",
            name="Calibration-in-the-large (A/E)",
            model_key=model_key,
            split=sp,
            quantity="ae_ratio",
            value=ae,
            ci=ae_ci,
            rating=_rag.rate(ae, "CAL-05.ae_ratio"),
            threshold_ref="CAL-05.ae_ratio",
            details={**common, "bootstrap": bootstrap_info(n_boot, seed, level, "none")},
        ),
        make_result(
            metric_id="CAL-05",
            name="Calibration slope",
            model_key=model_key,
            split=sp,
            quantity="slope",
            value=slope,
            ci=(slope_ci[0], slope_ci[1]),
            rating=_rag.rate(slope, "CAL-05.slope"),
            threshold_ref="CAL-05.slope",
            details={
                **common,
                "intercept": intercept,
                "model": "binomial GLM: logit P(y = 1) = a + b logit(PD)",
                "ci_method": "Wald",
                "converged": bool(getattr(fit, "converged", True)),
            },
        ),
    ]
