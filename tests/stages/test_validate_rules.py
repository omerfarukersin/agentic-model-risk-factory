from types import SimpleNamespace

from mrf.schemas import RAG, MetricResult, Split
from mrf.stages.validate import _severity, draft_findings, recommendation_for


def _m(mid, name, rag, split=Split.HOLDOUT, group=None, **details):
    return MetricResult(
        metric_id=mid,
        name=name,
        model_key="m1",
        split=split,
        group=group,
        value=0.5,
        rag=rag,
        evidence_id=f"E-T-MET-{mid}-{group or 'ALL'}",
        details=details,
    )


CTX = SimpleNamespace(model_key="m1")


def test_in_sample_calibration_raises_no_finding():
    assert _severity(_m("CAL-04", "Jeffreys test: grade G6", RAG.RED, split=Split.DEV)) is None
    assert _severity(_m("CAL-04", "Jeffreys test: grade G6", RAG.RED, split=Split.HOLDOUT)).value == "High"


def test_summary_rows_raise_no_finding():
    assert _severity(_m("CAL-04", "Jeffreys test: section summary", RAG.AMBER, quantity="red_grades")) is None


def test_one_finding_per_metric_with_worst_severity():
    metrics = [
        _m("FAIR-04", "AIR: <25", RAG.RED, split=None, group="<25"),
        _m("FAIR-04", "AIR: 65+", RAG.AMBER, split=None, group="65+"),
        _m("STAB-02", "CSI: W_UTIL", RAG.AMBER, split=Split.OOT, group="W_UTIL"),
        _m("STAB-02", "CSI: W_PAYR", RAG.AMBER, split=Split.OOT, group="W_PAYR"),
        _m("DISC-01", "Gini", RAG.GREEN),
    ]
    out = draft_findings(CTX, metrics, drift=[])
    assert [(f["metric_id"], f["severity"]) for f in out] == [("FAIR-04", "High"), ("STAB-02", "Medium")]
    assert len(out[0]["evidence_ids"]) == 2 and "AIR: 65+" in out[0]["note"]


def test_explicit_severity_in_details_wins():
    m = _m("FAIR-07", "Direct use: W_AGE", RAG.AMBER, split=None, severity="Medium")
    assert _severity(m).value == "Medium"


def test_input_lineage_follows_assignments_to_raw_columns():
    from mrf.stages.validate import input_lineage

    code = (
        "app$fw_b   <- factor(app$gastarb)   # foreign worker\n"
        "app$age_b  <- cut(app$alter, c(0, 25, 35, 99))\n"
        'df["w_x"] = woe(df["x_b"])\n'
        "W_AGE = -0.37 * (AGE < 25);\n"
    )
    lin = input_lineage(code, {"gastarb", "alter", "AGE"}, ["w_fw_b", "w_age_b", "W_AGE"], "w_")
    assert "gastarb" in lin["w_fw_b"] and "alter" in lin["w_age_b"]
    assert "AGE" in lin["W_AGE"] and "W_AGE" in lin["W_AGE"]  # an input always maps to itself


def test_synthetic_oot_comes_from_sources_yaml():
    from mrf.stages.validate import synthetic_oot

    assert synthetic_oot("m1") is True  # C9: M1's OOT is a synthetic covariate shift
    assert synthetic_oot("m3") is False  # a real time split


def test_sens02_is_skipped_for_models_without_a_sas_port():
    from mrf.stages.validate import _sens02

    ctx = SimpleNamespace(
        load_data=lambda: __import__("pandas").DataFrame({"x": [1]}),
        manifest=SimpleNamespace(ingest=SimpleNamespace(keys={}, language="python", baseline=None)),
    )
    assert _sens02(ctx, {"p_event": "score"}, "m3") == []


def test_implementation_records_are_test_evidence():
    from mrf.stages.redevelop import _register_implementation_tests

    added = []
    ctx = SimpleNamespace(ev=lambda etype, slug, **kw: added.append((etype.value, slug, kw["value"])))
    b2 = SimpleNamespace(port_sha256="ab" * 32, execution={"isolation": "seatbelt"})
    a = SimpleNamespace(port_sha256="cd" * 32, execution={})
    _register_implementation_tests(ctx, b2, a)
    slugs = {s for _, s, _ in added}
    assert {"PORT-SHA256-RUN-B", "PORT-SHA256-RUN-A", "SANDBOX-ISOLATION", "PARITY-SUITE"} <= slugs
    assert all(t == "TEST" for t, _, _ in added)


def test_amber_is_medium_on_tier_1_and_low_on_tiers_2_and_3():
    # spec 01 (D-043): Amber gives Medium on a Tier 1 model and Low on Tier 2-3; Red gives High
    strong = _m("EXPL-01", "Information value: w_std_b", RAG.AMBER, split=Split.DEV, group="w_std_b")
    assert _severity(strong, tier=1).value == "Medium" and _severity(strong, tier=3).value == "Low"
    assert _severity(_m("DISC-01", "Gini", RAG.RED), tier=2).value == "High"
    assert _severity(_m("DISC-01", "AUC", RAG.NA)) is None  # informational results raise nothing


def test_clause_tables_use_checklist_ids_and_tags_are_normalised():
    """Review A1-02/A1-03: every default clause exists in the mapping; agent tags lose their missing prefix."""
    from mrf.evidence.coverage import load_mapping
    from mrf.stages.validate import DRIFT_CLAUSES, METRIC_CLAUSES, normalise_tags

    ids = {i.id for i in load_mapping().items}
    for table in (DRIFT_CLAUSES, METRIC_CLAUSES):
        assert all(c in ids for clauses in table.values() for c in clauses)
    assert normalise_tags(["3.2b", "SS-4.4", "3.5b(i)–(iv)", "1.2c1", "9.9z", "SS-3.2b"], ids) == [
        "SS-3.2b",
        "SS-4.4",
        "SS-3.5b",
        "SS-1.2c1",
    ]


def test_code_writes_every_drift_recommendation():
    """I-93 and review D-057 (R-02, R-06; D-058): the validator agent advised making the document match the code,
    which would approve an expired overlay, an unapproved use or an undocumented cut-off as it stands. Code writes
    every drift recommendation; rule findings keep the validator's own words."""
    agent = "Reconcile documentation with implemented adjustments."

    def drift(category: str, severity: str = "High") -> dict:
        return {"source": "drift", "rule": f"documentation drift: {category}", "severity": severity}

    adj = recommendation_for(drift("adjustment"), agent)
    assert adj.startswith("Record the post-model adjustment as unapproved")
    assert "change control" in adj and "with and without" in adj and "independent validator" in adj
    assert "90 days" in adj  # the deadline still follows the severity
    ovr = recommendation_for(drift("override"), agent)
    assert ovr.startswith("Record the override rules as unapproved")
    assert "change control" in ovr and "who may override" in ovr and "expires" not in ovr
    use = recommendation_for(drift("use", "Medium"), agent)
    assert use.startswith("Escalate this use") and "or stops it" in use and "180 days" in use
    cutoff = recommendation_for(drift("cutoff"), "Align the cut-off.")
    assert cutoff.startswith("The model owner decides whether the code or the document")
    rule = {"source": "rule", "rule": "FAIR-04 · 2 results flagged", "severity": "Medium"}
    assert recommendation_for(rule, "Investigate the age gap.") == "Investigate the age gap."
    assert recommendation_for(rule, "").startswith("Investigate the result")
