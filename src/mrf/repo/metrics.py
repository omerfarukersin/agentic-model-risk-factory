"""Portfolio metrics for the Overview page: time per stage, first-time approval rate, validation coverage, time to
fix and review cycle time, overall and per released review (with its days per stage). Only people's decisions count: scripted fixture replays are left out.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

from mrf.audit import AuditLog
from mrf.repo import remediation
from mrf.repo.health import GATES


def _read(d: Path, name: str) -> Any:
    try:
        return json.loads((d / name).read_text())
    except (OSError, ValueError):
        return None


def _ts(value: Any) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _decisions(d: Path, meta: dict[str, Any], audit: AuditLog) -> list[tuple[str, str, datetime]]:
    """(gate, decision, time) for a run's human sign-offs, oldest first."""
    if meta.get("mode") == "demo":
        rows = [(s["gate"], s["decision"], _ts(s.get("at"))) for s in meta.get("signoffs", [])]
    else:
        rows = [
            (a.gate.value, a.decision.value, a.timestamp) for a in audit.approvals(d.name) if not a.scripted
        ]
    return sorted([r for r in rows if r[2] is not None], key=lambda r: r[2])


def compute(run_dirs: list[Path], latest_validated: list[Path], audit: AuditLog) -> dict[str, Any]:
    hours: dict[str, list[float]] = {g: [] for g in GATES}
    first_time, presented = 0, 0
    cycle: list[float] = []
    trend: list[dict[str, Any]] = []
    demo = False
    for d in run_dirs:
        meta = _read(d, "run.json") or {}
        rows = _decisions(d, meta, audit)
        if not rows:
            continue
        demo |= meta.get("mode") == "demo"
        prev = _ts(meta.get("started_at"))
        stages: dict[str, float] = {}
        for g in GATES:
            at_gate = [r for r in rows if r[0] == g]
            if not at_gate:
                break
            presented += 1
            first_time += all(r[1] == "approve" for r in at_gate)
            approved = [r[2] for r in at_gate if r[1] == "approve"]
            if approved and prev:
                done = max(approved)
                hours[g].append((done - prev).total_seconds() / 3600)
                stages[g] = round(hours[g][-1] / 24, 1)
                prev = done
        released = _ts(((_read(d, "run_summary.json") or {}).get("report") or {}).get("released_at"))
        started = _ts(meta.get("started_at"))
        if released and started:
            cycle.append((released - started).total_seconds() / 86400)
            trend.append(
                {"released": released.date().isoformat(), "days": round(cycle[-1], 1), "stages": stages}
            )

    cov = []
    fix_days: list[float] = []
    for d in latest_validated:
        c = ((_read(d, "run_summary.json") or {}).get("report") or {}).get("coverage") or {}
        if c.get("denominator"):
            cov.append(c["evidenced"] / c["denominator"])
    for d in run_dirs:
        data = remediation.load(d)
        opened = _ts((data.get("issue") or {}).get("opened_at"))
        for item in data["items"].values():
            merged = _ts((item.get("pr") or {}).get("mergedAt"))
            if merged and opened:
                fix_days.append((merged - opened).total_seconds() / 86400)

    return {
        "stage_hours": {g: round(median(v), 1) if v else None for g, v in hours.items()},
        "approve_rate": round(first_time / presented, 3) if presented else None,
        "gates_signed": presented,
        "coverage": round(sum(cov) / len(cov), 3) if cov else None,
        "coverage_models": len(cov),
        "fix_days": round(median(fix_days), 1) if fix_days else None,
        "fixes": len(fix_days),
        "cycle_days": round(median(cycle), 1) if cycle else None,
        "reviews": len(cycle),
        "cycle_trend": sorted(trend, key=lambda t: t["released"]),
        "includes_demo": demo,
    }
