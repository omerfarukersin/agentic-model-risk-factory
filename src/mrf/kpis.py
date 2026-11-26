"""KPI aggregator: the single source ``results/kpis.json`` (BLUEPRINT C15, claims policy §9.4; D-021).

Every KPI keeps its own denominator; nothing is pooled. Each one is computed by a pure function from run
artifacts and answer keys, and a missing input gives ``status: "n/a"`` with the reason instead of an error.

=========================  ==================================================  ===============================
KPI key                    input (default location)                            denominator
=========================  ==================================================  ===============================
defect_recall_self         tests/fixtures/drift/*answer_key*.yaml (set: self)  planted seeds, NEG excluded
                           + results/scoring/defects_self.yaml
defect_recall_outsider     answer keys with ``set: outsider``                  the outsider's seeds (5)
                           + results/scoring/defects_outsider.yaml
mutant_detection           results/mutants.json                                5 mutants
factcheck_seeded           tests/fixtures/factcheck/seeded_wrong_numbers.yaml  20 seeded wrong numbers
                           (the checker is re-run here, deterministically)
factcheck_live             runs/*/factcheck.json                               free numbers that reached the
                                                                               report (target 0), attempts
                                                                               blocked
doc_completeness           results/scoring/completeness_before_<model>.yaml    16 documentation items
                           + runs/*/coverage.json (or ..._after_<model>.yaml)
parity_levels              runs/<run>/parity.json                              Run B L1–L4 (4)
time_per_stage             runs/*/audit.jsonl (+ run.json)                     runs per model (median, n)
llm_cost                   runs/*/llm_costs.jsonl or audit ``llm.call``        runs (median, n)
reproducibility            replay runs: report.md, evidence/index.json         replay groups compared
=========================  ==================================================  ===============================

Formats proposed here (the coordinator may adjust them):

- scoring sheet: ``{set, scored_by, run_ids, matches: {SEED-ID: {found, by: agent|human, finding_ids}},
  false_positives: [...], findings_total: n}``; for a NEG seed, ``found: true`` means it was wrongly flagged;
- answer key (spec 02 §3): ``{model_id, set: self|outsider, planted_by, seeds: [{id, type, ...}]}``;
- mutants: ``{planted_by, mutants: [{id, detected, detector, severity, expected_severity}]}``;
- seeded fact-check cases: ``{planted_by, evidence: [{ref, display|value, title}], cases: [{id, text,
  allowed?, expect: caught|pass}]}``;
- run metadata: ``runs/<id>/run.json`` ``{run_id, model_key, mode, cold_reviewer, replay_of}``, or the
  ``run.started`` audit event's data.

Run it with ``uv run python -m mrf.kpis``.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from mrf.audit import Action, AuditRecord, load_jsonl
from mrf.config import CONFIG_DIR, FIXTURES_DIR, RESULTS_DIR, ROOT, RUNS_DIR
from mrf.evidence.coverage import DOCUMENTATION_ITEMS
from mrf.evidence.factcheck import FactCheckLog, check_text
from mrf.schemas import Evidence, EvidenceType, LLMCost, ParityResult, ParityRun, evidence_id

SCHEMA_VERSION = 1
EXPECTED_MUTANTS = 5
EXPECTED_SEEDED_NUMBERS = 20
POLICY = (
    "Separate denominators (D-021): never pooled. Recall always states who planted and who scored "
    "(BLUEPRINT §9.4 rule 2). Every number on a slide traces to this file or a run ID."
)


class KPI(BaseModel):
    key: str
    label: str
    status: Literal["measured", "n/a"]
    value: float | None = None
    numerator: float | None = None
    denominator: float | None = None
    unit: str | None = None
    display: str
    method: str = ""
    reason: str | None = None
    sources: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


def not_available(key: str, label: str, reason: str, *, method: str = "", sources: Sequence[str] = ()) -> KPI:
    return KPI(
        key=key, label=label, status="n/a", display="n/a", reason=reason, method=method, sources=list(sources)
    )


def _pct(num: float, den: float) -> str:
    return f"{num / den:.0%}" if den else "n/a"


def _frac(num: float, den: float) -> str:
    return f"{num:g}/{den:g} ({_pct(num, den)})"


# --------------------------------------------------------------------------------------------
# 1–2. Defect recall (self-planted and outsider held-out), separate denominators
# --------------------------------------------------------------------------------------------


def defect_recall(
    answer_keys: Sequence[Mapping[str, Any]],
    scores: Mapping[str, Any] | None,
    *,
    key: str,
    label: str,
    sources: Sequence[str] = (),
    found_by: Mapping[str, Mapping[str, str]] | None = None,
) -> KPI:
    """Recall = planted defects matched by a human scorer ÷ planted defects (spec 02 §3).

    ``found_by`` ({model: {item id: rule | agent | both}}, from the scored runs) splits the defects the agents
    found into those found by rule (code comparing facts) and those found by the Document agent (S11).

    The headline is "found by the agents alone"; "with the human reviewer" is in the details. Negative
    controls (``type: NEG`` seeds or a ``negative_controls`` list) are excluded from the denominator and
    count as false positives when flagged. ``not_drift_seeds`` (e.g. the parity trap and the fairness seed,
    measured by other parts of the factory) are reported separately, outside this denominator.
    """

    def items(k: Mapping[str, Any], field: str) -> list[Mapping[str, Any]]:
        return [s for s in (k.get(field) or []) if isinstance(s, Mapping) and s.get("id") is not None]

    seeds = [s for k in answer_keys for s in items(k, "seeds")]
    if not seeds:
        return not_available(key, label, "no answer keys with seeds for this set", sources=sources)
    planted = [s for s in seeds if str(s.get("type", "")).upper() != "NEG"]
    negatives = [s for s in seeds if str(s.get("type", "")).upper() == "NEG"]
    negatives += [s for k in answer_keys for s in items(k, "negative_controls")]
    elsewhere = [s for k in answer_keys for s in items(k, "not_drift_seeds")]
    planted_by = sorted({str(k.get("planted_by") or k.get("author") or "unknown") for k in answer_keys})
    if scores is None:
        return not_available(
            key,
            label,
            f"{len(planted)} planted defects in the answer keys, but no scoring sheet yet",
            method=f"Planted by {', '.join(planted_by)}; not yet scored",
            sources=sources,
        )
    matches: Mapping[str, Any] = scores.get("matches", {}) or {}
    found_agent, found_any, missed, unscored = [], [], [], []
    for s in planted:
        sid = str(s["id"])
        m = matches.get(sid)
        if m is None:
            unscored.append(sid)
            missed.append(sid)
            continue
        if m.get("found"):
            found_any.append(sid)
            if str(m.get("by", "agent")) == "agent":
                found_agent.append(sid)
        else:
            missed.append(sid)
    flagged_negatives = [str(s["id"]) for s in negatives if (matches.get(str(s["id"])) or {}).get("found")]
    false_positives = list(scores.get("false_positives", []) or [])
    findings_total = scores.get("findings_total")
    precision = None
    if isinstance(findings_total, int) and findings_total > 0:
        invalid = len(false_positives) + len(flagged_negatives)
        precision = (findings_total - invalid) / findings_total
    n = len(planted)
    if n == 0:
        return not_available(key, label, "the answer keys hold only negative controls", sources=sources)
    scored_by = str(scores.get("scored_by", "unknown"))
    known_ids = {str(s["id"]) for s in [*seeds, *negatives, *elsewhere]}
    details = {
        "planted": n,
        "found_by_agents": len(found_agent),
        "found_with_human": len(found_any),
        "recall_with_human": len(found_any) / n,
        "missed": missed,
        "unscored": unscored,
        "unknown_in_sheet": sorted(set(map(str, matches)) - known_ids),
        "measured_elsewhere": {
            str(s["id"]): (matches[str(s["id"])] or {}).get("found") if str(s["id"]) in matches else None
            for s in elsewhere
        },
        "negative_controls": len(negatives),
        "negative_controls_flagged": flagged_negatives,
        "false_positives": false_positives,
        "precision": precision,
        "planted_by": planted_by,
        "scored_by": scored_by,
        "run_ids": list(scores.get("run_ids", []) or []),
    }
    if found_by is not None:
        model_of = {str(s["id"]): str(k.get("model_id", "")) for k in answer_keys for s in items(k, "seeds")}

        def who(sid: str) -> set[str]:
            ids = (matches.get(sid) or {}).get("finding_ids") or []
            return {found_by.get(model_of.get(sid, ""), {}).get(str(i), "") for i in ids}

        details["found_by_rule"] = sum(bool(who(s) & {"rule", "both"}) for s in found_agent)
        details["found_by_agent_draft"] = sum(bool(who(s) & {"agent", "both"}) for s in found_agent)
    display = (
        f"{_frac(len(found_agent), n)} found by agents alone; {len(found_any)}/{n} with the human reviewer"
        + (f"; precision {precision:.0%}" if precision is not None else "")
    )
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=len(found_agent) / n,
        numerator=len(found_agent),
        denominator=n,
        unit="ratio",
        display=display,
        method=f"Planted by {', '.join(planted_by)}; scored by {scored_by} against the hidden answer keys",
        sources=list(sources),
        details=details,
    )


# --------------------------------------------------------------------------------------------
# 3. Mutant detection (of 5)
# --------------------------------------------------------------------------------------------


def mutant_detection(
    results: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None, *, sources: Sequence[str] = ()
) -> KPI:
    key, label = "mutant_detection", "Mutant detection (5 planted model defects)"
    if results is None:
        return not_available(key, label, "no mutant results (results/mutants.json)", sources=sources)
    if isinstance(results, Mapping):
        mutants = list(results.get("mutants", []))
        planted_by = str(results.get("planted_by", "unknown"))
    else:
        mutants, planted_by = list(results), "unknown"
    if not mutants:
        return not_available(key, label, "the mutant results list is empty", sources=sources)
    detected = [str(m.get("id")) for m in mutants if m.get("detected")]
    severity_ok = [
        str(m.get("id"))
        for m in mutants
        if m.get("detected")
        and m.get("expected_severity")
        and m.get("severity") == m.get("expected_severity")
    ]
    n = len(mutants)
    details = {
        "detected": detected,
        "missed": [str(m.get("id")) for m in mutants if not m.get("detected")],
        "severity_as_expected": severity_ok,
        "expected_count": EXPECTED_MUTANTS,
        "planted_by": planted_by,
    }
    if n != EXPECTED_MUTANTS:
        details["note"] = f"{n} mutants listed, the plan has {EXPECTED_MUTANTS}"
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=len(detected) / n,
        numerator=len(detected),
        denominator=n,
        unit="ratio",
        display=f"{_frac(len(detected), n)} detected; {len(severity_ok)} with the expected severity",
        method=f"Mutants planted by {planted_by}; detected by deterministic checks (spec 01 §5 mutant table)",
        sources=list(sources),
        details=details,
    )


# --------------------------------------------------------------------------------------------
# 4. Fact-check: 20 seeded wrong numbers (re-run here) and live attempts blocked
# --------------------------------------------------------------------------------------------


def _seed_evidence(entries: Iterable[Mapping[str, Any]]) -> list[Evidence]:
    out = []
    for e in entries:
        etype, _, slug = str(e["ref"]).partition("-")
        out.append(
            Evidence(
                id=evidence_id("SEED", EvidenceType(etype), slug),
                run_id="SEED",
                type=EvidenceType(etype),
                slug=slug,
                title=str(e.get("title", e["ref"])),
                value=e.get("value"),
                display=e.get("display"),
                unit=e.get("unit"),
                source="seeded fact-check fixture",
                produced_by="tests/fixtures/factcheck",
            )
        )
    return out


def factcheck_seeded(cases_doc: Mapping[str, Any] | None, *, sources: Sequence[str] = ()) -> KPI:
    """Re-run the checker on the seeded drafts: caught ÷ seeded (target 20/20), negative controls separate."""
    key, label = "factcheck_seeded", "Fact-check catches (seeded wrong numbers)"
    if cases_doc is None:
        return not_available(key, label, "no seeded fact-check cases file", sources=sources)
    cases = list(cases_doc.get("cases", []))
    if not cases:
        return not_available(key, label, "the seeded cases file has no cases", sources=sources)
    evidence = _seed_evidence(cases_doc.get("evidence", []) or []) or None
    seeded = [c for c in cases if str(c.get("expect", "caught")) == "caught"]
    controls = [c for c in cases if str(c.get("expect", "caught")) == "pass"]

    def flagged(case: Mapping[str, Any]) -> bool:
        return not check_text(str(case["text"]), evidence=evidence, allowed=case.get("allowed")).ok

    caught = [str(c.get("id")) for c in seeded if flagged(c)]
    missed = [str(c.get("id")) for c in seeded if str(c.get("id")) not in caught]
    flagged_controls = [str(c.get("id")) for c in controls if flagged(c)]
    n = len(seeded)
    if n == 0:
        return not_available(key, label, "no seeded (expect: caught) cases", sources=sources)
    details = {
        "caught": caught,
        "missed": missed,
        "negative_controls": len(controls),
        "negative_controls_flagged": flagged_controls,
        "expected_count": EXPECTED_SEEDED_NUMBERS,
        "planted_by": str(cases_doc.get("planted_by", "unknown")),
    }
    if n != EXPECTED_SEEDED_NUMBERS:
        details["note"] = f"{n} seeded cases, the plan has {EXPECTED_SEEDED_NUMBERS}"
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=len(caught) / n,
        numerator=len(caught),
        denominator=n,
        unit="ratio",
        display=f"{_frac(len(caught), n)} caught; {len(flagged_controls)}/{len(controls)} negative controls flagged",
        method="mrf.evidence.factcheck.check_text re-run on every seeded draft (deterministic, no LLM)",
        sources=list(sources),
        details=details,
    )


def factcheck_live(
    logs: Sequence[FactCheckLog], *, mode_of: Mapping[str, str] | None = None, sources: Sequence[str] = ()
) -> KPI:
    """D-021 wording: "0 free-typed numbers reached the report", plus the count of attempts blocked. Replays
    re-check the same drafts, so only recorded runs count (review A3-11)."""
    key, label = "factcheck_live", "Free-typed numbers that reached a report (and attempts blocked)"
    logs = [lg for lg in logs if (mode_of or {}).get(lg.run_id) != "replay"]
    if not logs:
        return not_available(key, label, "no runs/*/factcheck.json yet", sources=sources)
    totals: dict[str, int] = {}
    per_run = {}
    for log in logs:
        t = log.totals()
        per_run[log.run_id] = t
        for k, v in t.items():
            totals[k] = totals.get(k, 0) + v
    reached = totals.get("free_numbers_in_final", 0)
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=reached,
        numerator=reached,
        denominator=None,
        unit="count",
        display=(
            f"{reached} free-typed numbers reached a report; {totals.get('drafts_blocked', 0)} drafts blocked "
            f"({totals.get('free_numbers_blocked', 0)} typed numbers) across {len(logs)} recorded run"
            + ("s" if len(logs) != 1 else "")
        ),
        method="Totals of the fact-check attempt logs written during the runs",
        sources=list(sources),
        details={"totals": totals, "runs": per_run},
    )


# --------------------------------------------------------------------------------------------
# 5. Documentation completeness, before and after (16 items)
# --------------------------------------------------------------------------------------------


def _score_sheet(sheet: Mapping[str, Any]) -> tuple[int, list[str]]:
    items = sheet.get("items", {}) or {}
    unknown = sorted(set(items) - set(DOCUMENTATION_ITEMS))
    if unknown:
        raise ValueError(f"unknown documentation items in a completeness sheet: {unknown}")
    return sum(bool(items.get(i)) for i in DOCUMENTATION_ITEMS), [
        i for i in DOCUMENTATION_ITEMS if i not in items
    ]


def doc_completeness(
    before: Mapping[str, Mapping[str, Any]],
    after: Mapping[str, Mapping[str, Any]],
    *,
    sources: Sequence[str] = (),
) -> KPI:
    """Before (legacy document, scored blind by a person) and after (generated pack), out of 16, per model.

    ``before``: {model_key: completeness sheet}. ``after``: {model_key: sheet, or a coverage summary
    ``{"numerator": n, "denominator": d, "run_id": ...}``}.
    """
    key, label = "doc_completeness", "Documentation completeness before / after (16 items)"
    models = sorted(set(before) | set(after))
    if not models:
        return not_available(
            key, label, "no completeness scoring sheets or coverage results yet", sources=sources
        )
    per_model: dict[str, Any] = {}
    sum_after = sum_before = den_after = den_before = 0
    for mk in models:
        row: dict[str, Any] = {"denominator": len(DOCUMENTATION_ITEMS)}
        if mk in before:
            n, unscored = _score_sheet(before[mk])
            row.update(
                before=n, before_unscored=unscored, before_scored_by=before[mk].get("scored_by", "unknown")
            )
            row["before_blind"] = bool(before[mk].get("blind", False))
            sum_before += n
            den_before += len(DOCUMENTATION_ITEMS)
        if mk in after:
            a = after[mk]
            if "items" in a:
                n, unscored = _score_sheet(a)
                row.update(after=n, after_unscored=unscored, after_scored_by=a.get("scored_by", "unknown"))
                den = len(DOCUMENTATION_ITEMS)
            else:
                n, den = int(a["numerator"]), int(a["denominator"])
                row.update(
                    after=n, after_denominator=den, after_run_id=a.get("run_id"), after_scored_by="coverage"
                )
            sum_after += n
            den_after += den
        per_model[mk] = row
    parts = []
    for mk, row in per_model.items():
        b = f"{row['before']}/16" if "before" in row else "n/a"
        a = f"{row['after']}/{row.get('after_denominator', 16)}" if "after" in row else "n/a"
        parts.append(f"{mk}: {b} before → {a} after")
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=(sum_after / den_after) if den_after else None,
        numerator=sum_after if den_after else None,
        denominator=den_after or None,
        unit="ratio",
        display="; ".join(parts),
        method=(
            "Share of the 16 spec 01 §3 items Evidenced by the coverage mapping. An item with a code-raised open owner "
            "question (a placeholder inventory field, FAIR-07) or resting on scripted sign-offs counts as Partial; "
            "owner questions written by agents are listed in the documents, not scored (D-054)"
        ),
        sources=list(sources),
        details={
            "models": per_model,
            "before_total": [sum_before, den_before],
            "after_total": [sum_after, den_after],
        },
    )


# --------------------------------------------------------------------------------------------
# 6. Parity levels passed
# --------------------------------------------------------------------------------------------


def _parity_run_levels() -> dict[str, list[str]]:
    try:
        cfg = yaml.safe_load((CONFIG_DIR / "parity.yaml").read_text()) or {}
        return {run: list(spec.get("levels", [])) for run, spec in (cfg.get("runs") or {}).items()}
    except (OSError, yaml.YAMLError):
        return {"A": ["L0", "L2", "L3", "L4"], "B": ["L0", "L1", "L2", "L3", "L4"]}


def parity_levels(
    parity: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None,
    *,
    run_id: str | None = None,
    run_levels: Mapping[str, Sequence[str]] | None = None,
    sources: Sequence[str] = (),
) -> KPI:
    """Levels passed per parity run. Headline: Run B L1–L4 (the L1 KPI comes from Run B, D-017)."""
    key, label = "parity_levels", "Parity levels passed (Run B, L1–L4)"
    if parity is None:
        return not_available(key, label, "no parity.json in any run", sources=sources)
    if isinstance(parity, Mapping):
        raw = parity.get("results")
        if raw is None:  # mrf.parity.runs.build_parity_json layout: {"runs": {"A": {"levels": [...]}, ...}}
            raw = [lvl for run in (parity.get("runs") or {}).values() for lvl in run.get("levels", [])]
    else:
        raw = parity
    results = [ParityResult.model_validate(r) for r in raw]
    if not results:
        return not_available(key, label, "parity.json has no results", sources=sources)
    levels_cfg = {k: list(v) for k, v in (run_levels or _parity_run_levels()).items()}
    status: dict[str, dict[str, bool | None]] = {}
    for run, levels in levels_cfg.items():
        status[run] = {}
        for lvl in levels:
            rows = [r for r in results if r.run.value == run and r.level.value == lvl]
            status[run][lvl] = all(r.passed for r in rows) if rows else None
    headline = ["L1", "L2", "L3", "L4"]
    b = status.get(ParityRun.B.value, {})
    passed = [lvl for lvl in headline if b.get(lvl) is True]
    details: dict[str, Any] = {"runs": status, "run_id": run_id}
    if isinstance(parity, Mapping):
        for extra in ("iterations", "first_pass", "status"):
            if extra in parity:
                details[extra] = parity[extra]
    a_levels = status.get(ParityRun.A.value, {})
    a_passed = sum(v is True for v in a_levels.values())
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=len(passed) / len(headline),
        numerator=len(passed),
        denominator=len(headline),
        unit="ratio",
        display=f"Run B {len(passed)}/{len(headline)} (L1–L4); Run A {a_passed}/{len(a_levels)}",
        method="Each level passes only if every comparison at that level is within the parity.yaml tolerance",
        sources=list(sources),
        details=details,
    )


# --------------------------------------------------------------------------------------------
# 7. Time per stage, including human review
# --------------------------------------------------------------------------------------------


class RunData(BaseModel):
    """Everything the KPIs need from one run directory."""

    run_id: str
    meta: dict[str, Any] = Field(default_factory=dict)
    records: list[AuditRecord] = Field(default_factory=list)

    @property
    def model_key(self) -> str:
        return str(self.meta.get("model_key") or "unknown")

    @property
    def cold_reviewer(self) -> bool:
        return bool(self.meta.get("cold_reviewer", False))

    @property
    def review_measured(self) -> bool:
        """Review time counts only for runs whose run.json says the sign-offs were interactive (I-22, review A1-01).
        Runs recorded before that label existed carry none, and their seconds may come from a fixture."""
        return self.meta.get("approvals") == "interactive" and not self.scripted

    @property
    def scripted(self) -> bool:
        """Sign-offs replayed from an approvals file: their review time was never measured (I-22)."""
        if str(self.meta.get("approvals", "")).startswith("scripted"):
            return True
        return any(
            rec.event.action == Action.GATE_DECISION
            and (rec.event.data.get("approval") or {}).get("scripted")
            for rec in self.records
        )


def run_timings(records: Sequence[AuditRecord]) -> dict[str, Any]:
    """Seconds per stage (from stage.finished ``data.seconds`` or start/finish timestamps) and per gate."""
    stages: dict[str, float] = {}
    started: dict[str, datetime] = {}
    gates: dict[str, float] = {}
    for rec in records:
        ev = rec.event
        if ev.action == Action.STAGE_STARTED and ev.stage is not None:
            started[ev.stage.value] = ev.ts_utc
        elif ev.action == Action.STAGE_FINISHED and ev.stage is not None:
            secs = ev.data.get("seconds")
            if secs is None and ev.stage.value in started:
                secs = (ev.ts_utc - started[ev.stage.value]).total_seconds()
            if secs is not None:
                stages[ev.stage.value] = stages.get(ev.stage.value, 0.0) + float(secs)
        elif ev.action == Action.GATE_DECISION and ev.gate is not None and ev.seconds_spent is not None:
            gates[ev.gate.value] = gates.get(ev.gate.value, 0.0) + float(ev.seconds_spent)
    machine = sum(stages.values())
    human = sum(gates.values())
    return {
        "stages": stages,
        "gates": gates,
        "machine_s": machine,
        "human_review_s": human,
        "total_s": machine + human,
    }


def time_per_stage(runs: Sequence[RunData], *, sources: Sequence[str] = ()) -> KPI:
    """Median wall-clock per model, with n; human review time at the gates included; cold reviewers apart.

    Runs with scripted sign-offs count for machine time only: the seconds in an approvals file were typed, not
    measured, so they never become "human review" (I-22).
    """
    key, label = "time_per_stage", "Time per stage, including human review"
    timed = [(r, run_timings(r.records)) for r in runs]
    timed = [(r, t) for r, t in timed if t["stages"] or t["gates"]]
    if not timed:
        return not_available(key, label, "no stage or gate timings in any audit log yet", sources=sources)
    per_model: dict[str, Any] = {}
    for mk in sorted({r.model_key for r, _ in timed}):
        # a replay reuses cached answers, so its machine time is not a measurement (review A3-11)
        replays = [r.run_id for r, _ in timed if r.model_key == mk and r.meta.get("mode") == "replay"]
        rows = [
            (r, t) for r, t in timed if r.model_key == mk and not r.cold_reviewer and r.run_id not in replays
        ]
        cold = [(r, t) for r, t in timed if r.model_key == mk and r.cold_reviewer and not r.scripted]
        human = [(r, t) for r, t in rows if r.review_measured]
        entry: dict[str, Any] = {
            "n": len(rows),
            "n_human_review": len(human),
            "review_not_measured": [r.run_id for r, _ in rows if not r.review_measured],
            "replay_runs": replays,
            "cold_reviewer_runs": {r.run_id: t for r, t in cold},
        }
        if rows:
            stage_names = sorted({s for _, t in rows for s in t["stages"]})
            entry.update(
                median_machine_s=statistics.median(t["machine_s"] for _, t in rows),
                median_stage_s={
                    s: statistics.median(t["stages"].get(s, 0.0) for _, t in rows) for s in stage_names
                },
                run_ids=[r.run_id for r, _ in rows],
            )
        if human:
            gate_names = sorted({g for _, t in human for g in t["gates"]})
            entry.update(
                median_total_s=statistics.median(t["total_s"] for _, t in human),
                median_human_review_s=statistics.median(t["human_review_s"] for _, t in human),
                median_gate_s={
                    g: statistics.median(t["gates"].get(g, 0.0) for _, t in human) for g in gate_names
                },
            )
        per_model[mk] = entry
    parts = []
    for mk, e in per_model.items():
        if "median_total_s" in e:
            parts.append(
                f"{mk}: median {e['median_total_s'] / 60:.1f} min incl. {e['median_human_review_s'] / 60:.1f} min "
                f"human review (n={e['n_human_review']})"
            )
        if e["review_not_measured"]:
            parts.append(
                f"{mk}: machine time median {e['median_machine_s'] / 60:.1f} min; human review not measured in "
                f"{len(e['review_not_measured'])} run(s) (scripted or unlabelled sign-offs)"
            )
        if e["cold_reviewer_runs"]:
            parts.append(f"{mk}: {len(e['cold_reviewer_runs'])} cold-reviewer run(s) reported separately")
    measured = [
        (r, t)
        for r, t in timed
        if not r.cold_reviewer and r.review_measured and r.meta.get("mode") != "replay"
    ]
    regular = [t["total_s"] for _, t in measured]
    if len({r.model_key for r, _ in measured}) > 1:
        regular = []  # never pooled across models (D-021, I-38): the per-model medians are in the details
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=statistics.median(regular) if regular else None,
        numerator=None,
        denominator=len(regular),
        unit="seconds",
        display="; ".join(parts),
        method=(
            "Stage wall-clock from the audit log plus Approval.seconds_spent at G1–G5; medians with n. Runs with "
            "scripted sign-offs give machine time only (I-22)"
        ),
        sources=list(sources),
        details={"models": per_model},
    )


# --------------------------------------------------------------------------------------------
# 8. LLM cost per run
# --------------------------------------------------------------------------------------------


def llm_cost(
    costs: Mapping[str, Sequence[LLMCost]],
    *,
    model_of: Mapping[str, str] | None = None,
    mode_of: Mapping[str, str] | None = None,
    sources: Sequence[str] = (),
) -> KPI:
    """Tokens and USD list price per recorded run, one row per model (I-38). Free-tier calls cost $0; unknown
    prices are counted, not guessed. A replay makes no new calls (every answer comes from the cache), so it is
    listed apart and never pooled into the medians (D-021: separate denominators)."""
    key, label = "llm_cost", "LLM cost per run"
    runs = {rid: list(c) for rid, c in costs.items() if c}
    if not runs:
        return not_available(
            key, label, "no LLM cost records (llm_costs.jsonl or llm.call audit events)", sources=sources
        )
    per_run: dict[str, Any] = {}
    for rid, items in sorted(runs.items()):
        known = [c.usd_list_price for c in items if c.usd_list_price is not None]
        per_run[rid] = {
            "model_key": (model_of or {}).get(rid, "unknown"),
            "replay": (mode_of or {}).get(rid) == "replay" or all(c.cache_hit for c in items),
            "calls": len(items),
            "input_tokens": sum(c.input_tokens for c in items),
            "output_tokens": sum(c.output_tokens for c in items),
            "thinking_tokens": sum(c.thinking_tokens for c in items),
            "cache_hits": sum(c.cache_hit for c in items),
            "usd_known": round(sum(known), 6) if known else None,
            "calls_without_price": sum(c.usd_list_price is None for c in items),
            "models": sorted({c.model for c in items}),
        }
    recorded = {rid: v for rid, v in per_run.items() if not v["replay"]}
    replays = [rid for rid, v in per_run.items() if v["replay"]]

    def priced(rows: list[dict[str, Any]]) -> list[float]:
        return [v["usd_known"] for v in rows if v["usd_known"] is not None and not v["calls_without_price"]]

    per_model: dict[str, Any] = {}
    parts = []
    for mk in sorted({v["model_key"] for v in recorded.values()}):
        rows = [v for v in recorded.values() if v["model_key"] == mk]
        tokens = [v["input_tokens"] + v["output_tokens"] + v["thinking_tokens"] for v in rows]
        usd = priced(rows)
        per_model[mk] = {
            "n": len(rows),
            "median_tokens": statistics.median(tokens),
            "median_usd": statistics.median(usd) if usd else None,
            "run_ids": [rid for rid, v in recorded.items() if v["model_key"] == mk],
        }
        parts.append(
            f"{mk}: median {statistics.median(tokens):,.0f} tokens"
            + (f", ${statistics.median(usd):.2f}" if usd else "")
            + f" per recorded run (n={len(rows)})"
        )
    all_usd = priced(list(recorded.values()))
    median_usd = statistics.median(all_usd) if all_usd else None
    if len({v["model_key"] for v in recorded.values()}) > 1:
        median_usd = (
            None  # never pooled across models (D-021, review A3-13): the per-model medians are in the details
        )
    if replays:
        parts.append(f"{len(replays)} replay run{'s' if len(replays) != 1 else ''} made no new calls")
    if median_usd is not None:
        parts.append(f"median ${median_usd:.2f} per recorded run (n={len(all_usd)})")
    elif not all_usd:
        parts.append("USD price not verified")
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=median_usd,
        numerator=None,
        denominator=len(recorded),
        unit="usd",
        display="; ".join(parts),
        method=(
            "Token counts from the LLM gateway ledger times the dated price table (config/prices.yaml, D-024); one "
            "row per model, recorded runs only (replays reuse the cache and make no new calls)"
        ),
        sources=list(sources),
        details={"models": per_model, "replays": replays, "runs": per_run},
    )


# --------------------------------------------------------------------------------------------
# 9. Reproducibility: replay runs give identical outputs
# --------------------------------------------------------------------------------------------

_ISO_TS = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"  # ISO 8601
    r"|\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?(?: UTC)?"  # the reports' "generated 2026-11-05 08:45 UTC"
)


def normalised_digest(path: Path, run_id: str) -> str:
    """SHA-256 of a text artifact with its run ID and ISO timestamps neutralised.

    The run ID is replaced inside evidence IDs (``E-<run>-``) and, when it is at least 4 characters long,
    wherever it stands alone; a short ID such as "1" is never replaced inside other text ("Tier 1").
    """
    text = path.read_text(errors="replace")
    esc = re.escape(run_id)
    text = re.sub(rf"\bE-{esc}-", "E-<RUN>-", text)
    if len(run_id) >= 4:
        text = re.sub(rf"(?<![A-Za-z0-9]){esc}(?![A-Za-z0-9])", "<RUN>", text)
    # stored file hashes cover files that embed their own run ID and timestamp (the generated documents),
    # so they differ between replays by design; those files are compared directly, normalised, instead
    text = re.sub(r'"sha256":\s*"[0-9a-f]{64}"', '"sha256": "<SHA>"', text)
    return hashlib.sha256(_ISO_TS.sub("<TS>", text).encode()).hexdigest()


def reproducibility(
    groups: Mapping[str, Sequence[Path]],
    *,
    artifacts: Sequence[str] = ("report.md", "model_doc.md", "evidence/index.json"),
    sources: Sequence[str] = (),
) -> KPI:
    """Each group holds run directories that must match (a record run and its replays). Identical groups ÷ groups."""
    key, label = "reproducibility", "Reproducibility (replay gives identical outputs)"
    compared: dict[str, Any] = {}
    for name, dirs in groups.items():
        dirs = list(dirs)
        if len(dirs) < 2:
            continue
        common = [a for a in artifacts if all((d / a).is_file() for d in dirs)]
        if not common:
            compared[name] = {
                "identical": None,
                "reason": "no common artifact to compare",
                "runs": [d.name for d in dirs],
            }
            continue
        digests = {a: {d.name: normalised_digest(d / a, d.name) for d in dirs} for a in common}
        identical = all(len(set(v.values())) == 1 for v in digests.values())
        compared[name] = {
            "identical": identical,
            "artifacts": common,
            "runs": [d.name for d in dirs],
            "digests": digests,
        }
    checked = {k: v for k, v in compared.items() if v.get("identical") is not None}
    if not checked:
        return not_available(
            key, label, "no group of two or more replay runs with comparable artifacts", sources=sources
        )
    same = [k for k, v in checked.items() if v["identical"]]
    return KPI(
        key=key,
        label=label,
        status="measured",
        value=len(same) / len(checked),
        numerator=len(same),
        denominator=len(checked),
        unit="ratio",
        display=f"{len(same)}/{len(checked)} replay groups identical",
        method="SHA-256 of report.md and the evidence index, with run IDs and timestamps neutralised",
        sources=list(sources),
        details={"groups": compared},
    )


# --------------------------------------------------------------------------------------------
# Loading inputs and writing results/kpis.json
# --------------------------------------------------------------------------------------------


def _read_yaml(path: Path) -> Any:
    with open(path) as fh:
        return yaml.safe_load(fh)  # data only: fixtures are untrusted (docs/RULES.md rule 9)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def load_run(run_dir: Path) -> RunData:
    """Run metadata (run.json, else the run.started audit event) and the exported audit records."""
    records = load_jsonl(run_dir / "audit.jsonl") if (run_dir / "audit.jsonl").is_file() else []
    meta: dict[str, Any] = {}
    if (run_dir / "run.json").is_file():
        meta = dict(_read_json(run_dir / "run.json"))
    else:
        for rec in records:
            if rec.event.action == Action.RUN_STARTED:
                meta = {**rec.event.data, "model_key": rec.event.data.get("model_key") or rec.event.model_id}
                break
    return RunData(run_id=run_dir.name, meta=meta, records=records)


def _test_provider(run: Path) -> bool:
    """A run on the test-only provider (D-079) never enters a KPI: its numbers are not the product's."""
    costs = run / "llm_costs.jsonl"
    if not costs.is_file():
        return False
    lines = [x for x in costs.read_text().splitlines() if x.strip()]
    return any(json.loads(x).get("provider", "gemini") != "gemini" for x in lines)


def _run_dirs(runs_dir: Path) -> list[Path]:
    """Run folders only: a run writes run.json or its audit log; backups (_cache_backups) and leftovers do not
    count (review A3-19, I-84)."""
    if not runs_dir.is_dir():
        return []
    return sorted(
        p
        for p in runs_dir.iterdir()
        if p.is_dir()
        and not p.name.startswith("_")
        and ((p / "run.json").is_file() or (p / "audit.jsonl").is_file())
        and not _test_provider(p)
    )


def _load_costs(run: RunData, run_dir: Path) -> list[LLMCost]:
    path = run_dir / "llm_costs.jsonl"
    if path.is_file():
        return [LLMCost.model_validate_json(ln) for ln in path.read_text().splitlines() if ln.strip()]
    return [LLMCost.model_validate(r.event.data) for r in run.records if r.event.action == Action.LLM_CALL]


def _rel(path: Path) -> str:
    """A source path relative to the repo root, so kpis.json is the same on every clone."""
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _found_by(runs_dir: Path, run_ids: Sequence[str]) -> dict[str, dict[str, str]]:
    """{model: {drift or finding id: rule | agent | both}} for the scored runs (S11)."""
    out: dict[str, dict[str, str]] = {}
    for rid in run_ids:
        d = runs_dir / str(rid)
        model = (_read_json(d / "run.json") or {}).get("model_key") if (d / "run.json").is_file() else None
        if not model:
            continue
        drift = (
            {x["id"]: x.get("found_by", "agent") for x in (_read_json(d / "drift.json") or [])}
            if (d / "drift.json").is_file()
            else {}
        )
        findings = _read_json(d / "findings.json") if (d / "findings.json").is_file() else []
        by_finding = {
            f["id"]: drift.get(f.get("drift_id") or "", "agent")
            if f.get("source") == "drift"
            else ("rule" if f.get("source") == "rule" else "agent")
            for f in findings or []
        }
        out[model] = {**drift, **by_finding}
    return out


def build_kpis(
    *,
    runs_dir: Path | str = RUNS_DIR,
    drift_dir: Path | str = FIXTURES_DIR / "drift",
    scoring_dir: Path | str = RESULTS_DIR / "scoring",
    mutants_path: Path | str = RESULTS_DIR / "mutants.json",
    factcheck_cases_path: Path | str = FIXTURES_DIR / "factcheck" / "seeded_wrong_numbers.yaml",
    parity_run: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Collect every input that exists and compute all KPIs. Missing inputs become "n/a" with a reason."""
    runs_dir, drift_dir, scoring_dir = Path(runs_dir), Path(drift_dir), Path(scoring_dir)
    mutants_path, factcheck_cases_path = Path(mutants_path), Path(factcheck_cases_path)
    run_dirs = _run_dirs(runs_dir)
    runs = {d.name: load_run(d) for d in run_dirs}

    # answer keys, split by set
    keys: dict[str, list[tuple[Path, Mapping[str, Any]]]] = {"self": [], "outsider": []}
    for p in sorted(drift_dir.glob("*answer_key*.y*ml")) if drift_dir.is_dir() else []:
        doc = _read_yaml(p) or {}
        set_name = str(doc.get("set") or ("outsider" if "outsider" in p.name else "self"))
        keys.setdefault(set_name, []).append((p, doc))
    kpis: dict[str, KPI] = {}
    for set_name, key, label in (
        ("self", "defect_recall_self", "Self-planted defect recall (M1–M3 seeds)"),
        ("outsider", "defect_recall_outsider", "Outsider held-out defect recall (M2 copy)"),
    ):
        sheet_path = scoring_dir / f"defects_{set_name}.yaml"
        sheet = _read_yaml(sheet_path) if sheet_path.is_file() else None
        srcs = [_rel(p) for p, _ in keys.get(set_name, [])] + (
            [_rel(sheet_path)] if sheet is not None else []
        )
        kpis[key] = defect_recall(
            [d for _, d in keys.get(set_name, [])],
            sheet,
            key=key,
            label=label,
            sources=srcs,
            found_by=_found_by(runs_dir, (sheet or {}).get("run_ids") or []) if sheet else None,
        )

    kpis["mutant_detection"] = mutant_detection(
        _read_json(mutants_path) if mutants_path.is_file() else None, sources=[_rel(mutants_path)]
    )
    kpis["factcheck_seeded"] = factcheck_seeded(
        _read_yaml(factcheck_cases_path) if factcheck_cases_path.is_file() else None,
        sources=[_rel(factcheck_cases_path)],
    )
    fc_paths = [d / "factcheck.json" for d in run_dirs if (d / "factcheck.json").is_file()]
    kpis["factcheck_live"] = factcheck_live(
        [FactCheckLog.load(p) for p in fc_paths],
        mode_of={d.name: str(runs[d.name].meta.get("mode", "")) for d in run_dirs},
        sources=[_rel(p) for p in fc_paths],
    )

    before = {}
    after: dict[str, Mapping[str, Any]] = {}
    for p in sorted(scoring_dir.glob("completeness_before_*.y*ml")) if scoring_dir.is_dir() else []:
        doc = _read_yaml(p) or {}
        before[str(doc.get("model_key") or p.stem.removeprefix("completeness_before_"))] = doc
    for p in sorted(scoring_dir.glob("completeness_after_*.y*ml")) if scoring_dir.is_dir() else []:
        doc = _read_yaml(p) or {}
        after[str(doc.get("model_key") or p.stem.removeprefix("completeness_after_"))] = doc
    blind_after = set(after)  # a blind "after" sheet wins over the computed coverage
    for d in run_dirs:  # sorted, so the latest run per model with a coverage result wins
        cov = d / "coverage.json"
        mk = runs[d.name].model_key
        if cov.is_file() and mk not in blind_after:
            doc = _read_json(cov).get("documentation", {})
            after[mk] = {
                "numerator": doc.get("numerator", 0),
                "denominator": doc.get("denominator", 16),
                "run_id": d.name,
            }
    kpis["doc_completeness"] = doc_completeness(before, after, sources=[_rel(scoring_dir)])

    parity_dirs = [d for d in run_dirs if (d / "parity.json").is_file()]
    if parity_run is not None:
        parity_dirs = [d for d in parity_dirs if d.name == parity_run]
    pdir = parity_dirs[-1] if parity_dirs else None
    kpis["parity_levels"] = parity_levels(
        _read_json(pdir / "parity.json") if pdir else None,
        run_id=pdir.name if pdir else None,
        sources=[_rel(pdir / "parity.json")] if pdir else [],
    )

    kpis["time_per_stage"] = time_per_stage(list(runs.values()), sources=[_rel(runs_dir)])
    kpis["llm_cost"] = llm_cost(
        {d.name: _load_costs(runs[d.name], d) for d in run_dirs},
        model_of={d.name: runs[d.name].model_key for d in run_dirs},
        mode_of={d.name: str(runs[d.name].meta.get("mode", "")) for d in run_dirs},
        sources=[_rel(runs_dir)],
    )

    groups: dict[str, list[Path]] = {}
    for d in run_dirs:
        meta = runs[d.name].meta
        if str(meta.get("mode", "")) != "replay":
            continue
        source = meta.get("replay_of")
        gname = str(source or runs[d.name].model_key)
        groups.setdefault(gname, [])
        if source and (runs_dir / str(source)).is_dir() and runs_dir / str(source) not in groups[gname]:
            groups[gname].append(runs_dir / str(source))
        groups[gname].append(d)
    kpis["reproducibility"] = reproducibility(groups, sources=[_rel(runs_dir)])

    body = {k: v.model_dump(mode="json") for k, v in kpis.items()}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": (now or datetime.now(UTC)).isoformat(),
        "policy": POLICY,
        "kpis": body,
        "digest": digest,
    }


def write_kpis(data: Mapping[str, Any], path: Path | str | None = None) -> Path:
    """Write ``results/kpis.json`` (sorted keys; ``digest`` excludes the timestamp)."""
    out = Path(path) if path is not None else RESULTS_DIR / "kpis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return out


def main() -> None:  # pragma: no cover - thin CLI wrapper
    data = build_kpis()
    path = write_kpis(data)
    for k, v in data["kpis"].items():
        print(f"{k:24} {v['display']}" + (f"  [{v['reason']}]" if v["status"] == "n/a" else ""))
    print(f"wrote {path}")


if __name__ == "__main__":  # pragma: no cover
    main()
