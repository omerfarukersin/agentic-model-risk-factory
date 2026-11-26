"""The report's coverage caps (review D-057, R-01 and R-08; D-058)."""

from mrf.evidence import coverage
from mrf.stages.report import coverage_caps

DRIFT = [{"id": "DRIFT-03", "category": "adjustment", "evidence_ids": ["E-1-CODE-CONST-PMA_F"]}]
F13 = {"id": "F-13", "source": "drift", "drift_id": "DRIFT-03", "status": "confirmed", "evidence_ids": []}


def test_a_finding_rejected_at_g4_lifts_the_pma_cap_in_the_report():
    """R-01: the report dropped rejected findings before computing the caps, so a rejection never lifted one."""
    assert "SS-5.1" in coverage_caps({"drift": DRIFT, "findings": [F13], "approvals": []})
    rejected = {**F13, "status": "rejected"}
    assert "SS-5.1" not in coverage_caps({"drift": DRIFT, "findings": [rejected], "approvals": []})


def test_an_item_capped_twice_keeps_both_reasons(monkeypatch):
    """R-08: merging the drift caps with the scripted sign-off caps kept one reason and dropped the other."""
    monkeypatch.setitem(coverage.DRIFT_CAPS, "adjustment", ("SS-2.4",))
    caps = coverage_caps({"drift": DRIFT, "findings": [F13], "approvals": [{"scripted": True}]})
    assert "DRIFT-03 (adjustment)" in caps["SS-2.4"] and "sign-offs scripted" in caps["SS-2.4"]
    assert coverage_caps({"drift": [], "findings": [], "approvals": []}) == {}
