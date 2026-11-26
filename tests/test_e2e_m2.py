"""End-to-end M2 run in replay mode (I-53): the R application scorecard, scripted approvals, no API key.

Until cycle 1 no test replayed M2, so a prompt change could break its recording unnoticed. This file also holds the
guard rails' own test: remove one recorded answer and the degraded replay must be caught.
"""

from __future__ import annotations

import json
import shutil
import sys

import pytest
from replay_guard import CACHE, check_golden, degradation, replay

from mrf.audit import AuditLog

RUN_ID = "R-E2E-m2"  # no "-TEST-": it would collide with the TEST evidence prefix

pytestmark = pytest.mark.skipif(
    not (CACHE / "MANIFEST.yaml").exists(), reason="no complete recorded run in the cache yet"
)


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> dict:
    return replay("m2", RUN_ID, tmp_path_factory.mktemp("e2e-m2"))


def test_all_five_gates_in_order_and_completed(finished: dict) -> None:
    assert finished["gates"] == ["G1", "G2", "G3", "G4", "G5"]
    assert finished["state"]["status"] == "completed"


def test_protected_input_sets_the_floor_to_not_fit(finished: dict) -> None:
    op = finished["state"]["opinion"]
    assert op["floor"] == "not_fit" and op["chosen"] == "not_fit"  # foreign worker as an input (C11)


def test_replay_used_every_recorded_answer(finished: dict) -> None:
    assert degradation(finished, "m2") == []


def test_audit_chain_verifies(finished: dict) -> None:
    audit = AuditLog(db_path=finished["workdir"] / "factory.db", runs_dir=finished["workdir"] / "runs")
    assert audit.verify_chain().ok
    assert {a.gate.value for a in audit.approvals(RUN_ID)} == {"G1", "G2", "G3", "G4", "G5"}


@pytest.mark.skipif(
    sys.platform != "darwin", reason="snapshots are made on macOS; CI keeps the call and fallback guards"
)
@pytest.mark.parametrize("name", ["report.md", "model_doc.md"])
def test_outputs_match_the_golden_snapshots(finished: dict, name: str) -> None:
    check_golden(finished, "m2", RUN_ID, name)


def test_a_missing_recorded_answer_is_caught(finished: dict, tmp_path) -> None:
    """Remove the report's recorded answer: the run still completes (the fallback), but the guard must fail."""
    ledger = [
        json.loads(x) for x in (finished["run_dir"] / "outbound.jsonl").read_text().splitlines() if x.strip()
    ]
    key = next(e["cache_key"] for e in ledger if e["agent"] == "report")
    cache = tmp_path / "cache"
    shutil.copytree(CACHE, cache)
    answers = [p for p in cache.rglob("*.json") if p.stem == key]
    assert len(answers) == 1
    answers[0].unlink()
    (tmp_path / "work").mkdir()
    degraded = replay("m2", "R-E2E-m2-degraded", tmp_path / "work", cache_dir=cache)
    assert degraded["state"]["status"] == "completed"  # the silent fallback keeps the run going...
    problems = degradation(degraded, "m2")
    assert any("LLM calls replayed" in p for p in problems)  # ...but the guard sees the missing call
    assert any(
        "no recorded narrative" in p for p in problems
    )  # the data summary is labelled, and flagged here


def test_every_check_that_did_not_run_is_listed_with_its_reason(finished: dict) -> None:
    """I-34: M2 runs 14 of the toolkit's checks; the other 8 must appear under "Not tested", each with its reason."""
    md = (finished["run_dir"] / "report.md").read_text()
    section = md.split("**Not tested in this run.**")[1].split("\n## ")[0]
    for check in ("BENCH-01", "BT-02", "EXPL-02", "FAIR-03", "FAIR-LDA", "PMA-IMPACT", "SENS-02", "STAB-02"):
        line = next((x for x in section.splitlines() if check in x), "")
        assert "not run (" in line, f"{check} is missing from the Not tested list or has no reason"
    assert "produced no result" not in section  # every gap has a recorded reason
    assert "CAL-02" in section and "WoE monotonicity" in section  # in the toolkit, never wired (I-07)


def test_the_r_rebuild_fails_on_cut_then_passes_after_g3(finished: dict) -> None:
    """S1 (D-071): the literal port misses cut()'s right-closed default, R1 names it, and the fix passes L0-L4."""
    parity = json.loads((finished["run_dir"] / "parity.json").read_text())
    b = parity["runs"]["B"]
    assert (
        b["first_pass_status"] == "FAIL" and b["status"] == "PASS" and parity["runs"]["A"]["status"] == "PASS"
    )
    assert b["iterations"][0]["diagnosis"]["matches"][0]["gotcha_id"] == "R1"
    assert parity["legacy_program"]["language"] == "r"
    assert finished["state"]["parity"]["approved_by"]


def test_the_header_names_the_python_rebuild(finished: dict) -> None:
    """I-03 reversed by S1: M2 is now rebuilt, so the header names the rebuild next to the R legacy code."""
    header = (finished["run_dir"] / "report.md").read_text().split("## 1.")[0]
    assert "R legacy, Python rebuild" in header


def test_open_items_carry_the_owner_prefix_once(finished: dict) -> None:
    """I-11: the agent writes "OWNER INPUT REQUIRED: <question>" and the template adds the prefix again."""
    md = (finished["run_dir"] / "model_doc.md").read_text()
    assert "OWNER INPUT REQUIRED: OWNER INPUT REQUIRED" not in md and "- OWNER INPUT REQUIRED: " in md


def _reject_first_g2(gate: str, decisions: list[dict], visit: int) -> list[dict]:
    if gate == "G2" and visit == 1:
        return [{**decisions[0], "decision": "reject", "comment": ""}]
    return decisions


def test_a_g2_rejection_reruns_document_and_the_run_completes(tmp_path) -> None:
    """I-37: a G2 rejection reran Document with its own first-pass evidence in the prompt (a cache miss) and
    re-registered immutable evidence. Without a comment, the rerun must replay the first-pass answer and finish."""
    done = replay("m2", "R-E2E-m2-g2reject", tmp_path, tamper=_reject_first_g2)
    assert done["gates"].count("G2") == 2
    assert done["state"]["status"] == "completed" and done["state"]["rejections"]["G2"] == 1
    # half 1: the rerun prompt matched the first pass, so it replayed (no "needs record mode" detour, review A2-08)
    assert not any("record mode" in n for n in done["notices"])
    # half 2: the rerun registered its own evidence under P2- slugs instead of re-registering the first pass's
    from mrf.evidence.store import EvidenceStore

    store = EvidenceStore(db_path=done["workdir"] / "factory.db", runs_dir=done["workdir"] / "runs")
    refs = {e.ref for e in store.list_run("R-E2E-m2-g2reject")}
    assert any(r.startswith("DOC-GEN-P2-") for r in refs) and any(
        r.startswith("DOC-GENERATED-MODEL-DOC-P2-") for r in refs
    )
    # review A2-07 (I-70): coverage counts only the accepted draft, and each draft's document is kept as a copy
    cov = json.loads((done["run_dir"] / "coverage.json").read_text())
    doc_refs = {r for row in cov["rows"] for r in row["refs"] if r.startswith("DOC-GEN")}
    assert doc_refs and all(r.startswith(("DOC-GEN-P2-", "DOC-GENERATED-MODEL-DOC-P2-")) for r in doc_refs)
    copies = sorted(x.name for x in (done["run_dir"] / "evidence").glob("DOC-GENERATED-MODEL-DOC-*"))
    assert len(copies) == 2, copies


def _reject_g2_with_a_comment(gate: str, decisions: list[dict], visit: int) -> list[dict]:
    if gate == "G2" and visit == 1:
        return [{**decisions[0], "decision": "reject", "comment": "Expand D8 on the model's limitations."}]
    return decisions


def test_a_rejection_replay_cannot_serve_returns_to_the_gate_with_a_clear_message(tmp_path) -> None:
    """I-15: a comment changes the rerun's prompt, so replay has no answer. The run must not crash or stick: it
    returns to the same gate with the earlier draft and a notice that this path needs record mode."""
    done = replay("m2", "R-E2E-m2-g2comment", tmp_path, tamper=_reject_g2_with_a_comment)
    assert done["gates"].count("G2") == 2
    assert sum("record mode" in n for n in done["notices"]) == 1
    assert done["state"]["status"] == "completed"  # the reviewer then approved the earlier draft


def _reject_a_low_finding_at_g4(gate: str, decisions: list[dict], visit: int) -> list[dict]:
    if gate != "G4":
        return decisions
    d = decisions[0]
    return [
        {
            **d,
            "comment": "F-07 is a cosmetic note.",
            "edits": {**d["edits"], "findings": {"F-07": "rejected"}},
        }
    ]


def test_unrecorded_g4_choices_get_a_labelled_summary_written_from_data(tmp_path) -> None:
    """I-54: replay holds a narrative only for the recorded sign-offs. Rejecting a finding changes the report
    prompt, so the summary must come from data, labelled as such, never "Executive summary unavailable"."""
    done = replay("m2", "R-E2E-m2-g4other", tmp_path, tamper=_reject_a_low_finding_at_g4)
    assert done["state"]["status"] == "completed"
    md = (done["run_dir"] / "report.md").read_text()
    summary = md.split("## 1.")[1].split("## 2.")[0]
    assert (
        "No recorded narrative for these sign-offs" in summary and "Executive summary unavailable" not in md
    )
    assert "Not fit" in summary and "F-07" in summary  # the opinion and the rejected finding
    assert done["state"]["report"]["factcheck"]["free_numbers_in_final"] == 0  # counts come from evidence


def _reject_with_a_comment_at(target: str):
    def tamper(gate: str, decisions: list[dict], visit: int) -> list[dict]:
        if gate == target and visit == 1:
            return [{**decisions[0], "decision": "reject", "comment": "Tighten the wording of the findings."}]
        return decisions

    return tamper


@pytest.mark.parametrize("gate", ["G4", "G5"])
def test_a_g4_or_g5_rejection_comment_is_not_silently_ignored(gate: str, tmp_path) -> None:
    """I-14: the comment now reaches the rerun's prompt. Replay has no answer for it, so the run must come back to
    the gate with the record-mode notice, never fall back silently to rule text or a data summary."""
    done = replay("m2", f"R-E2E-m2-{gate.lower()}comment", tmp_path, tamper=_reject_with_a_comment_at(gate))
    assert done["gates"].count(gate) == 2
    assert sum("record mode" in n for n in done["notices"]) == 1
    assert done["state"]["status"] == "completed"
    assert degradation(done, "m2") == []  # after the notice, the reviewer approved the recorded outputs


def test_every_finding_carries_a_clause_and_a_recommendation(finished: dict) -> None:
    """Review A1-02: M2's recorded validator tagged clauses without the "SS-" prefix, so they were all dropped."""
    findings = finished["state"]["findings"]
    assert findings and all(f["ss123_refs"] and f["recommendation"] for f in findings)
    tier = next(f for f in findings if f["title"].lower().endswith("tier") or "tier" in f["title"].lower())
    assert "SS-1.3e" in tier["ss123_refs"]  # the agent's own tag survives next to the code floor


def test_a_rejection_comment_naming_a_signer_is_refused_at_g4(tmp_path) -> None:
    """Review A2-02: the name was blocked inside the rerun and the run stuck; the gate now refuses it up front."""

    def tamper(gate: str, decisions: list[dict], visit: int) -> list[dict]:
        if gate == "G4":
            return [
                {
                    **decisions[0],
                    "decision": "reject",
                    "comment": "Ask Demo Developer to tighten the wording.",
                }
            ]
        return decisions

    done = replay("m2", "R-E2E-m2-g4name", tmp_path, tamper=tamper)
    assert done["payload"]["gate"] == "G4" and "Do not name people" in done["payload"]["error"]


def _reject_at_g4(findings: dict[str, str], opinion: str):
    def tamper(gate: str, decisions: list[dict], visit: int) -> list[dict]:
        if gate != "G4":
            return decisions
        d = decisions[0]
        edits = {**d["edits"], "findings": findings, "opinion": opinion, "opinion_rationale": "Reviewed."}
        return [{**d, "comment": "Rejected after review of the evidence.", "edits": edits}]

    return tamper


def test_rejecting_the_critical_finding_widens_the_opinions_allowed(tmp_path) -> None:
    """I-12: the allowed opinions assumed every finding confirmed, so rejecting the Critical one never widened the
    choice. The gate now recomputes the floor from the findings the validator confirmed in this sign-off."""
    done = replay(
        "m2", "R-E2E-m2-g4widen", tmp_path, tamper=_reject_at_g4({"F-01": "rejected"}, "fit_with_conditions")
    )
    assert done["state"]["status"] == "completed"
    assert done["state"]["opinion"]["chosen"] == "fit_with_conditions"


def test_an_opinion_below_the_recomputed_floor_is_still_refused(tmp_path) -> None:
    done = replay(
        "m2", "R-E2E-m2-g4floor", tmp_path, tamper=_reject_at_g4({"F-07": "rejected"}, "fit_for_use")
    )
    assert done["payload"]["gate"] == "G4" and "more lenient than the floor" in done["payload"]["error"]


def test_a_rejection_replay_could_not_serve_is_marked_not_acted_on(tmp_path) -> None:
    """Review A2-04 (I-69): the rerun was logged as finished, and Appendix C read "reject: …" then "approve" as if the
    comment had been acted on."""
    from mrf.audit import AuditLog

    done = replay("m2", "R-E2E-m2-g2noted", tmp_path, tamper=_reject_g2_with_a_comment)
    audit = AuditLog(db_path=done["workdir"] / "factory.db", runs_dir=done["workdir"] / "runs")
    actions = [
        (r.event.action, r.event.stage.value if r.event.stage else None)
        for r in audit.records("R-E2E-m2-g2noted")
    ]
    assert ("stage.skipped", "document") in actions
    appendix = (done["run_dir"] / "report.md").read_text().split("## Appendix C")[1].split("## Appendix D")[0]
    g2_reject = next(x for x in appendix.splitlines() if x.startswith("| G2 ") and "reject" in x)
    assert "not acted on" in g2_reject


def test_the_rerun_notice_keeps_the_g4_replay_notice(tmp_path) -> None:
    """Review A2-11 (I-74): the rerun notice replaced G4's replay-mode notice; both must reach the reviewer."""
    done = replay("m2", "R-E2E-m2-g4both", tmp_path, tamper=_reject_with_a_comment_at("G4"))
    both = [n for n in done["notices"] if "record mode" in n and "Replay mode:" in n]
    assert len(both) == 1 and "what the agent is asked changed" in both[0]


def _edit_at_g4(description: str):
    def tamper(gate: str, decisions: list[dict], visit: int) -> list[dict]:
        if gate != "G4":
            return decisions
        d = decisions[0]
        return [{**d, "edits": {**d["edits"], "finding_text": {"F-01": {"description": description}}}}]

    return tamper


def test_a_finding_edited_at_g4_is_published_with_who_edited_it(tmp_path) -> None:
    """S10 (D-045): the independent validator rewrites a finding; numbers stay as evidence references."""
    first = replay("m2", "R-E2E-m2-g4edit-a", tmp_path / "a")["state"]["findings"][0]
    text = first["description"] + " The validator confirmed this against the development sample."
    done = replay("m2", "R-E2E-m2-g4edit", tmp_path / "b", tamper=_edit_at_g4(text))
    f01 = json.loads((done["run_dir"] / "findings.json").read_text())[0]
    assert f01["status"] == "edited" and f01["edited_by"] and f01["description"] == text
    assert "confirmed this against the development sample" in (done["run_dir"] / "report.md").read_text()


def test_a_typed_number_in_an_edited_finding_is_refused_at_g4(tmp_path) -> None:
    done = replay("m2", "R-E2E-m2-g4num", tmp_path, tamper=_edit_at_g4("The Gini fell to 0.31."))
    assert done["payload"]["gate"] == "G4" and "F-01 description" in done["payload"]["error"]
