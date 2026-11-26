"""Health components and the worst-of roll-up."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from mrf.repo.health import AMBER, GREEN, NA, RED, assess, pending_gate

POLICY = {1: 12, 2: 24, 3: 36}


def _write(d: Path, name: str, data: object) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps(data))


def _validated(d: Path, *, released: str, opinion: str, findings: list[str]) -> Path:
    _write(d, "inventory.json", {"tier": 1})
    _write(d, "drift.json", [{"severity": "High"}])
    _write(d, "findings.json", [{"severity": s, "status": "confirmed"} for s in findings])
    _write(
        d,
        "run_summary.json",
        {
            "opinion": {"chosen": opinion},
            "report": {
                "released_by": "A Person",
                "released_at": released,
                "coverage": {"evidenced": 3, "denominator": 4},
            },
        },
    )
    return d


def _rag(h, name: str) -> str:
    return next(c.rag for c in h.components if c.name == name)


def test_validated_model_with_conditions(tmp_path: Path) -> None:
    run = _validated(
        tmp_path / "R1",
        released="2026-11-01T10:00:00+00:00",
        opinion="fit_with_conditions",
        findings=["Medium"],
    )
    h = assess("m1", [run], {}, POLICY, today=date(2026, 11, 12))
    assert _rag(h, "Review current") == GREEN
    assert _rag(h, "Documentation") == GREEN  # approved at G2: the old document's drift is replaced
    assert _rag(h, "Findings") == AMBER
    assert _rag(h, "Opinion") == AMBER
    assert _rag(h, "Parity") == NA
    assert h.overall == AMBER  # worst of the rated components
    assert h.coverage == "3 of 4 assessable items evidenced"
    assert h.findings == {"high": 0, "medium": 1}
    assert h.opinion == "fit_with_conditions"
    assert h.last_reviewed == "2026-11-01"


def test_revalidation_due_soon_then_overdue(tmp_path: Path) -> None:
    run = _validated(
        tmp_path / "R1", released="2025-12-01T10:00:00+00:00", opinion="fit_for_use", findings=[]
    )
    assert _rag(assess("m1", [run], {}, POLICY, today=date(2026, 11, 12)), "Review current") == AMBER
    assert _rag(assess("m1", [run], {}, POLICY, today=date(2026, 12, 2)), "Review current") == RED


def test_no_policy_for_the_tier_is_not_rated(tmp_path: Path) -> None:
    run = _validated(
        tmp_path / "R1", released="2026-11-01T10:00:00+00:00", opinion="fit_for_use", findings=[]
    )
    assert _rag(assess("m1", [run], {}, {}, today=date(2026, 11, 12)), "Review current") == NA


def test_run_waiting_at_a_gate(tmp_path: Path) -> None:
    run = tmp_path / "R2"
    _write(run, "drift.json", [{"severity": "High"}])
    approvals = {"R2": [{"gate": "G1", "decision": "approve"}]}
    h = assess("m3", [run], approvals, POLICY)
    assert h.pending_gate == "G2" and h.waiting_on == ["model developer"]
    assert _rag(h, "Documentation") == RED  # drift stands until G2
    assert _rag(h, "Review current") == RED
    assert h.overall == RED


def test_escalation_after_repeated_rejections() -> None:
    signs = [{"gate": "G1", "decision": "approve"}] + [{"gate": "G2", "decision": "reject"}] * 3
    assert pending_gate(signs) == ("G2", True)
    assert pending_gate([]) == ("G1", False)
