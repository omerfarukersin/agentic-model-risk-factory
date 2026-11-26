"""BENCH-01 challenger and the contract C11 feature rule: never SEX, MARRIAGE or EDUCATION."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from mrf.metrics import (
    CHALLENGER_FORBIDDEN,
    assert_no_forbidden,
    benchmark_challenger,
    challenger_features,
    fit_challenger,
)
from mrf.schemas import RAG

M1_SOURCE = ["PAY_0", "PAY_2", "BILL_AMT1", "LIMIT_BAL", "AGE", "SEX", "EDUCATION", "MARRIAGE"]


def test_forbidden_set_is_exactly_the_contract():
    assert CHALLENGER_FORBIDDEN == frozenset({"SEX", "MARRIAGE", "EDUCATION"})


def test_challenger_features_drop_protected_columns_even_if_the_champion_uses_them():
    feats = challenger_features(M1_SOURCE)
    assert feats == [
        "PAY_0",
        "PAY_2",
        "BILL_AMT1",
        "LIMIT_BAL",
        "AGE",
    ]  # AGE stays: the champion uses it (C11)
    assert not set(feats) & CHALLENGER_FORBIDDEN
    tricky = ["sex", "Marriage", "W_SEX", "education_level", "SEXTANT", "PERCENTAGE", "x"]
    assert challenger_features(tricky) == ["SEXTANT", "PERCENTAGE", "x"]
    assert challenger_features(["gastarb", "dauer"], extra_excluded=["gastarb"]) == ["dauer"]


def test_fit_challenger_refuses_forbidden_features():
    X = pd.DataFrame({"AGE": [30, 40] * 50, "SEX": [1, 2] * 50})
    y = np.array([0, 1] * 50)
    for bad in (["AGE", "SEX"], ["sex"], ["W_MARRIAGE"], ["EDUCATION"]):
        with pytest.raises(ValueError, match="C11"):
            fit_challenger(X, y, bad)
    with pytest.raises(ValueError):
        assert_no_forbidden(["LIMIT_BAL", "Education"])
    model = fit_challenger(X, y, ["AGE"])
    assert list(model.feature_names_in_) == ["AGE"]


def _data(n: int, seed: int) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(
        {
            "PAY_0": rng.integers(-2, 4, n),
            "LIMIT_BAL": rng.uniform(1e4, 5e5, n),
            "AGE": rng.integers(21, 70, n),
            "SEX": rng.choice([1, 2], n),
            "MARRIAGE": rng.choice([1, 2, 3], n),
            "EDUCATION": rng.choice([1, 2, 3, 4], n),
        }
    )
    # SEX is made strongly predictive, so a challenger that used it would show it
    lin = -1.5 + 0.6 * X.PAY_0 - 2e-6 * X.LIMIT_BAL + 1.5 * (X.SEX == 2)
    y = (rng.random(n) < 1 / (1 + np.exp(-lin))).astype(int)
    return X, y


def test_benchmark_never_uses_protected_columns_even_when_predictive(fast_boot):
    X_dev, y_dev = _data(2500, 1)
    X_eval, y_eval = _data(1500, 2)
    champion = 1 / (1 + np.exp(-(-1.5 + 0.6 * X_eval.PAY_0 - 2e-6 * X_eval.LIMIT_BAL)))
    (res,) = benchmark_challenger(
        X_dev, y_dev, X_eval, y_eval, champion,
        champion_source_columns=["PAY_0", "LIMIT_BAL", "AGE", "SEX", "EDUCATION", "MARRIAGE"],
        model_key="t", n_boot=fast_boot,
    )  # fmt: skip
    assert res.details["features"] == ["PAY_0", "LIMIT_BAL", "AGE"]
    assert set(res.details["excluded_features"]) == {"SEX", "EDUCATION", "MARRIAGE"}
    # the challenger without SEX cannot beat the champion by much, though SEX is highly predictive
    assert res.details["auc_challenger"] < roc_auc_score(y_eval, champion) + 0.03
    # same model, refitted directly, gives the same AUC: nothing else entered the fit
    direct = fit_challenger(X_dev, y_dev, ["PAY_0", "LIMIT_BAL", "AGE"])
    p = direct.predict_proba(X_eval[["PAY_0", "LIMIT_BAL", "AGE"]])[:, 1]
    assert res.details["auc_challenger"] == pytest.approx(roc_auc_score(y_eval, p), abs=1e-12)
    assert res.details["auc_champion"] == pytest.approx(roc_auc_score(y_eval, champion), abs=1e-12)
    assert res.value == pytest.approx(res.details["auc_challenger"] - res.details["auc_champion"], abs=1e-12)
    assert res.details["cv_folds"] == 5 and 0.5 < res.details["challenger_cv_auc_mean"] < 1


def test_benchmark_red_when_the_challenger_is_much_better(fast_boot):
    X_dev, y_dev = _data(2500, 1)
    X_eval, y_eval = _data(1500, 2)
    weak = 1 / (1 + np.exp(-(-1.0 + 1e-7 * X_eval.LIMIT_BAL)))  # ignores PAY_0, the main driver
    (res,) = benchmark_challenger(
        X_dev,
        y_dev,
        X_eval,
        y_eval,
        weak,
        champion_source_columns=["PAY_0", "LIMIT_BAL"],
        model_key="t",
        n_boot=fast_boot,
    )
    assert res.value > 0.05 and res.ci_low > 0 and res.rag == RAG.RED
    assert res.threshold_ref == "BENCH-01.delta_auc"
