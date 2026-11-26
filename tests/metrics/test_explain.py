"""EXPL-01 information value and EXPL-02 coefficient signs and WoE monotonicity."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from mrf.metrics import coefficient_signs, expected_coefficient_sign, information_value
from mrf.schemas import RAG


def _two_bin_table() -> tuple[pd.DataFrame, np.ndarray]:
    # bin "a": 60 goods, 20 bads; bin "b": 40 goods, 80 bads
    x = ["a"] * 80 + ["b"] * 120
    y = [0] * 60 + [1] * 20 + [0] * 40 + [1] * 80
    return pd.DataFrame({"X": x}), np.array(y)


def test_iv_hand_computed():
    X, y = _two_bin_table()
    (res,) = information_value(X, y, model_key="t")
    # g = (0.6, 0.4), b = (0.2, 0.8): IV = 0.4 ln 3 + (-0.4) ln 0.5
    hand = 0.4 * math.log(3) - 0.4 * math.log(0.5)
    assert res.value == pytest.approx(hand, abs=1e-12)
    assert res.value == pytest.approx(0.7167, abs=1e-4)
    table = {row["bin"]: row for row in res.details["table"]}
    assert table["a"]["woe"] == pytest.approx(math.log(3)) and table["b"]["goods"] == 40
    assert res.rag == RAG.AMBER and "leakage" in res.details["flag"]
    assert res.group == "X" and res.metric_id == "EXPL-01"


def test_iv_weak_characteristic_is_flagged_to_drop():
    rng = np.random.default_rng(42)
    y = rng.integers(0, 2, 5000)
    X = pd.DataFrame({"noise": rng.choice([1, 2, 3], 5000)})
    (res,) = information_value(X, y, model_key="t")
    assert res.value < 0.02 and res.rag == RAG.AMBER and "drop" in res.details["flag"]


def test_iv_with_right_open_edges_and_deciles():
    rng = np.random.default_rng(0)
    x = rng.uniform(0, 1, 4000)
    y = (rng.random(4000) < 0.1 + 0.3 * x).astype(int)
    X = pd.DataFrame({"x": x, "x_copy": x})
    out = information_value(X, y, model_key="t", bins={"x": [0.25, 0.5, 0.75], "x_copy": "deciles"})
    by = {r.group: r for r in out}
    assert by["x"].details["bins"] == 4 and by["x_copy"].details["bins"] == 10
    goods = (
        np.bincount(np.searchsorted([0.25, 0.5, 0.75], x[y == 0], side="right"), minlength=4) / (y == 0).sum()
    )
    bads = (
        np.bincount(np.searchsorted([0.25, 0.5, 0.75], x[y == 1], side="right"), minlength=4) / (y == 1).sum()
    )
    assert by["x"].value == pytest.approx(float(np.sum((goods - bads) * np.log(goods / bads))), abs=1e-12)
    assert 0.02 <= by["x"].value <= 0.5 and by["x"].rag == RAG.GREEN


@pytest.mark.parametrize(
    "convention,event,sign",
    [
        ("good_over_bad", "default", -1),  # statsmodels Logit(BAD_FLAG) on M1's WoE
        ("good_over_bad", "non_default", 1),  # SAS default: P(BAD_DEV = 0)
        ("bad_over_good", "default", 1),  # M2's WoE = ln(%bad/%good)
        ("bad_over_good", "non_default", -1),
    ],
)
def test_expected_sign_conventions(convention, event, sign):
    assert expected_coefficient_sign(convention, event) == sign


def test_coefficient_signs():
    coefs = {"Intercept": -1.35, "W_DLQ_CUR": -0.604, "W_AGE": -0.449, "W_LIMIT_BAL": -0.153}
    (ok,) = coefficient_signs(coefs, model_key="m1")
    assert ok.rag == RAG.GREEN and ok.value == 0 and "Intercept" not in ok.details["coefficients"]
    flipped = {**coefs, "W_AGE": 0.449}
    (bad,) = coefficient_signs(flipped, model_key="m1")
    assert bad.rag == RAG.RED and bad.value == 1 and bad.details["wrong_sign"] == ["W_AGE"]
    sas = {"Intercept": 1.3454, "W_DLQ_CUR": 0.604, "W_AGE": 0.449}
    (sas_ok,) = coefficient_signs(sas, model_key="m1", modelled_event="non_default")
    assert sas_ok.rag == RAG.GREEN
    (zero,) = coefficient_signs({"const": 0.1, "W_X": 0.0}, model_key="t")
    assert zero.rag == RAG.RED  # a zero coefficient does not have the expected sign
    with pytest.raises(ValueError):
        coefficient_signs({"const": 1.0}, model_key="t")


def test_woe_monotonicity_only_rates_declared_characteristics():
    woe = {
        "DLQ_CUR": [0.4855, -0.5889, -2.0936, -2.3241],  # decreasing: more delinquency is riskier
        "REV_CNT6": [-0.2037, -0.4021, -0.2960, 0.8384],  # non-monotone
        "LIMIT_BAL": [-0.6945, -0.2207, 0.0985, 0.3269, 0.5370],
    }
    _, mono = coefficient_signs(
        {"W_DLQ_CUR": -0.6},
        model_key="m1",
        woe_tables=woe,
        expected_monotone={"DLQ_CUR": "decreasing", "LIMIT_BAL": "increasing"},
    )
    assert mono.rag == RAG.GREEN and mono.value == 0
    assert mono.details["patterns"] == {
        "DLQ_CUR": "decreasing",
        "REV_CNT6": "non-monotone",
        "LIMIT_BAL": "increasing",
    }
    _, breach = coefficient_signs(
        {"W_DLQ_CUR": -0.6}, model_key="m1", woe_tables=woe, expected_monotone={"REV_CNT6": "increasing"}
    )
    assert breach.rag == RAG.AMBER and breach.details["breaches"] == ["REV_CNT6"]
    _, info = coefficient_signs({"W_DLQ_CUR": -0.6}, model_key="m1", woe_tables=woe)
    assert info.rag == RAG.NA and info.value is None
    with pytest.raises(KeyError):
        coefficient_signs(
            {"W_A": -1.0}, model_key="t", woe_tables=woe, expected_monotone={"NOPE": "increasing"}
        )
