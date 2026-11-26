from __future__ import annotations

import markdown
import pytest

from mrf.evidence.refs import (
    EvidenceReferenceError,
    EvidenceValueError,
    UnknownEvidenceError,
    display_text,
    format_value,
    scan_references,
)
from mrf.evidence.render import EvidenceRenderer, find_unrendered, render_text
from mrf.schemas import EvidenceType


def test_swapped_values_two_placeholders_in_one_sentence(m1_evidence):
    """The failure that number matching cannot catch (spec 03 §0.2): each placeholder gets its own value."""
    r = EvidenceRenderer(m1_evidence)
    seg = r.render("Holdout Gini is {{E:MET-GINI-HOLDOUT}} and KS is {{E:MET-KS-HOLDOUT}}.")
    assert seg.markdown == "Holdout Gini is 0.488[^1] and KS is 0.371[^2]."
    assert [(i.ref, i.text) for i in seg.inserted] == [
        ("MET-GINI-HOLDOUT", "0.488"),
        ("MET-KS-HOLDOUT", "0.371"),
    ]

    # the writer swaps the order of the placeholders: the values follow the placeholders, not the positions
    swapped = EvidenceRenderer(m1_evidence).render(
        "KS is {{E:MET-KS-HOLDOUT}} and Gini is {{E:MET-GINI-HOLDOUT}}."
    )
    assert swapped.markdown == "KS is 0.371[^1] and Gini is 0.488[^2]."
    assert "Gini is 0.488" in render_text(seg.source, m1_evidence).markdown


def test_unknown_placeholder_raises_with_position_and_changes_nothing(m1_evidence):
    r = EvidenceRenderer(m1_evidence)
    with pytest.raises(UnknownEvidenceError) as exc:
        r.render("Line one.\nDev Gini is {{E:MET-GINI-DEV}} and KS is {{E:MET-KS-HOLDOUT}}.")
    problems = exc.value.problems
    assert [(p.kind, p.ref, p.line, p.col) for p in problems] == [("unknown_ref", "MET-GINI-DEV", 2, 13)]
    assert "MET-GINI-DEV" in str(exc.value) and "line 2, col 13" in str(exc.value)
    assert r.footnotes == []  # a failed render consumes no footnote numbers


@pytest.mark.parametrize(
    "draft",
    [
        "Gini is {{ev:M1.val.gini}}.",  # the old spec 01 grammar
        "Gini is {{E:MET-GINI-HOLDOUT}.",  # half-closed
        "Gini is {E:MET-GINI-HOLDOUT}.",  # single braces
        "Gini is (E:MET-GINI-HOLDOUT).",  # parentheses
        "Gini is [E: MET GINI].",  # broken citation
        "Gini is {{E:met-gini-holdout}}.",  # lowercase type
    ],
)
def test_malformed_references_are_rejected(m1_evidence, draft):
    with pytest.raises(EvidenceReferenceError) as exc:
        EvidenceRenderer(m1_evidence).render(draft)
    assert {p.kind for p in exc.value.problems} == {"malformed_ref"}


def test_unknown_evidence_type_is_an_unknown_reference(m1_evidence):
    with pytest.raises(UnknownEvidenceError, match="unknown evidence type 'METRIC'"):
        EvidenceRenderer(m1_evidence).render("Gini is {{E:METRIC-GINI}}.")


def test_citations_become_footnotes_and_numbers_are_reused(m1_evidence):
    r = EvidenceRenderer(m1_evidence)
    seg = r.render(
        "The document says there are no adjustments [E:DOC-M1-ADJ], but the code applies an overlay "
        "[E:CODE-m1_pd_scorecard.sas#L42-L57] that flips {{E:MET-OVERLAY-FLIPS}} decisions [E:DOC-M1-ADJ]."
    )
    assert seg.markdown == (
        "The document says there are no adjustments [^1], but the code applies an overlay [^2] "
        "that flips 897[^3] decisions [^1]."
    )
    assert seg.footnotes == [1, 2, 3]
    notes = r.footnotes_markdown()
    assert notes.splitlines()[1] == (
        "[^2]: PD overlay in the SAS code. Locator: `code/m1_pd_scorecard.sas#L42-L57`. "
        "Evidence: `E-0007-CODE-m1_pd_scorecard.sas#L42-L57`."
    )


def test_document_numbering_runs_across_segments(m1_evidence):
    r = EvidenceRenderer(m1_evidence)
    doc = r.document(
        [
            "Gini is {{E:MET-GINI-HOLDOUT}}.",
            "Approval is {{E:MET-APPROVAL-RATE}}; Gini again {{E:MET-GINI-HOLDOUT}}.",
        ]
    )
    assert doc.segments[1].markdown == "Approval is 65.5%[^2]; Gini again 0.488[^1]."
    assert [f.number for f in doc.footnotes] == [1, 2]
    assert doc.markdown.count("[^1]:") == 1
    assert find_unrendered(doc.markdown) == []


def test_html_has_clickable_anchors_with_title_locator_and_id(m1_evidence):
    doc = render_text("Holdout Gini is {{E:MET-GINI-HOLDOUT}} [E:DOC-M1-ADJ].", m1_evidence)
    html = doc.html
    assert '<span class="ev-value" data-evidence-id="E-0007-MET-GINI-HOLDOUT">0.488</span>' in html
    assert '<a href="#ev-fn-1" id="ev-ref-1-1"' in html
    assert 'title="Gini, holdout sample | metrics.json#DISC-01/holdout | E-0007-MET-GINI-HOLDOUT"' in html
    assert '<li id="ev-fn-1" value="1" data-evidence-id="E-0007-MET-GINI-HOLDOUT">' in html
    assert '<code class="ev-locator">metrics.json#DISC-01/holdout</code>' in html
    assert '<code class="ev-id">E-0007-MET-GINI-HOLDOUT</code>' in html
    assert 'href="#ev-ref-1-1"' in html  # back-link from the footnote to the text
    assert "Legacy document: &#x27;No adjustments are applied&#x27;" in html


def test_html_neutralises_markup_in_the_draft(m1_evidence):
    html = render_text(
        "Gini is {{E:MET-GINI-HOLDOUT}} <script>alert(1)</script> [link](javascript:alert(1)) **bold**",
        m1_evidence,
    ).html
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'href="javascript' not in html
    assert "<strong>bold</strong>" in html


def test_markdown_footnotes_render_with_python_markdown(m1_evidence):
    md = render_text("Gini is {{E:MET-GINI-HOLDOUT}}.", m1_evidence).markdown
    html = markdown.markdown(md, extensions=["footnotes"])
    assert 'class="footnote-ref"' in html and "E-0007-MET-GINI-HOLDOUT" in html and "0.488" in html


def test_anchor_prefix_and_inline_mode(m1_evidence):
    r = EvidenceRenderer(m1_evidence, anchor_prefix="docA")
    seg = r.render("Gini {{E:MET-GINI-HOLDOUT}}", block=False)
    assert not seg.html.startswith("<p>") and 'href="#docA-fn-1"' in seg.html
    with pytest.raises(ValueError):
        EvidenceRenderer(m1_evidence, anchor_prefix="bad prefix")


def test_section_allow_list_blocks_wrong_metric_family(m1_evidence):
    r = EvidenceRenderer(m1_evidence)
    with pytest.raises(EvidenceReferenceError) as exc:
        r.render("Gini is {{E:MET-KS-HOLDOUT}}.", allowed=["MET-GINI-*"])
    assert exc.value.problems[0].kind == "not_allowed_ref"
    assert (
        r.render("Gini is {{E:MET-GINI-HOLDOUT}}.", allowed=["MET-GINI-*"]).markdown == "Gini is 0.488[^1]."
    )


def test_placeholder_needs_an_insertable_value(m1_evidence):
    with pytest.raises(EvidenceReferenceError) as exc:
        EvidenceRenderer(m1_evidence).render("The document says {{E:DOC-M1-ADJ}}.")
    assert exc.value.problems[0].kind == "no_value"
    assert "cite it as [E:DOC-M1-ADJ]" in exc.value.problems[0].message


def test_evidence_from_two_runs_is_refused(m1_evidence, make_ev):
    other = make_ev(EvidenceType.MET, "GINI-OOT", "Gini OOT", run="0008", value=0.6)
    with pytest.raises(ValueError, match="more than one run"):
        EvidenceRenderer([*m1_evidence, other])


def test_markdown_special_characters_in_values_are_escaped(make_ev):
    ci = make_ev(EvidenceType.MET, "GINI-CI", "Gini 95% CI", display="[0.47, 0.51]")
    star = make_ev(EvidenceType.MET, "STAR", "Star", display="<0.01*")
    md = render_text("CI {{E:MET-GINI-CI}}, p {{E:MET-STAR}}", [ci, star]).markdown
    assert md.startswith("CI \\[0.47, 0.51\\][^1], p &lt;0.01\\*[^2]")


@pytest.mark.parametrize(
    "value,unit,expected",
    [
        (0.48812, None, "0.488"),
        (0.0004, None, "4.00e-04"),
        (3.2e-10, None, "3.20e-10"),
        (65.5, "%", "65.5%"),
        (0.17, "%", "0.17%"),
        (51.0, "%", "51%"),
        (487.123, None, "487.1"),
        (1242.5, None, "1,242.5"),
        (30000, None, "30,000"),
        (30000.0, None, "30,000"),
        (2019, "year", "2019"),
        (520, "points", "520 points"),
        (-0.05, None, "-0.050"),
        (0.0, None, "0"),
        (float("nan"), None, "n/a"),
        (True, None, "yes"),
        ("2019-03-14", None, "2019-03-14"),
    ],
)
def test_deterministic_value_formatting(value, unit, expected):
    assert format_value(value, unit) == expected


def test_composite_values_need_a_display_string(make_ev):
    with pytest.raises(EvidenceValueError):
        format_value([0.47, 0.51])
    with pytest.raises(EvidenceValueError):
        display_text(make_ev(EvidenceType.MET, "CI", "CI", value={"low": 0.47}))
    assert (
        display_text(make_ev(EvidenceType.MET, "CI", "CI", value={"low": 0.47}, display="0.47–0.51"))
        == "0.47–0.51"
    )


def test_scan_references_spans_are_exact():
    text = "a {{E:MET-X}} b [E:DOC-Y] c {{bad}}"
    found = scan_references(text)
    assert [(m.kind, text[m.start : m.end]) for m in found] == [
        ("placeholder", "{{E:MET-X}}"),
        ("citation", "[E:DOC-Y]"),
        ("malformed", "{{bad}}"),
    ]
    assert found[0].ref == "MET-X" and found[2].ref is None


def test_a_footnote_title_names_the_group_once():
    """I-96: metric titles end with " · <group>", and FAIR-04's name already holds the group, so footnotes read
    "AGE_BAND=<25 · AGE_BAND=<25". The footnote drops a repeated group; the evidence title (in prompts) is unchanged."""
    from mrf.evidence.store import make_evidence

    dup = make_evidence(
        "0007",
        EvidenceType.MET,
        "FAIR-04-AIR-AGE_BAND-LT25-HOLDOUT",
        title="FAIR-04 Adverse impact ratio: AGE_BAND=<25 (holdout) · AGE_BAND=<25",
        value=0.76,
        display="0.760",
        source="tests",
        produced_by="tests",
    )
    keep = make_evidence(
        "0007",
        EvidenceType.MET,
        "GINI-HOLDOUT-SEG-A",
        title="DISC-01 Gini (holdout) · segment A",
        value=0.5,
        display="0.500",
        source="tests",
        produced_by="tests",
    )
    r = EvidenceRenderer([dup, keep])
    r.render("AIR {{E:MET-FAIR-04-AIR-AGE_BAND-LT25-HOLDOUT}}; Gini {{E:MET-GINI-HOLDOUT-SEG-A}}.")
    notes = r.footnotes_markdown()
    assert "AGE\\_BAND=&lt;25 (holdout). Source" in notes and notes.count("AGE\\_BAND=&lt;25") == 1
    assert "DISC-01 Gini (holdout) · segment A. Source" in notes
    assert dup.title.endswith("· AGE_BAND=<25")  # the stored title, which prompts show, is untouched
    from mrf.evidence.render import footnote_title

    assert footnote_title("DISC-01 Gini · 1") == "DISC-01 Gini · 1"  # "1" inside "DISC-01" is not the group
    note = make_evidence(  # R-11: only metric titles are rewritten; any other title is printed as stored
        "0007",
        EvidenceType.CODE,
        "NOTE-9",
        title="Maintenance note · note",
        value=None,
        source="tests",
        produced_by="tests",
    )
    r2 = EvidenceRenderer([note])
    r2.render("A note [E:CODE-NOTE-9].")
    assert "Maintenance note · note. " in r2.footnotes_markdown()
    assert (
        footnote_title("PMA-IMPACT Decisions flipped by PMA · PMA") == "PMA-IMPACT Decisions flipped by PMA"
    )
