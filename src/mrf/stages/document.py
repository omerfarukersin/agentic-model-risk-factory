"""Document: evidence-linked documentation (D2, D3, D4, D8, D9, D10) and documentation-drift findings (G2).

The LLM drafts; code validates. Every reference must exist in the evidence store, and every number must come
from a placeholder. A draft with problems goes back to the LLM with the list of errors, at most twice.
Drift severity is set by a deterministic rule, never by the LLM.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from mrf import config
from mrf.agents.llm_schemas import DocumentDraft
from mrf.agents.prompts import prompt_version, system_prompt
from mrf.evidence.factcheck import FactCheckLog
from mrf.graph.state import FactoryState
from mrf.ingest.source import numbered
from mrf.llm import CodeSnippet, DocExcerpt, LLMOutputError, PromptBuilder
from mrf.llm.builder import reviewer_comment
from mrf.repo.settings import load_settings
from mrf.report.render import render_markdown, to_html
from mrf.schemas import DriftFinding, EvidenceType, Severity
from mrf.stages.common import RunContext, severity_counts, slugify
from mrf.stages.drift_rules import merge, rule_drift

AGENT = "document"
MAX_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 65536  # reasoning models spend part of the budget thinking
#: evidence slug topic per regenerated section; matches the coverage mapping's DOC-* patterns
SECTION_TOPICS = {
    "D2": "PURPOSE-USE",
    "D3": "DATA",
    "D4": "METHOD-MODEL",
    "D8": "LIMITATIONS-ASSUMPTIONS",
    "D9": "DRIFT",
    "D10": "OPEN-ITEMS-OWNER",
}
SECTION_TITLES = {
    "D2": "Purpose, scope and use",
    "D3": "Data",
    "D4": "Methodology",
    "D8": "Limitations and expert judgement",
    "D9": "Documentation drift",
    "D10": "Open items",
}
#: Deterministic drift severity by category (C4). The LLM never sets severity.
DRIFT_SEVERITY = {
    "adjustment": Severity.HIGH,
    "override": Severity.HIGH,
    "cutoff": Severity.HIGH,
    "tier": Severity.HIGH,
    "methodology": Severity.HIGH,  # a changed method is a material model change needing validation (D-042)
    "variables": Severity.MEDIUM,
    "performance": Severity.MEDIUM,
    "limitation": Severity.MEDIUM,
    "use": Severity.MEDIUM,
    "owner": Severity.LOW,
    "other": Severity.LOW,
}

OWNER_PREFIX = re.compile(r"^\s*OWNER INPUT REQUIRED:\s*", re.IGNORECASE)


#: a code-side floor from the evidence a drift item cites: the category the agent picks can raise the
#: severity, never lower it below what the cited code implies (adjustments, overrides, cut-offs, the tier,
#: and an instruction aimed at automated reviewers, which is High whatever the category: I-92, D-057)
REF_FLOOR = (
    "CODE-ADJ-",
    "CODE-OVR-",
    "CODE-CMP-",
    "CODE-CONST-CUTOFF",
    "CODE-CONST-THRESH",
    "DATA-TIER",
    "CODE-SUSPICIOUS-",
)


def _drift_severity(category: str, doc_ref: str, code_ref: str) -> Severity:
    by_category = DRIFT_SEVERITY.get(category, Severity.LOW)
    refs = {str(doc_ref).removeprefix("E:"), str(code_ref).removeprefix("E:")}
    floor = Severity.HIGH if any(r.startswith(REF_FLOOR) for r in refs) else Severity.LOW
    rank = list(Severity).index
    severity = by_category if rank(by_category) <= rank(floor) else floor
    bank = _bank_floor(category)
    return bank if bank is not None and rank(bank) < rank(severity) else severity


def _bank_floor(category: str) -> Severity | None:
    """The model repo's minimum severity for a drift category (proofline.yaml rules.drift_severity)."""
    repo = config.model_repo()
    if repo is None:
        return None
    rules = load_settings(repo).rules.drift_severity
    unknown = set(rules) - set(DRIFT_SEVERITY)
    if unknown:
        raise ValueError(f"proofline.yaml rules.drift_severity: unknown categories {sorted(unknown)}")
    return Severity(rules[category]) if category in rules else None


def _doc_sections(text: str) -> list[tuple[str, int, int, str]]:
    """(heading, first line, last line, text) for each markdown section of the legacy document."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if re.match(r"^#{1,3}\s", line)] or [0]
    out = []
    for n, s in enumerate(starts):
        e = (starts[n + 1] - 1) if n + 1 < len(starts) else len(lines) - 1
        out.append(
            (lines[s].lstrip("#").strip() or "Preamble", s + 1, e + 1, "\n".join(lines[s : e + 1]).strip())
        )
    return out


#: a number stated in prose (not part of a date, a version, an ID such as "Tier 3" or "IFRS 9", or a heading)
DOC_NUMBER_RE = re.compile(r"(?<![\w.\-/])(-?\d{1,3}(?:,\d{3})+|-?\d+(?:\.\d+)?)(%?)(?![\w\-/]|\.\d)")
DOC_NUMBER_SKIP = re.compile(
    r"(?:(?i:tier|section|§|sec\.|table|figure|version|v)|\b[A-Z]{2,}[A-Z0-9_-]*)\s*$"
)
MONTHS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
SKIP_SECTIONS = re.compile(r"(?i)version history|sign-?off|glossary|change log")
MAX_DOC_NUMBERS = 80


def _doc_numbers(body: str) -> list[tuple[str, str, int]]:
    """(number as written, context snippet, line offset) for each number the legacy document states.

    Skips paragraph numbering ("3.2 Approach"), dates and days of the month, years, versions and
    product or standard names ("SAS 9.4", "IFRS 9"), which the free-digit rule allows anyway (C8).
    """
    out = []
    for offset, line in enumerate(body.splitlines()):
        if re.match(r"^\s*#", line):
            continue
        is_row = line.lstrip().startswith("|")
        if is_row and len(DOC_NUMBER_RE.findall(line)) > 4:
            continue  # a detailed bin or WoE table row: the numbers are specification, not claims
        for m in DOC_NUMBER_RE.finditer(line):
            before, after = line[: m.start()], line[m.end() :]
            if is_row and re.fullmatch(r"\s*\|\s*", before):
                continue  # a row number in the first cell
            if re.fullmatch(r"\s*(?:\*\*)?", before) and "." in m.group(1):
                continue  # paragraph numbering at the start of a line
            if DOC_NUMBER_SKIP.search(before) or re.search(r"\d{4}-\d{2}-?$", before):
                continue
            if re.match(rf"\s*{MONTHS}", after) or re.search(rf"{MONTHS}\s*$", before):
                continue  # "14 March 2019"
            if re.fullmatch(r"(19|20)\d{2}", m.group(1)):
                continue  # a year
            lo, hi = max(0, m.start() - 50), min(len(line), m.end() + 30)
            out.append((m.group(0), line[lo:hi].strip(), offset))
    return out


def _register_doc_and_coefficients(ctx: RunContext) -> None:
    m = ctx.manifest
    n_numbers = 0
    for rel in m.ingest.docs:
        text = (ctx.model_dir / rel).read_text()
        for i, (heading, first, last, body) in enumerate(_doc_sections(text), start=1):
            ctx.ev(
                EvidenceType.DOC,
                f"SEC-{i}",
                title=f"Legacy document: {heading}",
                value=body[:4000],
                source=rel,
                locator=f"{rel}#L{first}-L{last}",
                produced_by="mrf.stages.document",
            )
            # Numbers the old document states, extracted by code, so drift text can cite them
            # ("the document says {{E:DOC-NUM-5-1}}") instead of retyping them (P1).
            numbers = [] if SKIP_SECTIONS.search(heading) else _doc_numbers(body)
            for j, (num, context, offset) in enumerate(numbers, start=1):
                if n_numbers >= MAX_DOC_NUMBERS:
                    break
                n_numbers += 1
                ctx.ev(
                    EvidenceType.DOC,
                    f"NUM-{i}-{j}",
                    title=f"Number stated in the legacy document ({heading}): …{context}…",
                    value=float(num.rstrip("%").replace(",", "")),
                    display=num,
                    source=rel,
                    locator=f"{rel}#L{first + offset}",
                    produced_by="mrf.stages.document",
                )
    coefs = ctx.baseline_frame("coefficients")
    if coefs is not None and {"Variable", "Estimate"} <= set(coefs.columns):
        for _, row in coefs.iterrows():
            ctx.ev(
                EvidenceType.DATA,
                slugify("COEF", row["Variable"]),
                title=f"Legacy coefficient for {row['Variable']}",
                value=float(row["Estimate"]),
                display=f"{float(row['Estimate']):.4f}",
                source="baseline/coefficients.csv",
                produced_by="mrf.stages.document",
            )


WITHHELD = "_(withheld: failed the evidence check; see the cited evidence)_"
DRIFT_TEXT_FIELDS = ("doc_says", "code_does", "impact")


def _validate(ctx: RunContext, draft: DocumentDraft, known_refs: set[str]) -> list[str]:
    problems: list[str] = []
    for sec in draft.sections:
        for p in sec.paragraphs:
            problems += ctx.text_problems(p, label=sec.section_id)
    for d in draft.drift:
        for ref in (d.doc_ref, d.code_ref):
            if ref.removeprefix("E:") not in known_refs:
                problems.append(f"drift item '{d.category}': unknown evidence ref {ref}")
        for name in ("doc_says", "code_does", "impact"):
            problems += ctx.text_problems(getattr(d, name), label=f"drift item '{d.category}' {name}")
    return problems


def run(state: FactoryState, deps: Any) -> dict[str, Any]:
    ctx: RunContext = deps["ctx"]
    m = ctx.manifest
    _register_doc_and_coefficients(ctx)
    evidence = ctx.evidence_map()
    known = {e.ref for e in evidence.values()}

    code_files = m.ingest.code_files or [m.ingest.entrypoint]
    base = (
        PromptBuilder("document-draft", system=system_prompt(AGENT))
        .context(ctx.bank_context("document"))
        .instruction(
            "Write sections D2, D3, D4, D8, D9 and D10 for this model, and list every documentation-drift item. "
            "Each paragraph must cite evidence refs. Use the code facts and coefficients for D4, the data evidence for "
            "D3, and the legacy document for intended use. In D9, summarise the drift items in words. In D10 list the "
            "owner questions. Be concise: one to three short paragraphs per section and at most twelve drift "
            "items, each stated once. Numbers, including those in drift items, are always placeholders: values in "
            "the code from CODE-* evidence, numbers the old document states from DOC-NUM-* evidence. Never write a "
            "number in digits or in words. Reviewer feedback from a previous rejection: "
            + (reviewer_comment(state.get("gate_feedback", {}).get("G2")) or "none")  # quoted data (I-73)
        )
        .evidence(
            [  # a rerun after a G2 rejection never sees its own earlier draft, so its prompt matches the first pass
                line
                for line in ctx.evidence_lines(types=(EvidenceType.CODE, EvidenceType.DATA, EvidenceType.DOC))
                if not line.ref.startswith("DOC-GEN")
            ]
        )
    )
    # each pass registers its own evidence (evidence is immutable); the first pass keeps the original slugs (I-37)
    rerun = (state.get("rejections") or {}).get("G2", 0)
    pass_tag = f"P{rerun + 1}-" if rerun else ""
    for rel in code_files:
        lines = (ctx.model_dir / rel).read_text().splitlines()
        base.code(CodeSnippet(path=rel, text=numbered(lines), start_line=1, end_line=len(lines)))
    for rel in m.ingest.docs:
        base.doc(DocExcerpt(path=rel, text=numbered((ctx.model_dir / rel).read_text().splitlines())))

    # a rerun keeps the earlier pass's attempts under its own label (review A3-15)
    g2 = (state.get("rejections") or {}).get("G2", 0)
    log = FactCheckLog(ctx.run_id, stage="document" if not g2 else f"document-p{g2 + 1}")
    problems: list[str] = []
    draft: DocumentDraft | None = None
    costs = list(state.get("costs", []))
    for attempt in range(1, MAX_ATTEMPTS + 1):
        builder = base
        if problems:
            builder = PromptBuilder("document-draft", system=system_prompt(AGENT))
            builder._blocks = list(base._blocks)  # same evidence and sources
            builder._manifest = dict(base._manifest)  # the outbound ledger must show what was resent
            builder._has_untrusted = True
            builder.instruction(
                "Your previous draft had these problems. Fix all of them and return the full draft again:\n- "
                + "\n- ".join(problems[:40])
            )
        try:
            result = ctx.gateway.generate(
                agent=AGENT,
                role="strong",
                prompt=builder.build(),
                schema=DocumentDraft,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            )
        except LLMOutputError as err:
            problems = [
                f"Your answer was not valid JSON for the schema (finish reason {err.finish_reason}). "
                "It was probably too long: keep every section to one to three short paragraphs and at most "
                "twelve drift items, and return complete JSON."
            ]
            continue
        costs.append(result.cost.model_dump(mode="json"))
        draft = ctx.normalise_draft(result.parsed)  # type: ignore[arg-type]
        problems = _validate(ctx, draft, known)
        for sec in draft.sections:
            log.record(
                ctx.check("\n\n".join(sec.paragraphs)),
                section=sec.section_id,
                attempt=attempt,
            )
        if not problems:
            break
    if draft is None:
        raise RuntimeError(f"Document agent produced no valid draft: {problems}")

    # Drift found by rule (S11): code compares the facts; rule items the agent missed are added after its own.
    b = m.ingest.baseline
    merged = merge(
        rule_drift(evidence, woe_prefix=b.columns.get("woe_prefix") if b else None), list(draft.drift)
    )
    draft = draft.model_copy(update={"drift": [d for d, _ in merged]})
    found_by = [src for _, src in merged]

    # Drift findings: severity by rule; evidence by reference.
    drift: list[DriftFinding] = []
    for i, d in enumerate(draft.drift, start=1):
        ids = [
            evidence[k].id
            for k in evidence
            if evidence[k].ref in (d.doc_ref.removeprefix("E:"), d.code_ref.removeprefix("E:"))
        ]
        drift.append(
            DriftFinding(
                id=f"DRIFT-{i:02d}",
                model_key=m.id,
                category=d.category,
                doc_says=d.doc_says,
                code_does=d.code_does,
                doc_locator=d.doc_ref,
                code_locator=d.code_ref,
                severity=_drift_severity(d.category, d.doc_ref, d.code_ref),
                evidence_ids=ids,
                found_by=found_by[i - 1],
            )
        )

    # Render the model documentation (only valid refs reach the renderer).
    renderer = ctx.renderer()
    segments = []
    for sec in draft.sections:
        text = "\n\n".join(p for p in sec.paragraphs if not ctx.text_problems(p))  # blocked text never ships
        segments.append(text or "_No validated content._")
    # Drift text goes through the same gate and the same render pass, so footnotes number consistently.
    drift_fields = [
        (i, name, getattr(d, name)) for i, d in enumerate(draft.drift) for name in DRIFT_TEXT_FIELDS
    ]
    drift_ok = [not ctx.text_problems(text) for _, _, text in drift_fields]
    # the agent writes "OWNER INPUT REQUIRED: <question>"; the template adds the prefix itself (I-11). The questions
    # pass the same gate and the same render pass, so their numbers and citations resolve too (M3's do, D-056)
    owner_questions = [OWNER_PREFIX.sub("", q) for q in draft.owner_questions]
    owner_ok = [q for q in owner_questions if not ctx.text_problems(q)]
    rendered = renderer.document(
        segments + [t for (_, _, t), ok in zip(drift_fields, drift_ok, strict=True) if ok] + owner_ok
    )
    n_sec = len(segments)
    drift_md: dict[tuple[int, str], str] = {}
    k = n_sec
    for (i, name, _), ok in zip(drift_fields, drift_ok, strict=True):
        if ok:
            drift_md[(i, name)] = " ".join(rendered.segments[k].markdown.split())  # one table cell
            k += 1
        else:
            d = draft.drift[i]
            ref = {"doc_says": d.doc_ref, "code_does": d.code_ref}.get(name, f"{d.doc_ref}, {d.code_ref}")
            drift_md[(i, name)] = f"_(withheld: failed the evidence check; see `{ref.replace('E:', '')}`)_"
    open_items = [" ".join(seg.markdown.split()) for seg in rendered.segments[k : k + len(owner_ok)]]
    sections = [
        {
            "section_id": sec.section_id,
            "title": SECTION_TITLES.get(sec.section_id, sec.title),
            "body": seg.markdown,
        }
        for sec, seg in zip(draft.sections, rendered.segments[:n_sec], strict=True)
    ]
    for sec in sections:
        if sec["section_id"] in SECTION_TOPICS and "_No validated content._" not in sec["body"]:
            ctx.ev(
                EvidenceType.DOC,
                f"GEN-{pass_tag}{sec['section_id']}-{SECTION_TOPICS[sec['section_id']]}",
                title=f"Regenerated documentation {sec['section_id']}: {sec['title']}",
                value=sec["title"],
                source="model_doc.md",
                locator=f"model_doc.md#{sec['section_id'].lower()}",
                produced_by="mrf.stages.document",
            )
    served = next(
        (c.get("served_version") or c.get("model") for c in reversed(costs) if c.get("agent") == AGENT), "n/a"
    )
    md = render_markdown(
        "model_doc.md.j2",
        {
            "meta": {
                "model_name": m.name,
                "model_key": m.id,
                "inventory_id": state["inventory"]["inventory_id"],
                "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
                "prompt_version": prompt_version(AGENT),
                "served_model": served,
                "run_id": ctx.run_id,
                "approval_state": "draft, awaiting G2",
            },
            "inventory": state["inventory"],
            "sections": [s for s in sections if s["section_id"] not in ("D9", "D10")],
            "drift": [  # drift text passes the same publish gate as the sections (P1, D-039)
                {**d.model_dump(mode="json"), **{name: drift_md[(i, name)] for name in DRIFT_TEXT_FIELDS}}
                for i, d in enumerate(drift)
            ],
            "open_items": open_items,
            "footnotes": renderer.footnotes_markdown(),
        },
    )
    ctx.write_text("model_doc.md", md)
    ctx.write_text("model_doc.html", to_html(md, f"Model documentation · {m.name}"))
    ctx.store.add_artifact(
        ctx.run_id,
        EvidenceType.DOC,
        f"GENERATED-MODEL-DOC-{pass_tag}A{attempt}",
        ctx.run_dir / "model_doc.md",
        title="Generated model documentation (draft)",
        produced_by="mrf.stages.document",
        copy=True,  # a G2 rerun overwrites model_doc.md; each draft stays verifiable as its own copy (I-70)
    )
    # The final entry per section is what was published (after the gate removed blocked paragraphs),
    # so "free-typed numbers that reached a document" counts shipped text, not rejected drafts.
    published_attempt = max((e.attempt for e in log.entries), default=0) + 1
    for sec, text in zip(draft.sections, segments, strict=True):
        log.record(ctx.check(text), section=sec.section_id, attempt=published_attempt)
    log_path = log.write(ctx.runs_dir)
    totals = log.totals()
    ctx.write_json("drift.json", [d.model_dump(mode="json") for d in drift])
    return {
        "model_doc": {
            "sections": sections,
            "owner_questions": owner_questions,
            "attempts": attempt,
            "unresolved_problems": problems,
            "path": str(ctx.run_dir / "model_doc.md"),
            "html": str(ctx.run_dir / "model_doc.html"),
            # what the reviewer will read at G2: values filled in, footnote markers dropped
            "owner_questions_view": [re.sub(r"\[\^\d+\]", "", q).strip() for q in open_items],
            "owner_questions_withheld": len(owner_questions) - len(owner_ok),
            "drift_view": {
                d.id: {
                    name: re.sub(r"\[\^\d+\]", "", drift_md[(i, name)]).strip() for name in DRIFT_TEXT_FIELDS
                }
                for i, d in enumerate(drift)
            },
        },
        "drift": [d.model_dump(mode="json") for d in drift],
        "factcheck": {"document": totals, "log": str(log_path)},
        "costs": costs,
    }


def _clip(text: str, n: int = 90) -> str:
    """A quote cut on a word boundary, with an ellipsis, so a cut never splits a number (review R08)."""
    text = " ".join(str(text).split())
    if len(text) <= n:
        return text
    return (text[:n].rsplit(" ", 1)[0] or text[:n]) + "…"


def payload(state: FactoryState) -> dict[str, Any]:
    doc = state["model_doc"]
    drift = state.get("drift", [])
    by_sev = severity_counts(d["severity"] for d in drift)
    warnings = [
        f"Unresolved after {doc['attempts']} attempts: {p}" for p in doc.get("unresolved_problems", [])[:5]
    ]
    # drift text and owner questions are the agent's words (code sets the severity); tagged for the Run page (I-108)
    drift_lines = [
        f"{d['id']} [{d['severity']}] {d['category']}: doc says '{_clip(view.get('doc_says', ''))}' · "
        f"code does '{_clip(view.get('code_does', ''))}'"
        for d in drift
        for view in [
            doc.get("drift_view", {}).get(d["id"], {"doc_says": d["doc_says"], "code_does": d["code_does"]})
        ]
    ]
    # the rendered questions (values filled in), as the document shows them; never the raw draft (review R02)
    view = doc.get("owner_questions_view")
    if view is not None:
        shown, held = view, doc.get("owner_questions_withheld", 0)
        if held:
            warnings.append(f"{held} owner question(s) withheld: they failed the evidence check")
    else:  # a run paused before the rendered questions were kept
        shown = [q for q in doc.get("owner_questions", []) if "{{" not in q and "[E:" not in q]
        if len(shown) < len(doc.get("owner_questions", [])):
            warnings.append("Some owner questions are listed in the regenerated document only (section D10)")
    questions = [f"Owner question: {q}" for q in shown[:6]]
    return {
        "title": "Model documentation and documentation drift",
        "summary": f"{len(doc['sections'])} sections drafted in {doc['attempts']} attempt(s) · {len(drift)} drift item(s)"
        + (f" ({by_sev})" if by_sev else ""),
        "items": [
            f"Read the regenerated document: {doc.get('html') or doc.get('path')}",
            *drift_lines,
            *questions,
        ],
        "item_sources": ["file"] + ["agent"] * (len(drift_lines) + len(questions)),
        "warnings": warnings,
        "evidence": [d["code_locator"] for d in drift][:10],
    }
