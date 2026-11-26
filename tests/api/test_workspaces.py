"""S5 (D-075): one workspace per visitor, copied from a template; shared settings read-only; a live-review budget."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mrf import config, workspaces
from mrf.api.app import app


@pytest.fixture
def demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    base = tmp_path / "workspaces"
    seeded = base / "_template" / "runs" / "R-SEED-m1"
    seeded.mkdir(parents=True)
    (seeded / "run.json").write_text(json.dumps({"run_id": "R-SEED-m1", "model_key": "m1", "mode": "replay",
                                                 "started_at": "2026-11-15T00:00:00"}))  # fmt: skip
    monkeypatch.setenv("MRF_WORKSPACES", "1")
    monkeypatch.setenv("MRF_WORKSPACES_DIR", str(base))
    monkeypatch.setenv("MRF_DAILY_LIVE_CAP", "4")
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    config.env.cache_clear()
    yield base
    config.env.cache_clear()


def _visitor() -> TestClient:
    c = TestClient(app)
    assert c.post("/api/workspace").status_code == 200
    return c


def test_without_a_workspace_the_api_asks_for_one(demo: Path) -> None:
    c = TestClient(app)
    assert c.get("/api/runs").status_code == 401
    assert c.get("/api/workspace").json() == {"demo": True, "ready": False}


def test_each_visitor_gets_a_copy_of_the_template_and_their_own_files(demo: Path) -> None:
    a, b = _visitor(), _visitor()
    assert [r["run_id"] for r in a.get("/api/runs").json()] == ["R-SEED-m1"]
    a_dir = workspaces.path(a.cookies.get(workspaces.COOKIE))
    assert a_dir is not None and a_dir != workspaces.path(b.cookies.get(workspaces.COOKIE))
    (a_dir / "runs" / "R-SEED-m1").rename(a_dir / "runs" / "R-MINE-m1")
    assert [r["run_id"] for r in b.get("/api/runs").json()] == ["R-SEED-m1"]  # b is untouched


def test_shared_settings_are_read_only(demo: Path) -> None:
    c = _visitor()
    assert c.put("/api/settings", json={"text": "x: 1"}).status_code == 403
    assert c.put("/api/sources", json={"key": "MRF_MODEL_REPO", "value": "/tmp"}).status_code in (403, 422)


def test_three_live_reviews_per_workspace_and_a_daily_cap(demo: Path) -> None:
    first, second = demo / "a", demo / "b"
    first.mkdir()
    second.mkdir()
    assert [workspaces.spend_live(first) for _ in range(4)] == [True, True, True, False]
    assert workspaces.status(first)["live_left"] == 0
    assert workspaces.spend_live(second) is True  # the fourth of today's cap of 4
    assert workspaces.spend_live(second) is False and workspaces.status(second)["daily_left"] == 0


def test_start_over_restores_the_template_and_keeps_the_budget(demo: Path) -> None:
    c = _visitor()
    ws = workspaces.path(c.cookies.get(workspaces.COOKIE))
    assert ws is not None and workspaces.spend_live(ws)
    (ws / "runs" / "R-SEED-m1").rename(ws / "runs" / "R-MINE-m1")
    info = c.post("/api/workspace/reset").json()
    assert [r["run_id"] for r in c.get("/api/runs").json()] == ["R-SEED-m1"]
    assert info["live_left"] == workspaces.LIVE_PER_WORKSPACE - 1


def test_start_over_works_when_the_old_folder_cannot_be_removed(
    demo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Azure Files keeps a folder with open SQLite files: start over must not depend on deleting it."""
    c = _visitor()
    old = workspaces.path(c.cookies.get(workspaces.COOKIE))
    assert old is not None
    (old / "runs" / "R-SEED-m1").rename(old / "runs" / "R-MINE-m1")
    monkeypatch.setattr(workspaces.shutil, "rmtree", lambda *a, **k: None)
    assert c.post("/api/workspace/reset").status_code == 200
    assert workspaces.path(c.cookies.get(workspaces.COOKIE)) != old
    assert [r["run_id"] for r in c.get("/api/runs").json()] == ["R-SEED-m1"]


def test_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MRF_WORKSPACES", raising=False)
    config.env.cache_clear()
    assert TestClient(app).get("/api/workspace").json() == {"demo": False}
    assert config.workspace() is None
