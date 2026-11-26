"""scripts/prune_cache.py can never delete a recording by accident (I-53, devils-advocate H-2).

It must default to a dry run, refuse when the given runs do not cover every model the MANIFEST lists (a fresh
recording such as M3 would otherwise be pruned), and back up what it removes.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "_prune_cache_under_test", ROOT / "scripts" / "prune_cache.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def setup(tmp_path: Path) -> dict:
    cache, runs = tmp_path / "cache", tmp_path / "runs"
    keys = {"m1": "aa" + "1" * 62, "m2": "bb" + "2" * 62, "stale": "cc" + "3" * 62}
    for key in keys.values():
        (cache / key[:2]).mkdir(parents=True)
        (cache / key[:2] / f"{key}.json").write_text("{}")
    manifest = {
        "recordings": [
            {"recorded_run": "R-M1", "model_key": "m1"},
            {"recorded_run": "R-M2", "model_key": "m2"},
        ]
    }
    (cache / "MANIFEST.yaml").write_text(yaml.safe_dump(manifest))
    for run_id, model in (("R-M1-REPLAY", "m1"), ("R-M2-REPLAY", "m2")):
        (runs / run_id).mkdir(parents=True)
        (runs / run_id / "run.json").write_text(json.dumps({"run_id": run_id, "model_key": model}))
        (runs / run_id / "outbound.jsonl").write_text(
            json.dumps({"agent": "report", "cache_key": keys[model]}) + "\n"
        )
    return {"cache": cache, "runs": runs, "keys": keys}


def test_dry_run_is_the_default_and_removes_nothing(setup: dict) -> None:
    removed = _load().main(["R-M1-REPLAY", "R-M2-REPLAY"], cache=setup["cache"], runs=setup["runs"])
    assert [p.stem for p in removed] == [setup["keys"]["stale"]]
    assert len(list(setup["cache"].rglob("*.json"))) == 3  # nothing deleted


def test_refuses_when_a_recorded_model_is_not_covered(setup: dict) -> None:
    with pytest.raises(SystemExit, match="m2"):
        _load().main(["R-M1-REPLAY"], apply=True, cache=setup["cache"], runs=setup["runs"])
    assert len(list(setup["cache"].rglob("*.json"))) == 3


def test_apply_backs_up_before_removing(setup: dict) -> None:
    _load().main(["R-M1-REPLAY", "R-M2-REPLAY"], apply=True, cache=setup["cache"], runs=setup["runs"])
    left = {p.stem for p in setup["cache"].rglob("*.json")}
    assert left == {setup["keys"]["m1"], setup["keys"]["m2"]}
    backups = list((setup["runs"] / "_cache_backups").rglob("*.json"))
    assert [p.stem for p in backups] == [setup["keys"]["stale"]]
