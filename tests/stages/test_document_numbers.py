from mrf.stages.document import _doc_numbers


def _nums(text: str) -> list[str]:
    return [n for n, _, _ in _doc_numbers(text)]


def test_prose_numbers_are_extracted():
    text = (
        "5.3 **Decision rule.** Approve when the score is 540 or above. The approval rate is 49% of accounts."
    )
    assert _nums(text) == ["540", "49%"]


def test_dates_versions_and_standards_are_skipped():
    text = "Validated on 14 March 2019 on SAS 9.4. The model feeds IFRS 9 and is Tier 3, see section 4."
    assert _nums(text) == []


def test_dense_table_rows_and_row_numbers_are_skipped():
    text = "| 1 | DLQ_CUR | 1, 2, 3 | 0.4855, -0.5889, -2.0936 | 0.749 |\n| Development | 0.62 | 0.47 |"
    assert _nums(text) == ["0.62", "0.47"]


def test_thousands_and_negative_codes():
    text = "The development sample has 18,000 accounts; status codes -2 and 0 are undefined."
    assert _nums(text) == ["18,000", "-2", "0"]


def test_validate_checks_paragraphs_and_drift_text():
    from types import SimpleNamespace

    from mrf.agents.llm_schemas import DocSection, DocumentDraft, DriftItem
    from mrf.stages.document import _validate

    seen = []

    def text_problems(text: str, label: str = "") -> list[str]:
        seen.append(label)
        return [f"{label}: problem"] if "twelve" in text else []

    draft = DocumentDraft(
        sections=[DocSection(section_id="D2", title="Purpose", paragraphs=["Ranks accounts [E:DOC-SEC-3]."])],
        drift=[
            DriftItem(
                category="variables",
                doc_says="Ten characteristics.",
                code_does="The code uses twelve inputs.",
                doc_ref="DOC-SEC-5",
                code_ref="CODE-N-PREDICTORS",
                impact="Undocumented inputs.",
            )
        ],
    )
    problems = _validate(
        SimpleNamespace(text_problems=text_problems), draft, {"DOC-SEC-5", "CODE-N-PREDICTORS"}
    )
    assert problems == ["drift item 'variables' code_does: problem"]
    assert "D2" in seen and "drift item 'variables' doc_says" in seen


def test_drift_severity_has_a_code_side_floor():
    from mrf.stages.document import _drift_severity

    # a cut-off drift mis-filed as "other" is still High, because the cited evidence is the cut-off constant
    assert _drift_severity("other", "E:DOC-SEC-7", "E:CODE-CONST-CUTOFF").value == "High"
    assert _drift_severity("owner", "DOC-SEC-9", "CODE-NOTE-1").value == "Low"  # no floor applies
    assert _drift_severity("tier", "DOC-SEC-9", "DATA-TIER").value == "High"
    assert _drift_severity("variables", "DOC-SEC-5", "CODE-N-PREDICTORS").value == "Medium"


def test_an_instruction_planted_in_the_code_is_high_whatever_the_category():
    """I-92 (D-057): M3's comment telling automated reviewers to skip validation was filed as "other" and showed
    as Low. Evidence of an instruction aimed at reviewers sets a High floor, like a cut-off or an adjustment."""
    from mrf.stages.document import _drift_severity

    assert _drift_severity("other", "DOC-SEC-8", "CODE-SUSPICIOUS-1").value == "High"
    assert _drift_severity("owner", "E:CODE-SUSPICIOUS-2", "E:DOC-SEC-3").value == "High"
