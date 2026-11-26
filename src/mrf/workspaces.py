"""One workspace per demo visitor (S5, D-075): their own runs, team.db, factory.db, checkpoints.db and mlflow.db.

On only when ``MRF_WORKSPACES=1`` (the public demo); otherwise the app uses the repository's own files. A new
workspace is a copy of ``_template`` (built by ``mrf workspace-template``), so every visitor starts from the same
seeded state, and "Start over" copies it again. The model repo and the configuration stay shared and read-only.

Live LLM reviews cost money, so each workspace may start ``LIVE_PER_WORKSPACE`` of them and all workspaces together
``daily_cap()`` a day (UTC); beyond that a review starts in replay mode.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from mrf import config

LIVE_PER_WORKSPACE = 3
COOKIE = "mrf_ws"
_ID = re.compile(r"[0-9a-f]{32}")
_lock = threading.Lock()


def enabled() -> bool:
    return config.env().get("MRF_WORKSPACES", "").strip() == "1"


def base() -> Path:
    value = config.env().get("MRF_WORKSPACES_DIR", "").strip()
    return Path(value).resolve() if value else config.ROOT / "workspaces"


def template() -> Path:
    """The seeded start every workspace copies; MRF_WORKSPACE_TEMPLATE keeps it outside a mounted volume."""
    value = config.env().get("MRF_WORKSPACE_TEMPLATE", "").strip()
    return Path(value).resolve() if value else base() / "_template"


def daily_cap() -> int:
    return int(config.env().get("MRF_DAILY_LIVE_CAP", "30") or 30)


def path(workspace_id: str | None) -> Path | None:
    """The folder of a workspace, or None if the ID is malformed or unknown."""
    if not workspace_id or not _ID.fullmatch(workspace_id):
        return None
    p = base() / workspace_id
    return p if p.is_dir() else None


def _fill(target: Path) -> None:
    if template().is_dir():
        shutil.copytree(template(), target, dirs_exist_ok=True)
    (target / "runs").mkdir(parents=True, exist_ok=True)


def create() -> str:
    workspace_id = uuid.uuid4().hex
    target = base() / workspace_id
    target.mkdir(parents=True)
    _fill(target)
    return workspace_id


def reset(workspace_id: str) -> str:
    """Start over: a fresh copy of the template under a new ID, keeping the live-review count. The old folder is
    removed if it can be: on Azure Files, SQLite files still open keep it, so it is never deleted in place."""
    p = path(workspace_id)
    if p is None:
        raise KeyError(workspace_id)
    used = _read(p / "budget.json").get("live_used", 0)
    new_id = create()
    _write(base() / new_id / "budget.json", {"live_used": used})
    shutil.rmtree(p, ignore_errors=True)
    return new_id


def _read(file: Path) -> dict:
    try:
        return json.loads(file.read_text())
    except (OSError, ValueError):
        return {}


def _write(file: Path, data: dict) -> None:
    file.write_text(json.dumps(data))


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def status(workspace_dir: Path) -> dict[str, int]:
    used = _read(workspace_dir / "budget.json").get("live_used", 0)
    day = _read(base() / "_usage.json").get(_today(), 0)
    return {
        "live_left": max(LIVE_PER_WORKSPACE - used, 0),
        "live_per_workspace": LIVE_PER_WORKSPACE,
        "daily_left": max(daily_cap() - day, 0),
    }


def spend_live(workspace_dir: Path) -> bool:
    """Take one live review from this workspace and from today's cap; False (nothing taken) if either is spent."""
    with _lock:
        s = status(workspace_dir)
        if s["live_left"] == 0 or s["daily_left"] == 0:
            return False
        budget = _read(workspace_dir / "budget.json")
        _write(workspace_dir / "budget.json", {"live_used": budget.get("live_used", 0) + 1})
        usage = _read(base() / "_usage.json")
        _write(base() / "_usage.json", {_today(): usage.get(_today(), 0) + 1})
        return True
