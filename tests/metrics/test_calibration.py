"""CAL-01 Hosmer-Lemeshow, CAL-02 Brier/BSS, CAL-04 Jeffreys, CAL-05 A/E and slope."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import beta, chi2
from sklearn.metrics import brier_score_loss
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

from mrf.metrics import (
    brier_skill,
    calibration_in_the_large,
    hosmer_lemeshow,
    jeffreys_interval,
    jeffreys_pvalue,
    jeffreys_test,
    make_grades,
)
from mrf.schemas import RAG, Split


def _expit(x):
    return 1 / (1 + np.exp(-x))


# --------------------------------------------------------------------------------------------
# CAL-02
# --------------------------------------------------------------------------------------------


def test_brier_and_bss_match_sklearn_and_the_formula(portfolio):
    brier, bss = brier_skill(portfolio.y, portfolio.pd, model_key="t", split="holdout")
    assert brier.value == pytest.approx(brier_score_loss(portfolio.y, portfolio.pd), abs=1e-12)
    ybar = portfolio.y.mean()
    assert bss.value == pytest.approx(1 - brier.value / (ybar * (1 - ybar)), abs=1e-12)
    assert brier.rag == RAG.NA and bss.rag == RAG.GREEN and bss.threshold_ref == "CAL-02.bss"


def test_bss_red_without_skill(portfolio):
    no_skill = np.full(portfolio.y.size, portfolio.y.mean() + 0.05)
    _, bss = brier_skill(portfolio.y, no_skill, model_key="t", split="holdout")
    assert bss.value < 0 and bss.rag == RAG.RED


def test_bss_amber_when_the_challenger_is_clearly_better(portfolio):
    _, bss = brier_skill(portfolio.y, portfolio.pd, model_key="t", split="holdout")
    _, close = brier_skill(
        portfolio.y, portfolio.pd, model_key="t", split="holdout", challenger_bss=bss.value + 0.01
    )
    _, behind = brier_skill(
        portfolio.y, portfolio.pd, model_key="t", split="holdout", challenger_bss=bss.value + 0.05
    )
    assert close.rag == RAG.GREEN
    assert behind.rag == RAG.AMBER and behind.details["challenger"]["gap"] == pytest.approx(0.05)


# --------------------------------------------------------------------------------------------
# CAL-01
# --------------------------------------------------------------------------------------------


def _hl_fixture():
    # four risk groups of 25 accounts with PD 0.1-0.4 and 2, 6, 7, 12 observed defaults
    pd_ = np.repeat([0.1, 0.2, 0.3, 0.4], 25)
    y = np.zeros(100, dtype=int)
    for g, defaults in enumerate((2, 6, 7, 12)):
        y[g * 25 : g * 25 + defaults] = 1
    return y, pd_


def test_hosmer_lemeshow_hand_computed():
    y, pd_ = _hl_fixture()
    expected_h = 0.25 / 2.25 + 1 / 4 + 0.25 / 5.25 + 4 / 6  # sum (O - E)^2 / (E (1 - E/n))
    (res,) = hosmer_lemeshow(y, pd_, model_key="t", split="holdout", n_groups=4)
    assert res.details["statistic"] == pytest.approx(expected_h, abs=1e-12)
    assert res.details["df"] == 4  # out of sample: df = g
    assert res.value == pytest.approx(chi2.sf(expected_h, 4), abs=1e-12)
    assert res.rag == RAG.NA and res.details["informational"] and "large n" in res.details["caveat"]
    (dev,) = hosmer_lemeshow(y, pd_, model_key="t", split=Split.DEV, n_groups=4)
    assert dev.details["df"] == 2  # in sample: df = g - 2
    assert dev.value == pytest.approx(chi2.sf(expected_h, 2), abs=1e-12)


# --------------------------------------------------------------------------------------------
# CAL-04
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("defaults,n", [(30, 1000), (0, 250), (5, 40), (40, 40), (180, 900)])
def test_jeffreys_interval_matches_scipy_beta_quantiles(defaults, n):
    lo, hi = jeffreys_interval(defaults, n)
    assert lo == pytest.approx(beta.ppf(0.025, defaults + 0.5, n - defaults + 0.5), abs=1e-12)
    assert hi == pytest.approx(beta.ppf(0.975, defaults + 0.5, n - defaults + 0.5), abs=1e-12)
    sm_lo, sm_hi = proportion_confint(defaults, n, alpha=0.05, method="jeffreys")
    assert (lo, hi) == pytest.approx((sm_lo, sm_hi), abs=1e-10)


def test_jeffreys_pvalue_formula_and_direction():
    assert jeffreys_pvalue(30, 1000, 0.02) == pytest.approx(beta.cdf(0.02, 30.5, 970.5), abs=1e-15)
    assert jeffreys_pvalue(60, 1000, 0.03) < 0.01  # observed 6% against a 3% PD: PD underestimates
    assert jeffreys_pvalue(10, 1000, 0.03) > 0.99  # observed 1% against 3%: conservative, not rejected
    with pytest.raises(ValueError):
        jeffreys_pvalue(11, 10, 0.1)


def test_jeffreys_test_by_grade_is_holm_adjusted():
    # three caller-supplied bands with known counts
    spec = {"A": (400, 8, 0.02), "B": (300, 30, 0.06), "C": (300, 75, 0.15)}
    labels, y, pd_ = [], [], []
    for band, (n, d, p) in spec.items():
        labels += [band] * n
        y += [1] * d + [0] * (n - d)
        pd_ += [p] * n
    out = jeffreys_test(np.array(y), np.array(pd_), model_key="t", split="holdout", grades=labels)
    summary, portfolio, *grades = out
    assert [g.group for g in grades] == ["A", "B", "C"]  # ordered by mean PD
    raw = [beta.cdf(p, d + 0.5, n - d + 0.5) for n, d, p in spec.values()]
    holm = multipletests(raw, method="holm")[1]
    for g, r, h in zip(grades, raw, holm, strict=True):
        assert g.details["p_value_raw"] == pytest.approx(r, abs=1e-12)
        assert g.value == pytest.approx(h, abs=1e-12)
    n_all, d_all = 1000, 113
    assert portfolio.value == pytest.approx(
        beta.cdf(np.mean(pd_), d_all + 0.5, n_all - d_all + 0.5), abs=1e-12
    )
    assert grades[2].rag == RAG.RED  # 25% observed against 15% PD
    assert summary.metric_id == "CAL-04" and summary.threshold_ref == "CAL-04.section"
    assert summary.rag == RAG.RED  # portfolio underestimates too (11.3% vs 7.1%)


def test_jeffreys_section_rules():
    rng = np.random.default_rng(5)
    pd_ = rng.uniform(0.02, 0.4, 6000)
    y = (rng.random(6000) < pd_).astype(int)
    summary, *_ = jeffreys_test(y, pd_, model_key="t", split="holdout")
    assert summary.rag == RAG.GREEN  # calibrated PDs
    y_bad = (rng.random(6000) < np.minimum(pd_ * 1.6, 1)).astype(int)
    summary, portfolio, *grades = jeffreys_test(y_bad, pd_, model_key="t", split="holdout")
    assert portfolio.rag == RAG.RED and summary.rag == RAG.RED
    assert "independent defaults" in summary.details["caveat"]


def test_make_grades_meets_the_minimums_and_orders_by_pd():
    rng = np.random.default_rng(42)
    pd_ = rng.beta(1, 12, size=3000)  # mostly low PDs, so the low grades must merge
    grades = make_grades(pd_)
    labels = np.unique(grades)
    assert labels.min() == 1 and len(labels) >= 2
    means = [pd_[grades == g].mean() for g in labels]
    assert means == sorted(means)
    for g in labels:
        assert pd_[grades == g].sum() >= 10
        assert (1 - pd_[grades == g]).sum() >= 10
    tiny = make_grades(np.full(50, 0.01))  # 0.5 expected defaults in total: one grade
    assert set(tiny) == {1}


# --------------------------------------------------------------------------------------------
# CAL-05
# --------------------------------------------------------------------------------------------


def test_calibration_in_the_large_and_slope_on_calibrated_pds(portfolio):
    ae, slope = calibration_in_the_large(
        portfolio.y, portfolio.pd, model_key="t", split="holdout", n_boot=200
    )
    assert ae.value == pytest.approx(portfolio.y.sum() / portfolio.pd.sum(), abs=1e-12)
    assert ae.rag == RAG.GREEN and ae.ci_low < ae.value < ae.ci_high
    assert slope.rag == RAG.GREEN and slope.ci_low < 1 < slope.ci_high


def test_calibration_detects_shifted_and_overconfident_pds(portfolio):
    low = portfolio.pd / 1.5  # every PD a third too low
    ae, _ = calibration_in_the_large(portfolio.y, low, model_key="t", split="holdout", n_boot=200)
    assert ae.value > 1.2 and ae.rag == RAG.RED
    logit = np.log(portfolio.pd / (1 - portfolio.pd))
    overconfident = _expit(2.0 * logit + 1.4)  # too extreme, mean roughly preserved
    _, slope = calibration_in_the_large(
        portfolio.y, overconfident, model_key="t", split="holdout", n_boot=200
    )
    assert slope.value == pytest.approx(0.5, abs=0.08) and slope.rag == RAG.AMBER
