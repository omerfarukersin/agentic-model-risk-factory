"""End to end on the synthetic M1-shaped model: the planted G1 test, the fix, Run A and parity.json."""

from __future__ import annotations

import json

import pytest

from mrf.parity.detectors import HIGH_CONFIDENCE
from mrf.parity.engine import load_tolerances
from mrf.parity.runs import FixNotApproved, IterationCapExceeded, build_parity_json, run_b
from mrf.schemas import Gate, GateDecision, GateDecisionKind, ParityLevel, Role

L0, L1, L2, L3, L4 = (ParityLevel(f"L{i}") for i in range(5))


def by_level(outcome):
    return {r.level: r for r in outcome.results}


def test_literal_port_fails_l1_and_l2_with_the_g1_signature(outcome_b_literal):
    lv = by_level(outcome_b_literal)
    assert outcome_b_literal.status == "FAIL" and outcome_b_literal.variant == "literal"
    assert lv[L0].passed  # the DATA steps are ported correctly; only the estimation differs
    assert not lv[L1].passed and lv[L1].n_mismatch == lv[L1].n_compared == 13
    assert lv[L1].details["n_sign_flips"] == 13
    assert not lv[L2].passed and lv[L2].max_abs_diff > 0.1
    assert outcome_b_literal.port["event_value"] == 1.0


def test_g1_is_detected_with_high_confidence_and_nothing_else(outcome_b_literal):
    d = outcome_b_literal.diagnosis
    assert d is not None and not d.escalate and d.unexplained_levels == []
    assert [m.gotcha_id for m in d.matches] == ["G1"]
    g1 = d.primary
    assert g1.confidence >= HIGH_CONFIDENCE
    assert g1.signature["slopes_flipped"] == g1.signature["n_slopes"] == 12
    assert g1.signature["intercept_flipped"] is True
    assert g1.signature["max_abs_diff_vs_one_minus_legacy"] < 1e-6
    assert g1.signature["sas_log"]["text"].startswith("NOTE: PROC LOGISTIC is modeling the probability")
    assert d.checked == ["G4", "G1", "G5", "G7", "G9"]
    assert "Same model, opposite question." in g1.explanation


def test_failing_rebuild_would_reverse_decisions(outcome_b_literal):
    rev = outcome_b_literal.decisions_reversed
    assert rev.n_reversed > 0 and rev.n_reversed == by_level(outcome_b_literal)[L4].n_mismatch
    assert rev.approve_to_decline + rev.decline_to_approve == rev.n_reversed


def test_corrected_port_passes_every_level(outcome_b_corrected):
    lv = by_level(outcome_b_corrected)
    assert outcome_b_corrected.status == "PASS" and set(lv) == {L0, L1, L2, L3, L4}
    tol = load_tolerances()
    assert lv[L1].max_abs_diff <= tol.l1_atol and lv[L2].max_abs_diff <= tol.l2_atol
    assert lv[L0].max_abs_diff == 0.0 and lv[L3].n_mismatch == 0 and lv[L4].n_mismatch == 0
    assert outcome_b_corrected.port["event_value"] == 0.0
    assert outcome_b_corrected.approval["reviewer"] == "Fixture Reviewer (test replay)"
    assert outcome_b_corrected.decisions_reversed.n_reversed == 0


def test_run_a_on_frozen_coefficients_passes(outcome_a):
    lv = by_level(outcome_a)
    assert outcome_a.status == "PASS" and set(lv) == {L0, L2, L3, L4}
    assert outcome_a.port["mode"] == "frozen" and lv[L2].max_abs_diff <= 1e-12


def test_generated_code_ran_in_the_sandbox(outcome_b_literal):
    ex = outcome_b_literal.execution
    assert ex["isolation"] in ("seatbelt", "subprocess-fallback")
    if ex["isolation"] == "subprocess-fallback":
        assert any("NOT SANDBOXED" in n for n in ex["notes"])


def test_fixed_port_needs_a_gate_3_approval(synthetic_inputs):
    with pytest.raises(FixNotApproved):
        run_b(synthetic_inputs, variant="corrected", iteration=2)
    wrong_role = GateDecision(
        gate=Gate.G3, role=Role.IV, reviewer="Someone", decision=GateDecisionKind.APPROVE
    )
    with pytest.raises(FixNotApproved):
        run_b(synthetic_inputs, variant="corrected", approval=wrong_role, iteration=2)
    rejected = GateDecision(gate=Gate.G3, role=Role.MD, reviewer="Someone", decision=GateDecisionKind.REJECT)
    with pytest.raises(FixNotApproved):
        run_b(synthetic_inputs, source="print('x')", approval=rejected, iteration=2)


def test_iteration_cap_comes_from_parity_yaml(synthetic_inputs, fixture_approval):
    cap = load_tolerances().max_iterations
    with pytest.raises(IterationCapExceeded):
        run_b(synthetic_inputs, variant="corrected", approval=fixture_approval, iteration=cap + 1)


def test_parity_json_records_both_runs_iterations_and_evidence(
    synthetic_inputs, outcome_a, outcome_b_literal, outcome_b_corrected
):
    pj = build_parity_json(
        synthetic_inputs, [outcome_a, outcome_b_literal, outcome_b_corrected], run_id="T0042"
    )
    json.dumps(pj, allow_nan=False)  # strict JSON
    assert pj["status"] == {"overall": "PASS", "A": "PASS", "B": "PASS"}
    assert pj["kpis"] == {"run_b_first_pass": "FAIL", "run_b_iterations": 2}
    b = pj["runs"]["B"]
    assert [it["variant"] for it in b["iterations"]] == ["literal", "corrected"]
    assert b["iterations"][0]["diagnosis"]["matches"][0]["gotcha_id"] == "G1"
    assert b["iterations"][1]["approval"]["gate"] == "G3"
    assert [lv["evidence_id"] for lv in b["levels"]] == [f"E-T0042-PAR-B-L{i}" for i in range(5)]
    assert b["iterations"][0]["levels"][1]["evidence_id"] == "E-T0042-PAR-B-IT1-L1"
    ev = {e["slug"]: e for e in pj["evidence"]}
    assert ev["B-IT1-REVERSED"]["value"] == outcome_b_literal.decisions_reversed.n_reversed
    assert ev["B-IT1-DIAGNOSIS"]["value"] == "G1" and ev["B-STATUS"]["value"] == "PASS"
    assert pj["metrics"]["parity.decision_agreement"] == 1.0
    assert pj["tolerances"]["L1"] == {"rtol": 1e-6, "atol": 1e-6}
    assert pj["baseline"]["integrity"]["status"] == "verified"
