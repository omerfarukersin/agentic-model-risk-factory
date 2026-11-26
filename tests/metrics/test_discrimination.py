"""DISC-01 AUC/Gini and DISC-03 KS against independent implementations (sklearn, scipy)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import ks_2samp, mannwhitneyu
from sklearn.metrics import roc_auc_score

from mrf.metrics import auc_gini, ks_statistic
from mrf.metrics._core import SortedScores, auc, bootstrap_indices, ks, resample_counts
from mrf.schemas import RAG, Split


def _tied_scores(n: int = 3000, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    s = np.round(rng.normal(size=n), 1)  # heavy ties, like integer scorecard points
    y = (rng.random(n) < 1 / (1 + np.exp(-(s - 1.0)))).astype(int)
    return y, s


def test_auc_matches_sklearn_and_mann_whitney_with_ties(fast_boot):
    y, s = _tied_scores()
    auc_r, gini_r = auc_gini(y, s, model_key="t", split="holdout", n_boot=fast_boot)
    expected = roc_auc_score(y, s)
    u = mannwhitneyu(s[y == 1], s[y == 0]).statistic
    assert auc_r.value == pytest.approx(expected, abs=1e-12)
    assert auc_r.value == pytest.approx(u / (y.sum() * (y.size - y.sum())), abs=1e-12)
    assert gini_r.value == pytest.approx(2 * expected - 1, abs=1e-12)
    assert auc_r.metric_id == gini_r.metric_id == "DISC-01"
    assert auc_r.rag == RAG.NA and gini_r.threshold_ref == "DISC-01.gini.behavioural"
    assert auc_r.split == Split.HOLDOUT
    assert gini_r.ci_low < gini_r.value < gini_r.ci_high
    assert gini_r.ci_low == pytest.approx(2 * auc_r.ci_low - 1)


def test_ks_matches_scipy(fast_boot):
    for y, s in (_tied_scores(), _tied_scores(seed=7)):
        (res,) = ks_statistic(y, s, model_key="t", split="dev", n_boot=fast_boot)
        assert res.value == pytest.approx(ks_2samp(s[y == 1], s[y == 0]).statistic, abs=1e-12)
        assert res.ci_low <= res.value <= res.ci_high
    rng = np.random.default_rng(1)
    s = rng.normal(size=2000)
    y = (rng.random(2000) < 1 / (1 + np.exp(-s))).astype(int)
    (res,) = ks_statistic(y, s, model_key="t", split="dev", n_boot=fast_boot)
    assert res.value == pytest.approx(ks_2samp(s[y == 1], s[y == 0]).statistic, abs=1e-12)


def test_points_score_orientation(fast_boot):
    y, s = _tied_scores()
    risk = auc_gini(y, s, model_key="t", split="dev", n_boot=fast_boot)[1]
    points = auc_gini(y, -s, model_key="t", split="dev", higher_is_riskier=False, n_boot=fast_boot)[1]
    assert points.value == pytest.approx(risk.value)
    wrong_way = auc_gini(y, -s, model_key="t", split="dev", n_boot=fast_boot)[1]
    assert wrong_way.value == pytest.approx(-risk.value)


def test_bootstrap_is_reproducible_and_seeded(fast_boot):
    y, s = _tied_scores()
    a = auc_gini(y, s, model_key="t", split="dev", n_boot=fast_boot)[1]
    b = auc_gini(y, s, model_key="t", split="dev", n_boot=fast_boot)[1]
    c = auc_gini(y, s, model_key="t", split="dev", n_boot=fast_boot, seed=7)[1]
    assert (a.ci_low, a.ci_high) == (b.ci_low, b.ci_high)
    assert (a.ci_low, a.ci_high) != (c.ci_low, c.ci_high)
    assert a.details["bootstrap"]["seed"] == 42 and c.details["bootstrap"]["seed"] == 7


def test_sorted_scores_match_rank_statistics_on_resamples():
    y, s = _tied_scores(800)
    scorer = SortedScores(y, s)
    for idx in bootstrap_indices(y, y.size, 25, 42):
        got_auc, got_ks = scorer.auc_ks(resample_counts(idx, y.size))
        assert got_auc == pytest.approx(auc(y[idx], s[idx]), abs=1e-12)
        assert got_ks == pytest.approx(ks(y[idx], s[idx]), abs=1e-12)
    rows = np.flatnonzero(s > 0)
    sub = SortedScores(y, s, rows=rows)
    assert sub.auc(np.ones(y.size)) == pytest.approx(roc_auc_score(y[rows], s[rows]), abs=1e-12)


def test_gini_bands_depend_on_portfolio_type(portfolio, fast_boot):
    noisy = portfolio.pd + np.random.default_rng(3).normal(scale=0.12, size=portfolio.pd.size)
    gini = auc_gini(portfolio.y, noisy, model_key="t", split="dev", n_boot=fast_boot)[1]
    assert 0.40 <= gini.value < 0.50  # tuned fixture: behavioural Amber, application Green
    app = auc_gini(portfolio.y, noisy, model_key="t", split="dev", portfolio="application", n_boot=fast_boot)[
        1
    ]
    assert gini.rag == RAG.AMBER and app.rag == RAG.GREEN
    fraud = auc_gini(portfolio.y, noisy, model_key="t", split="dev", portfolio="fraud", n_boot=fast_boot)[1]
    assert fraud.rag == RAG.NA


def test_input_validation():
    y, s = _tied_scores(200)
    with pytest.raises(ValueError):
        auc_gini(np.where(y == 1, 2, 0), s, model_key="t", split="dev")
    with pytest.raises(ValueError):
        auc_gini(y, np.r_[s[:-1], np.nan], model_key="t", split="dev")
    with pytest.raises(ValueError):
        auc_gini(y[:-1], s, model_key="t", split="dev")
    with pytest.raises(ValueError):
        auc_gini(np.zeros_like(y), s, model_key="t", split="dev")
    with pytest.raises(ValueError):
        ks_statistic(y, s, model_key="t", split="validation")  # not a C9 split name
