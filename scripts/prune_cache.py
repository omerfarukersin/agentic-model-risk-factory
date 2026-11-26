"""Keep only the recorded LLM answers that the given runs used; remove the rest from the replay cache.

    uv run python scripts/prune_cache.py R-M1-REPLAY-1 R-M2-REPLAY-1           # dry run: lists what would go
    uv run python scripts/prune_cache.py R-M1-REPLAY-1 R-M2-REPLAY-1 --apply   # backs up, then removes

A record run can leave answers that a later prompt change made unreachable. First replay every recording in the
MANIFEST with the current code: each replay's outbound ledger (runs/<id>/outbound.jsonl) lists the cache key of
every answer it used. Safety (I-53): the default is a dry run; the script refuses unless the given runs cover every
model the MANIFEST lists, so a fresh recording (for example M3) is never pruned by mistake; and removed answers are
copied to runs/_cache_backups/<UTC time>/ before they are deleted.
"""

from __future__ import annotations

import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tests/fixtures/llm_cache"


def _model_of(run_dir: Path) -> str | None:
    for name, field in (("run.json", "model_key"), ("run_summary.json", "model")):
        if (run_dir / name).exists():
            return json.loads((run_dir / name).read_text()).get(field)
    return None


def main(
    run_ids: list[str], apply: bool = False, *, cache: Path = CACHE, runs: Path = ROOT / "runs"
) -> list[Path]:
    used: set[str] = set()
    models: set[str] = set()
    for rid in run_ids:
        for line in (runs / rid / "outbound.jsonl").read_text().splitlines():
            if line.strip() and json.loads(line).get("cache_key"):
                used.add(json.loads(line)["cache_key"])
        models.add(_model_of(runs / rid) or "")
    if not used:
        raise SystemExit("no cache keys in those runs' ledgers: run a replay with the current code first")
    manifest_path = cache / "MANIFEST.yaml"
    manifest = yaml.safe_load(manifest_path.read_text()) if manifest_path.exists() else {}
    uncovered = sorted({r["model_key"] for r in manifest.get("recordings", [])} - models)
    if uncovered:
        raise SystemExit(
            f"the given runs do not cover {uncovered}, recorded in MANIFEST.yaml: pruning would delete those "
            "answers. Replay every recording first and pass all the replay run IDs."
        )
    removed = sorted(p for p in cache.rglob("*.json") if p.stem not in used)
    if apply and removed:
        backup = runs / "_cache_backups" / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        for path in removed:
            dest = backup / path.relative_to(cache)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            path.unlink()
        for d in sorted(cache.iterdir()):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        print(f"backed up {len(removed)} answers to {backup}")
    verb = "removed" if apply else "would remove (dry run; add --apply)"
    print(f"kept {len(used)} answers; {verb} {len(removed)}")
    return removed


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args, apply="--apply" in sys.argv)
