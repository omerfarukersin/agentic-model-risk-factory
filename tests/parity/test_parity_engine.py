"""Parity engine levels L0–L4 on crafted frames, with the tolerances exactly as parity.yaml sets them."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import pytest

from mrf.config import CONFIG_DIR
from mrf.parity.engine import (
    build_comparison,
    compare_l0,
    compare_l1,
    compare_l2,
    compare_l3,
    compare_l4,
    decisions_reversed,
    evaluate,
    load_tolerances,
    parity_evidence_slug,
)
from mrf.parity.sas_runtime import round_half_even, sas_round
from mrf.schemas import ParityLevel, ParityRun

TOL = load_tolerances()


def frame(n: int = 200, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    pd_ = rng.uniform(0.02, 0.6, n)
    u = 487.1229 + 28.8539 * np.log((1 - pd_) / pd_)
    score = sas_round(u)
    return pd.DataFrame(
        {
            "ID": np.arange(1, n + 1),
            "SPLIT": np.where(np.arange(n) % 3 == 0, "OOT", "DEV"),
            "W_AGE": rng.choice([-0.1666, 0.0756, 0.1855], n),
            "W_LIMIT_BAL": rng.choice([-0.6945, 0.0985], n),
            "PD": pd_,
            "SCORE": score,
            "SCORE__UNROUNDED": u,
            "DECISION": np.where(score >= 520, "APPROVE", "DECLINE"),
        }
    )


def test_tolerances_are_read_from_parity_yaml_as_written():
    raw = (CONFIG_DIR / "parity.yaml").read_bytes()
    assert TOL.sha256 == hashlib.sha256(raw).hexdigest()
    assert (TOL.l0_atol, TOL.l1_rtol, TOL.l1_atol, TOL.l2_atol, TOL.l4_min_match_rate) == (
        0.0,
        1e-6,
        1e-6,
        1e-6,
        1.0,
    )
    assert TOL.run_levels[ParityRun.A] == (ParityLevel.L0, ParityLevel.L2, ParityLevel.L3, ParityLevel.L4)
    assert TOL.run_levels[ParityRun.B] == tuple(ParityLevel)
    assert set(TOL.detectors_implemented) == {"G1", "G4", "G5", "G7", "G9", "R1", "R2", "R3", "R4"}
    # the L3 tie window is now explicit in parity.yaml (D-036), with the spec 01 §6 values
    assert TOL.l3_tie_eps[ParityRun.A] == 1e-9 and TOL.l3_tie_eps[ParityRun.B] == 1e-6
    assert TOL.l3_max_tie_share == 0.001
    assert not any("not in parity.yaml" in n for n in TOL.notes)


def test_l1_negative_control_one_coefficient_off_by_1e_3_fails():
    """Spec 03 guardrail C12: adding 1e-3 to one coefficient must make parity fail."""
    legacy = {"Intercept": 1.3454, "W_AGE": 0.4490, "W_DLQ_CUR": 0.6040}
    rebuilt = dict(legacy, W_AGE=0.4490 + 1e-3)
    r = compare_l1(legacy, rebuilt, TOL, run=ParityRun.B)
    assert not r.passed and r.n_mismatch == 1 and r.max_abs_diff == pytest.approx(1e-3)


def test_l1_uses_atol_plus_rtol_times_legacy():
    legacy = {"Intercept": 2.0, "W_AGE": 0.5}
    allowed = 1e-6 + 1e-6 * 2.0
    assert compare_l1(legacy, {"Intercept": 2.0 + 0.9 * allowed, "W_AGE": 0.5}, TOL, run=ParityRun.B).passed
    assert not compare_l1(
        legacy, {"Intercept": 2.0 + 1.1 * allowed, "W_AGE": 0.5}, TOL, run=ParityRun.B
    ).passed


def test_l1_matches_terms_by_name_and_fails_on_missing_terms():
    legacy = {"Intercept": 1.0, "W_AGE": 0.5}
    r = compare_l1(legacy, {"(Intercept)": 1.0, "w_age": 0.5}, TOL, run=ParityRun.B)
    assert r.passed  # R's (Intercept) and case differences still match by name
    r = compare_l1(legacy, {"const": 1.0}, TOL, run=ParityRun.B)
    assert not r.passed and r.details["missing_in_rebuilt"] == ["W_AGE"]


def test_l0_requires_identical_woe_and_the_same_rows():
    leg = frame()
    reb = leg.copy()
    reb.loc[5, "W_AGE"] = reb.loc[5, "W_AGE"] + 1e-15
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    r = compare_l0(cmp, TOL)
    assert not r.passed and r.n_mismatch == 1 and r.details["mismatch_ids"] == ["6"]
    cmp = build_comparison(leg, leg.drop(index=[0, 1]), run=ParityRun.B)
    r = compare_l0(cmp, TOL)
    assert not r.passed and r.details["n_missing_in_rebuilt"] == 2


def test_rows_are_aligned_by_id_not_position():
    leg = frame()
    reb = leg.sample(frac=1.0, random_state=1).reset_index(drop=True)
    reb["ID"] = reb["ID"].astype(float)  # 7.0 must match 7
    results = evaluate(build_comparison(leg, reb, run=ParityRun.A), TOL)
    assert all(r.passed for r in results)


def test_l2_missing_values_match_only_missing_values():
    leg = frame()
    leg.loc[3, "PD"] = np.nan
    reb = leg.copy()
    assert compare_l2(build_comparison(leg, reb, run=ParityRun.B), TOL).passed
    reb.loc[3, "PD"] = 0.2
    r = compare_l2(build_comparison(leg, reb, run=ParityRun.B), TOL)
    assert not r.passed and r.details["n_nan_mismatch"] == 1
    reb = leg.copy()
    reb["PD"] = reb["PD"] + 2e-6
    r = compare_l2(build_comparison(leg, reb, run=ParityRun.B), TOL)
    assert not r.passed and r.max_abs_diff == pytest.approx(2e-6)


def _tie_frames(n: int, ties: list[float]) -> tuple[pd.DataFrame, pd.DataFrame]:
    leg = frame(n)
    leg.loc[: len(ties) - 1, "SCORE__UNROUNDED"] = ties
    leg["SCORE"] = sas_round(leg["SCORE__UNROUNDED"])
    reb = leg.copy()
    reb["SCORE"] = round_half_even(reb["SCORE__UNROUNDED"])
    return leg, reb


def test_l3_lists_rounding_ties_within_the_cap():
    leg, reb = _tie_frames(10_000, [518.5, 600.5, 540.5])
    r = compare_l3(build_comparison(leg, reb, run=ParityRun.B), TOL)
    assert r.passed and r.n_mismatch == 3 and r.details["n_ties_listed"] == 3
    assert r.details["tie_ids"] == ["1", "2", "3"] and r.details["tie_cap"] == 10


def test_l3_fails_when_ties_exceed_the_cap_or_a_difference_is_not_a_tie():
    leg, reb = _tie_frames(200, [518.5, 600.5, 540.5])
    assert not compare_l3(build_comparison(leg, reb, run=ParityRun.B), TOL).passed  # cap = 0 for N = 200
    leg = frame(10_000)
    reb = leg.copy()
    reb.loc[7, "SCORE"] += 1
    r = compare_l3(build_comparison(leg, reb, run=ParityRun.B), TOL)
    assert not r.passed and r.details["n_non_tie_mismatch"] == 1


def test_l4_lists_differences_and_decisions_reversed_counts_them():
    leg = frame()
    reb = leg.copy()
    flip = [10, 11, 12]
    reb.loc[flip, "DECISION"] = np.where(reb.loc[flip, "DECISION"] == "APPROVE", "DECLINE", "APPROVE")
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    r = compare_l4(cmp, TOL)
    assert not r.passed and r.n_mismatch == 3 and r.details["mismatch_ids"] == ["11", "12", "13"]
    rev = decisions_reversed(cmp)
    assert rev.n_reversed == 3 and rev.approve_to_decline + rev.decline_to_approve == 3
    assert sum(rev.by_split.values()) == 3
    plain = decisions_reversed(leg["DECISION"].tolist(), reb["DECISION"].tolist())
    assert plain.n_reversed == 3


def test_evidence_ids_follow_contract_c7():
    leg = frame()
    results = evaluate(build_comparison(leg, leg.copy(), run=ParityRun.A), TOL, run_id="0007")
    assert [r.evidence_id for r in results] == [f"E-0007-PAR-A-{lv}" for lv in ("L0", "L2", "L3", "L4")]
    assert parity_evidence_slug(ParityRun.B, ParityLevel.L1, iteration=2) == "B-IT2-L1"
