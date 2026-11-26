"""Suite-wide markers: the full-pipeline replays are `e2e`, so the inner loop can skip them.

uv run pytest -m "not e2e"    # fast loop (unit, parity, API)
uv run pytest                 # everything, before a recording or a handoff
"""

from __future__ import annotations

import pytest

E2E_FILES = {
    "test_e2e_m1.py",
    "test_e2e_m2.py",
    "test_e2e_m3.py",
    "test_e2e_m9.py",
    "test_cli_replay.py",
    "test_ui_drive.py",
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.path.name in E2E_FILES:
            item.add_marker(pytest.mark.e2e)
