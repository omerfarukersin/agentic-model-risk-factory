"""The five real stages, wired into the LangGraph pipeline (BLUEPRINT §2)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mrf import config, tracing
from mrf.audit import AuditLog
from mrf.evidence.store import EvidenceStore
from mrf.graph.pipeline import Deps, StageSpec, build_graph
from mrf.graph.runner import open_checkpointer
from mrf.ingest import load_manifest
from mrf.llm import LLMGateway
from mrf.repo.sources import folder_commit
from mrf.schemas import EvidenceType
from mrf.stages import discover, document, redevelop, report, validate
from mrf.stages.common import RunContext

ROLE_SHORT = {"model_developer": "MD", "independent_validator": "IV", "approver": "AP"}


class ConfigChanged(RuntimeError):
    """thresholds.yaml or parity.yaml changed after the independent validator approved them at G1 (C17)."""


def check_config_hash(state: dict[str, Any]) -> None:
    """Refuse to run a stage on thresholds or tolerances edited after G1 approved their hash (I-18, C17)."""
    approved = state.get("approved_config_hash")
    if approved and approved != config.config_hash("thresholds.yaml", "parity.yaml"):
        raise ConfigChanged(
            "thresholds.yaml or parity.yaml changed since G1 approved them; start a new run so the independent "
            "validator can approve the new values"
        )


#: the fields of a sign-off that the audit log keeps
APPROVAL_KEYS = ("gate", "role", "reviewer", "decision", "comment", "edits", "seconds_spent", "scripted")


def build_pipeline(
    model_key: str,
    run_id: str,
    mode: str | None = None,
    checkpointer: Any = None,
    workdir: Path | None = None,
    approvals_source: str | None = None,
    cold_reviewer: bool = False,
) -> tuple[Any, dict[str, Any]]:
    """Return (compiled graph, initial state) for one run on one legacy model.

    `approvals_source` names the approvals file when the sign-offs are scripted, and `cold_reviewer` marks a run
    signed by someone who had not seen the product before; both go into `run.json` for the KPIs (I-22).

    `workdir` puts every output (runs/, factory.db, checkpoints.db) under one folder; tests use it.
    """
    tracing.init()
    manifest, model_dir = load_manifest(model_key)
    llm_mode = mode or config.llm_mode()
    runs_dir = (workdir / "runs") if workdir else config.runs_dir()
    db_path = (workdir / "factory.db") if workdir else None
    store = EvidenceStore(db_path=db_path, runs_dir=runs_dir)
    audit = AuditLog(db_path=db_path, runs_dir=runs_dir)
    ctx = RunContext(
        run_id=run_id,
        model_key=manifest.id,
        manifest=manifest,
        model_dir=model_dir,
        gateway=LLMGateway(run_id=run_id, mode=llm_mode, ledger_dir=runs_dir / run_id),
        store=store,
        audit=audit,
        mode=llm_mode,
        runs_dir=runs_dir,
    )

    def record_approval(_state: dict[str, Any], entry: dict[str, Any]) -> None:
        clean = {k: v for k, v in entry.items() if k in APPROVAL_KEYS}
        audit.record_approval(run_id, clean, model_id=manifest.id, thread_id=run_id)
        ctx.gateway.blocklist.add(str(clean.get("reviewer", "")).strip())  # never sent to the LLM (C13)
        role = ROLE_SHORT.get(clean["role"], clean["role"].upper())
        n = sum(
            1
            for e in ctx.store.list_run(run_id, EvidenceType.APPROVAL)
            if e.ref.startswith(f"APPROVAL-{clean['gate']}-{role}-")
        )
        ctx.ev(
            EvidenceType.APPROVAL,
            f"{clean['gate']}-{role}-{n + 1}",
            title=f"{clean['gate']} {clean['decision']} by {clean['reviewer']} ({clean['role'].replace('_', ' ')})",
            value=clean["decision"],
            display=f"{clean['reviewer']} · {clean['decision']}",
            source="audit log",
            produced_by="mrf.audit",
        )

    def check_approval(_state: dict[str, Any], entry: dict[str, Any]) -> None:
        """The audit log's own rules, run by the gate before anything is recorded (review A2-06)."""
        audit.check_approval(run_id, {k: v for k, v in entry.items() if k in APPROVAL_KEYS})

    def before_stage(state: dict[str, Any]) -> None:
        """Every name signed so far stays out of the prompts, also after a resume (review A2-05); and no stage runs
        on thresholds edited after G1 (I-18)."""
        check_config_hash(state)
        ctx.gateway.blocklist |= {
            str(a.get("reviewer", "")).strip() for a in state.get("approvals", []) if a.get("reviewer")
        }

    def stage_event(_state: dict[str, Any], action: str, stage: str, seconds: float | None) -> None:
        audit.append(
            {
                "run_id": run_id,
                "action": action,
                "actor_type": "agent",
                "actor_name": stage,
                "stage": stage,
                "model_id": manifest.id,
                "data": {"seconds": seconds} if seconds is not None else {},
            }
        )

    run_json = ctx.run_dir / "run.json"
    if not run_json.exists():  # a resumed run keeps its original metadata
        ctx.write_json(
            "run.json",
            {
                "run_id": run_id,
                "model_key": manifest.id,
                "mode": llm_mode,
                "started_at": datetime.now(UTC).isoformat(),
                "approvals": f"scripted ({approvals_source})" if approvals_source else "interactive",
                "cold_reviewer": cold_reviewer,
                **({"model_repo": repo.name} if (repo := config.model_repo()) else {}),
                **({"model_commit": commit} if (commit := folder_commit(model_dir)) else {}),
            },
        )
        audit.append(
            {
                "run_id": run_id,
                "action": "run.started",
                "actor_type": "system",
                "actor_name": "proofline",
                "model_id": manifest.id,
                "data": {
                    "model_key": manifest.id,
                    "mode": llm_mode,
                    "approvals": "scripted" if approvals_source else "interactive",
                    "cold_reviewer": cold_reviewer,
                },
            }
        )
    stages = {
        "discover": StageSpec(run=discover.run, payload=discover.payload, on_approve=discover.on_approve),
        "document": StageSpec(run=document.run, payload=document.payload),
        "redevelop": StageSpec(run=redevelop.run, payload=redevelop.payload, on_approve=redevelop.on_approve),
        "validate": StageSpec(
            run=validate.run,
            payload=validate.payload,
            on_approve=validate.on_approve,
            check_edits=validate.check_edits,
        ),
        "report": StageSpec(run=report.run, payload=report.payload, on_approve=report.on_approve),
    }
    graph = build_graph(
        stages,
        Deps(
            {
                "ctx": ctx,
                "record_approval": record_approval,
                "check_approval": check_approval,
                "before_stage": before_stage,
                "stage_event": stage_event,
            }
        ),
        checkpointer=checkpointer or open_checkpointer((workdir / "checkpoints.db") if workdir else None),
    )
    return graph, {"run_id": run_id, "model_key": manifest.id, "mode": llm_mode, "costs": [], "approvals": []}
