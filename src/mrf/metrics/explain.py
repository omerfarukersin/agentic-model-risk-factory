"""Explainability: EXPL-01 information value and EXPL-02 coefficient signs and WoE monotonicity (spec 01 §5)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

import numpy as np
import pandas as pd

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    as_binary,
    bin_samples,
    coerce_split,
    make_result,
    need_both_classes,
    same_length,
)
from mrf.schemas import RAG, MetricResult, Split

WoeConvention = Literal["good_over_bad", "bad_over_good"]
ModelledEvent = Literal["default", "non_default"]
Direction = Literal["increasing", "decreasing"]
INTERCEPT_NAMES = frozenset({"intercept", "const", "(intercept)"})


# --------------------------------------------------------------------------------------------
# EXPL-01 information value
# --------------------------------------------------------------------------------------------


def information_value(
    X: pd.DataFrame,
    y_true: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None = Split.DEV,
    bins: Mapping[str, Sequence[float] | str | None] | None = None,
    columns: Sequence[str] | None = None,
) -> list[MetricResult]:
    """EXPL-01: IV = sum_i (g_i - b_i) ln(g_i / b_i) for each characteristic, with g and b the shares of
    non-defaults and defaults in bin i (WoE_i = ln(g_i / b_i)). Shares are floored at 1e-4.

    `bins` maps a column to edges (right-open), 'categorical' or 'deciles'; other columns are binned by
    value when discrete (e.g. WoE columns) and by deciles otherwise.
    """
    y = as_binary(y_true)
    same_length(y_true=y, X=np.empty(len(X)))
    need_both_classes(y)
    bins = dict(bins or {})
    cols = list(columns) if columns is not None else (list(bins) or list(X.columns))
    missing = [c for c in cols if c not in X.columns]
    if missing:
        raise KeyError(f"characteristics missing from X: {missing}")
    floor = float(_rag.convention("iv")["floor"])
    n_bins = int(_rag.convention("psi")["n_bins"])
    sp = coerce_split(split)
    ref = "EXPL-01.iv"
    results = []
    for col in cols:
        (codes,), labels, how = bin_samples(X[col].reset_index(drop=True), spec=bins.get(col), n_bins=n_bins)
        k = len(labels)
        goods = np.bincount(codes[y == 0], minlength=k).astype(float)
        bads = np.bincount(codes[y == 1], minlength=k).astype(float)
        g = np.maximum(goods / goods.sum(), floor)
        b = np.maximum(bads / bads.sum(), floor)
        woe = np.log(g / b)
        contrib = (g - b) * woe
        iv = float(contrib.sum())
        rating = _rag.rate(iv, ref)
        flag = None
        if rating.rag == RAG.AMBER:
            flag = (
                "weak (< 0.02): candidate to drop"
                if iv < 0.02
                else "very strong (> 0.5): check for target leakage"
            )
        table = [
            {
                "bin": labels[i],
                "goods": int(goods[i]),
                "bads": int(bads[i]),
                "woe": woe[i],
                "iv_contribution": contrib[i],
            }
            for i in range(k)
        ]
        results.append(
            make_result(
                metric_id="EXPL-01",
                name=f"Information value: {col}",
                model_key=model_key,
                split=sp,
                quantity="iv",
                value=iv,
                rating=rating,
                threshold_ref=ref,
                group=str(col),
                group_kind="characteristic",
                details={
                    "flag": flag,
                    "binning": how,
                    "bins": k,
                    "share_floor": floor,
                    "woe_convention": "ln(share of non-defaults / share of defaults)",
                    "table": table,
                },
            )
        )
    return results


# --------------------------------------------------------------------------------------------
# EXPL-02 coefficient signs and WoE monotonicity
# --------------------------------------------------------------------------------------------


def expected_coefficient_sign(woe_convention: WoeConvention, modelled_event: ModelledEvent) -> int:
    """With WoE = ln(%good / %bad), a higher WoE is safer, so its coefficient is negative in a model of
    P(default) and positive in a model of P(non-default) (as SAS fits by default). Flip both for ln(%bad/%good)."""
    if woe_convention not in ("good_over_bad", "bad_over_good"):
        raise ValueError("woe_convention must be 'good_over_bad' or 'bad_over_good'")
    if modelled_event not in ("default", "non_default"):
        raise ValueError("modelled_event must be 'default' or 'non_default'")
    sign = -1 if woe_convention == "good_over_bad" else 1
    return sign if modelled_event == "default" else -sign


def _pattern(values: Sequence[float]) -> str:
    d = np.diff(np.asarray(values, dtype=float))
    if d.size == 0 or np.all(d == 0):
        return "constant"
    if np.all(d >= 0):
        return "increasing"
    if np.all(d <= 0):
        return "decreasing"
    return "non-monotone"


def coefficient_signs(
    coefficients: Mapping[str, float],
    *,
    model_key: str,
    woe_convention: WoeConvention = "good_over_bad",
    modelled_event: ModelledEvent = "default",
    woe_tables: Mapping[str, Sequence[float]] | None = None,
    expected_monotone: Mapping[str, Direction] | None = None,
    split: Split | str | None = Split.DEV,
) -> list[MetricResult]:
    """EXPL-02: every WoE coefficient must have the sign implied by the WoE convention and the modelled
    event (Red on any wrong sign). With `woe_tables` (WoE per ordered bin), also reports each
    characteristic's WoE pattern and rates the ones declared monotone in `expected_monotone` (Amber on a
    breach). Intercepts are skipped. Returns [signs] or [signs, monotonicity].
    """
    expected = expected_coefficient_sign(woe_convention, modelled_event)
    sp = coerce_split(split)
    checked = {}
    wrong = []
    for name, value in coefficients.items():
        if str(name).strip().lower() in INTERCEPT_NAMES:
            continue
        v = float(value)
        ok = v * expected > 0
        checked[str(name)] = {"coefficient": v, "expected_sign": expected, "ok": ok}
        if not ok:
            wrong.append(str(name))
    if not checked:
        raise ValueError("no coefficients to check (only an intercept was given)")
    results = [
        make_result(
            metric_id="EXPL-02",
            name="Coefficient signs",
            model_key=model_key,
            split=sp,
            quantity="wrong_signs",
            value=float(len(wrong)),
            rating=RAG.RED if wrong else RAG.GREEN,
            threshold_ref="EXPL-02.coefficient_signs",
            details={
                "wrong_sign": wrong,
                "coefficients": checked,
                "woe_convention": woe_convention,
                "modelled_event": modelled_event,
                "expected_sign": "negative" if expected < 0 else "positive",
            },
        )
    ]
    if woe_tables is not None:
        declared = dict(expected_monotone or {})
        unknown = [c for c in declared if c not in woe_tables]
        if unknown:
            raise KeyError(f"monotonicity declared for characteristics without a WoE table: {unknown}")
        patterns = {str(c): _pattern(w) for c, w in woe_tables.items()}
        violations = [c for c, direction in declared.items() if patterns[c] not in (direction, "constant")]
        rag = RAG.NA if not declared else (RAG.AMBER if violations else RAG.GREEN)
        results.append(
            make_result(
                metric_id="EXPL-02",
                name="WoE monotonicity",
                model_key=model_key,
                split=sp,
                quantity="monotonicity_breaches",
                value=float(len(violations)) if declared else None,
                rating=rag,
                threshold_ref="EXPL-02.woe_monotonicity",
                details={
                    "patterns": patterns,
                    "declared": declared,
                    "breaches": violations,
                    "note": "only characteristics declared monotone are rated; the others are reported",
                },
            )
        )
    return results
