"""Read-only helpers for the Streamlit UI: run folders, evidence, headline metrics and agent statistics.

Kept free of Streamlit so it can be unit-tested; app/ holds only layout.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from mrf import config
from mrf.schemas import CoverageLabel

#: headline tiles on the Validation page: (label, result_key, how to read it)
TILES: list[tuple[str, str, str]] = [
    ("Gini · holdout", "DISC-01.gini.holdout", "discrimination"),
    ("KS · holdout", "DISC-03.ks.holdout", "discrimination"),
    ("A/E · holdout", "CAL-05.ae_ratio.holdout", "calibration"),
    ("PSI · out-of-time sample (synthetic)", "STAB-01.psi.oot", "stability"),
    ("Approval ratio · under 25", "FAIR-04.air.AGE_BAND-lt25", "fairness, on all rows"),
    ("Challenger ΔAUC", "BENCH-01.delta_auc.holdout", "benchmark"),
]
SEVERITY_ORDER = ["Critical", "High", "Medium", "Low", "Observation"]
#: the five gates in order, with the short name the progress bar shows (Discover → G1 … Report → G5)
GATE_STEPS: list[tuple[str, str]] = [
    ("G1", "Inventory"),
    ("G2", "Documentation"),
    ("G3", "Rebuild"),
    ("G4", "Validation"),
    ("G5", "Report"),
]
#: who produced a gate line, as the stage tags it: an agent's draft, a code result, a point a person must check
#: (old claims, questions, approvals asked for), or a pointer to a file
ITEM_SOURCES = ("agent", "code", "check", "file")


@dataclass
class RunInfo:
    run_id: str
    model_key: str
    mode: str
    started_at: str
    status: str  # completed | in progress
    opinion: str | None
    scripted: bool = False  # sign-offs read from a test fixture, not typed by people


def runs_dir() -> Path:
    return config.runs_dir()


def read_json(run_id: str, name: str, default: Any = None, base: Path | None = None) -> Any:
    path = (base or runs_dir()) / run_id / name
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def read_text(run_id: str, name: str, base: Path | None = None) -> str | None:
    path = (base or runs_dir()) / run_id / name
    return path.read_text() if path.is_file() else None


def read_jsonl(run_id: str, name: str, base: Path | None = None) -> list[dict[str, Any]]:
    text = read_text(run_id, name, base) or ""
    return [json.loads(x) for x in text.splitlines() if x.strip()]


def list_runs(base: Path | None = None) -> list[RunInfo]:
    """Runs that have a run.json, newest first."""
    base = base or runs_dir()
    out = []
    for d in base.iterdir() if base.is_dir() else []:
        meta = read_json(d.name, "run.json", base=base)
        if not meta:
            continue
        summary = read_json(d.name, "run_summary.json", base=base)
        opinion = (summary or {}).get("opinion") or read_json(d.name, "opinion.json", base=base) or {}
        out.append(
            RunInfo(
                run_id=d.name,
                model_key=meta.get("model_key", "?"),
                mode=meta.get("mode", "?"),
                started_at=meta.get("started_at", ""),
                status="completed" if summary else "in progress",
                opinion=opinion.get("label"),
                scripted=str(meta.get("approvals", "")).startswith("scripted"),
            )
        )
    return sorted(out, key=lambda r: r.started_at, reverse=True)


def by_result_key(metrics: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {m["details"].get("result_key"): m for m in metrics if m.get("details", {}).get("result_key")}


def tiles(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    index = by_result_key(metrics)
    out = []
    for label, key, area in TILES:
        m = index.get(key)
        if m is None:
            continue
        out.append(
            {"label": label, "value": m["value"], "rag": m["rag"], "area": area, "metric_id": m["metric_id"]}
        )
    return out


def gate_progress(current_gate: str | None, done: bool, stopped: bool = False) -> list[dict[str, str]]:
    """The progress bar: each gate done, current (or stopped, for an escalated run) or next.

    Empty when the run's position is unknown, rather than a guess.
    """
    if done:
        return [{"gate": g, "label": label, "state": "done"} for g, label in GATE_STEPS]
    gates = [g for g, _ in GATE_STEPS]
    if current_gate not in gates:
        return []
    at = gates.index(current_gate)
    here = "stopped" if stopped else "current"
    return [
        {"gate": g, "label": label, "state": "done" if i < at else here if i == at else "next"}
        for i, (g, label) in enumerate(GATE_STEPS)
    ]


def stopped_gate(approvals: list[dict[str, Any]]) -> str:
    """Where an escalated run stopped: the gate after the last one approved (R01)."""
    gates = [g for g, _ in GATE_STEPS]
    passed = [
        gates.index(a["gate"]) for a in approvals if a.get("decision") == "approve" and a.get("gate") in gates
    ]
    return gates[min(max(passed) + 1, len(gates) - 1)] if passed else gates[0]


def tolerance_rows() -> list[dict[str, str]]:
    """What the thresholds hash approved at G1 covers, in words: each parity level and its tolerance."""
    rows = []
    for level, spec in config.load_yaml("parity.yaml")["levels"].items():
        rule = str(spec.get("rule", ""))
        if rule.startswith("identical_except"):
            tolerance = f"identical, except rounding ties (at most {spec['max_tie_share']:.1%} of rows)"
        elif rule == "identical":
            tolerance = "identical"
        else:
            parts = [
                f"{spec[k]:g} {name}" for k, name in (("atol", "absolute"), ("rtol", "relative")) if k in spec
            ]
            tolerance = "within " + " and ".join(parts)
        rows.append(
            {"level": level, "compares": str(spec["compare"]).replace("_", " "), "tolerance": tolerance}
        )
    return rows


_IMAGE = re.compile(r"!\[")
_DIRECTIVE = re.compile(r":(?=(?:[a-z]+(?:-badge|-background)?|rainbow|primary)\[)")
_ICON = re.compile(r":(?=material/)")


def safe_md(text: str) -> str:
    """Text from agents, legacy files or stages, made safe to show as Markdown (R05).

    It cannot load an image from the internet, or draw a badge, a colour or an icon of its own (a fake "Code
    proves" badge, say): images and Streamlit's ':red[...]' markup are escaped, and ':material/...:' is broken with
    a zero-width space. Ordinary emphasis, tables and note markers are left alone.
    """
    return _ICON.sub(":\u200b", _DIRECTIVE.sub(r"\\:", _IMAGE.sub(r"!\\[", text)))


def group_items(payload: dict[str, Any]) -> dict[str, list[str]] | None:
    """A gate's lines grouped by who produced them, from the stage's own tags.

    None when the tags are missing (a run paused before the stages tagged their lines) or do not line up, so the
    page shows the plain list instead of guessing: an agent's words must never be shown as a code result.
    """
    items = payload.get("items") or []
    sources = payload.get("item_sources")
    if not isinstance(sources, list) or len(sources) != len(items) or not set(sources) <= set(ITEM_SOURCES):
        return None
    groups: dict[str, list[str]] = {}
    for item, source in zip(items, sources, strict=True):
        groups.setdefault(source, []).append(item)
    return groups


def opinion_label(value: str) -> str:
    """'fit_with_conditions' → 'Fit with conditions'; an unknown value is shown as it is."""
    from mrf.stages.validate import OPINION_LABEL  # imported here: the stage module is heavy

    return {str(k): v for k, v in OPINION_LABEL.items()}.get(value, value)


def run_label(run: RunInfo) -> str:
    """How the sidebar names a run: the model, when it started, and where it stands."""
    try:
        when = datetime.fromisoformat(run.started_at)
        stamp = f"{when.day} {when:%b}, {when:%H:%M}"
    except ValueError:
        stamp = run.run_id
    # kept short to fit the sidebar; the opinion shows under the picker
    return f"{run.model_key.upper()} · {stamp} · {run.status}"


#: SS1/23 coverage statuses (contract C6), in the order the page lists them
COVERAGE_ORDER = [label.value for label in CoverageLabel]


def nonzero(counts: dict[str, int]) -> dict[str, int]:
    """Only the counts that occur: "7 High, 10 Medium", not five tiles of which three read zero."""
    return {k: n for k, n in counts.items() if n}


def coverage_counts(cov: dict[str, Any]) -> dict[str, int]:
    """SS1/23 items per coverage status, in a fixed order; statuses that do not occur are left out."""
    labels = [r.get("label", "") for r in cov.get("rows", [])]
    known = [k for k in COVERAGE_ORDER if k in labels] + sorted(
        {x for x in labels if x not in COVERAGE_ORDER}
    )
    return {k: labels.count(k) for k in known}


def coverage_sentence(cov: dict[str, Any]) -> str:
    """The SS1/23 coverage in plain words, with its denominator and what it leaves out.

    If the parts do not add up to the denominator, the code's own line is shown instead of a wrong sentence.
    """
    counts = coverage_counts(cov)
    overall = cov.get("overall") or {}
    assessed = overall.get("denominator")
    ev, partial, gap = (counts.get(k, 0) for k in ("Evidenced", "Partial", "Gap"))
    if not assessed or ev + partial + gap != assessed:
        return str(overall.get("display", ""))
    parts = [f"{ev} are evidenced", f"{partial} partly evidenced"] + (
        [f"{gap} have no evidence (gaps)"] if gap else []
    )
    text = f"Of the {assessed} SS1/23 items Proofline assesses for this model, {', '.join(parts[:-1])} and {parts[-1]}."
    if counts.get("Out of factory scope"):
        text += f" {counts['Out of factory scope']} more are outside Proofline's scope, such as firm-wide governance."
    if counts.get("N/A"):
        text += f" {counts['N/A']} do not apply."
    return text + " This measures evidence, not compliance."


def sign_off(run_id: str, gate: str, base: Path | None = None) -> dict[str, Any] | None:
    """The latest decision at a gate, from the audit log: the name, when, whether it was scripted, and the decision."""
    events = [
        e
        for e in read_jsonl(run_id, "audit.jsonl", base)
        if e.get("action") == "gate.decision" and e.get("gate") == gate
    ]
    if not events:
        return None
    last = events[-1]
    approval = (last.get("data") or {}).get("approval") or {}
    try:
        when_dt = datetime.fromisoformat(str(last.get("ts_utc", "")).replace("Z", "+00:00"))
        when = f"{when_dt.day} {when_dt:%b %Y, %H:%M} UTC"
    except ValueError:
        when = None
    return {
        "name": last.get("actor_name") or approval.get("reviewer"),
        "when": when,
        "scripted": bool(approval.get("scripted")),
        "decision": approval.get("decision"),
    }


def signed_at(run_id: str, gate: str, base: Path | None = None) -> str | None:
    """When the latest decision at a gate was recorded: '6 Nov 2026, 18:05 UTC'."""
    found = sign_off(run_id, gate, base)
    return found["when"] if found else None


def severity_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    live = [f for f in findings if f.get("status") != "rejected"]
    return {s: sum(f["severity"] == s for f in live) for s in SEVERITY_ORDER}


def agent_stats(base: Path | None = None) -> dict[str, dict[str, Any]]:
    """Per agent, across all runs: calls, replayed calls, tokens, mean latency of live calls, models used."""
    base = base or runs_dir()
    stats: dict[str, dict[str, Any]] = {}
    for d in base.iterdir() if base.is_dir() else []:
        for c in read_jsonl(d.name, "llm_costs.jsonl", base=base):
            s = stats.setdefault(
                c["agent"],
                {
                    "calls": 0,
                    "replayed": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "latency": [],
                    "models": set(),
                },
            )
            s["calls"] += 1
            s["replayed"] += int(bool(c.get("cache_hit")))
            s["input_tokens"] += c.get("input_tokens", 0)
            s["output_tokens"] += c.get("output_tokens", 0)
            if not c.get("cache_hit"):
                s["latency"].append(c.get("latency_s", 0.0))
            s["models"].add(c.get("served_version") or c.get("model"))
    for s in stats.values():
        lat = s.pop("latency")
        s["mean_latency_s"] = round(sum(lat) / len(lat), 1) if lat else None
        s["models"] = sorted(m for m in s["models"] if m)
    return stats
