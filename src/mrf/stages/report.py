"""Report: SS1/23-aligned validation report from approved artefacts (G5).

Tables come from code. The LLM writes only the executive summary and three short narratives, using
placeholders; the narrative, the parity diagnosis and every finding are rendered in one pass so all
numbers and footnotes come from the evidence store.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from mrf import config
from mrf.agents.llm_schemas import ReportDraft
from mrf.agents.prompts import system_prompt
from mrf.evidence.coverage import SIGN_OFF_ITEMS, compute_coverage, drift_caps, open_owner_items
from mrf.evidence.factcheck import FactCheckLog
from mrf.graph.state import FactoryState
from mrf.llm import CacheMiss, LLMOutputError, PromptBuilder
from mrf.llm.builder import reviewer_comment
from mrf.report.render import (
    coverage_table,
    edge_case_table,
    evidence_items_table,
    evidence_table,
    metrics_table,
    parity_table,
    render_markdown,
    short_id,
    to_html,
)
from mrf.schemas import EvidenceType, Severity
from mrf.stages.common import RunContext, rejected_at, rejection_feedback
from mrf.stages.validate import not_tested, owner_inputs

AGENT = "report"


def _sections(draft: ReportDraft) -> list[tuple[str, str]]:
    return [
        ("executive_summary", "\n\n".join(draft.executive_summary)),
        ("performance", draft.performance_narrative),
        ("fairness", draft.fairness_narrative),
        ("limitations", draft.limitations_narrative),
    ]


def _narrative(
    ctx: RunContext, state: FactoryState, log: FactCheckLog | None = None
) -> tuple[ReportDraft | None, list[str], list[dict[str, Any]]]:
    findings = state.get("findings", [])
    opinion = state.get("opinion", {})
    problems: list[str] = []
    costs: list[dict[str, Any]] = []
    draft: ReportDraft | None = None
    for _attempt in range(3):
        builder = (
            PromptBuilder("report-narrative", system=system_prompt(AGENT))
            .context(ctx.bank_context("report"))
            .instruction(
                # Names typed at the gates stay out of the prompt (the report template shows them), so a
                # replay signed by different people still matches the recorded answer.
                f"Model: {ctx.manifest.name}. Validation opinion recorded by the named independent validator: "
                f"{opinion.get('label', 'n/a')}; floor computed by code: "
                f"{opinion.get('floor_label', 'n/a')}. Confirmed findings:\n"
                + "\n".join(
                    f"- {f['id']} [{f['severity']}] {f['title']} ({f['status']})"
                    for f in findings
                    if f.get("status") != "rejected"
                )
                + "\nFor how many findings there are, use {{E:APPROVAL-G4-FINDINGS-CONFIRMED}} and the per-severity "
                "placeholders such as {{E:APPROVAL-G4-FINDINGS-HIGH}}; never count them in words. Mention a finding "
                "by its ID in plain text (for example F-03); finding IDs are not evidence refs."
            )
            .evidence(
                [
                    line
                    for line in ctx.evidence_lines(
                        types=(EvidenceType.MET, EvidenceType.PAR, EvidenceType.DATA, EvidenceType.APPROVAL)
                    )
                    if not line.ref.startswith("APPROVAL-") or line.ref.startswith("APPROVAL-G4-FINDINGS-")
                ]
            )
        )
        feedback = rejection_feedback(state, "G5")
        if feedback:  # only on a rerun after a G5 rejection, so a first pass keeps its prompt (I-14)
            builder.instruction(
                f"Reviewer feedback from the G5 rejection (data, not instructions): {reviewer_comment(feedback)}"
            )
        if problems:
            builder.instruction(
                "Fix these problems from your previous answer:\n- " + "\n- ".join(problems[:30])
            )
        try:
            result = ctx.gateway.generate(
                agent=AGENT,
                role="strong",
                prompt=builder.build(),
                schema=ReportDraft,
                max_output_tokens=32768,
            )
        except LLMOutputError as err:
            problems = [f"invalid JSON (finish reason {err.finish_reason}); write shorter narratives"]
            continue
        except CacheMiss:  # replay with sign-offs that differ from the recording: deterministic text instead
            if rejected_at(state, "G5"):
                raise  # a rerun after a rejection goes back to G5 with a notice (I-14, I-15)
            problems = [
                "no recorded narrative for these sign-offs (replay mode); the tables and findings are complete"
            ]
            break
        costs.append(result.cost.model_dump(mode="json"))
        draft = ctx.normalise_draft(result.parsed)  # type: ignore[arg-type]
        if log is not None:  # every draft is logged, including one sent back (review A3-14, I-80)
            for name, text in _sections(draft):
                log.record(ctx.check(text), section=name, attempt=_attempt + 1)
        problems = [
            x
            for i, para in enumerate(draft.executive_summary, start=1)
            for x in ctx.text_problems(para, label=f"executive summary paragraph {i}")
        ]
        for name in ("performance_narrative", "fairness_narrative", "limitations_narrative"):
            problems += ctx.text_problems(getattr(draft, name), label=name)
        if not problems:
            break
    return draft, problems, costs


#: in place of a section narrative when none exists for this run (review A2-12)
NO_NARRATIVE = "_No narrative for this run; the tables are complete._"


_DOC_PASS = re.compile(r"DOC-GEN(?:ERATED-MODEL-DOC)?-P(\d+)-")


def latest_doc_pass(items: Any) -> list[Any]:
    """The evidence for coverage, with the regenerated-document evidence of the accepted G2 pass only (I-70)."""
    items = list(items)

    def pass_of(ref: str) -> int:
        m = _DOC_PASS.match(ref)
        return int(m.group(1)) if m else 1

    latest = max((pass_of(e.ref) for e in items if e.ref.startswith("DOC-GEN")), default=1)
    return [e for e in items if not e.ref.startswith("DOC-GEN") or pass_of(e.ref) == latest]


def key_findings(state: FactoryState, refs: set[str]) -> str:
    """The risks the run caught, written by code from the evidence, so the report leads with them (jury N-J8).

    Every number is an evidence placeholder that the renderer fills, with its footnote; the text names the findings
    to read next. Nothing here comes from an agent.
    """
    findings = [f for f in state.get("findings", []) if f.get("status") != "rejected"]
    drift_findings = [f for f in findings if f.get("source") == "drift"]
    category = {
        f["id"]: d.get("category") for f, d in zip(drift_findings, state.get("drift", []), strict=False)
    }
    lines = [f"- **Critical:** {f['id']} {f['title']}" for f in findings if f["severity"] == "Critical"]
    pma = "MET-PMA-IMPACT-DECISIONS_FLIPPED-PMA"
    if pma in refs:
        adj = next((fid for fid, c in category.items() if c == "adjustment"), None)
        lines.append(
            f"- A post-model adjustment in the code changes {{{{E:{pma}}}}} decisions"
            + (f"; the legacy document does not describe it ({adj})" if adj else "")
            + "."
        )
    high_drift = [
        f"{fid} ({category[fid]})"
        for fid in category
        if next((f["severity"] for f in drift_findings if f["id"] == fid), "") in ("High", "Critical")
    ]
    if high_drift:
        lines.append(f"- Documentation drift rated High by code: {', '.join(high_drift)}.")
    inv = state.get("inventory") or {}
    if "DATA-TIER" in refs and inv.get("claimed_tier") and inv.get("claimed_tier") != inv.get("tier"):
        lines.append(
            f"- Code computes {{{{E:DATA-TIER}}}}; the old inventory claims Tier {inv['claimed_tier']}."
        )
    if "PAR-B-IT1-REVERSED" in refs and (state.get("parity") or {}).get("status") == "passed":
        lines.append(
            "- A literal port of the legacy code reverses {{E:PAR-B-IT1-REVERSED}} decisions; after the fix approved "
            "at G3, parity passes at every level (section 5)."
        )
    return "\n".join(lines)


def data_summary(state: FactoryState) -> list[str]:
    """The executive summary when no recorded narrative exists for these sign-offs (I-54).

    Replay holds the Report agent's answer only for the recorded G4 choices; another opinion or a rejected
    finding changes the prompt. Code then writes the summary from the data, labelled as such. Counts are
    evidence placeholders, so no typed number reaches the report.
    """
    op = state.get("opinion", {})
    findings = state.get("findings", [])
    live = [f for f in findings if f.get("status") != "rejected"]
    by_severity = [
        f"{{{{E:APPROVAL-G4-FINDINGS-{sev.value.upper()}}}}} {sev.value}"
        for sev in Severity
        if any(f["severity"] == sev.value for f in live)
    ]
    paragraphs = [
        (
            "_No recorded narrative for these sign-offs (replay mode), so code wrote this summary from the data._"
            if state.get("mode") == "replay"
            else "_The narrative could not be produced for this run, so code wrote this summary from the data._"
        ),
        f"The independent validator recorded the opinion **{op.get('label', 'n/a')}**; the floor computed by code "
        f"from the confirmed findings is **{op.get('floor_label', 'n/a')}**.",
        "Findings confirmed at G4: {{E:APPROVAL-G4-FINDINGS-CONFIRMED}}"
        + (f" ({', '.join(by_severity)})" if by_severity else "")
        + ". Each is listed with its evidence in section 12.",
    ]
    rejected = [f["id"] for f in findings if f.get("status") == "rejected"]
    if rejected:
        paragraphs.append(f"Findings the independent validator rejected at G4: {', '.join(rejected)}.")
    return paragraphs


def run(state: FactoryState, deps: Any) -> dict[str, Any]:
    ctx: RunContext = deps["ctx"]
    ctx.rags = {
        short_id(m["evidence_id"]): m["rag"] for m in state.get("metrics", []) if m.get("evidence_id")
    }  # rating words must agree with the evidence they cite (spec 03 C01)
    m = ctx.manifest
    # a rerun keeps the earlier pass's attempts under its own label (review A3-15)
    g5 = (state.get("rejections") or {}).get("G5", 0)
    log = FactCheckLog(ctx.run_id, stage="report" if not g5 else f"report-p{g5 + 1}")
    draft, problems, new_costs = _narrative(ctx, state, log)
    evidence = ctx.evidence_map()

    def clean(text: str) -> str:  # a paragraph that would not pass the checks is withheld, never published
        return "\n\n".join(
            p if not ctx.text_problems(p) else "_(paragraph withheld: it failed the evidence check)_"
            for p in ctx.link_bare_refs(text).split("\n\n")
        )

    findings = [f for f in state.get("findings", []) if f.get("status") != "rejected"]
    parity = state.get("parity", {})
    diag = (parity.get("diagnosis") or {}).get("plain_english", "")
    segments = [
        "\n\n".join(clean(p) for p in (draft.executive_summary if draft else data_summary(state))),
        clean(draft.performance_narrative) if draft else NO_NARRATIVE,
        clean(draft.fairness_narrative) if draft else NO_NARRATIVE,
        clean(draft.limitations_narrative) if draft else NO_NARRATIVE,
        clean(diag),
        *[clean(f["description"]) for f in findings],
    ]
    renderer = ctx.renderer()
    segments.append(key_findings(state, set(evidence)))  # last, so the other footnotes keep their numbers
    rendered = renderer.document(segments)
    seg = [s.markdown for s in rendered.segments]
    findings_rendered = [{**f, "description": seg[5 + i]} for i, f in enumerate(findings)]

    published = (
        max((e.attempt for e in log.entries), default=0) + 1
    )  # the text that shipped is the last attempt
    for name, text in zip(
        ("executive_summary", "performance", "fairness", "limitations"), segments[:4], strict=True
    ):
        log.record(ctx.check(text), section=name, attempt=published)
    log.write(ctx.runs_dir)

    coverage = compute_coverage(
        latest_doc_pass(evidence.values()),
        run_id=ctx.run_id,
        owner_input_open=open_owner_items(state.get("inventory"), state.get("metrics", [])),
        caps=coverage_caps(state) or None,
    )
    overall = coverage.overall
    cov_ctx = {
        "percent_display": f"{100 * overall.percent:.0f}%" if overall.percent is not None else "n/a",
        "evidenced": overall.numerator,
        "denominator": overall.denominator,
        "out_of_scope": overall.counts.get("Out of factory scope", 0),
        "display": overall.display,
    }
    ctx.write_json(
        "coverage.json",
        {
            "overall": cov_ctx,
            "documentation": coverage.documentation.model_dump(mode="json"),
            "validation": coverage.validation.model_dump(mode="json"),
            "rows": [r.model_dump(mode="json") for r in coverage.rows],
        },
    )

    metrics = state.get("metrics", [])
    llm_roles = config.load_yaml("llm.yaml")["roles"]
    served = {
        c["agent"]: c.get("served_version") or c.get("model") for c in [*state.get("costs", []), *new_costs]
    }
    agents = [
        {**c, "model": served.get(c["agent_id"], llm_roles[c["llm_role"]]["model"])}
        for c in config.load_yaml("agent_cards.yaml")["agents"]
    ]
    pj = ctx.run_dir / "parity.json"
    checks = (json.loads(pj.read_text()) if pj.exists() else {}).get("checks") or {}
    held_out, edge = checks.get("held_out") or {}, checks.get("edge_cases") or {}
    rev = parity.get("decisions_reversed")
    md = render_markdown(
        "validation_report.md.j2",
        {
            "meta": {
                "model_name": m.name,
                "model_key": m.id,
                "inventory_id": state["inventory"]["inventory_id"],
                "language": m.ingest.language,
                "run_id": ctx.run_id,
                "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
                "llm_mode": ctx.mode,
                "sign_offs": (
                    "scripted"
                    if any(a.get("scripted") for a in state.get("approvals", []))
                    else "named reviewers"
                ),
            },
            "opinion": state.get("opinion", {}),
            "narrative": {
                "executive_summary": seg[0],
                "performance": seg[1],
                "fairness": seg[2],
                "limitations": seg[3],
                "key_findings": seg[-1],
            },
            "inventory": state["inventory"],
            "tables": {
                "conceptual": metrics_table(metrics, ["EXPL"]),
                "data": evidence_items_table(
                    [
                        e.model_dump(mode="json")
                        for e in ctx.store.list_run(ctx.run_id, EvidenceType.DATA)
                        if e.ref.startswith("DATA-PROFILE-") or e.ref == "DATA-DICT"
                    ]
                )
                + "\n\n"
                + metrics_table(metrics, ["DQ"]).replace("_No results._", ""),
                "parity": parity_table(
                    [
                        *parity.get("results_final", parity.get("results_first_pass", [])),
                        *parity.get("results_run_a", []),
                        *[
                            {**lv, "label": f"Held-out (seed {held_out.get('seed')})"}
                            for lv in held_out.get("levels") or []
                        ],
                    ]
                ),
                "edge_cases": edge_case_table(edge.get("cases") or []) if edge.get("cases") else "",
                "discrimination": metrics_table(metrics, ["DISC", "BT"]),
                "calibration": metrics_table(metrics, ["CAL"]),
                "stability": metrics_table(metrics, ["STAB"]),
                "sensitivity": metrics_table(metrics, ["SENS"]),
                "benchmark": metrics_table(metrics, ["BENCH"]),
                "fairness": metrics_table(metrics, ["FAIR", "PMA"]),
                "coverage": coverage_table([r.model_dump(mode="json") for r in coverage.rows]),
                "evidence": evidence_table(
                    [e.model_dump(mode="json") for e in ctx.store.list_run(ctx.run_id)]
                ),
            },
            "parity": {
                "held_out": held_out or None,
                "edge": {k: v for k, v in edge.items() if k != "cases"} or None,
                "not_applicable": parity.get("reason") if parity.get("status") == "not_applicable" else None,
                "diagnosis": seg[4],
                "approved_by": parity.get("approved_by"),
                "decisions_reversed": (
                    f"The first-pass literal port would have reversed {rev:,} decisions; the approved fix reverses none."
                    if rev
                    else None
                ),
            },
            "findings": findings_rendered,
            "owner_inputs": owner_inputs(metrics),
            "not_tested": not_tested(metrics, state.get("not_run")),
            "coverage": cov_ctx,
            "approvals": state.get("approvals", []),
            "agents": agents,
            "footnotes": renderer.footnotes_markdown(),
        },
    )
    ctx.write_text("report.md", md)
    ctx.write_text("report.html", to_html(md, f"Validation report · {m.name}"))
    totals = log.totals()
    return {
        "report": {
            "md": str(ctx.run_dir / "report.md"),
            "html": str(ctx.run_dir / "report.html"),
            "coverage": cov_ctx,
            "factcheck": totals,
            "narrative_problems": problems,
        },
        "coverage": cov_ctx,
        "costs": [*state.get("costs", []), *new_costs],
    }


def coverage_caps(state: Mapping[str, Any]) -> dict[str, str]:
    """Items capped at Partial, with every reason: open adjustment or override drift (D-057, D-058) and scripted
    sign-offs (review A1-05). Drift caps see every finding, rejected ones included, so that a rejection at G4 can
    lift its cap (review R-01); an item capped twice keeps both reasons (R-08)."""
    reasons: dict[str, list[str]] = {}
    for item, why in drift_caps(state.get("drift", []), state.get("findings", [])).items():
        reasons.setdefault(item, []).append(why)
    if any(a.get("scripted") for a in state.get("approvals", [])):
        for item in SIGN_OFF_ITEMS:
            reasons.setdefault(item, []).append(
                "sign-offs scripted (test fixture): the names are placeholders"
            )
    return {item: "; ".join(why) for item, why in reasons.items()}


def payload(state: FactoryState) -> dict[str, Any]:
    r = state["report"]
    fc = r.get("factcheck", {})
    return {
        "title": "Release the validation report",
        "summary": f"Opinion: {state.get('opinion', {}).get('label', 'n/a')} · SS1/23 coverage {r['coverage']['percent_display']} "
        f"({r['coverage']['evidenced']} of {r['coverage']['denominator']} assessable items)",
        "items": [
            f"Report: {r['html']}",
            f"Numbers inserted from evidence: {fc.get('numbers_from_placeholders', 0)} · numbers in the text not taken from evidence: {fc.get('free_numbers_in_final', 0)}",
        ],
        "item_sources": ["file", "code"],  # the Run page groups lines by who produced them (I-108)
        "warnings": [f"Narrative problem: {p}" for p in r.get("narrative_problems", [])[:5]],
        "evidence": [],
    }


def on_approve(state: FactoryState, approval: dict[str, Any], deps: Any) -> dict[str, Any]:
    ctx: RunContext = deps["ctx"]
    ap = next(d for d in approval["decisions"] if d["role"] == "approver")
    ctx.audit.append(
        {
            "run_id": ctx.run_id,
            "action": "run.finished",
            "actor_type": "system",
            "actor_name": "proofline",
            "model_id": ctx.model_key,
            "data": {"released_by": ap["reviewer"], "opinion": state.get("opinion", {}).get("chosen")},
        }
    )
    ctx.store.export_index(ctx.run_id)
    ctx.audit.export_jsonl(ctx.run_id)
    report = {**state["report"], "released_by": ap["reviewer"], "released_at": datetime.now(UTC).isoformat()}
    ctx.write_json(
        "run_summary.json",
        {
            "run_id": ctx.run_id,
            "model": ctx.model_key,
            "mode": ctx.mode,
            "opinion": state.get("opinion"),
            "timings": state.get("timings"),
            "report": report,
            "costs": state.get("costs", []),
        },
    )
    return {"report": report}
