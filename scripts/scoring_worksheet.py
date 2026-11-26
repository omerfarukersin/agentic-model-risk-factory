"""A recall scoring worksheet for a human scorer (S8): each planted seed next to what a benchmark run found.

    uv run python scripts/scoring_worksheet.py            # benchmark runs R-BENCH-<model>-1

Writes results/scoring/worksheet_self.md (seeds, their match rules, and each run's drift items and findings) and
results/scoring/defects_self.TEMPLATE.yaml (every seed with found: null). The scorer, never the agent under test
(answer keys, spec 02 §3), fills in the template and saves it as defects_self.yaml; only then does `mrf kpis`
report recall. Runs as a script, outside the product: the answer keys never reach an agent (docs/RULES.md rule 9).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
KEYS = ROOT / "tests/fixtures/drift"
OUT = ROOT / "results/scoring"


def _run(model: str, n: int) -> Path | None:
    run = ROOT / "runs" / f"R-BENCH-{model}-{n}"
    return run if run.is_dir() else None


def _items(run: Path) -> list[str]:
    def load(name: str) -> list[dict]:
        p = run / name
        return json.loads(p.read_text()) if p.exists() else []

    drift = [f"- **{d['id']}** ({d.get('category')}, {d.get('severity')}, found by {d.get('found_by', 'agent')}): doc says *{d.get('doc_says')}*; code does *{d.get('code_does')}*" for d in load("drift.json")]  # fmt: skip
    findings = [f"- **{f['id']}** ({f.get('severity')}): {f.get('title')}" for f in (load("findings.json") or load("findings_draft.json"))]  # fmt: skip
    return ["**Drift items**", *drift, "", "**Findings**", *findings]


def main(n: int = 1) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = ["# Recall scoring worksheet (self-planted seeds)", "",
             "For each seed, decide whether the run found it, by its match rule. Write the result in "
             "`defects_self.TEMPLATE.yaml` (found: true/false, by: agent or human, finding_ids), then save it as "
             "`defects_self.yaml`. The scorer must not be the agent under test.", ""]  # fmt: skip
    template: dict = {"set": "self", "scored_by": "<name>", "run_ids": [], "matches": {}, "false_positives": [],
                      "findings_total": 0}  # fmt: skip
    for key_file in sorted(KEYS.glob("*_answer_key.yaml")):
        key = yaml.safe_load(key_file.read_text())
        model = key["model_id"]
        run = _run(model, n)
        lines += [f"## {model.upper()} · run {run.name if run else '(no benchmark run)'}", ""]
        for s in key.get("seeds") or []:
            lines += [f"### {s['id']} · {s.get('title', '')}", f"- type: {s.get('type')}, category: {s.get('category')}",
                      f"- match rule: {s.get('match_rule', '(see the answer key)')}", ""]  # fmt: skip
            template["matches"][s["id"]] = {"found": None, "by": None, "finding_ids": []}
        if run:
            template["run_ids"].append(run.name)
            lines += _items(run) + [""]
            fp = run / "findings.json"
            template["findings_total"] += len(json.loads(fp.read_text())) if fp.exists() else 0
    (OUT / "worksheet_self.md").write_text("\n".join(lines) + "\n")
    (OUT / "defects_self.TEMPLATE.yaml").write_text(yaml.safe_dump(template, sort_keys=False))
    print(f"Wrote {OUT / 'worksheet_self.md'} and {OUT / 'defects_self.TEMPLATE.yaml'}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
