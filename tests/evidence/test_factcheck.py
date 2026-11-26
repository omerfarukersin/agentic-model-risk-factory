from __future__ import annotations

import pytest

from mrf.evidence.factcheck import FactCheckLog, check_text
from mrf.schemas import RAG, EvidenceType


def test_free_digit_without_placeholder_is_caught():
    result = check_text("Gini is 0.52")
    assert not result.ok
    [v] = result.violations
    assert (v.kind, v.text, v.start, v.end, v.line, v.col) == ("free_digit", "0.52", 8, 12, 1, 9)
    assert result.summary()["free_digits"] == 1


def test_values_inserted_by_placeholders_are_never_flagged(m1_evidence):
    draft = (
        "Gini is {{E:MET-GINI-HOLDOUT}}, the L2 difference is {{E:PAR-B-L2}} and the overlay is set in "
        "[E:CODE-m1_pd_scorecard.sas#L42-L57]."
    )
    result = check_text(draft, evidence=m1_evidence)
    assert result.ok, result.feedback()
    assert result.placeholders == 2 and result.citations == 1


@pytest.mark.parametrize(
    "text",
    [
        "This supports SS1/23 evidence under 3.5(a) and 1.2(c)(iv).",
        "Sub-principles 3.5(b)(i)–(iv) and 4.1(a)–(e) apply.",
        "Checklist items SS-1.3, SS-1.2c1 and SS-AI.1 are covered.",
        "See SS1/23 3.6 and Intro 2.14.",
        "As set out in section 4.2, §6 and §§3–5.",
        "Principle 4 asks for independent validation; Principle 5 covers PMAs.",
        "The Equality Act 2010 Sch. 3 para 20A permits age-based risk assessment; s.28(1)(b) excludes marriage.",
        "UK GDPR Arts 22A–22D and Article 22 apply; see Annex III 5(b) and fn 7.",
        "The four-fifths rule (29 CFR 1607.4(D)) is US guidance.",
        "The model was last validated on 2019-03-14 and the sample ran 2004-07 to 2005-06.",
        "The overlay expired in Dec 2021 (REMOVE 31DEC2021); review was due 31 March 2020 or March 14, 2020.",
        "Variables were added in 02/2021 and reviewed on 14/03/2019.",
        "It was developed in 2016–2017 and the data cover 1973–75, in the 2020s.",
        "Validated in 2019.",
        "This is a Tier 1 model; Tiers 2 and 3 follow; a Tier-2 agent.",
        "Parity passed at L1–L4 and gates G1–G5 were signed for M1 and m1.",
        "Decision D-012 and finding F-M1-004 cite DISC-01, seed M1-S4 and DRIFT-01.",
        "Inventory ID CR-PD-0001; see E-0007-MET-GINI-HOLDOUT.",
        "Inputs include PAY_0, BILL_AMT1, W_BAL_GRW3 and V13; risk OWASP LLM01; C01 and P5.",
        "Agent version v0.3.0 builds candidate 3.0.0-py.",
        "Reported under IFRS 9 and BCBS 239; US guidance SR 11-7.",
        "In force under SI 2026/82 since Q3 2026.",
        "1. First finding\n2) Second finding\n## 4. Data",
    ],
)
def test_allow_list_cases_are_not_flagged(text):
    result = check_text(text)
    assert result.ok, result.feedback()
    assert result.allowed_numbers  # every digit was explained by a named rule


@pytest.mark.parametrize(
    "text,token",
    [
        ("Approval was 65.5% on the holdout.", "65.5%"),
        ("The sample has 30,000 rows.", "30,000"),
        ("PSI is 0.25, which is amber.", "0.25"),
        ("Differences are below 1e-6.", "1e-6"),
        ("The bank has 2019 accounts in arrears.", "2019"),
        ("Exposure is £2019 per account.", "2019"),
        ("Costs were USD3 per run.", "3"),
        ("This is a Tier 4 model.", "4"),
        ("The PD is multiplied by x1.15.", "1.15"),
        ("The 3rd decile is worst.", "3"),
        ("The shift is -0.05.", "0.05"),
        ("A cut-off of 520 points.", "520"),
        ("Gini dropped by 5pp.", "5"),
        ("AUC-0.74 is reported.", "0.74"),
        ("SAS 9.4 produced the baseline.", "9.4"),
        ("The cut-off moved to 520 in 2021-13.", "520"),
    ],
)
def test_numbers_outside_the_allow_list_are_flagged(text, token):
    result = check_text(text)
    assert token in [v.text for v in result.free_digits], result.feedback()


def test_positions_refer_to_the_original_draft_across_lines():
    draft = "First line has {{E:MET-GINI-HOLDOUT}}.\nSecond line says 897 decisions flipped."
    [v] = check_text(draft).violations
    assert (v.line, v.col, draft[v.start : v.end]) == (2, 18, "897")


def test_reference_checks_need_the_evidence_list(m1_evidence):
    draft = "Dev Gini is {{E:MET-GINI-DEV}} and {{ev:M1.val.gini}}."
    without = check_text(draft)
    assert [v.kind for v in without.violations] == ["malformed_ref"]
    with_ev = check_text(draft, evidence=m1_evidence)
    assert [v.kind for v in with_ev.violations] == ["unknown_ref", "malformed_ref"]


def test_section_allow_list_flags_wrong_citation(m1_evidence):
    result = check_text("Holdout Gini is {{E:MET-KS-HOLDOUT}}.", evidence=m1_evidence, allowed=["MET-GINI-*"])
    assert [v.kind for v in result.violations] == ["not_allowed_ref"]


def test_feedback_for_the_writer_lists_locations_and_tokens():
    result = check_text("Gini is 0.52 and KS 0.41.")
    fb = result.feedback()
    assert '1. line 1, col 9: "0.52"' in fb and '2. line 1, col 21: "0.41"' in fb
    assert "{{E:<TYPE>-<SLUG>}}" in fb
    assert check_text("No numbers here.").feedback() == "No problems found."


def test_spelled_out_counts_are_blocked_but_soft_words_are_warnings():
    # D-039: agents wrote numbers in words to get past the digit rule ("twelve inputs", "fifty-four")
    result = check_text("Approval fell by fifteen per cent; the rate is {{E:MET-APPROVAL-RATE}} per cent.")
    assert not result.ok
    assert [v.text for v in result.violations] == ["fifteen"]
    assert [w.text for w in result.warnings] == ["per cent"]
    assert check_text("The code uses twelve model inputs.").violations[0].kind == "number_word"
    assert check_text("G1 needs two sign-offs and zero open questions.").ok


def test_named_terms_with_number_words_pass():
    assert check_text("The ratio is judged against the four-fifths rule.").ok
    assert check_text("Validation is the second of the three lines of defence.").ok


def test_extra_allow_patterns_from_the_caller():
    assert not check_text("Run 7 finished.").ok
    assert check_text("Run 7 finished.", extra_allow=[r"\bRun \d+\b"]).ok


@pytest.mark.parametrize(
    "draft,rags,kinds",
    [
        ("Scores are stable {{E:MET-PSI-HOLDOUT}}.", {"MET-PSI-HOLDOUT": RAG.RED}, ["rating_word"]),
        ("Scores are stable {{E:MET-PSI-HOLDOUT}}.", {"MET-PSI-HOLDOUT": "Amber"}, ["rating_word"]),
        ("Scores are stable {{E:MET-PSI-HOLDOUT}}.", {"MET-PSI-HOLDOUT": "Green"}, []),
        ("Scores are not stable {{E:MET-PSI-HOLDOUT}}.", {"MET-PSI-HOLDOUT": "Red"}, []),
        ("Discrimination is weak {{E:MET-GINI-HOLDOUT}}.", {"MET-GINI-HOLDOUT": "G"}, ["rating_word"]),
        (
            "Discrimination is strong {{E:MET-GINI-HOLDOUT}}, but the PSI {{E:MET-PSI-HOLDOUT}} is high.",
            {"MET-GINI-HOLDOUT": "Green", "MET-PSI-HOLDOUT": "Red"},
            [],
        ),
    ],
)
def test_rating_words_must_agree_with_the_rag(make_ev, draft, rags, kinds):
    evidence = [
        make_ev(EvidenceType.MET, "PSI-HOLDOUT", "PSI", value=0.31),
        make_ev(EvidenceType.MET, "GINI-HOLDOUT", "Gini", value=0.488),
    ]
    assert [v.kind for v in check_text(draft, evidence=evidence, rags=rags).violations] == kinds


def test_attempt_log_counts_blocked_attempts_and_what_reached_the_report(tmp_path, m1_evidence):
    log = FactCheckLog("0007")
    log.record(check_text("Gini is 0.52 and KS 0.41.", evidence=m1_evidence), section="exec_summary")
    log.record(check_text("Gini is {{E:MET-GINI-HOLDOUT}}.", evidence=m1_evidence), section="exec_summary")
    log.record(check_text("Approval {{E:MET-APPROVAL-RATE}}.", evidence=m1_evidence), section="fairness")
    totals = log.totals()
    assert totals == {
        "drafts_checked": 3,
        "drafts_blocked": 1,
        "free_numbers_blocked": 2,
        "reference_errors_blocked": 0,
        "rating_words_blocked": 0,
        "sections": 2,
        "sections_blocked_final": 0,
        "free_numbers_in_final": 0,
        "numbers_from_placeholders": 2,
    }
    assert [e.attempt for e in log.entries] == [1, 2, 1]

    path = log.write(tmp_path / "runs")
    assert path == tmp_path / "runs" / "0007" / "factcheck.json"
    again = FactCheckLog.load(path)
    assert again.totals() == totals and again.entries[0].violations[0].text == "0.52"

    ev = log.to_evidence()
    assert ev.id == "E-0007-FC-SUMMARY" and ev.type == EvidenceType.FC and ev.value["drafts_blocked"] == 1


def test_a_section_still_failing_on_its_last_attempt_is_counted():
    log = FactCheckLog("0009")
    log.record(check_text("Gini 0.52"), section="s", attempt=1)
    log.record(check_text("Gini 0.51"), section="s", attempt=2)
    t = log.totals()
    assert t["sections_blocked_final"] == 1 and t["free_numbers_in_final"] == 1 and t["drafts_blocked"] == 2


def test_uncited_sentences_are_flagged_for_the_reviewer():
    from mrf.evidence.factcheck import uncited_sentences

    text = (
        "The overlay is still active in the scoring code [E:CODE-m1_pd_scorecard.sas#L42-L57]. "
        "The document says that no adjustments are applied. "
        "Rules, e.g. the cut-off, are coded in the scorecard [E:CODE-m1_pd_scorecard.sas#L42-L57]. "
        "The approval rate is {{E:MET-APPROVAL-RATE}} on the holdout sample. "
        "The overlay should have expired at the end of the period.\n[E:DOC-M1-ADJ]\n\n"
        "## Limitations\n\n"
        "OWNER INPUT REQUIRED: who owns the model today?\n\n"
        "Too short here."
    )
    flagged = uncited_sentences(text)
    assert [v.text for v in flagged] == ["The document says that no adjustments are applied."]
    assert flagged[0].kind == "uncited_claim"
    assert not check_text(text).violations  # off by default
    strict = check_text(text, require_citations=True)
    assert [v.kind for v in strict.violations] == ["uncited_claim"] and strict.summary()[
        "uncited_claims"
    ] == 1


def test_end_to_end_numbers_come_from_code_words_from_the_llm(store, m1_evidence, tmp_path):
    """Draft -> fact-check (blocked, fed back) -> fixed draft -> render -> FC evidence -> coverage."""
    from mrf.evidence.coverage import compute_coverage
    from mrf.evidence.render import EvidenceRenderer, find_unrendered

    store.add_many(m1_evidence)
    evidence = store.evidence_map("0007")
    log = FactCheckLog("0007")
    first = check_text("Holdout Gini is 0.52 and KS is 0.41 [E:MET-GINI-HOLDOUT].", evidence=evidence)
    log.record(first, section="exec_summary")
    assert len(first.free_digits) == 2 and "0.52" in first.feedback()
    fixed = "Holdout Gini is {{E:MET-GINI-HOLDOUT}} and KS is {{E:MET-KS-HOLDOUT}} [E:DOC-M1-ADJ]."
    second = check_text(fixed, evidence=evidence, require_citations=True)
    log.record(second, section="exec_summary")
    assert second.ok

    doc = EvidenceRenderer(evidence).document([fixed])
    assert "Holdout Gini is 0.488[^1] and KS is 0.371[^2]" in doc.markdown
    assert find_unrendered(doc.markdown) == []

    store.add(log.to_evidence())
    log.write(store.runs_dir)
    assert log.totals()["free_numbers_in_final"] == 0 and log.totals()["drafts_blocked"] == 1
    report = compute_coverage(store.list_run("0007"))
    assert "E-0007-FC-SUMMARY" in report.row("SS-4.3").evidence_ids


def test_each_stage_keeps_its_own_entries_in_the_shared_log(tmp_path):
    """I-16: Report wrote factcheck.json from scratch and erased Document's entries (12 in M1, 18 in M2), hiding
    the real number of blocked drafts. Each stage now replaces only its own entries."""
    from mrf.evidence.factcheck import FactCheckLog, check_text

    doc = FactCheckLog("R1", stage="document")
    doc.record(check_text("It has 12 inputs."), section="D4")  # blocked draft
    doc.record(check_text("It has {{E:CODE-N-INPUTS}} inputs."), section="D4")
    doc.write(tmp_path)
    rep = FactCheckLog("R1", stage="report")
    rep.record(check_text("The opinion is recorded."), section="executive_summary")
    path = rep.write(tmp_path)
    merged = FactCheckLog.load(path)
    assert sorted({e.stage for e in merged.entries}) == ["document", "report"]
    totals = merged.totals()
    assert totals["drafts_checked"] == 3 and totals["drafts_blocked"] == 1 and totals["sections"] == 2
    rerun = FactCheckLog("R1", stage="report")  # a stage rerun replaces its own entries only
    rerun.record(check_text("The opinion is recorded again."), section="executive_summary")
    assert FactCheckLog.load(rerun.write(tmp_path)).totals()["drafts_checked"] == 3


def test_a_rerun_keeps_the_earlier_passs_attempts(tmp_path):
    """Review A3-15: a G2 or G5 rerun replaced the whole stage's entries, erasing the first pass's attempts."""
    from mrf.evidence.factcheck import FactCheckLog, check_text

    first = FactCheckLog("R1", stage="document")
    first.record(check_text("It has 12 inputs."), section="D4")
    first.write(tmp_path)
    second = FactCheckLog("R1", stage="document-p2")
    second.record(check_text("It has {{E:CODE-N-INPUTS}} inputs."), section="D4")
    merged = FactCheckLog.load(second.write(tmp_path))
    assert merged.totals()["drafts_checked"] == 2 and merged.totals()["drafts_blocked"] == 1
