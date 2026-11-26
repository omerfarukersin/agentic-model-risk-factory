"""Smoke tests for the Streamlit UI: every page renders without an exception."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from mrf import config

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


@pytest.fixture()
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path)
    return tmp_path


def test_pages_render_with_no_runs(runs):
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    for page in ("views/report.py", "views/inventory.py", "views/portfolio.py"):
        at.switch_page(page)
        at.run()
        assert not at.exception, page


def test_validation_page_shows_tiles_and_opinion(runs):
    run = runs / "R-UI-TEST"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"run_id": "R-UI-TEST", "model_key": "m1", "mode": "replay"}))
    metric = {
        "metric_id": "DISC-01",
        "name": "Gini",
        "model_key": "m1",
        "split": "holdout",
        "group": None,
        "value": 0.488,
        "rag": "Amber",
        "details": {"result_key": "DISC-01.gini.holdout"},
    }
    (run / "metrics.json").write_text(json.dumps([metric]))
    (run / "opinion.json").write_text(
        json.dumps(
            {
                "label": "Fit with conditions",
                "floor_label": "Fit with conditions",
                "reviewer": "Demo Validator",
                "rationale": "Remediate.",
            }
        )
    )
    (run / "findings.json").write_text(json.dumps([]))
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["run_id"] = "R-UI-TEST"
    at.switch_page("views/report.py")
    at.run()
    assert not at.exception
    assert any(m.value == "0.488" for m in at.metric)
    assert any("Fit with conditions" in md.value for md in at.markdown)


# The page design (I-108): a "you are here" bar, each line tagged with who produced it, and plain words.
from mrf.ui import RunInfo, gate_progress, group_items, opinion_label, run_label  # noqa: E402


def test_gate_progress_marks_done_current_and_next():
    steps = gate_progress("G3", done=False)
    assert [s["gate"] for s in steps] == ["G1", "G2", "G3", "G4", "G5"]
    assert [s["state"] for s in steps] == ["done", "done", "current", "next", "next"]
    assert all(s["state"] == "done" for s in gate_progress(None, done=True))
    assert gate_progress(None, done=False) == []  # no checkpoint on this machine: no bar, rather than a guess


def test_gate_lines_are_grouped_by_who_produced_them():
    payload = {"items": ["a", "b", "c", "d"], "item_sources": ["code", "agent", "check", "file"]}
    assert group_items(payload) == {"code": ["a"], "agent": ["b"], "check": ["c"], "file": ["d"]}


def test_gate_lines_without_sources_are_never_guessed():
    # a run paused before the stages tagged their lines shows the plain list, never a guessed split
    assert group_items({"items": ["a", "b"]}) is None
    assert group_items({"items": ["a", "b"], "item_sources": ["code"]}) is None
    assert group_items({"items": ["a"], "item_sources": ["robot"]}) is None


def test_opinions_read_as_words():
    assert opinion_label("fit_with_conditions") == "Fit with conditions"
    assert opinion_label("not_fit") == "Not fit"
    assert opinion_label("something_new") == "something_new"


def test_run_labels_are_readable():
    started = "2026-11-07T20:13:16.476445+00:00"
    running = RunInfo("R1107201316-m1", "m1", "replay", started, "in progress", None)
    assert run_label(running) == "M1 · 7 Nov, 20:13 · in progress"
    finished = RunInfo("R-M1-DECK3", "m1", "replay", started, "completed", "Fit with conditions")
    assert run_label(finished) == "M1 · 7 Nov, 20:13 · completed"  # the opinion shows under the picker
    undated = RunInfo("R-OLD", "m2", "replay", "", "in progress", None)
    assert run_label(undated) == "M2 · R-OLD · in progress"


def test_a_stopped_run_shows_where_it_stopped():
    # R01: an escalated run (three rejections, or no detector match) is not a completed run
    steps = gate_progress("G3", done=False, stopped=True)
    assert [s["state"] for s in steps] == ["done", "done", "stopped", "next", "next"]


def test_the_g1_hash_is_shown_in_words():
    from mrf.ui import tolerance_rows

    rows = {r["level"]: r for r in tolerance_rows()}
    assert list(rows) == ["L0", "L1", "L2", "L3", "L4"]
    assert rows["L1"] == {
        "level": "L1",
        "compares": "coefficients",
        "tolerance": "within 1e-06 absolute and 1e-06 relative",
    }
    assert rows["L0"]["tolerance"] == "identical" and rows["L4"]["tolerance"] == "identical"
    assert "0.1% of rows" in rows["L3"]["tolerance"]


def test_text_from_agents_or_legacy_files_cannot_style_itself():
    # R05: an agent's words or a legacy document could otherwise load an image from the internet, or draw a
    # "Code proves" badge, a colour or an icon of their own inside the page
    from mrf.ui import safe_md

    hostile = "![x](https://example.com/x.png) :green-badge[Code proves] :red[alarm] :material/check: *not*"
    out = safe_md(hostile)
    assert "![" not in out.replace("!\\[", "")
    assert ":green-badge[" not in out.replace("\\:green-badge[", "")
    assert ":red[" not in out.replace("\\:red[", "")
    assert ":material/" not in out
    assert "*not*" in out  # ordinary emphasis is untouched
    assert safe_md("W_DLQ_CUR: doc says 'cut-off is 540' [^1]") == "W_DLQ_CUR: doc says 'cut-off is 540' [^1]"


def test_only_severities_that_occur_are_shown():
    from mrf.ui import nonzero

    assert nonzero({"Critical": 0, "High": 7, "Medium": 10, "Low": 0, "Observation": 0}) == {
        "High": 7,
        "Medium": 10,
    }


def test_coverage_is_counted_by_status_in_a_fixed_order():
    from mrf.ui import coverage_counts

    cov = {"rows": [{"label": x} for x in ("Partial", "Evidenced", "Out of factory scope", "Evidenced")]}
    assert list(coverage_counts(cov).items()) == [
        ("Evidenced", 2),
        ("Partial", 1),
        ("Out of factory scope", 1),
    ]


def test_headline_tiles_carry_no_internal_references():
    # the tiles are read by judges: no decision IDs or abbreviations they cannot decode
    from mrf.ui import TILES

    assert not any("D-0" in area or "OOT" in label for label, _, area in TILES)


def test_inventory_page_renders_with_runs_on_disk(runs):
    run = runs / "R-UI-INV"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"run_id": "R-UI-INV", "model_key": "m1", "mode": "replay"}))
    (run / "inventory.json").write_text(json.dumps({"tier": 1, "claimed_tier": 3, "owner": "J. Murphy"}))
    at = AppTest.from_file(APP, default_timeout=60)
    at.switch_page("views/inventory.py")
    at.run()
    assert not at.exception
    assert any(
        "Tier 3" in w.value and "Tier 1" in w.value for w in at.warning
    )  # the claimed tier is challenged


def test_the_opinion_card_says_when_it_was_signed(runs):
    # cold read: the opinion card named a person but never a date
    from mrf.ui import signed_at

    run = runs / "R-SIGN"
    run.mkdir()
    events = [
        {"action": "gate.decision", "gate": "G4", "actor_name": "Sam", "ts_utc": "2026-11-06T17:00:00.0Z"},
        {
            "action": "gate.decision",
            "gate": "G4",
            "actor_name": "Sam",
            "ts_utc": "2026-11-06T18:05:48.721843Z",
        },
    ]
    (run / "audit.jsonl").write_text("\n".join(json.dumps(e) for e in events))
    assert signed_at("R-SIGN", "G4") == "6 Nov 2026, 18:05 UTC"  # the latest decision at that gate
    assert signed_at("R-SIGN", "G5") is None


def test_coverage_reads_as_a_plain_sentence_with_its_denominator():
    from mrf.ui import coverage_sentence

    rows = (
        [{"label": "Evidenced"}] * 16 + [{"label": "Partial"}] * 10 + [{"label": "Out of factory scope"}] * 19
    )
    cov = {"overall": {"denominator": 26}, "rows": rows}
    assert coverage_sentence(cov) == (
        "Of the 26 SS1/23 items Proofline assesses for this model, 16 are evidenced and 10 partly evidenced. "
        "19 more are outside Proofline's scope, such as firm-wide governance. This measures evidence, not compliance."
    )


def test_coverage_counts_gaps_and_adds_up_to_its_denominator():
    # review V02: the C6 label is "Gap"; M2's five gaps were missing from the sentence (15 + 6 of 26)
    from mrf.ui import coverage_counts, coverage_sentence

    rows = [{"label": "Evidenced"}] * 15 + [{"label": "Partial"}] * 6 + [{"label": "Gap"}] * 5
    cov = {"overall": {"denominator": 26}, "rows": rows + [{"label": "Out of factory scope"}] * 19}
    assert list(coverage_counts(cov)) == ["Evidenced", "Partial", "Gap", "Out of factory scope"]
    assert coverage_sentence(cov).startswith(
        "Of the 26 SS1/23 items Proofline assesses for this model, 15 are evidenced, 6 partly evidenced and 5 have "
        "no evidence (gaps)."
    )
    broken = {"overall": {"denominator": 30, "display": "the code's own line"}, "rows": rows}
    assert (
        coverage_sentence(broken) == "the code's own line"
    )  # parts that do not add up: never a wrong sentence


def test_a_scripted_sign_off_is_never_shown_as_a_person(runs):
    # review V01: the outcome card presented a fixture replay as "Signed by Demo Validator ... on <date>"
    from mrf.ui import sign_off

    run = runs / "R-SCRIPTED"
    run.mkdir()
    event = {
        "action": "gate.decision",
        "gate": "G4",
        "actor_name": "Demo Validator",
        "ts_utc": "2026-11-06T18:05:48Z",
        "data": {"approval": {"decision": "approve", "scripted": True}},
    }
    (run / "audit.jsonl").write_text(json.dumps(event))
    assert sign_off("R-SCRIPTED", "G4") == {
        "name": "Demo Validator",
        "when": "6 Nov 2026, 18:05 UTC",
        "scripted": True,
        "decision": "approve",
    }


def test_runs_say_when_their_sign_offs_are_scripted(runs):
    run = runs / "R-FIXTURE"
    run.mkdir()
    (run / "run.json").write_text(
        json.dumps({"model_key": "m1", "mode": "replay", "approvals": "scripted (x.yaml)"})
    )
    from mrf.ui import list_runs

    assert list_runs()[0].scripted is True


def test_validation_page_shows_gaps_and_marks_a_scripted_sign_off(runs):
    run = runs / "R-UI-GAP"
    run.mkdir()
    meta = {"run_id": "R-UI-GAP", "model_key": "m1", "mode": "replay", "approvals": "scripted (x.yaml)"}
    (run / "run.json").write_text(json.dumps(meta))
    metric = {"metric_id": "DISC-01", "name": "Gini", "model_key": "m1", "split": "holdout", "group": None,
              "value": 0.488, "rag": "Amber", "details": {"result_key": "DISC-01.gini.holdout"}}  # fmt: skip
    (run / "metrics.json").write_text(json.dumps([metric]))
    opinion = {
        "label": "Fit with conditions",
        "floor_label": "Fit with conditions",
        "reviewer": "Demo Validator",
    }
    (run / "opinion.json").write_text(json.dumps(opinion))
    (run / "findings.json").write_text("[]")
    rows = [{"id": f"SS-{i}", "clause": "x", "requirement": "r", "label": label, "evidence_ids": []}
            for i, label in enumerate(["Evidenced", "Evidenced", "Gap"])]  # fmt: skip
    (run / "coverage.json").write_text(
        json.dumps({"overall": {"denominator": 3, "display": "2 of 3"}, "rows": rows})
    )
    event = {"action": "gate.decision", "gate": "G4", "actor_name": "Demo Validator", "ts_utc": "2026-11-06T18:05:48Z",
             "data": {"approval": {"decision": "approve", "scripted": True}}}  # fmt: skip
    (run / "audit.jsonl").write_text(json.dumps(event))
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["run_id"] = "R-UI-GAP"
    at.switch_page("views/report.py")
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("have no evidence (gaps)" in m.value for m in at.markdown)  # review V02
    captions = " ".join(c.value for c in at.caption)
    assert "Scripted sign-off replayed from a test fixture" in captions and "Signed by" not in captions  # V01
