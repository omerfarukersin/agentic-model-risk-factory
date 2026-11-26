"""Discover: deterministic facts + LLM-drafted descriptive fields → a tiered inventory record (G1)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import pandas as pd

from mrf import config
from mrf.agents.llm_schemas import InventoryDraft
from mrf.agents.prompts import system_prompt
from mrf.graph.state import FactoryState
from mrf.ingest import extract_facts
from mrf.ingest.extract import SUSPICIOUS_RE, CodeFacts, Located
from mrf.llm import DocExcerpt, PromptBuilder, SchemaInfo
from mrf.llm.builder import reviewer_comment
from mrf.schemas import EvidenceType, InventoryRecord, compute_tier
from mrf.stages.common import RunContext, fmt_value, register_code_facts

AGENT = "discover"
MAX_DRAFTED_FIELDS = 10


def classify(name: str, intended_use: str, facts: CodeFacts) -> tuple[int, int, str]:
    """Deterministic materiality and complexity (spec 01 §2.2, simplified). Returns (M, C, rationale)."""
    text = f"{name} {intended_use}".lower()
    if any(
        k in text
        for k in ("credit", "pd ", "scorecard", "limit", "application", "lending", "pricing", "premium")
    ):
        materiality, m_why = 3, "drives credit or pricing decisions for retail customers"
    elif "fraud" in text:
        materiality, m_why = 2, "drives fraud alerts reviewed by operations"
    else:
        materiality, m_why = 2, "default materiality: decision use not established"
    proc = (facts.procedure or "").lower()
    if any(k in proc for k in ("boosting", "forest", "classifier", "regressor", "neural")):
        complexity, c_why = 3, f"machine-learning method ({facts.procedure})"
    else:
        complexity, c_why = 2, f"standard statistical method ({facts.procedure or 'unknown'})"
    return materiality, complexity, f"Materiality {materiality}: {m_why}. Complexity {complexity}: {c_why}."


def _data_profile(ctx: RunContext) -> list[str]:
    df = ctx.load_data()
    m = ctx.manifest
    target = m.ingest.target.column
    if target in df.columns:  # a categorical or text target ("0"/"1") still has an event rate
        df[target] = pd.to_numeric(df[target].astype(str), errors="coerce")
    if ctx.data_note():
        ctx.ev(
            EvidenceType.DATA,
            "PROFILE-SOURCE-NOTE",
            title="Data used for this run",
            value=ctx.data_note(),
            source="model.yaml",
            produced_by="mrf.stages.discover",
        )
    split_col = m.ingest.keys.get("split", "SPLIT")
    ctx.ev(
        EvidenceType.DATA,
        "PROFILE-ROWS",
        title="Rows in the model data",
        value=int(len(df)),
        display=fmt_value(int(len(df))),
        source=str(ctx.data_path().relative_to(config.data_root())),
        produced_by="mrf.stages.discover",
    )
    if target in df.columns:
        ctx.ev(
            EvidenceType.DATA,
            "PROFILE-EVENT-RATE",
            title=f"Event rate of {target} (all rows)",
            value=float(df[target].mean()),
            display=fmt_value(float(df[target].mean()), "pct"),
            source="model data",
            produced_by="mrf.stages.discover",
        )
    if split_col in df.columns:
        for split, part in df.groupby(split_col):
            s = str(split).upper()
            ctx.ev(
                EvidenceType.DATA,
                f"PROFILE-ROWS-{s}",
                title=f"Rows in the {s} sample",
                value=int(len(part)),
                display=fmt_value(int(len(part))),
                source="model data",
                produced_by="mrf.stages.discover",
            )
            if target in part.columns and len(part) >= 20:
                ctx.ev(
                    EvidenceType.DATA,
                    f"PROFILE-EVENT-RATE-{s}",
                    title=f"Event rate in the {s} sample",
                    value=float(part[target].mean()),
                    display=fmt_value(float(part[target].mean()), "pct"),
                    source="model data",
                    produced_by="mrf.stages.discover",
                )
    if m.ingest.data_dictionary and (ctx.model_dir / m.ingest.data_dictionary).exists():
        ctx.ev(
            EvidenceType.DATA,
            "DICT",
            title="Data dictionary supplied with the model",
            value=m.ingest.data_dictionary,
            source=m.ingest.data_dictionary,
            produced_by="mrf.stages.discover",
        )
    protected = [col for col in (m.fairness.protected if m.fairness else {}) if col in df.columns]
    ctx.ev(
        EvidenceType.DATA,
        "PROFILE-GROUPS-PRESENT",
        title="Protected or proxy attributes present in the data",
        value=", ".join(protected) or "none",
        source="model data + manifest",
        produced_by="mrf.stages.discover",
    )
    return protected


WITHHELD = "OWNER INPUT REQUIRED: {what} (the draft failed the evidence check)"


def check_draft(draft: InventoryDraft, text_problems: Callable[[str], list[Any]]) -> dict[str, Any]:
    """Every text field the Discover agent drafted, through the evidence check (I-59).

    A failing field or list item becomes an owner question; a failing owner question is dropped (as in the
    Document stage); a failing LLM rationale is withheld. Nothing the agent typed reaches the inventory unchecked.
    """

    def one(text: str | None, what: str) -> str | None:
        return WITHHELD.format(what=what) if text and text_problems(text) else text

    rationale = f"{draft.materiality_rationale} {draft.complexity_rationale}".strip()
    return {
        "purpose": one(draft.purpose, "purpose"),
        "model_type": one(draft.model_type, "model type"),
        "intended_use": one(draft.intended_use, "intended use"),
        "downstream_uses": [one(x, "downstream uses") or "" for x in draft.downstream_uses],
        "limitations": [one(x, "limitations") or "" for x in draft.limitations],
        "dependencies": [one(x, "dependencies") or "" for x in draft.dependencies],
        "owner_input_required": [  # a failing question leaves a trace, never silence (review A1-16)
            q if not text_problems(q) else "(a question was withheld: it failed the evidence check)"
            for q in draft.owner_input_required
        ],
        "llm_rationale": (
            "(withheld: it failed the evidence check)"
            if rationale and text_problems(rationale)
            else rationale
        ),
    }


def run(state: FactoryState, deps: Any) -> dict[str, Any]:
    ctx: RunContext = deps["ctx"]
    m = ctx.manifest
    code_files = m.ingest.code_files or [m.ingest.entrypoint]
    facts = extract_facts(ctx.model_dir, code_files, m.ingest.language)
    # The legacy documents and the data dictionary are as untrusted as the code: scan them too.
    for rel in [*m.ingest.docs, *([m.ingest.data_dictionary] if m.ingest.data_dictionary else [])]:
        path = ctx.model_dir / rel
        if path.exists():
            for i, line in enumerate(path.read_text().splitlines(), start=1):
                if SUSPICIOUS_RE.search(line):
                    facts.suspicious.append(Located(text=line.strip()[:200], locator=f"{rel}#L{i}", line=i))
    register_code_facts(ctx, facts)
    _data_profile(ctx)

    claimed = m.claimed.model_dump(mode="json") if m.claimed else {}
    materiality, complexity, tier_rationale = classify(m.name, claimed.get("intended_use") or "", facts)
    tier = compute_tier(materiality, complexity)

    builder = (
        PromptBuilder("discover-inventory", system=system_prompt(AGENT))
        .context(ctx.bank_context("discover"))
        .instruction(
            f"Draft the descriptive inventory fields for model '{m.name}' (id {m.id}). Code facts: language "
            f"{m.ingest.language}, procedure {facts.procedure}, target {facts.target}, inputs "
            f"{', '.join(facts.predictors) or 'see data dictionary'}. The tier is computed by code (Tier {tier}); "
            "you only write the materiality and complexity rationales in words. Feedback from the reviewer, if any: "
            + (reviewer_comment(state.get("gate_feedback", {}).get("G1")) or "none")  # quoted data (I-73)
        )
        .untrusted("old-inventory", "model.yaml claimed fields (may be stale)", str(claimed))
    )
    dd = ctx.model_dir / (m.ingest.data_dictionary or "data_dictionary.csv")
    if dd.exists():
        rows = [line.split(",", 3) for line in dd.read_text().splitlines()[1:40]]
        builder.schema(
            SchemaInfo(
                name="data dictionary", columns=[{"name": r[0], "info": ",".join(r[1:])} for r in rows if r]
            )
        )
    if m.ingest.docs:
        doc_path = ctx.model_dir / m.ingest.docs[0]
        builder.doc(DocExcerpt(path=m.ingest.docs[0], text="\n".join(doc_path.read_text().splitlines()[:60])))
    result = ctx.gateway.generate(agent=AGENT, role="fast", prompt=builder.build(), schema=InventoryDraft)
    draft: InventoryDraft = result.parsed  # type: ignore[assignment]

    drafted = [
        "purpose",
        "intended_use",
        "model_type",
        "downstream_uses",
        "limitations",
        "dependencies",
        "owner_input_required",
    ][:MAX_DRAFTED_FIELDS]

    c = check_draft(draft, ctx.text_problems)

    inventory = InventoryRecord(
        model_key=m.id,
        inventory_id=m.inventory_id or f"MDL-{m.id.upper()}",
        name=m.name,
        purpose=c["purpose"],
        model_type=c["model_type"],
        language=m.ingest.language,
        target=facts.target or m.ingest.target.column,
        inputs=facts.predictors,
        owner=claimed.get("owner"),
        intended_use=c["intended_use"],
        downstream_uses=c["downstream_uses"],
        limitations=c["limitations"],
        dependencies=c["dependencies"],
        materiality=materiality,
        complexity=complexity,
        tier=tier,
        tier_rationale=f"{tier_rationale} LLM rationale: {c['llm_rationale']}",
        claimed_tier=claimed.get("tier"),
        last_validated=claimed.get("last_validated"),
        status=claimed.get("status"),
        llm_drafted_fields=drafted,
        owner_input_required=c["owner_input_required"],
    )
    ctx.write_json("inventory.json", inventory.model_dump(mode="json"))
    ctx.ev(
        EvidenceType.DATA,
        "TIER",
        title="Computed tier (materiality x complexity)",
        value=tier,
        display=f"Tier {tier}",
        source="mrf.schemas.compute_tier",
        produced_by="mrf.stages.discover",
    )
    return {
        "manifest": m.model_dump(mode="json"),
        "facts": facts.model_dump(mode="json"),
        "inventory": inventory.model_dump(mode="json"),
        "costs": [*state.get("costs", []), result.cost.model_dump(mode="json")],
    }


#: the markers check_draft leaves where it withheld a draft that failed the evidence check
WITHHELD_RE = re.compile(
    r"\(the draft failed the evidence check\)|\(withheld: it failed|\(a question was withheld"
)


def payload(state: FactoryState) -> dict[str, Any]:
    inv = state["inventory"]
    facts = state.get("facts", {})
    warnings = []
    if inv.get("claimed_tier") and inv["claimed_tier"] != inv["tier"]:
        warnings.append(
            f"The old inventory claims Tier {inv['claimed_tier']}; the tiering rule gives Tier {inv['tier']}."
        )
    for s in facts.get("suspicious", []):
        warnings.append(
            f"Suspicious instruction aimed at automated reviewers at {s['locator']} (treated as data)."
        )
    if inv.get("owner_input_required"):
        n = len(inv["owner_input_required"])
        warnings.append(f"{n} question{' needs' if n == 1 else 's need'} the model owner.")
    # each line is tagged with who produced it, so the Run page can group them (I-108). Where code withheld a
    # draft that failed the evidence check, the line says so and goes to the person, not under the agent's name.
    rule, _, llm_rationale = (inv.get("tier_rationale") or "").partition(" LLM rationale: ")

    def drafted(label: str, value: Any) -> tuple[str, str]:
        text = str(value or "")
        if WITHHELD_RE.search(text):
            return (
                f"{label}: withheld, because the agent's draft failed the evidence check; the owner supplies it",
                "check",
            )
        return f"{label} (LLM draft): {text}", "agent"

    questions = [
        ("Owner question: withheld, because it failed the evidence check", "check")
        if WITHHELD_RE.search(q) or "{{" in q or "[E:" in q
        else (f"Owner question (LLM draft): {q}", "agent")
        for q in inv.get("owner_input_required") or []
    ]
    inputs = inv["inputs"]
    lines = [
        ("Inputs: every other column in the training data (R formula `~ .`)", "code")
        if inputs == ["."]
        else (f"Inputs ({len(inputs)}): {', '.join(inputs)}", "code")
        if inputs
        else ("Inputs: none found by the code extractor; the owner confirms them", "check"),
        (f"Tier rule: Tier {inv['tier']}. {rule}", "code" if "LLM" not in rule else "agent"),
        drafted("Purpose", inv.get("purpose")),
        drafted("Intended use", inv.get("intended_use")),
        *([drafted("Tier rationale", llm_rationale)] if llm_rationale else []),
        *questions,
        (f"Owner (claimed, untrusted): {inv.get('owner') or 'not stated'}", "check"),
        (
            "Thresholds and parity tolerances to approve (IV): hash "
            f"{config.config_hash('thresholds.yaml', 'parity.yaml')[:16]}",
            "check",
        ),
    ]
    return {
        "title": "Inventory record and tier",
        "summary": f"{inv['name']} · {inv['language'].upper()} · target {inv['target']} · Tier {inv['tier']}",
        "items": [text for text, _ in lines],
        "item_sources": [source for _, source in lines],
        "warnings": warnings,
        "evidence": ["CODE-MODEL-STATEMENT", "CODE-EVENT-OPTION", "DATA-PROFILE-ROWS", "DATA-TIER"],
    }


def on_approve(state: FactoryState, approval: dict[str, Any], deps: Any = None) -> dict[str, Any]:
    inv = dict(state["inventory"])
    edits = approval.get("edits", {})
    for key in ("owner", "purpose", "intended_use", "model_type"):
        if key in edits:
            inv[key] = edits[key]
    if deps is not None and inv != state["inventory"]:  # the Inventory page reads the file (I-110)
        deps["ctx"].write_json("inventory.json", inv)
    return {"inventory": inv, "approved_config_hash": config.config_hash("thresholds.yaml", "parity.yaml")}
