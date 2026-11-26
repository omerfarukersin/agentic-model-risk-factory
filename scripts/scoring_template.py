"""Write a blank defect-recall scoring sheet for a HUMAN scorer (spec 02 §3, D-021).

    uv run python scripts/scoring_template.py R-M1-DEMO [more run ids]

Writes results/scoring/defects_self.TEMPLATE.yaml: every planted seed ID from the hidden answer keys, with
`found` left empty, and the findings of the given runs listed for reference. A teammate who did not build
the agents opens the answer keys, decides each match, fills in `found`/`by`/`finding`, and saves the file
as results/scoring/defects_self.yaml; `uv run mrf kpis` then reports the recall. This script never decides
a match: the answer keys say "scored_by: a human scorer, never the agent under test".
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main(run_ids: list[str]) -> Path:
    keys = sorted((ROOT / "tests/fixtures/drift").glob("*answer_key*.yaml"))
    seeds = [
        s["id"]
        for k in keys
        for s in (yaml.safe_load(k.read_text()) or {}).get("seeds", [])
        if isinstance(s, dict) and str(s.get("type", "")).upper() != "NEG"
    ]
    findings: list[str] = []
    for rid in run_ids:
        path = ROOT / "runs" / rid / "findings.json"
        for f in json.loads(path.read_text()) if path.is_file() else []:
            if f.get("status") != "rejected":
                findings.append(f"{rid} {f['id']} [{f['severity']}] {f['title']}")
    lines = [
        "# Defect-recall scoring sheet. Fill in by a HUMAN who did not build the agents (D-021).",
        "# For each seed, open tests/fixtures/drift/<model>_answer_key.yaml, apply its match_rule to the",
        "# findings below, then set found: true/false, by: agent | human, finding: <run id> <finding id>.",
        "# Save as results/scoring/defects_self.yaml and run `uv run mrf kpis`.",
        "scored_by: <your name>",
        f"run_ids: {json.dumps(run_ids)}",
        f"findings_total: {len(findings)}",
        "matches:",
        *[f"  {sid}: {{found: null, by: agent, finding: null, note: ''}}" for sid in seeds],
        "false_positives: []   # findings that are wrong, as '<run id> <finding id>'",
        "",
        "# Findings in the runs above, for reference:",
        *[f"#   {x}" for x in findings],
    ]
    out = ROOT / "results/scoring/defects_self.TEMPLATE.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    return out


if __name__ == "__main__":
    print(main(sys.argv[1:]))
