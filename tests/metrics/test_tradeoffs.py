"""The less-discriminatory refit (refit_without_feature) and the PMA impact helper."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from sklearn.metrics import roc_auc_score

from mrf.metrics import approve_lowest_pd, pma_impact, refit_without_feature
from mrf.schemas import RAG


def _age_world(n: int, seed: int) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Default risk from a behaviour score plus a small age effect; the young group is also riskier on behaviour."""
    rng = np.random.default_rng(seed)
    young = rng.random(n) < 0.25
    behaviour = rng.normal(size=n) + 0.3 * young
    w_age = np.where(young, -0.4, 0.2) + rng.normal(scale=0.05, size=n)  # WoE-like age input
    lin = -1.4 + 1.0 * behaviour - 0.5 * w_age
    y = (rng.random(n) < 1 / (1 + np.exp(-lin))).astype(int)
    X = pd.DataFrame({"W_BEHAV": behaviour, "W_AGE": w_age})
    return X, y, np.where(young, "<25", "25+")


def test_refit_without_feature_reports_the_gini_and_ratio_trade_off(fast_boot):
    X_dev, y_dev, _ = _age_world(6000, 1)
    X_ev, y_ev, g_ev = _age_world(4000, 2)
    d_gini, d_ratio = refit_without_feature(
        X_dev,
        y_dev,
        X_ev,
        y_ev,
        g_ev,
        feature="W_AGE",
        attribute="AGE_BAND",
        model_key="t",
        approval_rate=0.7,
        n_boot=fast_boot,
    )
    # independent recomputation with statsmodels and scikit-learn
    full = sm.Logit(y_dev, sm.add_constant(X_dev)).fit(disp=0)
    red = sm.Logit(y_dev, sm.add_constant(X_dev[["W_BEHAV"]])).fit(disp=0)
    p_full = full.predict(sm.add_constant(X_ev)).to_numpy()
    p_red = red.predict(sm.add_constant(X_ev[["W_BEHAV"]])).to_numpy()
    g_full, g_red = 2 * roc_auc_score(y_ev, p_full) - 1, 2 * roc_auc_score(y_ev, p_red) - 1
    assert d_gini.value == pytest.approx(g_red - g_full, abs=1e-9)
    assert d_gini.details["gini_with"] == pytest.approx(g_full, abs=1e-9)
    assert d_gini.value < 0  # age carries some signal
    assert d_ratio.value > 0  # dropping age narrows the approval gap for the young group
    rates = d_ratio.details["approval_rates_by_group"]
    assert rates["<25"]["without"] > rates["<25"]["with"]
    assert d_ratio.details["approval_rate_with"] == pytest.approx(0.7, abs=0.01)
    assert d_ratio.details["approval_rate_without"] == pytest.approx(0.7, abs=0.01)
    assert d_gini.rag == d_ratio.rag == RAG.NA  # information for a human decision
    assert d_gini.metric_id == "FAIR-LDA" and d_gini.group == "W_AGE"
    assert d_gini.ci_low < d_gini.value < d_gini.ci_high
    with pytest.raises(KeyError):
        refit_without_feature(X_dev, y_dev, X_ev, y_ev, g_ev, feature="W_SEX", attribute="A", model_key="t")


def test_approve_lowest_pd():
    p = np.array([0.5, 0.1, 0.3, 0.2, 0.4])
    assert approve_lowest_pd(p, 0.6).tolist() == [0, 1, 1, 1, 0]
    assert approve_lowest_pd(np.array([0.1, 0.2, 0.2, 0.3]), 0.5).tolist() == [
        1,
        1,
        1,
        0,
    ]  # ties approved together
    with pytest.raises(ValueError):
        approve_lowest_pd(p, 0.0)


def _decide(p: np.ndarray) -> np.ndarray:
    # M1-style: points from the PD, SAS half-away-from-zero rounding, approve at 520
    raw = 487.1229 + 28.8539 * np.log((1 - p) / p)
    score = np.sign(raw) * np.floor(np.abs(raw) + 0.5)
    return (score >= 520).astype(int)


def test_pma_impact_counts_flipped_decisions():
    rng = np.random.default_rng(42)
    p = rng.uniform(0.01, 0.5, 5000)
    y = (rng.random(5000) < p).astype(int)
    groups = rng.choice(["F", "M"], 5000)
    flips, change = pma_impact(
        p, overlay=1.15, decide=_decide, model_key="m1", split=None, y_true=y, groups=groups, attribute="SEX"
    )
    a0, a1 = _decide(p), _decide(np.minimum(p * 1.15, 0.9999))
    assert flips.value == (a0 != a1).sum() > 0
    assert (
        flips.details["approve_to_decline"] == ((a0 == 1) & (a1 == 0)).sum() == flips.value
    )  # an uplift only declines
    assert flips.details["decline_to_approve"] == 0
    assert change.value == pytest.approx(a1.mean() - a0.mean()) and change.value < 0
    assert flips.details["ae_with"] == pytest.approx(y.sum() / np.minimum(p * 1.15, 0.9999).sum())
    assert flips.details["bad_rate_approved_with"] <= flips.details["bad_rate_approved_without"]
    assert set(flips.details["approval_rates_by_group"]) == {"F", "M"}
    assert flips.metric_id == change.metric_id == "PMA-IMPACT" and flips.rag == RAG.NA


def test_pma_impact_with_a_custom_overlay():
    p = np.array([0.05, 0.10, 0.15, 0.20])
    (flips, change) = pma_impact(
        p, overlay=lambda q: q + 0.06, decide=lambda q: (q < 0.15).astype(int), model_key="t", split="holdout"
    )
    assert flips.value == 1  # only 0.10 crosses 0.15
    assert change.value == pytest.approx(-0.25)
    assert flips.details["overlay"] == "custom function"
