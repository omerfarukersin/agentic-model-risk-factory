import json
from pathlib import Path

from mrf.audit import AuditLog
from mrf.repo import metrics


def _run(root: Path, name: str, started: str, released: str) -> Path:
    d = root / name
    d.mkdir()
    signoffs = [{"gate": "G1", "decision": "approve", "at": released}]
    (d / "run.json").write_text(json.dumps({"mode": "demo", "started_at": started, "signoffs": signoffs}))
    (d / "run_summary.json").write_text(json.dumps({"report": {"released_at": released}}))
    return d


def test_cycle_trend_lists_each_released_review_oldest_first(tmp_path: Path) -> None:
    later = _run(tmp_path, "b", "2026-06-01T00:00:00", "2026-06-11T12:00:00")
    earlier = _run(tmp_path, "a", "2026-01-01T00:00:00", "2026-01-31T00:00:00")
    out = metrics.compute([later, earlier], [], AuditLog(tmp_path / "audit.db", runs_dir=tmp_path))
    assert out["cycle_trend"] == [
        {"released": "2026-01-31", "days": 30.0, "stages": {"G1": 30.0}},
        {"released": "2026-06-11", "days": 10.5, "stages": {"G1": 10.5}},
    ]
    assert out["cycle_days"] == 20.2
