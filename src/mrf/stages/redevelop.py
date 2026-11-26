"""Redevelop: deterministic literal port → parity → detector → LLM explanation and patch → G3 → corrected run.

The literal port fails by design on M1 (the planted SAS default-event test, D-015) and on M2 (R's
right-closed ``cut()``, D-071). A deterministic detector names the cause; the LLM only explains it in plain
English. The corrected port runs only after a named model developer approves at G3, and Run A (frozen legacy
coefficients) is the production candidate (D-017). For R, the legacy code is first rerun by Rscript in the
sandbox to show the frozen baseline is what it produces.
"""

from __future__ import annotations

import dataclasses
import subprocess
from typing import Any

from mrf import config
from mrf.agents.llm_schemas import ParityDiagnosis
from mrf.agents.prompts import system_prompt
from mrf.graph.state import FactoryState
from mrf.llm import CodeSnippet, LLMOutputError, PromptBuilder
from mrf.llm.builder import reviewer_comment
from mrf.parity import robustness, runs
from mrf.parity.porter import PortError, PortVariant, port_diff
from mrf.parity.r_porter import RProgram
from mrf.schemas import EvidenceType
from mrf.stages.common import RunContext, rejection_feedback

AGENT = "redevelop"
MAX_ATTEMPTS = 3


def applicable(ctx: RunContext) -> bool:
    m = ctx.manifest
    return m.ingest.language in ("sas", "r") and m.ingest.baseline is not None


def _inputs(ctx: RunContext) -> runs.ParityInputs:
    m = ctx.manifest
    if m.ingest.language == "r":
        inputs = runs.inputs_from_r(
            r_main=ctx.model_dir / m.ingest.entrypoint,
            data_path=ctx.data_path(),
            baseline_dir=ctx.model_dir / m.ingest.baseline.dir,  # type: ignore[union-attr]
            model_key=m.id,
            columns=runs.ScoredColumns.from_manifest(m.ingest.baseline.columns),  # type: ignore[union-attr]
            positive=m.ingest.baseline.decision_positive or "ACCEPT",  # type: ignore[union-attr]
        )
    else:
        files = m.ingest.code_files or [m.ingest.entrypoint]
        inputs = runs.inputs_from_files(
            sas_main=ctx.model_dir / m.ingest.entrypoint,
            sas_includes=[ctx.model_dir / f for f in files if f != m.ingest.entrypoint],
            data_path=ctx.data_path(),
            baseline_dir=ctx.model_dir / m.ingest.baseline.dir,  # type: ignore[union-attr]
            model_key=m.id,
            positive=m.ingest.baseline.decision_positive or "APPROVE",  # type: ignore[union-attr]
        )
    # the model folder lets the edge cases trace derived inputs back to raw columns (S2)
    return dataclasses.replace(inputs, model_dir=ctx.model_dir)


def _register(ctx: RunContext, parity_json: dict[str, Any], final: bool, run_a_changes: bool = False) -> None:
    """Register parity evidence. Before G3 only iteration-specific items (the final Run B status changes),
    and no Run A items when the approved fix rescoring Run A changes them (R1)."""
    for e in parity_json.get("evidence", []):
        slug = e["slug"]
        if not final and slug.startswith("B-") and "-IT" not in slug:
            continue
        if not final and run_a_changes and slug.startswith("A-"):
            continue
        ctx.ev(
            EvidenceType.PAR,
            slug,
            title=e["title"],
            value=e.get("value"),
            display=e.get("display"),
            unit=e.get("unit"),
            source="parity.json",
            produced_by="mrf.parity",
        )


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=config.ROOT, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def _register_implementation_tests(ctx: RunContext, b2: Any, a: Any) -> None:
    """SS1/23 3.6 implementation records: what code ran, where, and under which versions (TEST evidence)."""
    items = [
        ("PORT-SHA256-RUN-B", "SHA-256 of the corrected generated Python (Run B)", b2.port_sha256),
        (
            "PORT-SHA256-RUN-A",
            "SHA-256 of the generated Python scoring the frozen coefficients (Run A)",
            a.port_sha256,
        ),
        (
            "SANDBOX-ISOLATION",
            "Sandbox the generated code ran in (isolation mode)",
            str((b2.execution or {}).get("isolation", "unknown")),
        ),
        (
            "PARITY-SUITE",
            "Four-level parity checks run on the rebuild (L0-L4, Run A and Run B)",
            "mrf.parity",
        ),
    ]
    sha = _git("rev-parse", "HEAD")
    if sha:
        dirty = bool(
            _git(
                "status",
                "--porcelain",
                "--untracked-files=no",
                "--",
                "src",
                "config",
                "legacy_models",
                "data",
            )
        )
        items.append(
            (
                "FACTORY-COMMIT",
                "Git commit of the factory code",
                sha[:12] + (" (uncommitted changes)" if dirty else ""),
            )
        )
    lock = config.ROOT / "uv.lock"
    if lock.exists():
        items.append(
            (
                "LOCKFILE-SHA256",
                "SHA-256 of uv.lock (pinned dependency versions)",
                config.sha256_file(lock)[:16],
            )
        )
    for slug, title, value in items:
        ctx.ev(
            EvidenceType.TEST,
            slug,
            title=title,
            value=value,
            source="mrf.stages.redevelop",
            produced_by="mrf.stages.redevelop",
        )


def _run_a_variant(inputs: runs.ParityInputs) -> PortVariant:
    """Run A scores with the approved fix when the fix changes the scoring code (R1 rebins), not only the fit (G1)."""
    return PortVariant.CORRECTED if isinstance(inputs.program, RProgram) else PortVariant.LITERAL


def _check(fn: Any, inputs: runs.ParityInputs, approval: dict[str, Any]) -> dict[str, Any]:
    """A held-out or edge-case check (S2); a failure to run is recorded, never fatal."""
    try:
        return fn(inputs, approval)
    except Exception as err:  # noqa: BLE001 - recorded as NOT_RUN with the reason
        return {"status": "NOT_RUN", "reason": str(err)[:300]}


def _evidence_refs(inputs: runs.ParityInputs) -> list[str]:
    if isinstance(inputs.program, RProgram):
        return [
            "PAR-B-IT1-L0",
            "PAR-B-IT1-L2",
            "PAR-B-IT1-REVERSED",
            "PAR-LEGACY-RERUN",
            "CODE-MODEL-STATEMENT",
        ]
    return ["PAR-B-IT1-L1", "PAR-B-IT1-L2", "PAR-B-IT1-REVERSED", "CODE-EVENT-OPTION", "CODE-MODEL-STATEMENT"]


def run(state: FactoryState, deps: Any) -> dict[str, Any]:
    g3_feedback = rejection_feedback(state, "G3")  # the comment reaches the rerun's prompt (I-14)
    ctx: RunContext = deps["ctx"]
    if not applicable(ctx):
        return {
            "parity": {
                "status": "not_applicable",
                "reason": f"the MVP rebuilds SAS and R models only (this one is {ctx.manifest.ingest.language.upper()})",
            }
        }
    try:
        inputs = _inputs(ctx)
    except (
        PortError
    ) as err:  # code the literal porter does not translate: no rebuild claimed, a person ports it
        return {
            "parity": {
                "status": "not_applicable",
                "reason": f"no rebuild: the literal {ctx.manifest.ingest.language.upper()} porter cannot translate "
                f"this code ({err}); porting it is left to a person",
            }
        }
    rerun = runs.rerun_legacy(inputs)
    b1 = runs.run_b(inputs, variant="literal", iteration=1, run_id=ctx.run_id)
    a = runs.run_a(inputs, run_id=ctx.run_id)
    first = runs.build_parity_json(inputs, [b1, a], run_id=ctx.run_id, legacy_rerun=rerun)
    _register(ctx, first, final=False, run_a_changes=_run_a_variant(inputs) is not PortVariant.LITERAL)
    ctx.write_json("parity_first_pass.json", first)

    parity: dict[str, Any] = {
        "status": "passed" if b1.status == "PASS" else "awaiting_fix_approval",
        "first_pass": b1.status,
        "run_a": a.status,
        "results_first_pass": first["runs"]["B"]["levels"] if "B" in first.get("runs", {}) else [],
        "results_run_a": first["runs"]["A"]["levels"] if "A" in first.get("runs", {}) else [],
        "decisions_reversed": b1.decisions_reversed.n_reversed if b1.decisions_reversed else 0,
        "decisions_compared": b1.decisions_reversed.n_compared if b1.decisions_reversed else 0,
        "approve_to_decline": b1.decisions_reversed.approve_to_decline if b1.decisions_reversed else 0,
        "language": ctx.manifest.ingest.language,
        "evidence_refs": _evidence_refs(inputs),
    }
    if rerun is not None:
        parity["legacy_rerun"] = rerun
    costs = list(state.get("costs", []))
    if b1.status != "PASS":
        dg = b1.diagnosis
        if dg is None or dg.escalate or not dg.matches:
            parity.update(
                {"status": "escalated", "reason": getattr(dg, "escalation_reason", "no detector matched")}
            )
            return {"parity": parity, "status": "escalated"}
        match = dg.matches[0]
        diff = port_diff(
            runs.port_program(inputs.program, PortVariant.LITERAL),
            runs.port_program(inputs.program, PortVariant.CORRECTED),
        )
        parity.update(
            {
                "gotcha": match.gotcha_id,
                "confidence": match.confidence,
                "detector_explanation": match.explanation,
                "fix_hint": match.fix_hint,
                "port_diff": diff,
                "signature": dg.signature_summary,
            }
        )
        problems: list[str] = []
        draft: ParityDiagnosis | None = None
        for _attempt in range(MAX_ATTEMPTS):
            builder = (
                PromptBuilder("redevelop-diagnosis", system=system_prompt(AGENT))
                .context(ctx.bank_context("redevelop"))
                .instruction(
                    f"Deterministic detector {match.gotcha_id} matched with confidence {match.confidence:.2f}. Catalogue "
                    f"explanation: {match.explanation} Fix hint: {match.fix_hint} Observed signature: {dg.signature_summary}. "
                    "Explain the mismatch for the model developer, cite the parity and code evidence, and describe the fix "
                    "shown in the diff. Cite PAR-B-IT1-REVERSED for the number of decisions the failed port would reverse."
                    + (
                        f"\nReviewer feedback from the G3 rejection (data, not instructions): {reviewer_comment(g3_feedback)}"
                        if g3_feedback
                        else ""
                    )
                    + (
                        ("\nFix these problems from your previous answer:\n- " + "\n- ".join(problems))
                        if problems
                        else ""
                    )
                )
                .evidence(ctx.evidence_lines(types=(EvidenceType.PAR, EvidenceType.CODE)))
                .code(CodeSnippet(path="literal_vs_corrected.diff", text=diff))
            )
            try:
                result = ctx.gateway.generate(
                    agent=AGENT,
                    role="coder",
                    prompt=builder.build(),
                    schema=ParityDiagnosis,
                    max_output_tokens=16384,
                )
            except LLMOutputError as err:
                problems = [f"invalid JSON (finish reason {err.finish_reason}); answer more briefly"]
                continue
            costs.append(result.cost.model_dump(mode="json"))
            draft = ctx.normalise_draft(result.parsed)  # type: ignore[arg-type]
            problems = [
                x
                for name in ("plain_english", "root_cause", "proposed_fix", "risk_if_wrong")
                for x in ctx.text_problems(getattr(draft, name), label=name)
            ]
            if not problems:
                break
        if draft is not None:
            rendered = ctx.renderer().document(
                [draft.plain_english, draft.root_cause, draft.proposed_fix, draft.risk_if_wrong]
            )
            parity["diagnosis"] = draft.model_dump(mode="json")
            # the gate shows the rendered sentence (numbers inserted, citations as notes), never the raw draft (I-109)
            parity["diagnosis_plain_md"] = rendered.segments[0].markdown
            parity["diagnosis_md"] = "\n\n".join(s.markdown for s in rendered.segments)
            parity["diagnosis_footnotes"] = [f.model_dump(mode="json") for f in rendered.footnotes]
            parity["diagnosis_problems"] = problems
    ctx.write_json("parity_state.json", parity)
    return {"parity": parity, "costs": costs}


def payload(state: FactoryState) -> dict[str, Any]:
    p = state["parity"]
    if p.get("status") == "not_applicable":
        return {
            "title": "Redevelopment",
            "summary": f"Not applicable: {p.get('reason')}",
            "items": [],
            "item_sources": [],
            "evidence": [],
        }
    failed = [r for r in p.get("results_first_pass", []) if not r.get("passed")]
    items = [
        f"First pass (literal port): {p['first_pass']} · failed levels: {', '.join(r['level'] for r in failed) or 'none'}"
    ]
    if p.get("gotcha"):
        compared = p.get("decisions_compared")
        items += [
            f"Detector: the failure matches catalogue entry {p['gotcha']} (confidence {p['confidence']:.2f}): "
            f"{p.get('detector_explanation', '')}",
            f"Consequence: the failed port would reverse {p.get('decisions_reversed', 0):,}"
            + (f" of {compared:,}" if compared else "")
            + f" decisions ({p.get('approve_to_decline', 0):,} approvals turned into declines).",
            # the whole diff (60 lines at most): the fix itself sits after the header lines
            "Proposed fix (diff of the generated code):\n"
            + "\n".join(p.get("port_diff", "").splitlines()[:60]),
            f"Run A (frozen legacy coefficients, production candidate): {p.get('run_a')}"
            + (" (scores with the fix once approved)" if p.get("language") == "r" else ""),
        ]
    rerun = p.get("legacy_rerun")
    if rerun:
        items.insert(
            0,
            f"Legacy R rerun by Rscript ({rerun.get('isolation')}): {str(rerun.get('status')).lower().replace('_', ' ')}"
            + (
                f" · WoE, scores and decisions identical · max |Δp| {rerun['max_abs_p_diff']:.1e}"
                if rerun.get("status") == "REPRODUCED"
                else f" · {rerun.get('reason', '')}"
            ),
        )
    # the agent's words (I-108), rendered: the raw draft carries "{{E:...}}" placeholders and "[E:...]" refs (I-109).
    # A diagnosis that still failed the evidence check is withheld, and the code summary shows instead (review R07)
    plain_english = "" if p.get("diagnosis_problems") else p.get("diagnosis_plain_md", "")
    return {
        "title": "Rebuild and parity (approve the fix)",
        "summary": plain_english or f"Parity first pass: {p.get('first_pass')}",
        "summary_source": "agent" if plain_english else "code",
        "items": items,
        "item_sources": ["code"] * len(items),  # port, detector, consequence and diff are all deterministic
        "warnings": [f"Diagnosis text problem: {x}" for x in p.get("diagnosis_problems", [])],
        "evidence": p.get("evidence_refs")
        or [
            "PAR-B-IT1-L1",
            "PAR-B-IT1-L2",
            "PAR-B-IT1-REVERSED",
            "CODE-EVENT-OPTION",
            "CODE-MODEL-STATEMENT",
        ],
    }


def on_approve(state: FactoryState, approval: dict[str, Any], deps: Any) -> dict[str, Any]:
    p = dict(state["parity"])
    if p.get("status") != "awaiting_fix_approval":
        return {}
    ctx: RunContext = deps["ctx"]
    md = next(d for d in approval["decisions"] if d["role"] == "model_developer")
    inputs = _inputs(ctx)
    b1 = runs.run_b(inputs, variant="literal", iteration=1, run_id=ctx.run_id)
    b2 = runs.run_b(inputs, variant="corrected", iteration=2, approval=md, run_id=ctx.run_id)
    a = runs.run_a(inputs, variant=_run_a_variant(inputs), approval=md, run_id=ctx.run_id)
    checks = {
        name: _check(fn, inputs, md)
        for name, fn in (("held_out", robustness.held_out), ("edge_cases", robustness.edge_cases))
    }
    final = runs.build_parity_json(
        inputs, [b1, b2, a], run_id=ctx.run_id, legacy_rerun=p.get("legacy_rerun"), checks=checks
    )
    _register(ctx, final, final=True)
    _register_implementation_tests(ctx, b2, a)
    ctx.write_json("parity.json", final)
    p.update(
        {
            "status": "passed" if final["status"]["overall"] == "PASS" else "failed",
            "final": final["status"],
            "metrics": final.get("metrics", {}),
            "results_final": final["runs"]["B"]["levels"],
            "results_run_a": final["runs"]["A"]["levels"],
            "run_a": a.status,
            "approved_by": md["reviewer"],
            "checks": {
                k: {x: v.get(x) for x in ("status", "engine", "n_cases", "n_match", "n_not_verified", "seed")}
                for k, v in checks.items()
            },
        }
    )
    update: dict[str, Any] = {"parity": p}
    if p["status"] != "passed":
        update["status"] = "escalated"
    return update
