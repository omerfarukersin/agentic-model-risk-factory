"""Deterministic gotcha detectors on crafted cases: the right one fires, and the others stay silent."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mrf.config import ROOT
from mrf.parity.detectors import (
    CATALOGUE,
    HIGH_CONFIDENCE,
    detect_g1,
    detect_g4,
    detect_g5,
    detect_g7,
    detect_g9,
    diagnose,
)
from mrf.parity.engine import build_comparison, evaluate, load_tolerances
from mrf.parity.porter import BinSpec
from mrf.parity.sas_runtime import round_half_even, sas_if_chain, sas_round
from mrf.schemas import ParityLevel, ParityRun

TOL = load_tolerances()
AGE = BinSpec(
    "AGE", "W_AGE", (25.0, 30.0, 35.0, 45.0, 55.0), (-0.1666, 0.0756, 0.1855, 0.0048, -0.1506, -0.3676)
)
PAYR = BinSpec(
    "PAYR_M1", "W_PAYR_M1", (0.0, 0.04, 0.10, 0.50, 1.0), (-0.0949, -0.5857, 0.0441, 0.0535, 0.2702, 0.4655)
)
BINS = [AGE, PAYR]


def legacy_frame(n: int = 400, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.integers(21, 70, n).astype(float)
    payr = np.round(rng.uniform(-0.2, 1.5, n), 3)
    xb = (
        1.3
        + 0.45 * sas_if_chain(age, "<", AGE.edges, AGE.woes)
        + 0.17 * sas_if_chain(payr, "<", PAYR.edges, PAYR.woes)
    )
    xb = xb + rng.normal(0, 0.8, n)
    pd_ = 1 / (1 + np.exp(xb))
    u = 487.1229 + 28.8539 * np.log((1 - pd_) / pd_)
    score = sas_round(u)
    return pd.DataFrame(
        {
            "ID": np.arange(1, n + 1),
            "SPLIT": "DEV",
            "AGE": age,
            "PAYR_M1": payr,
            "W_AGE": sas_if_chain(age, "<", AGE.edges, AGE.woes),
            "W_PAYR_M1": sas_if_chain(payr, "<", PAYR.edges, PAYR.woes),
            "PD": pd_,
            "SCORE": score,
            "SCORE__UNROUNDED": u,
            "DECISION": np.where(score >= 520, "APPROVE", "DECLINE"),
        }
    )


def others_silent(cmp, keep: str) -> None:
    found = {
        "G1": detect_g1(cmp),
        "G4": detect_g4(cmp, bins=BINS),
        "G5": detect_g5(cmp),
        "G7": detect_g7(cmp, bins=BINS),
        "G9": detect_g9(cmp, cutoff=520.0),
    }
    assert {k for k, v in found.items() if v is not None} == {keep}


def test_g1_crafted_flipped_event():
    leg = legacy_frame()
    reb = leg.copy()
    reb["PD"] = 1 - leg["PD"]
    coefs = {"Intercept": 1.3, "W_AGE": 0.45, "W_PAYR_M1": 0.17}
    cmp = build_comparison(leg, reb, run=ParityRun.B, legacy_coefficients=coefs,
                           rebuilt_coefficients={k: -v for k, v in coefs.items()})  # fmt: skip
    m = detect_g1(
        cmp, sas_log="x\nNOTE: PROC LOGISTIC is modeling the probability that BAD_DEV=0.\n", rebuilt_event=1
    )
    assert m is not None and m.confidence >= HIGH_CONFIDENCE
    assert m.signature["slopes_flipped"] == 2 and m.signature["intercept_flipped"] is True
    assert m.signature["corr_p_vs_one_minus_legacy"] > 0.9999
    assert m.signature["sas_log"]["line"] == 2 and m.signature["sas_log"]["modelled_level"] == "0"
    assert m.explanation == CATALOGUE["G1"].explanation


def test_g4_row_count_mismatch_from_dropped_incomplete_rows():
    leg = legacy_frame()
    inputs = leg[["ID", "AGE", "PAYR_M1"]].copy()
    dropped = [4, 9, 16, 25, 36]
    inputs.loc[dropped, "PAYR_M1"] = np.nan
    reb = leg.drop(index=dropped)  # what dropna() before scoring would do
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    m = detect_g4(cmp, bins=BINS, inputs=inputs)
    assert m is not None and m.confidence >= HIGH_CONFIDENCE
    assert m.signature["n_missing_in_rebuilt"] == 5 and m.signature["dropped_rows_with_missing_inputs"] == 5
    d = diagnose(cmp, evaluate(cmp, TOL), bins=BINS, cutoff=520.0, inputs=inputs)
    assert d.primary.gotcha_id == "G4" and not d.escalate


def test_g4_sas_missing_is_smaller_than_any_number():
    leg = legacy_frame()
    miss = [3, 30, 300]
    leg.loc[miss, "PAYR_M1"] = np.nan  # e.g. PAY_AMT1 / 0 in SAS is missing
    leg.loc[miss, "W_PAYR_M1"] = PAYR.woes[0]  # SAS: missing < 0, so the first bin
    reb = leg.copy()
    reb.loc[miss, "W_PAYR_M1"] = PAYR.woes[-1]  # pandas: NaN < edge is False, so the ELSE (last) bin
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    m = detect_g4(cmp, bins=BINS)
    assert m is not None and m.confidence >= HIGH_CONFIDENCE
    assert m.signature["missing_as_smallest"]["PAYR_M1"] == {
        "n_rows": 3, "raw_value": "missing", "legacy_bin": "first", "rebuilt_bin": "last"}  # fmt: skip
    assert "smaller than any number" in m.fix_hint
    others_silent(cmp, "G4")


def test_g5_sas_round_versus_bankers_rounding():
    leg = legacy_frame(n=400)
    ties = {7: 518.5, 70: 600.5, 170: 540.5, 270: 486.5}
    for i, u in ties.items():
        leg.loc[i, "SCORE__UNROUNDED"] = u
    leg["SCORE"] = sas_round(leg["SCORE__UNROUNDED"])
    leg["DECISION"] = np.where(leg["SCORE"] >= 520, "APPROVE", "DECLINE")
    reb = leg.copy()
    reb["SCORE"] = round_half_even(reb["SCORE__UNROUNDED"])  # Python round()
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    m = detect_g5(cmp)
    assert m is not None and m.confidence >= HIGH_CONFIDENCE
    assert m.signature["n_mismatch"] == 4 and m.signature["n_at_half_ties"] == 4
    assert m.signature["legacy_rule"].startswith("half away from zero")
    others_silent(cmp, "G5")
    rows = [ParityLevel.L0, ParityLevel.L2, ParityLevel.L3, ParityLevel.L4]
    d = diagnose(cmp, evaluate(cmp, TOL, levels=rows), bins=BINS, cutoff=520.0)
    assert [x.gotcha_id for x in d.matches] == ["G5"] and d.failed_levels == [ParityLevel.L3]
    assert not d.escalate


def test_g7_edge_values_in_the_next_bin():
    leg = legacy_frame()
    leg.loc[:9, "AGE"] = [25, 30, 35, 45, 55, 25, 30, 35, 45, 55]
    leg["W_AGE"] = sas_if_chain(leg["AGE"], "<", AGE.edges, AGE.woes)  # SAS: IF AGE < edge, [lo, hi)
    reb = leg.copy()
    reb["W_AGE"] = sas_if_chain(reb["AGE"], "<=", AGE.edges, AGE.woes)  # pandas.cut(right=True): (lo, hi]
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    m = detect_g7(cmp, bins=BINS)
    assert m is not None and m.confidence >= HIGH_CONFIDENCE
    n_edge = int(np.isin(leg["AGE"], AGE.edges).sum())
    assert m.signature["variables"]["AGE"]["n_on_edge"] == n_edge == m.signature["n_rows_total"]
    assert "[lo, hi)" in m.signature["legacy_rule"] and "(lo, hi]" in m.signature["rebuilt_rule"]
    others_silent(cmp, "G7")


def test_g9_cutoff_operator():
    leg = legacy_frame()
    leg.loc[:5, "SCORE"] = 520.0
    leg["DECISION"] = np.where(leg["SCORE"] >= 520, "APPROVE", "DECLINE")  # legacy: >=
    reb = leg.copy()
    reb["DECISION"] = np.where(reb["SCORE"] > 520, "APPROVE", "DECLINE")  # rebuild: >
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    m = detect_g9(cmp, cutoff=520.0)
    assert m is not None and m.confidence >= HIGH_CONFIDENCE
    assert m.signature["n_mismatch"] == m.signature["n_at_cutoff"] == int((leg["SCORE"] == 520).sum())
    assert m.signature["legacy_operator"] == "approve if score >= cut-off"
    others_silent(cmp, "G9")


def test_unmatched_failure_escalates_with_the_signature_summary():
    leg = legacy_frame()
    reb = leg.copy()
    reb["PD"] = np.clip(leg["PD"] + np.random.default_rng(1).normal(0, 1e-3, len(leg)), 1e-6, 1 - 1e-6)
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    d = diagnose(cmp, evaluate(cmp, TOL, levels=[ParityLevel.L0, ParityLevel.L2]), bins=BINS, cutoff=520.0)
    assert d.matches == [] and d.escalate and "escalate" in d.escalation_reason
    assert d.signature_summary["probabilities"]["corr_vs_legacy"] > 0.99


def test_failed_level_not_explained_by_the_match_escalates():
    leg = legacy_frame()
    leg.loc[:5, "SCORE"] = 520.0
    leg["DECISION"] = np.where(leg["SCORE"] >= 520, "APPROVE", "DECLINE")
    reb = leg.copy()
    reb["DECISION"] = np.where(reb["SCORE"] > 520, "APPROVE", "DECLINE")
    reb["PD"] = reb["PD"] + 1e-4  # an unrelated L2 failure
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    d = diagnose(cmp, evaluate(cmp, TOL, levels=[ParityLevel.L2, ParityLevel.L4]), bins=BINS, cutoff=520.0)
    assert [m.gotcha_id for m in d.matches] == ["G9"]
    assert d.escalate and d.unexplained_levels == [ParityLevel.L2]


def test_passing_comparison_needs_no_diagnosis():
    leg = legacy_frame()
    cmp = build_comparison(leg, leg.copy(), run=ParityRun.B)
    d = diagnose(
        cmp, evaluate(cmp, TOL, levels=[ParityLevel.L0, ParityLevel.L2, ParityLevel.L3, ParityLevel.L4])
    )
    assert d.failed_levels == [] and d.matches == [] and not d.escalate


GOTCHAS = ROOT / "docs" / "parity_gotchas.md"


@pytest.mark.skipif(not GOTCHAS.exists(), reason="gotcha catalogue not present")
@pytest.mark.parametrize("gid", sorted(CATALOGUE))
def test_explanations_and_fixes_are_verbatim_from_the_catalogue(gid):
    text = Path(GOTCHAS).read_text(encoding="utf-8")
    entry = CATALOGUE[gid]
    assert entry.explanation in text and entry.fix in text and entry.signature in text
