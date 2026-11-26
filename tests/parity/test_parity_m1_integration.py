"""Integration: the real M1 legacy program against its frozen baseline (skips until the files exist).

The baseline of record may be the R twin until the SAS ODA run (D-022). Assertions are structural,
not hard-coded figures, so a re-freeze does not break them.
"""

from __future__ import annotations

import pytest
import yaml

from mrf.config import ROOT
from mrf.parity.detectors import HIGH_CONFIDENCE
from mrf.parity.engine import load_tolerances
from mrf.parity.runs import build_parity_json, load_inputs, run_a, run_b
from mrf.schemas import Gate, GateDecision, GateDecisionKind, ParityLevel, Role

M1 = ROOT / "legacy_models" / "m1_cc_pd_sas"
NEEDED = [
    M1 / "model.yaml",
    M1 / "code" / "m1_pd_scorecard.sas",
    M1 / "code" / "m1_woe_bins.sas",
    M1 / "baseline" / "coefficients.csv",
    M1 / "baseline" / "scored.csv",
]


def _data_path():
    if not (M1 / "model.yaml").exists():
        return None
    ingest = yaml.safe_load((M1 / "model.yaml").read_text())["ingest"]
    entry = next((d for d in ingest["data"] if d.get("role") == "model_input"), ingest["data"][0])
    return ROOT / entry["path"]


DATA = _data_path()
pytestmark = pytest.mark.skipif(
    not all(p.exists() for p in NEEDED) or DATA is None or not DATA.exists(),
    reason="real M1 legacy code, baseline or prepared data not present yet",
)


@pytest.fixture(scope="module")
def m1():
    inputs = load_inputs(M1, require_checksums=(M1 / "baseline" / "SHA256SUMS").exists())
    approval = GateDecision(gate=Gate.G3, role=Role.MD, reviewer="Fixture Reviewer (test replay)",
                            decision=GateDecisionKind.APPROVE)  # fmt: skip
    a = run_a(inputs, run_id="IT-M1")
    b1 = run_b(inputs, run_id="IT-M1", iteration=1)
    b2 = run_b(inputs, run_id="IT-M1", iteration=2, variant="corrected", approval=approval)
    return inputs, a, b1, b2


def test_m1_baseline_is_intact_and_bins_match_the_code(m1):
    inputs, *_ = m1
    if (M1 / "baseline" / "SHA256SUMS").exists():
        assert inputs.baseline.integrity["status"] == "verified"
    if inputs.baseline.bins:
        code = [(b.variable, b.edges, b.woes, b.operator) for b in inputs.program.bins]
        assert [(b.variable, b.edges, b.woes, b.operator) for b in inputs.baseline.bins] == code


def test_m1_run_a_frozen_coefficients_passes(m1):
    _, a, _, _ = m1
    assert a.status == "PASS", [(r.level, r.n_mismatch, r.max_abs_diff) for r in a.results]


def test_m1_literal_port_fails_with_g1_only(m1):
    _, _, b1, _ = m1
    lv = {r.level: r for r in b1.results}
    assert b1.status == "FAIL" and lv[ParityLevel.L0].passed
    assert not lv[ParityLevel.L1].passed and not lv[ParityLevel.L2].passed
    assert [m.gotcha_id for m in b1.diagnosis.matches] == ["G1"] and not b1.diagnosis.escalate
    assert b1.diagnosis.primary.confidence >= HIGH_CONFIDENCE
    assert b1.decisions_reversed.n_reversed == lv[ParityLevel.L4].n_mismatch > 0


def test_m1_corrected_port_passes_l0_to_l4(m1):
    inputs, a, b1, b2 = m1
    tol = load_tolerances()
    lv = {r.level: r for r in b2.results}
    assert b2.status == "PASS", [(r.level, r.n_mismatch, r.max_abs_diff) for r in b2.results]
    assert lv[ParityLevel.L1].max_abs_diff <= tol.l1_atol and lv[ParityLevel.L2].max_abs_diff <= tol.l2_atol
    pj = build_parity_json(inputs, [a, b1, b2], run_id="IT-M1")
    assert pj["status"]["overall"] == "PASS" and pj["kpis"]["run_b_first_pass"] == "FAIL"
