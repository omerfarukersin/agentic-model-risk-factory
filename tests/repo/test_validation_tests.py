"""The Tests panel's data: one entry per test, worst first, values as the evidence store shows them."""

from __future__ import annotations

from typing import Any

import pytest

from mrf.repo import validation_tests as vt


def test_status_is_the_worst_rated_result() -> None:
    def rows(*rags: str, excluded: bool = False) -> list[dict[str, Any]]:
        return [{"rag": r, "excluded": "why" if excluded else None} for r in rags]

    assert vt._status(rows("Green", "Amber", "N/A")) == "Amber"
    assert vt._status(rows("Green", "Red")) == "Red"
    assert vt._status(rows("N/A", "N/A")) == "N/A"
    assert (
        vt._status(rows("Green") + rows("Red", excluded=True)) == "Green"
    )  # in-sample calibration does not count


def test_a_test_links_to_the_rule_finding_that_cites_it() -> None:
    rows = [{"evidence_id": "E-1"}, {"evidence_id": "E-2"}]
    findings = [
        {"id": "F-01", "severity": "High", "source": "drift", "evidence_ids": ["E-2"]},
        {
            "id": "F-02",
            "severity": "Medium",
            "source": "rule",
            "evidence_ids": ["E-2", "E-9"],
            "status": "confirmed",
        },
    ]
    assert vt._finding(rows, findings) == {"id": "F-02", "severity": "Medium", "status": "confirmed"}
    assert vt._finding([{"evidence_id": "E-5"}], findings) is None


def test_target_is_the_green_band() -> None:
    assert vt._target("STAB-01.psi") == "< 0.10"
    assert vt._target("DISC-01.gini.behavioural") == "≥ 0.50"
    assert vt._target("DISC-01.gini.fraud") == "Information only"
    assert vt._target(None) is None


def test_parity_rows_pass_and_fail() -> None:
    parity = {"runs": {"B": {"levels": [
        {"level": "L0", "metric": "woe_per_row", "max_abs_diff": 0.0, "tolerance_abs": 0.0, "passed": True},
        {"level": "L2", "metric": "probabilities", "max_abs_diff": 0.2, "tolerance_abs": 1e-6, "passed": False},
    ]}}}  # fmt: skip
    rows = vt._parity_rows(parity)
    assert [r["rag"] for r in rows] == ["Green", "Red"]
    assert rows[0]["target"] == "identical" and rows[1]["target"] == "≤ 1.00e-06"


def test_run_tests_uses_the_evidence_display(monkeypatch: pytest.MonkeyPatch) -> None:
    base = {"model_key": "m1", "group": None, "details": {}, "rag": "Amber", "threshold_ref": "STAB-01.psi"}
    metrics = [
        {**base, "metric_id": "STAB-01", "name": "PSI", "split": "oot", "value": 0.153, "ci_low": 0.1,
         "ci_high": 0.2, "evidence_id": "E-1"},
        {**base, "metric_id": "CAL-05", "name": "A/E", "split": "dev", "value": 1.2, "ci_low": None,
         "ci_high": None, "evidence_id": "E-2", "threshold_ref": None},
    ]  # fmt: skip
    files: dict[str, Any] = {"metrics.json": metrics, "parity.json": None}
    monkeypatch.setattr(vt, "read_json", lambda _run, name: files[name])

    class Store:
        def list_run(self, _run: str) -> list[Any]:
            return [type("E", (), {"id": "E-1", "display": "0.15"})()]

    monkeypatch.setattr(vt, "EvidenceStore", Store)
    [row] = vt.run_tests("R1")["STAB-01"]
    assert row["value"] == "0.15" and row["ci"] == ["0.1", "0.2"] and row["target"] == "< 0.10"
    assert row["excluded"] is None
    [cal] = vt.run_tests("R1")["CAL-05"]
    assert cal["excluded"] == "In sample: calibration is judged out of sample"


def test_a_result_reads_in_plain_words() -> None:
    air = {
        "metric_id": "FAIR-04", "name": "Adverse impact ratio: AGE_BAND=<25", "model_key": "m1", "value": 0.75,
        "rag": "Red", "details": {"quantity": "air", "attribute": "AGE_BAND", "group_value": "<25",
        "approval_rate": 0.514, "reference_group": "35-44", "reference_approval_rate": 0.684,
        "rag_note": "the whole 95% CI lies in the red band"},
    }  # fmt: skip
    row = vt.row(air, {})
    assert row["label"] == "Age band <25"
    assert row["note"] == "51.4% approved, against 68.4% for 35-44"
    assert row["why_rating"] == "the whole 95% CI lies in the red band"
    sens = {"metric_id": "SENS-02", "name": "Monotonicity", "model_key": "m1", "value": 54.0, "rag": "Red",
            "split": "holdout", "details": {"quantity": "accounts_pd_fell", "n": 6000}}  # fmt: skip
    assert vt.row(sens, {})["note"].startswith("54 of 6,000 accounts")
    bare = {"metric_id": "DISC-01", "name": "Gini", "model_key": "m1", "value": 0.5, "rag": "Green",
            "details": {"quantity": "air"}}  # fmt: skip
    assert vt.row(bare, {})["note"] is None  # numbers missing: no reading, never a guess


def test_every_test_says_what_it_checks_and_why() -> None:
    for title, about, why in vt.TESTS.values():
        assert title and about and why


def test_findings_get_a_plain_title_and_keep_a_validators_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    files: dict[str, Any] = {
        "findings.json": [
            {"id": "F-01", "source": "rule", "evidence_ids": ["E-1", "E-2"], "title": "FAIR-04 · 2 results flagged"},
            {"id": "F-02", "source": "drift", "drift_id": "DRIFT-01", "title": "documentation drift: cutoff"},
            {"id": "F-03", "source": "rule", "evidence_ids": ["E-1"], "title": "My title", "status": "edited"},
        ],
        "metrics.json": [{"evidence_id": "E-1", "metric_id": "FAIR-04"}, {"evidence_id": "E-2", "metric_id": "FAIR-04"}],
    }  # fmt: skip
    monkeypatch.setattr(vt, "read_json", lambda _run, name: files.get(name))
    drift = [
        {"id": "DRIFT-01", "category": "cutoff", "doc_says": "Cut-off 540.", "code_does": "Cut-off 520."}
    ]
    rows = [{"id": f["id"], "title": f["title"]} for f in files["findings.json"]]
    f1, f2, f3 = vt.explain("R1", rows, drift)
    assert f1["plain"] == {"title": "Adverse impact", "count": 2}
    assert f1["title"] == "FAIR-04 · 2 results flagged"  # the stored title is untouched
    assert f2["plain"] == {
        "title": "Document and code disagree: approval cut-off",
        "doc_says": "Cut-off 540.",
        "code_does": "Cut-off 520.",
    }
    assert f3["plain"] is None
