"""Model health for the Portfolio page (PLATFORM_draft §4D).

Each component is Red, Amber, Green or N/A, from code and the run outputs; the overall rating is the worst one. There
is no weighted score. SS1/23 coverage is shown as a count, never rated.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from mrf.graph.pipeline import MAX_REJECTIONS, SEQUENCE
from mrf.schemas import GATE_ROLES, Gate

GREEN, AMBER, RED, NA = "Green", "Amber", "Red", "N/A"
ORDER = {RED: 0, AMBER: 1, GREEN: 2, NA: 3}
GATES = [g.value for _, g in SEQUENCE]
OPINION_RAG = {
    "fit_for_use": GREEN,
    "fit_with_conditions": AMBER,
    "fit_for_restricted_use": RED,
    "not_fit": RED,
}
OPINION_LABEL = {
    "fit_for_use": "Fit for use",
    "fit_with_conditions": "Fit with conditions",
    "fit_for_restricted_use": "Fit for restricted use",
    "not_fit": "Not fit",
}


@dataclass
class Component:
    name: str
    rag: str
    detail: str


@dataclass
class ModelHealth:
    model_key: str
    tier: int | None
    overall: str
    components: list[Component]
    latest_run: str | None = None
    validated_run: str | None = None
    pending_gate: str | None = None
    waiting_on: list[str] = field(default_factory=list)
    escalated: bool = False
    next_due: str | None = None  # ISO date of the next revalidation, when a policy is set
    last_reviewed: str | None = None  # ISO date the latest validation report was released
    coverage: str | None = None
    findings: dict[str, int] | None = None  # open findings from the latest validation, by severity band
    opinion: str | None = None


def _read(run_dir: Path, name: str) -> Any:
    try:
        return json.loads((run_dir / name).read_text())
    except (OSError, ValueError):
        return None


def _released_at(run_dir: Path) -> date | None:
    report = (_read(run_dir, "run_summary.json") or {}).get("report") or {}
    if not report.get("released_by") or not report.get("released_at"):
        return None
    return datetime.fromisoformat(str(report["released_at"]).replace("Z", "+00:00")).astimezone(UTC).date()


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def pending_gate(approvals: list[dict[str, Any]]) -> tuple[str, bool]:
    """(the gate a run waits at, whether it was escalated) from its sign-offs, in order."""
    approved = [
        GATES.index(a["gate"]) for a in approvals if a.get("decision") == "approve" and a["gate"] in GATES
    ]
    nxt = GATES[min(max(approved) + 1, len(GATES) - 1)] if approved else GATES[0]
    rejections = sum(1 for a in approvals if a.get("gate") == nxt and a.get("decision") == "reject")
    return nxt, rejections > MAX_REJECTIONS


def assess(
    model_key: str,
    run_dirs: list[Path],
    approvals: dict[str, list[dict[str, Any]]],
    revalidation_months: dict[int, int],
    due_soon_days: int = 90,
    today: date | None = None,
) -> ModelHealth:
    """Health of one model. `run_dirs` are its runs, newest first; `approvals` maps run ID to its sign-offs."""
    today = today or datetime.now(UTC).date()
    latest = run_dirs[0] if run_dirs else None
    validated = next((d for d in run_dirs if _released_at(d)), None)
    inv = next((i for d in run_dirs if (i := _read(d, "inventory.json"))), {})
    tier = inv.get("tier")
    comps: list[Component] = []
    findings: dict[str, int] | None = None
    chosen: str | None = None

    # Review current
    next_due = None
    if validated is None:
        comps.append(Component("Review current", RED, "Never reviewed by Proofline"))
    elif tier not in revalidation_months:
        comps.append(Component("Review current", NA, f"No review schedule set for Tier {tier}"))
    else:
        due = _add_months(_released_at(validated), revalidation_months[tier])
        next_due = due.isoformat()
        days = (due - today).days
        rag = RED if days < 0 else AMBER if days <= due_soon_days else GREEN
        comps.append(Component("Review current", rag, f"Next review due {due.isoformat()}"))

    # Documentation: the latest run that reached Document. Once G2 approves the regenerated document, the old
    # document's drift is replaced; until then the drift stands.
    drift_run = next((d for d in run_dirs if (d / "drift.json").is_file()), None)
    if drift_run is None:
        comps.append(Component("Documentation", RED, "Never documented by Proofline"))
    else:
        sev = [x.get("severity") for x in _read(drift_run, "drift.json") or []]
        high = sum(s in ("High", "Critical") for s in sev)
        drift = f"{len(sev)} drift items in the old document, {high} High or Critical"
        g2 = (drift_run / "run_summary.json").is_file() or any(
            a.get("gate") == "G2" and a.get("decision") == "approve"
            for a in approvals.get(drift_run.name, [])
        )
        if g2:
            comps.append(
                Component("Documentation", GREEN, f"Regenerated and approved at G2; replaced {drift}")
            )
        else:
            comps.append(
                Component("Documentation", RED if high else AMBER if sev else GREEN, f"Awaiting G2; {drift}")
            )

    # Findings and opinion: from the latest validation
    if validated is None:
        comps.append(Component("Findings", NA, "No validation yet"))
        comps.append(Component("Opinion", NA, "No validation yet"))
    else:
        found = [f for f in _read(validated, "findings.json") or [] if f.get("status") != "rejected"]
        high = sum(f.get("severity") in ("High", "Critical") for f in found)
        medium = sum(f.get("severity") == "Medium" for f in found)
        findings = {"high": high, "medium": medium}
        rag = RED if high else AMBER if medium else GREEN
        comps.append(Component("Findings", rag, f"{high} High or Critical, {medium} Medium"))
        chosen = ((_read(validated, "run_summary.json") or {}).get("opinion") or {}).get("chosen")
        comps.append(
            Component("Opinion", OPINION_RAG.get(chosen, NA), OPINION_LABEL.get(chosen, "Not recorded"))
        )

    # Parity: only for a rebuilt model
    parity_run = next((d for d in run_dirs if (d / "parity.json").is_file()), None)
    if parity_run is None:
        comps.append(Component("Parity", NA, "No rebuild"))
    else:
        overall = ((_read(parity_run, "parity.json") or {}).get("status") or {}).get("overall")
        comps.append(Component("Parity", GREEN if overall == "PASS" else RED, f"Rebuild parity: {overall}"))

    # Governance: where the latest run stands
    gate, waiting_on, escalated = None, [], False
    if latest is None:
        comps.append(Component("Governance", RED, "No review"))
    elif (latest / "run_summary.json").is_file():
        comps.append(Component("Governance", GREEN, "Every gate signed"))
    else:
        gate, escalated = pending_gate(approvals.get(latest.name, []))
        if escalated:
            comps.append(Component("Governance", RED, f"Escalated at {gate} after repeated rejections"))
        else:
            waiting_on = [r.value.replace("_", " ") for r in GATE_ROLES[Gate(gate)]]
            comps.append(
                Component("Governance", AMBER, f"Waiting at {gate} for the {' and '.join(waiting_on)}")
            )

    coverage = None
    if validated is not None:
        cov = ((_read(validated, "run_summary.json") or {}).get("report") or {}).get("coverage") or {}
        if cov.get("denominator"):
            coverage = f"{cov['evidenced']} of {cov['denominator']} assessable items evidenced"

    rated = [c.rag for c in comps if c.rag != NA]
    overall = min(rated, key=ORDER.__getitem__) if rated else NA
    return ModelHealth(
        model_key=model_key,
        tier=tier,
        overall=overall,
        components=comps,
        latest_run=latest.name if latest else None,
        validated_run=validated.name if validated else None,
        pending_gate=gate,
        waiting_on=waiting_on,
        escalated=escalated,
        next_due=next_due,
        last_reviewed=_released_at(validated).isoformat() if validated else None,
        coverage=coverage,
        findings=findings,
        opinion=chosen,
    )


def portfolio(runs_dir: Path | None = None, db_path: Path | None = None) -> list[ModelHealth]:
    """Health of every model in the connected repo, from the runs on disk and the audit log."""
    from mrf import config
    from mrf.audit import AuditLog
    from mrf.ingest import list_models
    from mrf.repo.settings import load_settings

    base = runs_dir or config.runs_dir()
    repo = config.model_repo()
    settings = load_settings(repo) if repo else None
    signed = AuditLog(db_path=db_path, runs_dir=base).approvals_by_run()
    runs: dict[str, list[tuple[str, Path]]] = {}
    for d in base.iterdir() if base.is_dir() else []:
        meta = _read(d, "run.json")
        if meta and meta.get("model_key") and meta.get("model_repo") == (repo.name if repo else None):
            runs.setdefault(meta["model_key"], []).append((meta.get("started_at", ""), d))
    out = []
    for key in list_models():
        dirs = [d for _, d in sorted(runs.get(key, []), reverse=True)]
        approvals = {
            d.name: [{"gate": a.gate.value, "decision": a.decision.value} for a in signed.get(d.name, [])]
            for d in dirs
        }
        out.append(
            assess(
                key,
                dirs,
                approvals,
                settings.revalidation_months if settings else {},
                settings.due_soon_days if settings else 90,
            )
        )
    return out
