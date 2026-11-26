"""Describe the committed replay cache after a complete record run.

    uv run python scripts/write_cache_manifest.py R-M1-DEMO2 R-M2-DEMO R-M3-DEMO

Writes tests/fixtures/llm_cache/MANIFEST.yaml: which run recorded the answers, when, with which served model
versions and prompt versions, and how many answers the cache holds. tests/test_e2e_m1.py runs only when this
file exists, so a half-recorded cache never turns CI red.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tests/fixtures/llm_cache"


def _describe(run_id: str) -> dict:
    run_dir = ROOT / "runs" / run_id
    costs = [json.loads(x) for x in (run_dir / "llm_costs.jsonl").read_text().splitlines() if x.strip()]
    meta = json.loads((run_dir / "run.json").read_text()) if (run_dir / "run.json").exists() else {}
    summary_path = run_dir / "run_summary.json"
    if summary_path.exists():  # a finished run
        summary = json.loads(summary_path.read_text())
        model_key, opinion = summary["model"], (summary.get("opinion") or {}).get("chosen")
    else:  # a recording that stops at a gate by design: M3 is documented only (D-056)
        model_key, opinion = meta["model_key"], None
    out = {
        "recorded_run": run_id,
        "model_key": model_key,
        "llm_calls_in_run": len(costs),
        "served_models": sorted({f"{c['agent']}: {c.get('served_version') or c['model']}" for c in costs}),
        "opinion": opinion,
    }
    if meta.get("started_at"):
        out["recorded_on"] = str(meta["started_at"])[:10]
    approvals = meta.get("approvals", "")
    if approvals and f"{model_key}_demo.yaml" not in approvals:  # anything but the default demo sign-offs
        out["approvals"] = approvals
    return out


def main(run_ids: list[str]) -> Path:
    cards = yaml.safe_load((ROOT / "config/agent_cards.yaml").read_text())["agents"]
    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout
    manifest = {
        "written_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "factory_commit": sha.strip() or None,
        "answers_in_cache": sum(1 for p in CACHE.rglob("*.json")),
        "key_version": 2,
        "approvals": "tests/fixtures/approvals/<model>_demo.yaml (scripted; disclosed)",
        "prompt_versions": {c["agent_id"]: c["prompt_version"] for c in cards},
        "recordings": [_describe(r) for r in run_ids],
    }
    out = CACHE / "MANIFEST.yaml"
    if out.exists():  # hand-written provenance notes survive a rewrite, only for runs still listed (D-052)
        old = (yaml.safe_load(out.read_text()) or {}).get("notes") or {}
        kept = {r: old[r] for r in run_ids if r in old}
        if kept:
            manifest["notes"] = kept
    out.write_text(
        "# Written by scripts/write_cache_manifest.py after complete record runs. Replay mode needs no API key.\n"
        + yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True)
    )
    return out


if __name__ == "__main__":
    print(main(sys.argv[1:] or ["R-M1-DEMO2"]))
