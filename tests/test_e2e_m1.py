"""End-to-end M1 run in replay mode: five stages, five gates, scripted approvals, no API key.

Replays the Gemini answers recorded in tests/fixtures/llm_cache, so it is deterministic and free.
To re-record after a prompt change: uv run mrf run --model m1 --mode record \
    --approvals tests/fixtures/approvals/m1_demo.yaml
"""

from __future__ import annotations

import json
import re
import sys

import pytest
from replay_guard import CACHE, check_golden, degradation, replay

from mrf.audit import AuditLog

RUN_ID = "R-E2E-m1"  # no "-TEST-": it would collide with the TEST evidence prefix

# Written after a complete record run; until then there is nothing to replay.
pytestmark = pytest.mark.skipif(
    not (CACHE / "MANIFEST.yaml").exists(), reason="no complete recorded M1 run in the cache yet"
)


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> dict:
    return replay("m1", RUN_ID, tmp_path_factory.mktemp("e2e"))


def test_all_five_gates_in_order_and_completed(finished: dict) -> None:
    assert finished["gates"] == ["G1", "G2", "G3", "G4", "G5"]
    assert finished["state"]["status"] == "completed"
    signed = [(a["gate"], a["role"]) for a in finished["state"]["approvals"]]
    assert ("G1", "model_developer") in signed and ("G1", "independent_validator") in signed
    assert ("G4", "independent_validator") in signed and ("G5", "approver") in signed


def test_every_llm_call_was_replayed(finished: dict) -> None:
    costs = finished["state"]["costs"]
    assert costs, "the run made no LLM calls"
    assert all(c["cache_hit"] for c in costs)


def test_replay_used_every_recorded_answer(finished: dict) -> None:
    # a cache miss in Validate or Report falls back silently and logs no call (I-53)
    assert degradation(finished, "m1") == []


@pytest.mark.skipif(
    sys.platform != "darwin", reason="snapshots are made on macOS; CI keeps the call and fallback guards"
)
@pytest.mark.parametrize("name", ["report.md", "model_doc.md"])
def test_outputs_match_the_golden_snapshots(finished: dict, name: str) -> None:
    check_golden(finished, "m1", RUN_ID, name)


def test_scripted_sign_offs_are_labelled_and_untimed(finished: dict) -> None:
    # I-22: the demo's sign-offs come from a fixture, so they are labelled and carry no review time
    meta = json.loads((finished["run_dir"] / "run.json").read_text())
    assert meta["approvals"].startswith("scripted") and meta["cold_reviewer"] is False
    assert all(a["scripted"] and a["seconds_spent"] is None for a in finished["state"]["approvals"])
    md = (finished["run_dir"] / "report.md").read_text()
    assert "sign-offs: scripted" in md.splitlines()[5]  # the header's Run line
    assert "no review time was measured" in md.split("## Appendix C")[1].split("## Appendix D")[0]


def test_open_owner_questions_keep_documentation_items_partial(finished: dict) -> None:
    # I-35: M1's purpose failed the evidence check and its age input needs the owner's evidence (FAIR-07)
    cov = json.loads((finished["run_dir"] / "coverage.json").read_text())
    rows = {r["id"]: r for r in cov["rows"]}
    assert rows["SS-1.2c1"]["label"] == "Partial" and "open OWNER INPUT" in rows["SS-1.2c1"]["note"]
    assert rows["SS-3.2b"]["label"] == "Partial"
    assert cov["documentation"]["numerator"] < cov["documentation"]["denominator"]


def test_inventory_tier_is_computed_not_claimed(finished: dict) -> None:
    inv = finished["state"]["inventory"]
    assert inv["tier"] == 1  # the legacy inventory claims Tier 3


def test_parity_demo_story(finished: dict) -> None:
    p = finished["state"]["parity"]
    assert p["first_pass"] == "FAIL"  # literal port: SAS models P(bad=0) by default (D-015)
    assert p["gotcha"] == "G1" and p["confidence"] >= 0.9
    assert p["decisions_reversed"] > 0
    assert p["status"] == "passed" and p["approved_by"] == "Demo Developer"
    assert p["run_a"] == "PASS"


def test_opinion_respects_code_floor(finished: dict) -> None:
    op = finished["state"]["opinion"]
    assert op["reviewer"] == "Demo Validator"
    order = ["fit_for_use", "fit_with_conditions", "fit_for_restricted_use", "not_fit"]
    assert order.index(op["chosen"]) >= order.index(op["floor"])


def test_report_has_no_free_numbers_and_no_compliance_claim(finished: dict) -> None:
    report = finished["state"]["report"]
    md = (finished["workdir"] / "runs" / RUN_ID / "report.md").read_text()
    assert report["factcheck"]["free_numbers_in_final"] == 0
    assert "compliant" not in md.lower()
    assert re.search(r"\d+ of \d+", report["coverage"]["display"])  # coverage % always has its denominator
    assert report["released_by"] == "Demo Approver"
    assert "{{E:" not in md  # every placeholder was filled from the evidence store


def test_audit_chain_verifies(finished: dict) -> None:
    audit = AuditLog(db_path=finished["workdir"] / "factory.db", runs_dir=finished["workdir"] / "runs")
    assert audit.verify_chain().ok
    assert {a.gate.value for a in audit.approvals(RUN_ID)} == {"G1", "G2", "G3", "G4", "G5"}


def test_outbound_ledger_has_no_row_level_data(finished: dict) -> None:
    ledger = finished["workdir"] / "runs" / RUN_ID / "outbound.jsonl"
    entries = [json.loads(x) for x in ledger.read_text().splitlines() if x.strip()]
    assert entries and not any(e["sent_to_provider"] for e in entries)  # replay: nothing left the machine
    allowed = {"instruction", "code", "document", "schema", "aggregates", "evidence", "chars"}
    assert all(set(e["manifest"]) <= allowed for e in entries)  # code, schemas, aggregates only (C13)


def test_open_items_carry_the_owner_prefix_once(finished: dict) -> None:
    """I-11: the agent writes "OWNER INPUT REQUIRED: <question>" and the template adds the prefix again."""
    md = (finished["run_dir"] / "model_doc.md").read_text()
    assert "OWNER INPUT REQUIRED: OWNER INPUT REQUIRED" not in md and "- OWNER INPUT REQUIRED: " in md


def test_every_finding_carries_a_clause_and_a_recommendation(finished: dict) -> None:
    """I-55 (and review A1-02): code supplies a clause floor and a recommendation for every finding."""
    findings = finished["state"]["findings"]
    assert findings and all(f["ss123_refs"] and f["recommendation"] for f in findings)
    drift = [f for f in findings if f["source"] == "drift"]
    assert drift and all(
        "SS-3.5a" in f["ss123_refs"] for f in drift
    )  # spec 01 maps the drift register to 3.5(a)
    md = (finished["run_dir"] / "report.md").read_text()
    assert "| **documentation drift" not in md  # titles start with a capital letter in the table


def test_all_sixteen_documentation_labels_are_pinned(finished: dict) -> None:
    """Review A1-04/A1-05: the documentation score is pinned item by item, not only as numerator < denominator."""
    cov = json.loads((finished["run_dir"] / "coverage.json").read_text())
    docs = {r["id"]: r for r in cov["rows"] if r["assessable"] == "documentation"}
    partial = {
        "SS-1.2c1",
        "SS-1.2c4",
        "SS-2.4",
        "SS-3.2b",
        "SS-3.4",
        "SS-5.1",
    }  # purpose, two scripted sign-off items, the age question; the open adjustment and override drift (D-058)
    assert len(docs) == 16 and {k for k, r in docs.items() if r["label"] == "Partial"} == partial
    assert all(r["label"] == "Evidenced" for k, r in docs.items() if k not in partial)
    assert all(docs[k]["note"] for k in partial)  # every Partial says why


def test_the_report_logs_every_narrative_draft_it_checked(finished: dict) -> None:
    """Review A3-14 (I-80): M1's replay calls the Report agent twice, but its log showed one attempt."""
    report_calls = sum(c["agent"] == "report" for c in finished["state"]["costs"])
    log = json.loads((finished["run_dir"] / "factcheck.json").read_text())
    attempts = {e["attempt"] for e in log["entries"] if e["stage"].startswith("report")}
    assert len(attempts) == report_calls + 1  # each draft, plus the published text


def test_drift_findings_carry_their_drift_id_and_code_written_recommendations(finished: dict) -> None:
    """I-93 and review D-057 (R-02, R-04, R-10; D-058): every drift finding names its drift item, and code writes
    its recommendation, so no report advises writing an undocumented adjustment into the document as it stands."""
    category = {d["id"]: d["category"] for d in finished["state"]["drift"]}
    drift = [f for f in finished["state"]["findings"] if f["source"] == "drift"]
    assert drift and all(f.get("drift_id") in category for f in drift)
    rec = {category[f["drift_id"]]: f["recommendation"] for f in drift}
    assert rec["adjustment"].startswith("Record the post-model adjustment as unapproved")
    assert rec["override"].startswith("Record the override rules as unapproved")
    assert rec["cutoff"].startswith("The model owner decides whether the code or the document")
    assert all("match" not in r.lower() for r in rec.values())


def test_the_report_leads_with_the_risks_caught(finished: dict) -> None:
    """Jury N-J8: the expired overlay that changes 897 decisions was buried in the report. A box written by code
    from the evidence now opens it; its numbers are evidence placeholders, filled with footnotes."""
    md = (finished["run_dir"] / "report.md").read_text()
    box = md.split("**Key findings (written by code from the evidence):**")[1].split("\n## 1.")[0]
    assert "post-model adjustment" in box and "897" in box  # the overlay, with its evidence-filled count
    assert "19,831" in box and "Tier 1" in box and "Tier 3" in box  # the parity reversal and the tier claim
    assert "{{E:" not in box and "[^" in box  # every number is filled from evidence, with its footnote


def test_every_gate_line_says_who_produced_it(finished: dict) -> None:
    """I-108: the Run page groups each gate's lines by who produced them, so every line carries the stage's tag,
    an agent's draft is never tagged as a code result, and G3's plain-English summary is marked as the agent's."""
    for p in finished["payloads"]:
        assert len(p["item_sources"]) == len(p["items"]), p["gate"]
        assert set(p["item_sources"]) <= {"agent", "code", "check", "file"}, p["gate"]
        for item, source in zip(p["items"], p["item_sources"], strict=True):
            if "LLM" in item:
                assert source == "agent", (p["gate"], item)
    by_gate = {p["gate"]: p for p in finished["payloads"]}
    g1 = dict(zip(by_gate["G1"]["items"], by_gate["G1"]["item_sources"], strict=True))
    assert [s for i, s in g1.items() if i.startswith("Inputs")] == ["code"]
    assert [s for i, s in g1.items() if i.startswith("Tier rule")] == ["code"]
    assert [s for i, s in g1.items() if "claimed, untrusted" in i] == ["check"]
    assert by_gate["G3"]["summary_source"] == "agent"
    assert {s for s in by_gate["G4"]["item_sources"]} <= {"agent", "code"}


def test_the_g3_summary_is_the_rendered_text_not_raw_placeholders(finished: dict) -> None:
    """I-109: G3 showed the agent's raw text, with "{{E:PAR-B-IT1-REVERSED}}" where code puts 19,831, and the raw
    "[E:...]" citations. The gate now shows the rendered sentence: numbers inserted by code, citations as notes."""
    g3 = next(p for p in finished["payloads"] if p["gate"] == "G3")
    assert "{{" not in g3["summary"] and "[E:" not in g3["summary"], g3["summary"][:300]
    assert "19,831" in g3["summary"]


def test_red_test_lines_name_the_group_once(finished: dict) -> None:
    """I-108: G4's red-test lines repeated the group ("AGE_BAND=<25 AGE_BAND=<25"); the metric name already has it."""
    g4 = next(p for p in finished["payloads"] if p["gate"] == "G4")
    reds = [i for i in g4["items"] if i.startswith("Red test")]
    assert reds
    assert not any(r.count("AGE_BAND=<25") > 1 or "AGE_BAND AGE_BAND" in r for r in reds), reds


def test_no_gate_shows_a_raw_placeholder_or_citation(finished: dict) -> None:
    """I-109, widened after review R02: no gate a person reads carries "{{E:...}}" or "[E:...]"."""
    for p in finished["payloads"]:
        for text in [p.get("summary", ""), *p.get("items", []), *p.get("warnings", [])]:
            assert "{{" not in text and "[E:" not in text, (p["gate"], text[:200])


def test_g1_shows_a_withheld_draft_as_a_point_to_check(finished: dict) -> None:
    """Cold read and review R06: code's withhold marker read like a crash under "Agents draft"."""
    g1 = finished["payloads"][0]
    by = dict(zip(g1["items"], g1["item_sources"], strict=True))
    withheld = [i for i in by if i.startswith("Purpose")]
    assert withheld and "withheld" in withheld[0] and by[withheld[0]] == "check"
    # the question the "1 question(s)" warning counts is shown, as the agent's words
    assert any(i.startswith("Owner question") and s == "agent" for i, s in by.items())


def test_g3_shows_the_real_fix_and_the_denominator(finished: dict) -> None:
    """Cold read: G3's diff stopped at line 16, before the fix (lines 19 to 26), and 19,831 had no total."""
    g3 = next(p for p in finished["payloads"] if p["gate"] == "G3")
    assert any("_event = float(np.unique" in i for i in g3["items"])
    assert any("19,831 of 30,000 decisions" in i for i in g3["items"])
    assert not any(i.startswith("Detector G") for i in g3["items"])  # "Detector G1" read like Gate G1


def test_held_out_and_edge_cases_run_after_g3(finished: dict) -> None:
    """S2 (D-072): the held-out split passes; every edge case matches the R emulation except the missing-input
    cases, which are reported as not verified against SAS (the emulation lacks SAS's missing-value rules)."""
    checks = json.loads((finished["run_dir"] / "parity.json").read_text())["checks"]
    assert checks["held_out"]["status"] == "PASS" and checks["held_out"]["seed"] == 7
    edge = checks["edge_cases"]
    assert edge["status"] == "PASS" and edge["n_match"] == edge["n_cases"] and edge["n_not_verified"] == 7
