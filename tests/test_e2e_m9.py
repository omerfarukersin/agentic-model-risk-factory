"""End-to-end M9 replay (S4, D-074): code written by others (the scorecard package's vignette), no answer key."""

from __future__ import annotations

import sys

import pytest
from replay_guard import CACHE, check_golden, degradation, recording, replay

RUN_ID = "R-E2E-m9"


def _recorded() -> bool:
    try:
        return (CACHE / "MANIFEST.yaml").exists() and bool(recording("m9"))
    except StopIteration:
        return False


pytestmark = pytest.mark.skipif(not _recorded(), reason="no M9 recording in the cache yet")


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> dict:
    return replay("m9", RUN_ID, tmp_path_factory.mktemp("e2e-m9"))


def test_completes_at_the_floor_with_every_recorded_answer(finished: dict) -> None:
    assert finished["gates"] == ["G1", "G2", "G3", "G4", "G5"] and finished["state"]["status"] == "completed"
    assert finished["state"]["opinion"]["chosen"] == finished["state"]["opinion"]["floor"]
    assert degradation(finished, "m9") == []


def test_no_rebuild_is_claimed_for_code_the_porter_cannot_translate(finished: dict) -> None:
    parity = finished["state"]["parity"]
    assert parity["status"] == "not_applicable" and "library(scorecard)" in parity["reason"]
    header = (finished["run_dir"] / "report.md").read_text().split("## 1.")[0]
    assert "Python rebuild" not in header


def test_decision_checks_are_listed_as_not_run(finished: dict) -> None:
    md = (finished["run_dir"] / "report.md").read_text()
    assert "the model sets no cut-off" in md


@pytest.mark.skipif(sys.platform != "darwin", reason="snapshots are made on macOS")
@pytest.mark.parametrize("name", ["report.md", "model_doc.md"])
def test_outputs_match_the_golden_snapshots(finished: dict, name: str) -> None:
    check_golden(finished, "m9", RUN_ID, name)
