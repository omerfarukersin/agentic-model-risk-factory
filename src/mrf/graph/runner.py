"""Start and resume pipeline runs. Shared by the CLI and the Streamlit UI.

A run pauses at every gate. `start()` returns the first gate payload; `resume()` takes the reviewer's
decision(s) and returns the next payload, or the final state when the run has finished.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from mrf import config


@dataclass
class Step:
    run_id: str
    done: bool
    gate_payload: dict[str, Any] | None
    state: dict[str, Any]


def open_checkpointer(path: Path | None = None) -> SqliteSaver:
    path = path or config.checkpoints_path()
    conn = sqlite3.connect(str(path), check_same_thread=False)
    return SqliteSaver(conn)


def _step(graph: Any, run_id: str, result: dict[str, Any]) -> Step:
    interrupts = result.get("__interrupt__") or []
    state = graph.get_state({"configurable": {"thread_id": run_id}}).values
    if interrupts:
        return Step(run_id=run_id, done=False, gate_payload=interrupts[0].value, state=state)
    return Step(run_id=run_id, done=True, gate_payload=None, state=state)


def start(graph: Any, run_id: str, initial_state: dict[str, Any]) -> Step:
    cfg = {"configurable": {"thread_id": run_id}}
    result = graph.invoke({**initial_state, "run_id": run_id}, cfg)
    return _step(graph, run_id, result)


def record_starter(run_id: str, model_key: str, by: str) -> None:
    """Who opened the review by hand: kept in the run's ``trigger.json`` and in the audit log. There is no login,
    so the name is as given."""
    import json

    from mrf.audit import AuditEvent, AuditLog

    folder = config.runs_dir() / run_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "trigger.json").write_text(json.dumps({"kind": "manual", "by": by}))
    AuditLog(runs_dir=config.runs_dir()).append(
        AuditEvent(
            run_id=run_id, action="review.started", actor_type="human", actor_name=by, model_id=model_key
        )
    )


def resume(graph: Any, run_id: str, decision: dict[str, Any] | list[dict[str, Any]]) -> Step:
    """`decision` is a GateDecision dict, or a list of them for G1 (MD + IV)."""
    cfg = {"configurable": {"thread_id": run_id}}
    result = graph.invoke(Command(resume=decision), cfg)
    return _step(graph, run_id, result)


def scripted_decisions(script: dict[str, Any], payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Gate decisions replayed from an approvals YAML file (test fixtures and recorded demos only).

    Format: {reviewers: {role: name}, gates: {G1: [{role, decision, comment, edits}], ...}}.
    Product code never calls this on its own: a person passes the file explicitly, and the run is
    labelled as scripted (docs/RULES.md rule 4). Every decision carries ``scripted: True`` and no review time:
    a ``seconds_spent`` typed into the file is ignored, because nobody measured it (I-22).
    """
    gate = payload["gate"]
    names = script.get("reviewers", {})
    return [
        {
            "gate": gate,
            "role": d["role"],
            "reviewer": d.get("reviewer", names.get(d["role"], d["role"])),
            "decision": d.get("decision", "approve"),
            "comment": d.get("comment", ""),
            "edits": d.get("edits", {}),
            "seconds_spent": None,
            "scripted": True,
        }
        for d in script["gates"][gate]
    ]


def current(graph: Any, run_id: str) -> Step | None:
    """Where a run stands, from the checkpointer: paused at a gate, finished, or stopped mid-stage.

    Returns None for an unknown run. A step with done=False and no gate payload stopped on an error
    (for example an LLM quota); `retry()` re-runs the stage that failed.
    """
    snap = graph.get_state({"configurable": {"thread_id": run_id}})
    if not snap.values:
        return None
    interrupts = list(getattr(snap, "interrupts", ()) or ())
    if not interrupts:
        interrupts = [i for t in snap.tasks for i in getattr(t, "interrupts", ())]
    if interrupts:
        return Step(run_id=run_id, done=False, gate_payload=interrupts[0].value, state=snap.values)
    return Step(run_id=run_id, done=not snap.next, gate_payload=None, state=snap.values)


def past_gates(graph: Any, run_id: str) -> list[dict[str, Any]]:
    """The payload each gate showed last, from the checkpoint history, in gate order.

    A rejected gate runs again, so the latest payload is the one the reviewers finally signed (or still see).
    """
    latest: dict[str, dict[str, Any]] = {}
    for snap in graph.get_state_history({"configurable": {"thread_id": run_id}}):  # newest first
        for task in snap.tasks:
            for i in getattr(task, "interrupts", ()):
                latest.setdefault(i.value["gate"], i.value)
    return [latest[g] for g in sorted(latest)]


def retry(graph: Any, run_id: str) -> Step:
    """Re-run the stage that stopped on an error, from the last checkpoint."""
    result = graph.invoke(None, {"configurable": {"thread_id": run_id}})
    return _step(graph, run_id, result)
