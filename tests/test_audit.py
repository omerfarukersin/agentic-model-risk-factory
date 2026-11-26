from __future__ import annotations

import json
import sqlite3

import pytest

from mrf.audit import (
    GENESIS_HASH,
    Action,
    ApprovalError,
    AuditEvent,
    AuditLog,
    GateRoleError,
    SeparationOfDutiesError,
    load_jsonl,
    verify_jsonl,
)
from mrf.schemas import Approval, Finding, Gate, GateDecision, GateDecisionKind, Role, Severity, Stage

RUN = "0007"
APPROVE, EDIT, REJECT = GateDecisionKind.APPROVE, GateDecisionKind.EDIT, GateDecisionKind.REJECT


@pytest.fixture
def log(tmp_path) -> AuditLog:
    return AuditLog(tmp_path / "factory.db", runs_dir=tmp_path / "runs")


def approval(gate: Gate, role: Role, reviewer: str, decision=APPROVE, **kw) -> Approval:
    return Approval(gate=gate, role=role, reviewer=reviewer, decision=decision, **kw)


def fill(log: AuditLog, n: int = 5, run: str = RUN) -> None:
    for i in range(n):
        log.append(AuditEvent(run_id=run, action=Action.NOTE, data={"i": i}))


def raw(log: AuditLog) -> sqlite3.Connection:
    return sqlite3.connect(log.db_path)


def test_append_builds_a_valid_chain(log):
    assert log.head() == (0, GENESIS_HASH)
    first = log.append(
        AuditEvent(run_id=RUN, action=Action.RUN_STARTED, data={"model_key": "m1", "mode": "replay"})
    )
    assert first.seq == 1 and first.run_seq == 1 and first.prev_hash == GENESIS_HASH
    second = log.append({"run_id": "0008", "action": "note"})
    third = log.append(AuditEvent(run_id=RUN, action=Action.STAGE_STARTED, stage=Stage.DISCOVER))
    assert second.prev_hash == first.row_hash and third.prev_hash == second.row_hash
    assert (third.seq, third.run_seq) == (3, 2)
    report = log.verify_chain()
    assert report.ok and report.rows == 3 and report.head == third.row_hash == log.head()[1]
    assert [r.event.action for r in log.records(RUN)] == ["run.started", "stage.started"]
    assert len(log.records(action="note")) == 1


def test_triggers_make_the_table_append_only(log):
    fill(log, 2)
    conn = raw(log)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE audit SET action = 'x' WHERE seq = 1")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM audit WHERE seq = 1")


def test_hash_chain_detects_a_changed_row(log):
    fill(log, 5)
    assert log.verify_chain().ok
    conn = raw(log)
    conn.execute("DROP TRIGGER audit_no_update")  # a tamperer with raw database access
    conn.execute("UPDATE audit SET event_json = replace(event_json, '\"i\":2', '\"i\":9') WHERE seq = 3")
    conn.commit()
    report = log.verify_chain()
    assert not report.ok and report.first_bad_seq == 3
    assert any("row was changed" in p for p in report.problems)


def test_hash_chain_detects_a_deleted_row_and_column_edits(log):
    fill(log, 5)
    conn = raw(log)
    conn.execute("DROP TRIGGER audit_no_delete")
    conn.execute("DROP TRIGGER audit_no_update")
    conn.execute("DELETE FROM audit WHERE seq = 2")
    conn.commit()
    report = log.verify_chain()
    assert not report.ok and report.first_bad_seq == 3
    assert any("prev_hash" in p for p in report.problems) and any("gap" in p for p in report.problems)

    other = AuditLog(log.db_path.parent / "other.db")
    fill(other, 2)
    c2 = raw(other)
    c2.execute("DROP TRIGGER audit_no_update")
    c2.execute("UPDATE audit SET action = 'stage.finished' WHERE seq = 2")  # hashed JSON left untouched
    c2.commit()
    assert any("indexed columns" in p for p in other.verify_chain().problems)


def test_external_anchor_detects_truncation(log):
    fill(log, 4)
    seq, head = log.head()
    conn = raw(log)
    conn.execute("DROP TRIGGER audit_no_delete")
    conn.execute("DELETE FROM audit WHERE seq = 4")
    conn.commit()
    assert log.verify_chain().ok  # a cut at the end leaves a valid chain...
    report = log.verify_chain(expected_head=head)  # ...which only an anchor recorded elsewhere reveals
    assert not report.ok and "anchor" in report.problems[-1] and seq == 4


def test_g3_and_g4_reviewers_must_differ(log):
    log.record_approval(RUN, approval(Gate.G3, Role.MD, "Omer Ersin", seconds_spent=120))
    for same in ("Omer Ersin", "  omer   ersin ", "OMER ERSIN"):
        with pytest.raises(SeparationOfDutiesError, match="must differ"):
            log.record_approval(RUN, approval(Gate.G4, Role.IV, same))
    assert log.approvals(RUN, Gate.G4) == []  # nothing was recorded for the refused decisions
    log.record_approval(RUN, approval(Gate.G4, Role.IV, "Aoife Byrne"))
    assert [a.reviewer for a in log.approvals(RUN)] == ["Omer Ersin", "Aoife Byrne"]
    # a later G3 decision by the G4 reviewer is refused as well
    with pytest.raises(SeparationOfDutiesError):
        log.record_approval(RUN, approval(Gate.G3, Role.MD, "Aoife Byrne", decision=EDIT))
    # the check is per run
    log.record_approval("0008", approval(Gate.G3, Role.MD, "Aoife Byrne"))
    assert log.verify_chain().ok


def test_g4_reviewer_never_signed_as_model_developer(log):
    """I-104: a G1 or G2 model-developer sign-off bars that person from G4, as G3 does."""
    log.record_approval(RUN, approval(Gate.G1, Role.MD, "Jose Anaya"))
    log.record_approval(RUN, approval(Gate.G3, Role.MD, "Omer Ersin"))
    with pytest.raises(SeparationOfDutiesError, match="must differ"):
        log.record_approval(RUN, approval(Gate.G4, Role.IV, "jose anaya"))
    log.record_approval(RUN, approval(Gate.G4, Role.IV, "Ganavi Karthikeyan"))


def test_g4_needs_a_recorded_g3_first(log):
    with pytest.raises(SeparationOfDutiesError, match="G3 decision first"):
        log.record_approval(RUN, approval(Gate.G4, Role.IV, "Aoife Byrne"))


@pytest.mark.parametrize(
    "gate,role",
    [(Gate.G1, Role.AP), (Gate.G2, Role.IV), (Gate.G3, Role.IV), (Gate.G4, Role.MD), (Gate.G5, Role.IV)],
)
def test_role_must_be_allowed_at_the_gate(log, gate, role):
    with pytest.raises(GateRoleError):
        log.record_approval(RUN, approval(gate, role, "Someone Real"))


@pytest.mark.parametrize("name", ["", "   ", "agent", "System", "auto", "LLM"])
def test_a_named_human_is_required(log, name):
    with pytest.raises(ApprovalError):
        log.record_approval(RUN, approval(Gate.G2, Role.MD, name))


def test_g1_needs_both_the_md_and_the_iv(log):
    log.record_approval(RUN, approval(Gate.G1, Role.MD, "Omer Ersin"))
    assert not log.gate_signed(RUN, Gate.G1)
    log.record_approval(RUN, approval(Gate.G1, Role.IV, "Aoife Byrne", artifact_sha256="ab" * 32))
    assert log.gate_signed(RUN, "G1")
    log.record_approval(
        RUN, approval(Gate.G1, Role.IV, "Aoife Byrne", decision=REJECT, comment="tier too low")
    )
    assert log.gate_status(RUN, Gate.G1) == {Role.MD: APPROVE, Role.IV: REJECT}
    assert not log.gate_signed(RUN, Gate.G1)


def test_g4_approval_is_blocked_by_undecided_high_or_critical_findings(log):
    log.record_approval(RUN, approval(Gate.G3, Role.MD, "Omer Ersin"))
    draft = Finding(id="F-M1-001", model_key="m1", severity=Severity.HIGH, title="t", description="d")
    with pytest.raises(ApprovalError, match="F-M1-001"):
        log.record_approval(RUN, approval(Gate.G4, Role.IV, "Aoife Byrne"), findings=[draft])
    confirmed = draft.model_copy(update={"status": "confirmed"})
    low = Finding(id="F-M1-002", model_key="m1", severity=Severity.LOW, title="t", description="d")
    log.record_approval(RUN, approval(Gate.G4, Role.IV, "Aoife Byrne"), findings=[confirmed, low])


def test_gate_decisions_only_enter_through_record_approval(log):
    with pytest.raises(ApprovalError, match="record_approval"):
        log.append(AuditEvent(run_id=RUN, action=Action.GATE_DECISION, actor_name="x"))


def test_approval_fields_are_stored_and_dict_payloads_accepted(log):
    resume = GateDecision(
        gate=Gate.G2,
        role=Role.MD,
        reviewer="Omer Ersin",
        decision=EDIT,
        comment="tightened the limitations section",
        edits={"D8": {"before": "a", "after": "b"}},
        seconds_spent=95.5,
    ).model_dump(mode="json")  # how it travels through Command(resume=...) (D-024)
    rec = log.record_approval(RUN, resume, model_id="m1", stage=Stage.DOCUMENT)
    ev = rec.event
    assert (ev.actor_type, ev.actor_name, ev.role, ev.gate) == ("human", "Omer Ersin", Role.MD, Gate.G2)
    assert ev.seconds_spent == 95.5 and ev.rationale == "tightened the limitations section"
    assert ev.data["decision"] == "edit" and ev.data["edit_diff"] == {"D8": {"before": "a", "after": "b"}}
    [stored] = log.approvals(RUN, Gate.G2)
    assert stored.edits == {"D8": {"before": "a", "after": "b"}} and stored.seconds_spent == 95.5
    log.record_approval(RUN, GateDecision(gate=Gate.G5, role=Role.AP, reviewer="Ciara", decision=APPROVE))
    assert log.gate_signed(RUN, Gate.G5)


def test_export_jsonl_per_run_and_standalone_verification(log, tmp_path):
    log.append(AuditEvent(run_id=RUN, action=Action.RUN_STARTED, data={"model_key": "m1"}))
    log.append(AuditEvent(run_id="0008", action=Action.NOTE))
    log.record_approval(RUN, approval(Gate.G3, Role.MD, "Omer Ersin", seconds_spent=60))
    log.append(
        AuditEvent(run_id=RUN, action=Action.STAGE_FINISHED, stage=Stage.REPORT, data={"seconds": 3.5})
    )
    path = log.export_jsonl(RUN)
    assert path == tmp_path / "runs" / RUN / "audit.jsonl"
    lines = [json.loads(x) for x in path.read_text().splitlines()]
    assert [x["run_seq"] for x in lines] == [1, 2, 3] and {x["run_id"] for x in lines} == {RUN}
    assert {"prev_hash", "row_hash", "seq", "event_id", "ts_utc", "action"} <= set(lines[0])
    assert verify_jsonl(path).ok
    records = load_jsonl(path)
    assert records == log.records(RUN)

    lines[1]["actor_name"] = "Someone Else"  # tamper with the exported file
    bad = tmp_path / "tampered.jsonl"
    bad.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    report = verify_jsonl(bad)
    assert not report.ok and report.first_bad_seq == lines[1]["seq"]

    missing = tmp_path / "missing.jsonl"
    missing.write_text("\n".join(json.dumps(x) for x in (lines[0], lines[2])) + "\n")
    assert any("run_seq gap" in p for p in verify_jsonl(missing).problems)


def test_default_paths_come_from_config(monkeypatch, tmp_path):

    from mrf import config

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "default.db")
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    log = AuditLog()
    assert log.db_path == tmp_path / "default.db" and log.runs_dir == tmp_path / "runs"


def test_naive_timestamps_do_not_raise_false_tamper_alarms(log):
    from datetime import datetime

    payload = {
        "gate": "G2",
        "role": "model_developer",
        "reviewer": "Omer Ersin",
        "decision": "approve",
        "timestamp": "2026-11-10T09:00:00",  # no timezone, as a UI form might send it
    }
    rec = log.record_approval(RUN, payload)
    assert rec.event.ts_utc.tzinfo is not None and rec.event.ts_utc.hour == 9
    log.append(AuditEvent(run_id=RUN, action=Action.NOTE, ts_utc=datetime(2026, 11, 10, 10, 0)))
    assert log.verify_chain().ok


def test_model_vendor_agent_and_role_names_are_not_people(tmp_path):
    """Review A2-15: "Gemini", "A.I.", an agent's ID or a role name cannot sign a gate."""
    from mrf.audit import ApprovalError, AuditLog

    log = AuditLog(tmp_path / "f.db", runs_dir=tmp_path / "runs")
    for name in ("Gemini", "A.I.", "ChatGPT", "redevelop", "Independent Validator"):
        with pytest.raises(ApprovalError, match="not a person"):
            log.check_approval(
                "R1", {"gate": "G1", "role": "model_developer", "reviewer": name, "decision": "approve"}
            )
    log.check_approval(
        "R1", {"gate": "G1", "role": "model_developer", "reviewer": "Demo Validator", "decision": "approve"}
    )
