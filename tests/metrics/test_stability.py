"""STAB-01 PSI and STAB-02 CSI: hand-computed examples, the shifted-fixture guard, floors and binning."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from mrf.metrics import csi, psi, psi_from_counts
from mrf.schemas import RAG, Split

# Known example: four equal expected bins against actual shares 10/20/30/40%.
HAND_PSI = sum((a - 0.25) * math.log(a / 0.25) for a in (0.1, 0.2, 0.3, 0.4))  # 0.228217...


def test_psi_hand_computed_from_counts():
    value, e_share, a_share, contrib = psi_from_counts([25, 25, 25, 25], [10, 20, 30, 40])
    assert value == pytest.approx(HAND_PSI, abs=1e-12)
    assert value == pytest.approx(0.2282173, abs=1e-6)
    assert list(e_share) == [0.25] * 4
    assert contrib.sum() == pytest.approx(value)


def test_psi_hand_computed_on_binned_scores(fast_boot):
    expected = np.repeat([1, 2, 3, 4], 25)
    actual = np.repeat([1, 2, 3, 4], [10, 20, 30, 40])
    (res,) = psi(expected, actual, model_key="t", split="oot", categorical=True, n_boot=fast_boot)
    assert res.value == pytest.approx(HAND_PSI, abs=1e-12)
    assert res.rag == RAG.AMBER and res.metric_id == "STAB-01" and res.split == Split.OOT
    assert res.details["expected_split"] == "dev"
    # the same example with explicit right-open edges: a value on an edge goes to the upper bin
    edges = [1.5, 2.5, 3.5]
    (res2,) = psi(
        expected.astype(float),
        actual.astype(float),
        model_key="t",
        split="oot",
        edges=edges,
        n_boot=fast_boot,
    )
    assert res2.value == pytest.approx(HAND_PSI, abs=1e-12)
    (res3,) = psi([1, 2, 3, 4], [2, 3, 4, 4], model_key="t", split="oot", edges=[2, 3, 4], n_boot=fast_boot)
    assert [row["actual_share"] for row in res3.details["table"]] == [0.0, 0.25, 0.25, 0.5]


def test_psi_is_never_zero_on_a_shifted_fixture(fast_boot):
    """Guard against the toad trap (fact-check #6): PSI silently returning 0.0 on raw continuous scores."""
    rng = np.random.default_rng(42)
    expected = rng.normal(0.0, 1.0, 5000)
    actual = rng.normal(0.5, 1.0, 5000)  # half a standard deviation of shift
    (res,) = psi(expected, actual, model_key="t", split="oot", n_boot=fast_boot)
    assert res.value > 0.1, "PSI must detect a 0.5 sd shift in raw continuous scores"
    assert res.ci_low > 0
    assert res.rag in (RAG.AMBER, RAG.RED)
    assert res.details["bins"] == 10 and "quantile" in res.details["binning"]
    # integer scorecard points with heavy ties are binned too, and the shift is still found
    (pts,) = psi(
        np.round(expected * 20 + 520),
        np.round(actual * 20 + 520),
        model_key="t",
        split="oot",
        n_boot=fast_boot,
    )
    assert pts.value > 0.1


def test_psi_near_zero_without_a_shift(fast_boot):
    rng = np.random.default_rng(42)
    x = rng.normal(size=4000)
    (same,) = psi(x, x, model_key="t", split="holdout", n_boot=fast_boot)
    assert same.value == 0.0 and same.rag == RAG.GREEN
    (fresh,) = psi(x, rng.normal(size=4000), model_key="t", split="holdout", n_boot=fast_boot)
    assert fresh.value < 0.02 and fresh.rag == RAG.GREEN


def test_psi_floors_an_empty_bin():
    value, *_ = psi_from_counts([50, 50], [100, 0])
    floor = 1e-4
    hand = (1.0 - 0.5) * math.log(1.0 / 0.5) + (floor - 0.5) * math.log(floor / 0.5)
    assert math.isfinite(value) and value == pytest.approx(hand, abs=1e-12)
    with pytest.raises(ValueError):
        psi_from_counts([0, 0], [1, 1])


def test_psi_puts_missing_values_in_their_own_bin(fast_boot):
    expected = np.r_[np.arange(100, dtype=float), [np.nan] * 10]
    actual = np.r_[np.arange(100, dtype=float), [np.nan] * 40]
    (res,) = psi(expected, actual, model_key="t", split="oot", n_boot=fast_boot)
    assert res.details["table"][-1]["bin"] == "missing"
    assert res.value > 0


def test_csi_per_characteristic_on_the_models_own_bins(fast_boot):
    rng = np.random.default_rng(42)
    dev = pd.DataFrame(
        {
            "W_AGE": rng.choice([-0.17, 0.08, 0.19, 0.005], 3000),  # WoE column: one value per bin
            "UTIL": rng.uniform(0, 1, 3000),
            "LIMIT": rng.uniform(1e4, 5e5, 3000),
        }
    )
    oot = pd.DataFrame(
        {
            "W_AGE": rng.choice([-0.17, 0.08, 0.19, 0.005], 3000, p=[0.4, 0.3, 0.2, 0.1]),
            "UTIL": rng.uniform(0.3, 1.3, 3000),
            "LIMIT": rng.uniform(1e4, 5e5, 3000),
        }
    )
    out = csi(
        dev,
        oot,
        model_key="t",
        split="oot",
        bins={"UTIL": [0.05, 0.3, 0.6, 0.9], "W_AGE": None, "LIMIT": "deciles"},
        n_boot=fast_boot,
    )
    by = {r.group: r for r in out}
    assert set(by) == {"W_AGE", "UTIL", "LIMIT"}
    assert all(r.metric_id == "STAB-02" and r.threshold_ref == "STAB-02.csi" for r in out)
    assert by["W_AGE"].details["binning"] == "by value" and by["W_AGE"].details["bins"] == 4
    assert by["UTIL"].details["bins"] == 5 and by["UTIL"].value > 0.25 and by["UTIL"].rag == RAG.RED
    assert by["LIMIT"].value < 0.05 and by["LIMIT"].rag == RAG.GREEN
    # hand check for the UTIL edges
    e = np.bincount(np.searchsorted([0.05, 0.3, 0.6, 0.9], dev.UTIL, side="right"), minlength=5)
    a = np.bincount(np.searchsorted([0.05, 0.3, 0.6, 0.9], oot.UTIL, side="right"), minlength=5)
    assert by["UTIL"].value == pytest.approx(psi_from_counts(e, a)[0], abs=1e-12)
    with pytest.raises(KeyError):
        csi(dev, oot, model_key="t", split="oot", columns=["NOT_THERE"])
