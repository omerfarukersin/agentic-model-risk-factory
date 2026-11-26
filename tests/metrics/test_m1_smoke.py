"""Smoke test on the frozen M1 sample (data/prepared/m1_taiwan_prepared.csv); skipped if the file is absent.

It rebuilds M1's WoE scorecard from the spec 02 §2.2 constants, refits the logit on DEV with statsmodels
(Run B style, P(default)), and checks that the toolkit reproduces the figures recorded in spec 02.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

import mrf.metrics as m
from mrf.config import PREPARED_DIR
from mrf.schemas import RAG, Severity

DATA = PREPARED_DIR / "m1_taiwan_prepared.csv"
pytestmark = pytest.mark.skipif(not DATA.exists(), reason="prepared M1 data not present")

BOOT = 200
PAY = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
BINS = {  # spec 02 §2.2: right-open edges and WoE = ln(%good/%bad)
    "DLQ_CUR": ([1, 2, 3], [0.4855, -0.5889, -2.0936, -2.3241]),
    "DLQ_MAX5": ([1, 3], [0.4678, -0.9901, -1.7896]),
    "DLQ_CNT6": ([1, 2, 4], [0.6834, -0.4844, -1.0857, -1.9165]),
    "REV_CNT6": ([1, 4, 6], [-0.2037, -0.4021, -0.2960, 0.8384]),
    "NOUSE_CNT6": ([1, 4], [-0.0432, 0.0917, 0.1937]),
    "PIF_CNT6": ([1, 4], [-0.1271, 0.1900, 0.3164]),
    "UTIL_M1": ([0.05, 0.30, 0.60, 0.90], [0.0784, 0.4421, -0.0353, -0.2725, -0.2664]),
    "PAYR_M1": ([0, 0.04, 0.10, 0.50, 1], [-0.0949, -0.5857, 0.0441, 0.0535, 0.2702, 0.4655]),
    "LIMIT_BAL": ([50000, 100000, 200000, 360000], [-0.6945, -0.2207, 0.0985, 0.3269, 0.5370]),
    "PAYAMT_AVG3": ([1000, 3000, 10000], [-0.4702, -0.1844, 0.3657, 0.7789]),
    "AGE": ([25, 30, 35, 45, 55], [-0.1666, 0.0756, 0.1855, 0.0048, -0.1506, -0.3676]),
    "BAL_GRW3": ([-0.10, 0.10, 0.30], [-0.2343, -0.0224, 0.3404, 0.0215]),
}
SOURCE_COLUMNS = [
    "LIMIT_BAL",
    "SEX",
    "EDUCATION",
    "MARRIAGE",
    "AGE",
    *PAY,
    "BILL_AMT1",
    "BILL_AMT2",
    "BILL_AMT4",
]
SOURCE_COLUMNS += ["PAY_AMT1", "PAY_AMT2", "PAY_AMT3"]


def woe_inputs(raw: pd.DataFrame) -> pd.DataFrame:
    P = raw[PAY].to_numpy(float)
    c = {
        "DLQ_CUR": np.maximum(P[:, 0], 0),
        "DLQ_MAX5": np.maximum(P[:, 1:].max(axis=1), 0),
        "DLQ_CNT6": (P >= 1).sum(axis=1),
        "REV_CNT6": (P == 0).sum(axis=1),
        "NOUSE_CNT6": (P == -2).sum(axis=1),
        "PIF_CNT6": (P == -1).sum(axis=1),
        "UTIL_M1": raw.BILL_AMT1 / raw.LIMIT_BAL,
        "PAYR_M1": np.where(raw.BILL_AMT2 > 0, raw.PAY_AMT1 / np.maximum(raw.BILL_AMT2, 1), -1),
        "LIMIT_BAL": raw.LIMIT_BAL,
        "PAYAMT_AVG3": (raw.PAY_AMT1 + raw.PAY_AMT2 + raw.PAY_AMT3) / 3,
        "AGE": raw.AGE,
        "BAL_GRW3": (raw.BILL_AMT1 - raw.BILL_AMT4) / raw.LIMIT_BAL,
    }
    out = {}
    for name, (edges, woes) in BINS.items():
        idx = np.searchsorted(np.asarray(edges, float), np.asarray(c[name], float), side="right")
        out[f"W_{name}"] = np.asarray(woes)[idx]
    return pd.DataFrame(out, index=raw.index)


def sas_round(x: np.ndarray) -> np.ndarray:
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def score(p: np.ndarray) -> np.ndarray:
    return sas_round(487.1229 + 28.8539 * np.log((1 - p) / p))


@pytest.fixture(scope="module")
def m1() -> dict[str, object]:
    raw = pd.read_csv(DATA)
    W = woe_inputs(raw)
    y = raw.BAD_FLAG.to_numpy()
    split = raw.SPLIT.to_numpy()
    dev = split == "DEV"
    fit = sm.Logit(y[dev], sm.add_constant(W[dev])).fit(disp=0)
    p = fit.predict(sm.add_constant(W)).to_numpy()
    p_adj = np.minimum(p * 1.15, 0.9999)  # the undocumented COVID overlay
    pts = score(p_adj)
    decision = (pts >= 520).astype(int)
    util = (raw.BILL_AMT1 / raw.LIMIT_BAL).to_numpy()
    decision[(util >= 1) & (decision == 1)] = 0  # override P01
    v01 = (
        (raw.LIMIT_BAL.to_numpy() >= 500000)
        & (decision == 0)
        & (np.maximum(raw.PAY_0, 0).to_numpy() < 2)
        & (pts >= 505)
    )
    decision[v01] = 1  # override V01
    return {
        "raw": raw,
        "W": W,
        "y": y,
        "split": split,
        "fit": fit,
        "pd": p,
        "points": pts,
        "decision": decision,
    }


def _mask(d, name):
    return d["split"] == name


def test_m1_discrimination_matches_spec_02(m1):
    expected = {"DEV": (0.526, 0.388), "HOLDOUT": (0.488, 0.371), "OOT": (0.600, 0.483)}
    for name, (gini, ks) in expected.items():
        msk = _mask(m1, name)
        g = m.auc_gini(m1["y"][msk], m1["pd"][msk], model_key="m1", split=name, n_boot=BOOT)[1]
        (k,) = m.ks_statistic(m1["y"][msk], m1["pd"][msk], model_key="m1", split=name, n_boot=BOOT)
        assert g.value == pytest.approx(gini, abs=6e-4), name
        assert k.value == pytest.approx(ks, abs=6e-4), name
    (bt2,) = m.out_of_time(
        m1["y"][_mask(m1, "DEV")], m1["pd"][_mask(m1, "DEV")], m1["y"][_mask(m1, "OOT")], m1["pd"][_mask(m1, "OOT")],
        model_key="m1", synthetic=True, n_boot=BOOT,
    )  # fmt: skip
    assert bt2.details["synthetic_oot"] and bt2.value < 0  # the synthetic OOT Gini rises (footnoted)


def test_m1_refit_signs_and_information_values(m1):
    (signs,) = m.coefficient_signs(m1["fit"].params.to_dict(), model_key="m1")
    assert signs.rag == RAG.GREEN  # P(default) on ln(%good/%bad) WoE: every slope negative
    dev = _mask(m1, "DEV")
    iv = {r.group: r.value for r in m.information_value(m1["W"][dev], m1["y"][dev], model_key="m1")}
    spec_iv = {
        "W_DLQ_CUR": 0.749,
        "W_DLQ_CNT6": 0.768,
        "W_REV_CNT6": 0.241,
        "W_AGE": 0.019,
        "W_BAL_GRW3": 0.018,
    }
    for col, value in spec_iv.items():
        assert iv[col] == pytest.approx(value, abs=6e-4), col


def test_m1_stability_matches_spec_02(m1):
    dev, oot = _mask(m1, "DEV"), _mask(m1, "OOT")
    (score_psi,) = m.psi(m1["points"][dev], m1["points"][oot], model_key="m1", split="oot", n_boot=BOOT)
    assert score_psi.value == pytest.approx(0.15, abs=0.01) and score_psi.rag == RAG.AMBER
    out = m.csi(
        m1["W"][dev],
        m1["W"][oot],
        model_key="m1",
        split="oot",
        columns=["W_AGE", "W_UTIL_M1", "W_LIMIT_BAL"],
        n_boot=BOOT,
    )
    got = {r.group: r.value for r in out}
    assert got == pytest.approx({"W_AGE": 0.10, "W_UTIL_M1": 0.16, "W_LIMIT_BAL": 0.09}, abs=0.006)


def test_m1_data_quality_finds_the_undocumented_codes(m1):
    dictionary = {
        "SEX": {"kind": "integer", "codes": [1, 2]},
        "EDUCATION": {"kind": "integer", "codes": [1, 2, 3, 4]},
        "MARRIAGE": {"kind": "integer", "codes": [1, 2, 3]},
        "PAY_0": {"kind": "integer", "codes": [-1, 1, 2, 3, 4, 5, 6, 7, 8, 9]},
        "BAD_FLAG": {"kind": "integer", "codes": [0, 1]},
    }
    summary, *cols = m.schema_and_codes(m1["raw"], dictionary, model_key="m1")
    by = {r.group: r for r in cols}
    assert by["EDUCATION"].details["undocumented_codes"] == {
        "0": 14,
        "5": 280,
        "6": 51,
    }  # 345 rows (spec 02 §1.3)
    assert by["MARRIAGE"].value == 54
    assert by["PAY_0"].value / len(m1["raw"]) == pytest.approx(0.58, abs=0.01)  # 58% coded -2 or 0
    assert "SEX" not in by and summary.rag == RAG.AMBER


def test_m1_pma_flips_897_decisions(m1):
    def decide(q: np.ndarray) -> np.ndarray:
        return (score(q) >= 520).astype(int)

    flips, change = m.pma_impact(
        m1["pd"], overlay=1.15, decide=decide, model_key="m1", split=None, y_true=m1["y"]
    )
    assert flips.value == 897
    assert flips.details["approval_rate_without"] == pytest.approx(0.724, abs=6e-4)
    assert flips.details["approval_rate_with"] == pytest.approx(0.695, abs=6e-4)


def test_m1_age_fairness_and_direct_use(m1):
    y, decision = m1["y"], m1["decision"]
    bands = m.age_bands(m1["raw"].AGE)
    assert decision.mean() == pytest.approx(0.655, abs=6e-4)  # final approval after P01 and V01
    air = m.adverse_impact_ratio(
        y, decision, bands, model_key="m1", split=None, attribute="AGE_BAND", reference="35-44", n_boot=BOOT
    )
    young = next(r for r in air if r.details["group_value"] == "<25")
    assert young.value == pytest.approx(0.75, abs=0.01)  # spec 02 M1-F1: 51.4% vs 68.4%
    assert young.rag == RAG.RED  # on all 30,000 rows the whole CI sits below 0.80
    by = {
        r.group: r
        for r in m.direct_use(
            list(m1["W"].columns),
            {"SEX": "sex", "AGE": "age", "MARRIAGE": "marriage_civil_partnership"},
            model_key="m1",
            tier=1,
        )
    }
    assert by["AGE"].rag == RAG.AMBER and by["AGE"].details["severity"] == Severity.MEDIUM.value
    assert by["SEX"].rag == RAG.GREEN and by["MARRIAGE"].rag == RAG.GREEN


def test_m1_challenger_excludes_protected_columns(m1):
    raw, y, p = m1["raw"], m1["y"], m1["pd"]
    dev, hold = _mask(m1, "DEV"), _mask(m1, "HOLDOUT")
    (bench,) = m.benchmark_challenger(
        raw[dev],
        y[dev],
        raw[hold],
        y[hold],
        p[hold],
        champion_source_columns=SOURCE_COLUMNS,
        model_key="m1",
        n_boot=BOOT,
    )
    assert not {"SEX", "EDUCATION", "MARRIAGE"} & set(bench.details["features"])
    assert "AGE" in bench.details["features"]
    assert bench.rag in (RAG.GREEN, RAG.AMBER, RAG.RED)


def test_m1_refit_without_age_runs(m1):
    dev, hold = _mask(m1, "DEV"), _mask(m1, "HOLDOUT")
    bands = m.age_bands(m1["raw"].AGE[hold])
    d_gini, d_ratio = m.refit_without_feature(
        m1["W"][dev],
        m1["y"][dev],
        m1["W"][hold],
        m1["y"][hold],
        bands,
        feature="W_AGE",
        attribute="AGE_BAND",
        model_key="m1",
        n_boot=BOOT,
    )
    assert abs(d_gini.value) < 0.01  # age adds little discrimination (IV 0.019)
    assert d_ratio.details["approval_ratio_without"] > d_ratio.details["approval_ratio_with"]
