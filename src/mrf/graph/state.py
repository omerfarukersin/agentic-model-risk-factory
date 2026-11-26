"""Pipeline state. Values are plain JSON-serialisable dicts and lists, so LangGraph checkpoints stay
portable and gate decisions travel as dicts (D-024)."""

from __future__ import annotations

from typing import Any, TypedDict


class FactoryState(TypedDict, total=False):
    run_id: str
    model_key: str
    status: str  # running | awaiting_gate | completed | escalated | failed
    mode: str  # LLM mode for this run: record | replay | live
    manifest: dict[str, Any]
    facts: dict[str, Any]  # deterministic code facts (ingest)
    inventory: dict[str, Any]
    approved_config_hash: str  # thresholds.yaml + parity.yaml, approved by the IV at G1 (C17)
    model_doc: dict[str, Any]
    coverage: dict[str, Any]
    factcheck: dict[str, Any]
    costs: list[dict[str, Any]]
    drift: list[dict[str, Any]]
    parity: dict[str, Any]
    metrics: list[dict[str, Any]]
    not_run: list[str]  # checks that could not run on this model, each with the reason (I-34)
    replay_notes: dict[str, str]  # gate -> why a rerun could not be replayed; shown at that gate (I-15)
    last_outcome: dict[
        str, str
    ]  # gate -> "reject" or "approve" for its latest visit, all sign-offs together (A2-01)
    findings: list[dict[str, Any]]
    opinion: dict[str, Any]
    report: dict[str, Any]
    approvals: list[dict[str, Any]]
    gate_feedback: dict[str, str]  # gate -> latest reviewer comment, passed back to the agent on a rejection
    rejections: dict[str, int]  # gate -> number of rejections so far
    timings: dict[str, float]  # "<stage>" = agent seconds, "<gate>" = human seconds
    errors: list[str]
