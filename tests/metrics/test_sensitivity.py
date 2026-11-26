"""SENS-02 monotonicity under worsened delinquency."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mrf.metrics import delinquency_monotonicity
from mrf.schemas import RAG

PAY = ["PAY_0", "PAY_2"]


def _accounts(n: int = 2000) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {"PAY_0": rng.integers(-2, 9, n), "PAY_2": rng.integers(-2, 9, n), "OTHER": rng.normal(size=n)}
    )


def monotone_scorer(df: pd.DataFrame) -> np.ndarray:
    dlq = np.maximum(df["PAY_0"].to_numpy(float), 0) + 0.5 * np.maximum(df["PAY_2"].to_numpy(float), 0)
    return 1 / (1 + np.exp(-(-2 + 0.4 * dlq + 0.1 * df["OTHER"].to_numpy())))


def revolving_bonus_scorer(df: pd.DataFrame) -> np.ndarray:
    # like a non-monotone count bin: exactly one revolving month (code 0) is treated as risky
    revolving = (df[PAY].to_numpy(float) == 0).sum(axis=1)
    dlq = np.maximum(df["PAY_0"].to_numpy(float), 0)
    return 1 / (1 + np.exp(-(-2 + 0.05 * dlq + 1.0 * (revolving == 1))))


def test_monotone_scorer_is_green():
    (res,) = delinquency_monotonicity(
        monotone_scorer, _accounts(), columns=PAY, model_key="t", split="holdout"
    )
    assert res.rag == RAG.GREEN and res.value == 0
    assert set(res.details["scenarios"]) == {"all columns", "PAY_0", "PAY_2"}
    assert res.metric_id == "SENS-02" and res.threshold_ref == "SENS-02.monotonicity"


def test_non_monotone_scorer_is_red_and_counts_accounts():
    X = _accounts()
    (res,) = delinquency_monotonicity(
        revolving_bonus_scorer, X, columns=PAY, model_key="t", split="holdout", apply_from=0, cap=8
    )
    assert res.rag == RAG.RED and res.value > 0
    # independent count: accounts whose PD falls in at least one scenario
    base = revolving_bonus_scorer(X)
    fell = np.zeros(len(X), dtype=bool)
    for cols in (PAY, ["PAY_0"], ["PAY_2"]):
        shocked = X.copy()
        for c in cols:
            v = shocked[c].to_numpy(float)
            shocked[c] = np.where((v >= 0) & (v < 8), v + 1, v)
        fell |= revolving_bonus_scorer(shocked) < base - 1e-12
    assert res.value == fell.sum()


def test_apply_from_and_cap_limit_the_shock():
    X = pd.DataFrame({"PAY_0": [-2, -1, 0, 7, 8], "PAY_2": [0, 0, 0, 0, 0]})
    seen = {}

    def spy(df: pd.DataFrame) -> np.ndarray:
        seen.setdefault("calls", []).append(df["PAY_0"].tolist())
        return np.full(len(df), 0.1)

    delinquency_monotonicity(spy, X, columns=["PAY_0"], model_key="t", split="dev", apply_from=0, cap=8)
    assert seen["calls"][1] == [-2, -1, 1, 8, 8]  # codes below 0 untouched, 8 is the cap
    with pytest.raises(KeyError):
        delinquency_monotonicity(spy, X, columns=["PAY_9"], model_key="t", split="dev")
