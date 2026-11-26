"""Sensitivity: SENS-02 monotonicity under worsened delinquency (spec 01 §5).

Worsen delinquency (PAY_x + 1) and re-score: no account's PD may fall. The scorer is passed in, so the
same check runs on the legacy port, the rebuild or a challenger without this module knowing their internals.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd

from mrf.metrics import rag as _rag
from mrf.metrics._core import ArrayLike, as_prob, coerce_split, make_result
from mrf.schemas import RAG, MetricResult, Split

Scorer = Callable[[pd.DataFrame], ArrayLike]


def _worsen(
    X: pd.DataFrame, cols: Sequence[str], delta: float, apply_from: float | None, cap: float | None
) -> pd.DataFrame:
    out = X.copy()
    for c in cols:
        v = out[c].astype("float64").to_numpy()
        hit = np.ones(v.size, dtype=bool) if apply_from is None else (v >= apply_from)
        new = v + delta
        if cap is not None:
            new = np.minimum(new, cap)
            hit &= v < cap
        out[c] = np.where(hit, new, v)
    return out


def delinquency_monotonicity(
    score_fn: Scorer,
    X: pd.DataFrame,
    *,
    columns: Sequence[str],
    model_key: str,
    split: Split | str | None,
    delta: float = 1.0,
    apply_from: float | None = None,
    cap: float | None = None,
    each_column: bool = True,
) -> list[MetricResult]:
    """SENS-02: shift the delinquency columns by `delta` and check that no account's PD falls.

    Scenarios: all columns together, plus each column alone when `each_column`. `apply_from` limits the
    shock to values >= it (e.g. 0 for PAY codes, so 'no use' and 'paid in full' are not treated as
    delinquency); `cap` is the highest code (e.g. 9). `score_fn` maps raw inputs to PD. The value is the
    number of accounts whose PD falls in at least one scenario; any such account is Red.
    """
    cols = list(dict.fromkeys(columns))
    if not cols:
        raise ValueError("give at least one delinquency column")
    missing = [c for c in cols if c not in X.columns]
    if missing:
        raise KeyError(f"columns missing from X: {missing}")
    tol = float(_rag.convention("sensitivity")["pd_tolerance"])
    base = as_prob(score_fn(X), "score_fn(X)")
    if base.size != len(X):
        raise ValueError("score_fn must return one PD per row")

    scenarios: dict[str, list[str]] = {"all columns": cols}
    if each_column and len(cols) > 1:
        scenarios.update({c: [c] for c in cols})
    fell_any = np.zeros(base.size, dtype=bool)
    table = {}
    for name, sc_cols in scenarios.items():
        shocked_X = _worsen(X, sc_cols, delta, apply_from, cap)
        changed = np.zeros(base.size, dtype=bool)
        for c in sc_cols:
            changed |= shocked_X[c].to_numpy(dtype=float) != X[c].to_numpy(dtype=float)
        shocked = as_prob(score_fn(shocked_X), "score_fn(shocked X)")
        diff = shocked - base
        fell = diff < -tol
        fell_any |= fell
        table[name] = {
            "accounts_shocked": int(changed.sum()),
            "accounts_pd_fell": int(fell.sum()),
            "share_of_shocked_pd_fell": float(fell.sum() / changed.sum()) if changed.any() else 0.0,
            "largest_pd_fall": float(-diff.min()) if fell.any() else 0.0,
            "mean_pd_change_shocked": float(diff[changed].mean()) if changed.any() else 0.0,
        }
    n_fell = int(fell_any.sum())
    return [
        make_result(
            metric_id="SENS-02",
            name="Monotonicity under worsened delinquency",
            model_key=model_key,
            split=coerce_split(split),
            quantity="accounts_pd_fell",
            value=float(n_fell),
            rating=RAG.RED if n_fell > 0 else RAG.GREEN,
            threshold_ref="SENS-02.monotonicity",
            details={
                "n": int(base.size),
                "columns": cols,
                "delta": delta,
                "apply_from": apply_from,
                "cap": cap,
                "tolerance": tol,
                "scenarios": table,
            },
        )
    ]
