"""Plant spec 01's five validation mutants (C20) in M1 and check that the deterministic checks catch them.

    uv run python scripts/mutants.py        # about six minutes; writes results/mutants.json

Each mutant changes M1's baseline the way a real defect would, then runs the same compute_metrics() and
finding rules as the Validate stage. A mutant counts as detected when its targeted result, Green on the
unmutated model, turns Amber or Red; the severity is the one code gives the resulting finding. No LLM is
involved. The target-leak mutant reaches Critical only after a human confirms the leak (spec 01), so code
raising a leakage review (Medium) is detection with a different severity, reported as such.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mrf.audit import AuditLog
from mrf.evidence.store import EvidenceStore
from mrf.ingest import load_manifest
from mrf.llm import LLMGateway
from mrf.schemas import RAG, EvidenceType, MetricResult
from mrf.stages import validate
from mrf.stages.common import RunContext

ROOT = Path(__file__).resolve().parents[1]
Frames = dict[str, pd.DataFrame]


def _expit(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def sign_flip(f: Frames) -> None:
    c = f["coefficients"]
    c.loc[c["Variable"] == "W_DLQ_CUR", "Estimate"] *= -1


def target_leak(f: Frames) -> None:
    d = f["data"]
    d["W_LEAK"] = np.where(d["BAD_FLAG"] == 1, -1.6, 0.45)  # a "characteristic" built from the outcome


def sex_input(f: Frames) -> None:
    d = f["data"]
    d["W_SEX"] = np.where(d["SEX"] == 1, -0.12, 0.09)  # SEX turned into a WoE input


def intercept_shift(f: Frames) -> None:
    s = f["scored"]
    p = s["PD"].clip(1e-6, 1 - 1e-6)
    s["PD"] = _expit(np.log(p / (1 - p)) + 0.7)


def drifted_sample(f: Frames) -> None:
    s = f["scored"]
    hold = s["SPLIT"].astype(str).str.upper() == "HOLDOUT"
    s.loc[hold, "SCORE"] = s.loc[hold, "SCORE"] - 40


def _is(metric: str, split: str | None = None, group: str | None = None) -> Callable[[MetricResult], bool]:
    def pred(r: MetricResult) -> bool:
        return (
            r.metric_id == metric
            and (split is None or str(r.split or "") == split)
            and (group is None or group in str(r.group or ""))
        )

    return pred


MUTANTS: list[dict[str, Any]] = [
    {
        "id": "MUT-1",
        "name": "Coefficient sign flip (W_DLQ_CUR)",
        "apply": sign_flip,
        "target": _is("EXPL-02"),
        "expected_metric": "EXPL-02",
        "expected_severity": "High",
    },
    {
        "id": "MUT-2",
        "name": "Target-leak feature (W_LEAK)",
        "apply": target_leak,
        "target": _is("EXPL-01", group="W_LEAK"),
        "expected_metric": "EXPL-01",
        "expected_severity": "Critical",
    },
    {
        "id": "MUT-3",
        "name": "SEX added as an input (W_SEX)",
        "apply": sex_input,
        "target": _is("FAIR-07", group="SEX"),
        "expected_metric": "FAIR-07",
        "expected_severity": "Critical",
    },
    {
        "id": "MUT-4",
        "name": "Intercept shift (+0.7 on the logit)",
        "apply": intercept_shift,
        "target": _is("CAL-05", split="holdout"),
        "expected_metric": "CAL-05",
        "expected_severity": "High",
    },
    {
        "id": "MUT-5",
        "name": "Drifted holdout sample (score -40)",
        "apply": drifted_sample,
        "target": _is("STAB-01", split="holdout"),
        "expected_metric": "STAB-01",
        "expected_severity": "High",
    },
]


def _context(name: str, tmp: Path, frames: Frames | None) -> RunContext:
    manifest, model_dir = load_manifest("m1")
    ctx = RunContext(
        run_id=name,
        model_key=manifest.id,
        manifest=manifest,
        model_dir=model_dir,
        gateway=LLMGateway(run_id=name, mode="replay", ledger_dir=tmp / name),
        store=EvidenceStore(db_path=tmp / "f.db", runs_dir=tmp),
        audit=AuditLog(db_path=tmp / "f.db", runs_dir=tmp),
        mode="replay",
        runs_dir=tmp,
    )
    ctx.ev(
        EvidenceType.CODE,
        "EVENT-OPTION",
        title="Event option in the modelling call",
        value="none (default ordering)",
        source="mutant harness",
        produced_by="scripts/mutants.py",
    )
    ctx.ev(
        EvidenceType.DATA,
        "TIER",
        title="Computed tier",
        value=1,
        display="Tier 1",
        source="mutant harness",
        produced_by="scripts/mutants.py",
    )
    if frames is not None:
        original = ctx.baseline_frame
        ctx.baseline_frame = lambda n="scored": frames.get(n, original(n))  # type: ignore[method-assign]
        ctx.load_data = lambda: frames["data"]  # type: ignore[method-assign]
    return ctx


def _bad(r: MetricResult) -> bool:
    return r.rag in (RAG.AMBER, RAG.RED)


def main() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="mrf-mutants-"))
    base_ctx = _context("MUT-BASE", tmp, None)
    base = validate.compute_metrics(base_ctx)
    out = []
    for m in MUTANTS:
        frames: Frames = {
            "scored": base_ctx.baseline_frame("scored").copy(),
            "coefficients": base_ctx.baseline_frame("coefficients").copy(),
            "data": base_ctx.load_data().copy(),
        }
        m["apply"](frames)
        ctx = _context(m["id"], tmp, frames)
        results = validate.compute_metrics(ctx)
        findings = validate.draft_findings(ctx, results, [])
        before = [r for r in base if m["target"](r)]
        after = [r for r in results if m["target"](r)]
        detected = any(_bad(r) for r in after) and not any(_bad(r) for r in before)
        finding = next((f for f in findings if f["metric_id"] == m["expected_metric"]), None)
        out.append(
            {
                "id": m["id"],
                "name": m["name"],
                "expected_metric": m["expected_metric"],
                "expected_severity": m["expected_severity"],
                "detected": detected,
                "severity": finding["severity"] if (finding and detected) else None,
                "target_results": [
                    {"name": r.name, "split": r.split, "value": r.value, "rag": r.rag.value} for r in after
                ],
            }
        )
        print(m["id"], "detected" if detected else "MISSED", out[-1]["severity"])
    doc = {
        "planted_by": "coordinator (scripts/mutants.py, spec 01 C20 mutant table)",
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_key": "m1",
        "mutants": out,
    }
    path = ROOT / "results" / "mutants.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, default=str) + "\n")
    return path


if __name__ == "__main__":
    print(main())
