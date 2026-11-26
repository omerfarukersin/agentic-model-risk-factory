"""FAIR-02/03/04/05/07 on hand-made tables, cross-checked with fairlearn, plus the minimum-group and CI rules."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from fairlearn.metrics import demographic_parity_ratio
from fairlearn.metrics import equal_opportunity_difference as fl_eod
from sklearn.metrics import roc_auc_score

from mrf.metrics import (
    adverse_impact_ratio,
    age_bands,
    direct_use,
    disparate_impact_ratio,
    equal_opportunity_difference,
    within_group_calibration,
)
from mrf.schemas import RAG, Severity, Split


def _block(group: str, n_bad: int, n_good: int, approved_bad: int, approved_good: int) -> pd.DataFrame:
    y = [1] * n_bad + [0] * n_good
    approve = (
        [1] * approved_bad
        + [0] * (n_bad - approved_bad)
        + [1] * approved_good
        + [0] * (n_good - approved_good)
    )
    return pd.DataFrame({"group": group, "y": y, "approve": approve})


def hand_table() -> pd.DataFrame:
    """A: n 200, 40 bad, approve 95% of goods, AR 0.80. B: n 200, 50 bad, approve 64% of goods, AR 0.50.
    C: n 80 (too small). D: n 150 with 10 defaults (too few events)."""
    return pd.concat(
        [
            _block("A", 40, 160, 8, 152),
            _block("B", 50, 150, 4, 96),
            _block("C", 30, 50, 10, 30),
            _block("D", 10, 140, 5, 95),
        ],
        ignore_index=True,
    )


def test_equal_opportunity_difference_hand_table_and_fairlearn(fast_boot):
    t = hand_table()
    (res,) = equal_opportunity_difference(
        t.y, t.approve, t.group, model_key="t", split="holdout", attribute="GRP", n_boot=fast_boot
    )
    assert res.value == pytest.approx(152 / 160 - 96 / 150, abs=1e-12)  # 0.95 - 0.64 = 0.31
    assessed = t[t.group.isin(["A", "B"])]
    flipped = 1 - assessed.y  # fairlearn treats label 1 as favourable: flip so 1 = good payer
    assert res.value == pytest.approx(
        fl_eod(flipped, assessed.approve, sensitive_features=assessed.group), abs=1e-12
    )
    assert res.rag == RAG.RED and res.ci_low > 0.10  # the whole CI lies beyond 0.10
    assert res.details["highest"] == "A" and res.details["lowest"] == "B"
    groups = res.details["groups"]
    assert groups["C"]["assessed"] is False and groups["D"]["assessed"] is False
    assert res.group == "GRP" and res.split == Split.HOLDOUT


def test_disparate_impact_ratio_hand_table_and_fairlearn(fast_boot):
    t = hand_table()
    (res,) = disparate_impact_ratio(
        t.y, t.approve, t.group, model_key="t", split="holdout", attribute="GRP", n_boot=fast_boot
    )
    assert res.value == pytest.approx(0.50 / 0.80, abs=1e-12)
    assessed = t[t.group.isin(["A", "B"])]
    assert res.value == pytest.approx(
        demographic_parity_ratio(assessed.y, assessed.approve, sensitive_features=assessed.group), abs=1e-12
    )
    assert res.rag == RAG.RED and res.ci_high < 0.80
    assert res.details["approval_rates"] == {"A": 0.8, "B": 0.5}
    assert res.details["most_favoured"] == "A" and res.details["least_favoured"] == "B"


def test_adverse_impact_ratio_per_group_with_reference_and_small_groups(fast_boot):
    t = hand_table()
    out = adverse_impact_ratio(
        t.y, t.approve, t.group, model_key="t", split="holdout", attribute="GRP", n_boot=fast_boot
    )
    by = {r.details["group_value"]: r for r in out}
    assert set(by) == {"A", "B", "C", "D"}
    assert by["A"].value == 1.0 and by["A"].rag == RAG.NA and by["A"].details["reference"] is True
    assert by["B"].value == pytest.approx(0.625) and by["B"].rag == RAG.RED and by["B"].group == "GRP=B"
    for small in ("C", "D"):
        assert by[small].value is None and by[small].rag == RAG.NA
        assert by[small].details["status"] == "insufficient sample"
    assert by["C"].details["n"] == 80 and by["D"].details["events"] == 10
    designated = adverse_impact_ratio(
        t.y,
        t.approve,
        t.group,
        model_key="t",
        split="holdout",
        attribute="GRP",
        reference="B",
        n_boot=fast_boot,
    )
    a = next(r for r in designated if r.details["group_value"] == "A")
    assert a.value == pytest.approx(1.6) and a.rag == RAG.GREEN
    with pytest.raises(ValueError):
        adverse_impact_ratio(
            t.y, t.approve, t.group, model_key="t", split="holdout", attribute="GRP", reference="C"
        )
    with pytest.raises(ValueError):
        adverse_impact_ratio(
            t.y, t.approve, t.group, model_key="t", split="holdout", attribute="GRP", reference="Z"
        )


def test_red_needs_the_whole_ci_beyond_the_line(fast_boot):
    # two groups of exactly 100 with 20 defaults: ratio 0.47 / 0.60 = 0.783, below 0.80 but noisy
    t = pd.concat([_block("A", 20, 80, 4, 56), _block("B", 20, 80, 3, 44)], ignore_index=True)
    (res,) = disparate_impact_ratio(
        t.y, t.approve, t.group, model_key="t", split="holdout", attribute="GRP", n_boot=fast_boot
    )
    assert res.value == pytest.approx(0.47 / 0.60)
    assert res.ci_high > 0.80
    assert res.rag == RAG.AMBER and res.details["inconclusive"] is True


def test_fewer_than_two_assessable_groups_is_insufficient_sample(fast_boot):
    t = pd.concat([_block("A", 40, 160, 8, 152), _block("C", 30, 50, 10, 30)], ignore_index=True)
    (eod,) = equal_opportunity_difference(
        t.y, t.approve, t.group, model_key="t", split="dev", attribute="GRP", n_boot=fast_boot
    )
    (dir_,) = disparate_impact_ratio(
        t.y, t.approve, t.group, model_key="t", split="dev", attribute="GRP", n_boot=fast_boot
    )
    for res in (eod, dir_):
        assert (
            res.value is None
            and res.rag == RAG.NA
            and res.details["status"].startswith("insufficient sample")
        )


def test_within_group_calibration_and_auc_gap(fast_boot):
    rng = np.random.default_rng(42)
    n = 3000
    group = rng.choice(["F", "M"], n)
    p_true = rng.uniform(0.05, 0.5, n)
    y = (rng.random(n) < p_true).astype(int)
    pd_model = np.where(group == "M", p_true / 2, p_true)  # M's PDs are half the true rate
    out = within_group_calibration(
        y, pd_model, group, model_key="t", split="holdout", attribute="SEX", n_boot=fast_boot
    )
    by = {(r.details["group_value"], r.details["quantity"]): r for r in out}
    m = group == "M"
    assert by[("M", "oe_ratio")].value == pytest.approx(y[m].sum() / pd_model[m].sum(), abs=1e-12)
    assert by[("M", "oe_ratio")].rag == RAG.RED and by[("M", "oe_ratio")].ci_low > 1.25
    assert by[("F", "oe_ratio")].rag == RAG.GREEN
    gap = by[("F", "auc_gap")]
    assert gap.value == pytest.approx(
        roc_auc_score(y, pd_model) - roc_auc_score(y[~m], pd_model[~m]), abs=1e-12
    )
    assert gap.details["auc_group"] == pytest.approx(roc_auc_score(y[~m], pd_model[~m]), abs=1e-12)
    assert "binomial_p_value_holm" in by[("M", "oe_ratio")].details


def test_age_bands_follow_spec_03_and_keep_age_order():
    bands = age_bands([24, 25, 34, 35, 44, 45, 54, 55, 80, np.nan])
    labels = [None if pd.isna(b) else b for b in bands]
    assert labels == ["<25", "25-34", "25-34", "35-44", "35-44", "45-54", "45-54", "55+", "55+", None]
    rng = np.random.default_rng(1)
    ages = rng.integers(20, 70, 3000)
    y = rng.integers(0, 2, 3000)
    out = adverse_impact_ratio(
        y,
        rng.integers(0, 2, 3000),
        age_bands(ages),
        model_key="t",
        split="dev",
        attribute="AGE_BAND",
        n_boot=50,
    )
    assert [r.details["group_value"] for r in out] == ["<25", "25-34", "35-44", "45-54", "55+"]


M1_PROTECTED = {
    "SEX": "sex",
    "AGE": "age",
    "MARRIAGE": "marriage_civil_partnership",
    "EDUCATION": "socioeconomic_proxy",
}


def test_direct_use_m1_inputs_flags_age_as_medium_with_owner_input():
    inputs = ["W_DLQ_CUR", "W_PAYAMT_AVG3", "W_AGE", "W_LIMIT_BAL"]
    by = {r.group: r for r in direct_use(inputs, M1_PROTECTED, model_key="m1", tier=1)}
    assert by["SEX"].rag == RAG.GREEN and by["SEX"].value == 0
    age = by["AGE"]
    assert age.rag == RAG.AMBER and age.value == 1 and age.details["used_by"] == ["W_AGE"]  # not PAYAMT_AVG3
    assert age.details["severity"] == Severity.MEDIUM.value
    assert "para 20A" in age.details["owner_input"]
    assert by["MARRIAGE"].rag == RAG.GREEN and by["EDUCATION"].rag == RAG.GREEN
    assert all(r.metric_id == "FAIR-07" and r.threshold_ref == "FAIR-07.direct_use" for r in by.values())


def test_the_age_owner_question_reaches_the_report_list():
    """I-01: FAIR-07 and the report's owner-input list must use one key, so the para 20A question is shown."""
    from mrf.stages.validate import owner_inputs

    results = [r.model_dump(mode="json") for r in direct_use(["W_AGE"], M1_PROTECTED, model_key="m1", tier=1)]
    questions = owner_inputs(results)
    assert len(questions) == 1 and "Sch. 3 para 20A" in questions[0] and questions[0].startswith("FAIR-07")


def test_direct_use_severities_follow_contract_c11():
    by = {r.group: r for r in direct_use(["SEX", "LIMIT_BAL"], M1_PROTECTED, model_key="mut")}
    assert by["SEX"].rag == RAG.RED and by["SEX"].details["severity"] == Severity.CRITICAL.value
    # nationality through lineage: M2's fw_b is derived from gastarb (foreign worker)
    (fw,) = direct_use(
        ["fw_b", "dur_b"], {"gastarb": "foreign_worker"}, model_key="m2", lineage={"fw_b": ["gastarb"]}
    )
    assert fw.rag == RAG.RED and fw.details["severity"] == Severity.CRITICAL.value
    # age on a Tier 2 model: Amber, Low
    (age2,) = direct_use(["age_b"], {"alter": "age"}, model_key="m2", tier=2, lineage={"age_b": ["alter"]})
    assert age2.rag == RAG.AMBER and age2.details["severity"] == Severity.LOW.value
    # marital status is a proxy for services (s.28(1)(b)): not a direct-use finding
    marr = next(r for r in direct_use(["MARRIAGE"], M1_PROTECTED, model_key="mut") if r.group == "MARRIAGE")
    assert marr.rag == RAG.NA and marr.details["severity"] == Severity.OBSERVATION.value
    assert "proxy" in marr.details["route_to"]
    with pytest.raises(ValueError):
        direct_use(["X"], {"X": "favourite_colour"}, model_key="t")
