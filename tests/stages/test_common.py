from pydantic import BaseModel

from mrf.stages.common import normalise_draft, normalise_refs, slugify


def test_combined_citation_is_split():
    text = "The model uses WoE inputs [E:DOC-SEC-3, E:CODE-MODEL-STATEMENT]."
    assert normalise_refs(text) == "The model uses WoE inputs [E:DOC-SEC-3] [E:CODE-MODEL-STATEMENT]."


def test_semicolon_and_missing_prefix_are_split():
    assert normalise_refs("[E:MET-A; MET-B]") == "[E:MET-A] [E:MET-B]"


def test_single_refs_and_placeholders_are_untouched():
    text = "Gini {{E:MET-GINI-HOLDOUT}} on holdout [E:DATA-ROWS-HOLDOUT]; see section 4."
    assert normalise_refs(text) == text


def test_normalise_draft_walks_nested_fields():
    class Inner(BaseModel):
        text: str

    class Draft(BaseModel):
        items: list[Inner]
        summary: str

    d = Draft(items=[Inner(text="x [E:A-1, E:B-2]")], summary="[E:C-3,E:D-4]")
    out = normalise_draft(d)
    assert out.items[0].text == "x [E:A-1] [E:B-2]" and out.summary == "[E:C-3] [E:D-4]"


def test_slugify():
    assert slugify("DISC-01", "auc gini", "holdout", None) == "DISC-01-AUC-GINI-HOLDOUT"


def test_bare_refs_get_their_prefix():
    assert normalise_refs("failed [PAR-B-IT1-STATUS] and {{PAR-B-IT1-REVERSED}}") == (
        "failed [E:PAR-B-IT1-STATUS] and {{E:PAR-B-IT1-REVERSED}}"
    )
    assert normalise_refs("see [Appendix-A] and [1]") == "see [Appendix-A] and [1]"  # not evidence types


def test_short_id_strips_the_run():
    from mrf.report.render import short_id

    assert short_id("E-R-M1-DBG2-MET-CAL-04-X-DEV") == "MET-CAL-04-X-DEV"
    assert short_id("E-R0105-m1-DOC-SEC-3") == "DOC-SEC-3"


def _ctx_with(evidence):
    from types import SimpleNamespace

    from mrf.stages.common import RunContext

    fake = SimpleNamespace(evidence_map=lambda: {e.ref: e for e in evidence})
    return lambda text: RunContext.link_bare_refs(fake, text)


def _ev(ref, value, display=None):
    from types import SimpleNamespace

    return SimpleNamespace(ref=ref, value=value, display=display)


def test_bare_refs_become_placeholders_or_citations():
    link = _ctx_with(
        [
            _ev("DOC-NUM-5-1", 10.0, "10"),
            _ev("CODE-CONST-CUTOFF", 520, "520"),
            _ev("DOC-SEC-3", "a long section body " * 10),
        ]
    )
    assert (
        link("Scorecard uses DOC-NUM-5-1 characteristics")
        == "Scorecard uses {{E:DOC-NUM-5-1}} characteristics"
    )
    assert link("The code uses CODE-CONST-CUTOFF.") == "The code uses {{E:CODE-CONST-CUTOFF}}."
    assert link("See DOC-SEC-3 for the purpose") == "See [E:DOC-SEC-3] for the purpose"


def test_linked_refs_and_unknown_refs_are_left_alone():
    link = _ctx_with([_ev("DOC-SEC-3", "body")])
    assert link("Cited [E:DOC-SEC-3] and {{E:DOC-SEC-3}}.") == "Cited [E:DOC-SEC-3] and {{E:DOC-SEC-3}}."
    assert link("Unknown DOC-NUM-9-9 stays as written.") == "Unknown DOC-NUM-9-9 stays as written."


def test_numeric_constants_parse():
    from mrf.stages.common import _as_number

    assert _as_number("520") == 520 and _as_number(" 1.15;") == 1.15 and _as_number("'APPROVE'") is None


def test_redundant_citation_after_a_placeholder_is_dropped():
    assert (
        normalise_refs("EOD is {{E:MET-FAIR-02-EOD}} [E:MET-FAIR-02-EOD].") == "EOD is {{E:MET-FAIR-02-EOD}}."
    )
    assert normalise_refs("{{E:MET-A}} [E:MET-B]") == "{{E:MET-A}} [E:MET-B]"  # different evidence: kept


def test_a_ref_that_lost_its_type_is_repaired_when_unambiguous():
    link = _ctx_with(
        [_ev("MET-DISC-01-GINI-DEV", 0.526, "0.526"), _ev("MET-X-1", 1, "1"), _ev("PAR-X-1", 2, "2")]
    )
    assert link("Gini {{E:DISC-01-GINI-DEV}} [E:DISC-01-GINI-DEV].") == "Gini {{E:MET-DISC-01-GINI-DEV}}."
    assert link("Ambiguous {{E:X-1}}") == "Ambiguous {{E:X-1}}"  # MET-X-1 and PAR-X-1 both exist: left alone


def test_finding_ids_written_as_refs_become_plain_labels():
    assert normalise_refs("See [E:F-11] and {{E:F-02}}.") == "See F-11 and F-02."


def test_identifier_fields_are_never_rewritten():
    from types import SimpleNamespace

    from mrf.agents.llm_schemas import FindingDraft, ValidatorDraft
    from mrf.stages.common import RunContext

    fake = SimpleNamespace(evidence_map=lambda: {"MET-X-1": _ev("MET-X-1", 0.5, "0.500")})
    fake.link_bare_refs = lambda text: RunContext.link_bare_refs(fake, text)
    draft = ValidatorDraft(
        findings=[
            FindingDraft(
                source_ref="MET-X-1", title="t", description="Value MET-X-1 is low.", recommendation="r"
            )
        ]
    )
    out = RunContext.normalise_draft(fake, draft)
    assert out.findings[0].source_ref == "MET-X-1"  # an identifier stays as written
    assert out.findings[0].description == "Value {{E:MET-X-1}} is low."  # prose is repaired


def test_rejection_feedback_only_on_a_rerun_after_a_rejection():
    """I-14: the comment reaches the rerun's prompt; a first pass or an approved gate adds nothing."""
    from mrf.stages.common import rejection_feedback

    rejected = {
        "approvals": [{"gate": "G4", "decision": "reject"}],
        "gate_feedback": {"G4": " F-02 duplicates F-01. "},
    }
    assert rejection_feedback(rejected, "G4") == "F-02 duplicates F-01."
    assert rejection_feedback(rejected, "G5") == ""
    approved = {**rejected, "approvals": [*rejected["approvals"], {"gate": "G4", "decision": "approve"}]}
    assert rejection_feedback(approved, "G4") == ""
    assert rejection_feedback({}, "G3") == ""


# ---------------------------------------------------------------- which data file a run reads (D-056)
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402

from mrf import config  # noqa: E402
from mrf.ingest.manifest import load_manifest  # noqa: E402
from mrf.stages.common import RunContext  # noqa: E402

M3_NOTE = (
    "the committed sample m3_fraud_sample.csv was used, not the full file data/interim/m3_ulb_fraud.parquet"
)


def _ctx(manifest):
    ns = SimpleNamespace(manifest=manifest)
    ns.data_path = lambda role="model_input": RunContext.data_path(ns, role)
    return ns


def _switch(monkeypatch, value: str) -> None:
    monkeypatch.setenv("MRF_SAMPLE_DATA", value)  # the process environment overrides any .env setting
    config.env.cache_clear()


@pytest.fixture
def m3_root(tmp_path, monkeypatch):
    """A repository root holding M3's full file and its committed sample, as empty placeholders."""
    manifest, _ = load_manifest("m3")
    for d in manifest.ingest.data:
        (tmp_path / d.path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / d.path).write_text("")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    yield SimpleNamespace(manifest=manifest, root=tmp_path)
    config.env.cache_clear()


def test_the_full_file_is_read_where_it_exists(m3_root, monkeypatch):
    _switch(monkeypatch, "0")
    ctx = _ctx(m3_root.manifest)
    assert ctx.data_path().name == "m3_ulb_fraud.parquet"
    assert RunContext.data_note(ctx) is None


def test_the_sample_switch_reads_what_a_fresh_clone_reads(m3_root, monkeypatch):
    """MRF_SAMPLE_DATA=1: a machine with the full file reads the committed sample, so M3's recording replays here."""
    _switch(monkeypatch, "1")
    ctx = _ctx(m3_root.manifest)
    assert ctx.data_path().name == "m3_fraud_sample.csv"
    assert RunContext.data_note(ctx) == M3_NOTE


def test_a_missing_full_file_gives_the_same_sample_and_the_same_note(m3_root, monkeypatch):
    """The note reaches the model document, so both routes must render the same text (golden snapshots)."""
    _switch(monkeypatch, "0")
    (m3_root.root / "data/interim/m3_ulb_fraud.parquet").unlink()
    ctx = _ctx(m3_root.manifest)
    assert ctx.data_path().name == "m3_fraud_sample.csv"
    assert RunContext.data_note(ctx) == M3_NOTE


def test_the_sample_switch_leaves_a_model_without_a_sample_alone(monkeypatch):
    _switch(monkeypatch, "1")
    try:
        manifest, _ = load_manifest("m1")
        assert _ctx(manifest).data_path().name == "m1_taiwan_prepared.csv"
    finally:
        config.env.cache_clear()


def test_gate_summaries_count_severities_in_words():
    """The G3 and G4 panels printed a raw dictionary ("17 draft findings {'Medium': 10, 'High': 7}"), visible in the
    app and the README's screenshot. Counts read in severity order instead."""
    from mrf.stages import validate
    from mrf.stages.common import severity_counts

    assert severity_counts(["Medium", "High", "Medium", "Critical"]) == "1 Critical, 1 High, 2 Medium"
    assert severity_counts([]) == ""
    state = {
        "findings": [
            {"id": f"F-0{i}", "severity": s, "title": "t"}
            for i, s in enumerate(["Medium", "High", "Medium"], 1)
        ],
        "opinion": {"floor": "fit_with_conditions"},
        "metrics": [],
    }
    summary = validate.payload(state)["summary"]
    assert summary.startswith("3 draft findings (1 High, 2 Medium) · opinion floor") and "{" not in summary
