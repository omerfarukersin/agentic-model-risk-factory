"""BT-01 out-of-sample and BT-02 out-of-time back-tests."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from mrf.metrics import out_of_sample, out_of_time
from mrf.schemas import RAG, Split

from .conftest import make_portfolio


def _gini(y, p):
    return 2 * roc_auc_score(y, p) - 1


def test_out_of_sample_relative_gini_drop(fast_boot):
    dev = make_portfolio(4000, seed=1)
    hold = make_portfolio(4000, seed=2)
    rng = np.random.default_rng(9)
    degraded = np.clip(hold.pd + rng.normal(scale=0.08, size=hold.pd.size), 1e-4, 1 - 1e-4)
    (res,) = out_of_sample(dev.y, dev.pd, hold.y, degraded, model_key="t", n_boot=fast_boot)
    g_dev, g_hold = _gini(dev.y, dev.pd), _gini(hold.y, degraded)
    assert res.value == pytest.approx((g_dev - g_hold) / g_dev, abs=1e-12)
    assert res.details["gini_dev"] == pytest.approx(g_dev) and res.details["gini_holdout"] == pytest.approx(
        g_hold
    )
    assert res.metric_id == "BT-01" and res.split == Split.HOLDOUT
    assert res.value > 0.10 and res.rag == RAG.RED
    (stable,) = out_of_sample(dev.y, dev.pd, hold.y, hold.pd, model_key="t", n_boot=fast_boot)
    assert stable.rag in (RAG.GREEN, RAG.AMBER) and abs(stable.value) < 0.10
    assert stable.ci_low < stable.value < stable.ci_high


def test_out_of_time_is_labelled_synthetic_when_the_caller_says_so(fast_boot):
    dev, oot = make_portfolio(3000, seed=1), make_portfolio(3000, seed=3)
    (res,) = out_of_time(dev.y, dev.pd, oot.y, oot.pd, model_key="m1", synthetic=True, n_boot=fast_boot)
    assert res.metric_id == "BT-02" and res.split == Split.OOT
    assert res.details["synthetic_oot"] is True and res.details["footnote_required"] is True
    assert "synthetic" in res.name and "synthetic" in res.details["oot_label"]
    (real,) = out_of_time(dev.y, dev.pd, oot.y, oot.pd, model_key="m3", synthetic=False, n_boot=fast_boot)
    assert real.details["synthetic_oot"] is False and "synthetic" not in real.name
    (custom,) = out_of_time(
        dev.y,
        dev.pd,
        oot.y,
        oot.pd,
        model_key="m1",
        synthetic=True,
        label="reweighted 2005-07 to 2005-09",
        n_boot=fast_boot,
    )
    assert custom.details["oot_label"] == "reweighted 2005-07 to 2005-09"


def test_out_of_time_rating_is_the_worst_component(fast_boot):
    dev, oot = make_portfolio(3000, seed=1), make_portfolio(3000, seed=3)
    (fine,) = out_of_time(dev.y, dev.pd, oot.y, oot.pd, model_key="t", synthetic=False, n_boot=fast_boot)
    assert fine.details["components"]["ae_oot"]["rag"] == "Green"
    (miscal,) = out_of_time(
        dev.y, dev.pd, oot.y, oot.pd / 2, model_key="t", synthetic=False, n_boot=fast_boot
    )
    assert miscal.details["ae_oot"] > 1.2
    assert miscal.details["components"]["ae_oot"]["rag"] == "Red"
    assert miscal.rag == RAG.RED  # ranking unchanged, calibration broken
    assert miscal.value == pytest.approx(fine.value)


def test_backtest_input_checks():
    dev = make_portfolio(500, seed=1)
    with pytest.raises(ValueError):
        out_of_sample(dev.y, dev.pd, dev.y[:-1], dev.pd, model_key="t")
    with pytest.raises(ValueError):
        out_of_time(dev.y, dev.pd, dev.y, dev.pd * 3, model_key="t", synthetic=True)  # PDs above 1
