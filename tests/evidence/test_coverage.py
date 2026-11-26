from __future__ import annotations

import csv
import json

import pytest
import yaml
from pydantic import ValidationError

from mrf.evidence.coverage import (
    DOCUMENTATION_ITEMS,
    MAPPING_PATH,
    Assessable,
    CoverageMapping,
    CoverageOverride,
    compute_coverage,
    documentation_completeness,
    load_mapping,
    summarise,
)
from mrf.schemas import CoverageLabel, EvidenceType

L = CoverageLabel


def test_static_mapping_has_45_items_16_documentation_and_about_10_validation():
    mapping = load_mapping()
    assert len(mapping.items) == 45 and len(set(mapping.ids)) == 45
    docs = [i.id for i in mapping.items if i.assessable == Assessable.DOCUMENTATION]
    val = [i.id for i in mapping.items if i.assessable == Assessable.VALIDATION]
    oos = [i for i in mapping.items if i.assessable == Assessable.OUT_OF_SCOPE]
    assert sorted(docs) == sorted(DOCUMENTATION_ITEMS)
    assert 8 <= len(val) <= 12  # "about 10" (C6)
    assert all(i.reason for i in oos)
    assert all(i.clause and i.requirement and i.evidence_types for i in mapping.items)
    assert "complian" not in mapping.wording.lower()
    # spot checks against spec 01 §1
    assert mapping.item("SS-3.5a").clause == "3.5(a)"
    assert mapping.item("SS-1.3d").assessable == Assessable.OUT_OF_SCOPE
    assert mapping.item("SS-3.3c").evidence_types == [EvidenceType.PAR]


def test_mapping_validation_rejects_a_broken_file(tmp_path):
    raw = yaml.safe_load(MAPPING_PATH.read_text())
    short = {**raw, "items": raw["items"][:-1]}
    with pytest.raises(ValidationError, match="45 items"):
        CoverageMapping.model_validate(short)
    bad = json.loads(json.dumps(raw))
    bad["items"][0]["assessable"] = "documentation"  # SS-1.1 is not one of the 16
    with pytest.raises(ValidationError, match="16 of spec 01"):
        CoverageMapping.model_validate(bad)
    noreason = json.loads(json.dumps(raw))
    noreason["items"][0]["reason"] = ""
    with pytest.raises(ValidationError, match="needs a reason"):
        CoverageMapping.model_validate(noreason)


def test_coverage_percent_always_comes_with_its_denominator(make_ev):
    evidence = [
        make_ev(EvidenceType.DOC, "M1-PURPOSE", "Purpose"),
        make_ev(EvidenceType.CODE, "m1.sas#L1-L20", "Model code"),
        make_ev(EvidenceType.DATA, "M1-PROFILE", "Data profile"),
        make_ev(EvidenceType.MET, "GINI-HOLDOUT", "Gini holdout", value=0.488),
        make_ev(EvidenceType.PAR, "B-L1", "Parity L1 run B", value=True),
        make_ev(EvidenceType.APPROVAL, "G4", "G4 sign-off"),
    ]
    links = {
        "SS-1.2c1": ["DOC-M1-PURPOSE"],
        "SS-3.1": ["DOC-M1-PURPOSE", "CODE-m1.sas#L1-L20"],
        "SS-3.2a": ["DATA-M1-PROFILE"],
        "SS-2.2": ["E-0007-APPROVAL-G4"],  # full IDs work too
        "SS-4.1": ["APPROVAL-G4"],
    }
    report = compute_coverage(
        evidence, links, not_applicable={"SS-5.1": "no post-model adjustment in this model"}
    )
    evidenced = {r.id for r in report.rows if r.label == L.EVIDENCED}
    assert evidenced == {
        # explicit links
        "SS-1.2c1",
        "SS-3.1",
        "SS-3.2a",
        "SS-2.2",
        "SS-4.1",
        # auto-linked by the YAML patterns
        "SS-1.2c4",  # APPROVAL-* (named validator sign-off)
        "SS-2.4",  # APPROVAL-*
        "SS-3.5a",  # PAR-*L1* (Run B replication)
        "SS-3.3b1",  # MET-*-HOLDOUT
        "SS-3.3c",  # PAR-*
        "SS-4.2a5",  # MET-*
        "SS-4.3",  # PAR-*
    }
    assert report.numerator == 12
    assert report.denominator == 45 - 1 - 19 == 25
    assert report.percent == pytest.approx(12 / 25)
    assert report.display == (
        "12 of 25 assessed items Evidenced (48%); denominator 25 = 45 items − 1 N/A − 19 Out of factory scope"
    )
    assert compute_coverage(evidence, links, auto_link=False).numerator == 5
    assert report.documentation.denominator == 15 and report.validation.denominator == 10
    assert (
        report.row("SS-5.1").label == L.NOT_APPLICABLE
        and "no post-model adjustment" in report.row("SS-5.1").note
    )
    assert report.row("SS-1.3d").label == L.OUT_OF_SCOPE
    assert report.row("SS-3.1").evidence_ids == ["E-0007-CODE-m1.sas#L1-L20", "E-0007-DOC-M1-PURPOSE"]


def test_summarise_is_the_c6_formula():
    s = summarise([L.EVIDENCED, L.EVIDENCED, L.PARTIAL, L.GAP, L.NOT_APPLICABLE, L.OUT_OF_SCOPE])
    assert (s.numerator, s.denominator, s.total) == (2, 4, 6)
    assert s.percent == 0.5
    assert summarise([L.OUT_OF_SCOPE]).percent is None  # no assessed items: never divide by zero


def test_gap_partial_and_evidenced_rules(make_ev):
    evidence = [
        make_ev(EvidenceType.TEST, "BARRIER-CANARY", "Barrier canary test"),
        make_ev(EvidenceType.MET, "SENS02-MONOTONE", "Monotonicity", value=True),
        make_ev(EvidenceType.DOC, "M1-LIMITS", "Limitations"),
        make_ev(EvidenceType.MET, "IV-W_AGE", "IV of W_AGE", value=0.019),
    ]
    links = {"SS-1.2c2": ["DOC-M1-LIMITS"], "SS-3.3b2": ["MET-SENS02-MONOTONE"], "SS-3.6": ["MET-IV-W_AGE"]}
    report = compute_coverage(evidence, links, owner_input_open=["SS-1.2c2"], auto_link=False)
    assert report.row("SS-1.2c4").label == L.GAP and report.row("SS-1.2c4").note.startswith(
        "no evidence of type"
    )
    assert report.row("SS-1.2c2").label == L.PARTIAL and "open OWNER INPUT" in report.row("SS-1.2c2").note
    assert report.row("SS-3.3b2").label == L.PARTIAL and "SENS-02" in report.row("SS-3.3b2").note  # capped
    assert report.row("SS-3.6").label == L.GAP  # MET is not a satisfying type for implementation testing
    assert "other types: MET-IV-W_AGE" in report.row("SS-3.6").note
    # SS-2.2 needs a named sign-off: a barrier test alone is Partial
    with_test = compute_coverage(evidence, {"SS-2.2": ["TEST-BARRIER-CANARY"]}, auto_link=False)
    assert with_test.row("SS-2.2").label == L.PARTIAL and "APPROVAL" in with_test.row("SS-2.2").note


def test_invalid_links_are_reported_not_counted(make_ev):
    report = compute_coverage(
        [make_ev(EvidenceType.DOC, "X", "x")], {"SS-3.4": ["CODE-NOPE"]}, auto_link=False
    )
    row = report.row("SS-3.4")
    assert row.label == L.GAP and row.invalid_links == ["CODE-NOPE"] and "CODE-NOPE" in row.note
    with pytest.raises(KeyError):
        compute_coverage([], {"SS-9.9": ["DOC-X"]})


def test_reviewer_overrides_are_bounded(make_ev):
    evidence = [make_ev(EvidenceType.DOC, "M1-PURPOSE", "Purpose")]
    links = {"SS-1.2c1": ["DOC-M1-PURPOSE"]}
    down = compute_coverage(
        evidence,
        links,
        overrides={"SS-1.2c1": CoverageOverride(label=L.PARTIAL, note="actual use not confirmed")},
    )
    assert down.row("SS-1.2c1").label == L.PARTIAL and down.row("SS-1.2c1").note.startswith(
        "reviewer: actual use"
    )
    na = compute_coverage(
        evidence, overrides={"SS-3.3c": CoverageOverride(label=L.NOT_APPLICABLE, note="no rebuild")}
    )
    assert na.row("SS-3.3c").label == L.NOT_APPLICABLE and na.denominator == 25
    with pytest.raises(ValueError, match="without evidence"):
        compute_coverage(evidence, overrides={"SS-3.4": CoverageOverride(label=L.EVIDENCED, note="trust me")})
    with pytest.raises(ValueError, match="out of factory scope"):
        compute_coverage(evidence, overrides={"SS-2.5": CoverageOverride(label=L.GAP, note="x")})
    with pytest.raises(ValueError, match="versioned mapping"):
        compute_coverage(evidence, overrides={"SS-3.4": CoverageOverride(label=L.OUT_OF_SCOPE, note="x")})
    with pytest.raises(ValueError, match="written reason"):
        compute_coverage(evidence, not_applicable={"SS-3.4": "  "})


def test_exports_show_the_denominator_and_never_claim_compliance(tmp_path, make_ev):
    report = compute_coverage([make_ev(EvidenceType.PAR, "B-L4", "Parity L4", value=True)])
    md = report.to_markdown()
    assert md.splitlines()[0].startswith("Coverage supports SS1/23 evidence: ")
    assert "denominator" in md.splitlines()[0]
    assert "complian" not in md.lower()
    assert md.count("\n| SS-") == 45
    assert report.to_markdown(include_out_of_scope=False).count("\n| SS-") == 26

    rows = list(csv.DictReader(open(report.to_csv(tmp_path / "coverage.csv"))))
    assert len(rows) == 45 and rows[0]["id"] == "SS-1.1" and rows[0]["coverage"] == "Out of factory scope"
    data = json.loads(report.to_json(tmp_path / "coverage.json").read_text())
    assert data["overall"]["denominator"] == 26 and "denominator 26" in data["display"]
    assert data["documentation"]["denominator"] == 16


def test_documentation_completeness_is_out_of_16(make_ev):
    report = compute_coverage(
        [make_ev(EvidenceType.DOC, "M1-PURPOSE", "Purpose")],
        {"SS-1.2c1": ["DOC-M1-PURPOSE"]},
        auto_link=False,
    )
    comp = documentation_completeness(report)
    assert (comp.numerator, comp.denominator) == (1, 16)


def test_coverage_is_per_run(make_ev):
    with pytest.raises(ValueError, match="per run"):
        compute_coverage(
            [make_ev(EvidenceType.DOC, "A", "a"), make_ev(EvidenceType.DOC, "B", "b", run="0008")]
        )


def test_open_owner_items_come_from_placeholders_and_code_raised_questions_only():
    """I-35: an open owner question keeps its documentation item Partial; LLM-written questions never count."""
    from mrf.evidence.coverage import open_owner_items

    inventory = {
        "purpose": "OWNER INPUT REQUIRED: purpose (the draft failed the evidence check)",
        "intended_use": "Credit-line management for existing accounts",
        "model_type": "Logistic regression scorecard (WoE)",
        "owner": None,
        "owner_input_required": ["Please confirm the age input"],  # LLM-written: ignored
    }
    metrics = [
        {
            "metric_id": "FAIR-07",
            "group": "W_AGE",
            "details": {"owner_input_required": "Supply the para 20A evidence"},
        },
        {"metric_id": "FAIR-07", "group": "W_SEX", "details": {"severity": "Critical"}},
        {"metric_id": "DISC-01", "details": {}},
    ]
    assert open_owner_items(inventory, metrics) == {
        "SS-1.2c1",
        "SS-2.4",
        "SS-3.2b",
    }  # purpose: inventory clause only
    with_list = {
        **inventory,
        "limitations": ["OWNER INPUT REQUIRED: limitations (the draft failed the evidence check)"],
    }
    assert "SS-1.2c2" in open_owner_items(
        with_list, []
    )  # a placeholder in a list field counts (review A1-04)
    complete = {**inventory, "purpose": "Rank accounts by risk", "owner": "J. Murphy"}
    assert open_owner_items(complete, metrics[1:]) == set()
    assert open_owner_items(
        complete, [{"metric_id": "FAIR-07", "details": {"owner_input": "Classify famges"}}]
    ) == {"SS-3.2b"}


def test_caps_turn_evidenced_items_partial_with_their_reason(m1_evidence):
    """Review A1-05: with scripted sign-offs, the items that rest on them are capped at Partial, with the reason."""
    capped = compute_coverage(m1_evidence, caps={"SS-1.2c1": "sign-offs scripted"}, auto_link=True)
    row = next(r for r in capped.rows if r.id == "SS-1.2c1")
    plain = next(r for r in compute_coverage(m1_evidence, auto_link=True).rows if r.id == "SS-1.2c1")
    if plain.label.value == "Evidenced":
        assert row.label.value == "Partial" and "sign-offs scripted" in row.note
    else:
        assert row.label == plain.label  # a cap never raises a label


def test_an_undocumented_adjustment_caps_pma_governance_at_partial(m1_evidence):
    """I-94 (D-057) and review R-03, R-04 (D-058): an open adjustment drift item holds SS-5.1 (PMAs) and SS-3.4
    (expert-judgement adjustments) at Partial, an override holds SS-3.4, and a cut-off holds neither. A drift item's
    own finding, matched by its drift ID, lifts the cap only when the independent validator rejected it."""
    from mrf.evidence.coverage import drift_caps

    pma = {"id": "DRIFT-03", "category": "adjustment", "evidence_ids": ["E-0007-CODE-CONST-PMA_F"]}
    ovr = {"id": "DRIFT-04", "category": "override", "evidence_ids": ["E-0007-CODE-OVR-1"]}
    cut = {"id": "DRIFT-02", "category": "cutoff", "evidence_ids": ["E-0007-CODE-CONST-CUTOFF"]}
    caps = drift_caps([pma, ovr, cut], [])
    assert set(caps) == {"SS-3.4", "SS-5.1"}
    assert "DRIFT-03 (adjustment)" in caps["SS-3.4"] and "DRIFT-04 (override)" in caps["SS-3.4"]
    assert "DRIFT-02" not in caps["SS-3.4"] and drift_caps([cut], []) == {}

    def finding(drift_id: str, status: str) -> dict:
        return {
            "source": "drift",
            "drift_id": drift_id,
            "status": status,
            "evidence_ids": ["E-0007-CODE-CONST-PMA_F"],
        }

    assert set(drift_caps([pma], [finding("DRIFT-03", "confirmed")])) == {"SS-3.4", "SS-5.1"}
    assert drift_caps([pma], [finding("DRIFT-03", "rejected")]) == {}
    # a rejected duplicate with the same evidence never lifts the cap of a confirmed item (R-04)
    twin = {**pma, "id": "DRIFT-06"}
    held = drift_caps([pma, twin], [finding("DRIFT-03", "confirmed"), finding("DRIFT-06", "rejected")])
    assert "DRIFT-03 (adjustment)" in held["SS-5.1"] and "DRIFT-06" not in held["SS-5.1"]
    row = next(r for r in compute_coverage(m1_evidence, caps=caps).rows if r.id == "SS-5.1")
    assert row.label != CoverageLabel.EVIDENCED
