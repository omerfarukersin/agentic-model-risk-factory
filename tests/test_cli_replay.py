"""`mrf run` end to end from the command line, in replay mode with the scripted M1 sign-offs."""

from __future__ import annotations

import json
import shutil
import uuid

import pytest
from typer.testing import CliRunner

from mrf import config
from mrf.cli import app

needs_recording = pytest.mark.skipif(
    not (config.FIXTURES_DIR / "llm_cache" / "MANIFEST.yaml").exists(),
    reason="no complete recorded M1 run yet",
)


@needs_recording
def test_cli_runs_m1_through_all_gates_in_replay():
    run_id = f"R-CLI-{uuid.uuid4().hex[:8]}-m1"  # unique: the checkpoint store keeps finished runs
    shutil.rmtree(config.RUNS_DIR / run_id, ignore_errors=True)
    try:
        result = CliRunner().invoke(
            app,
            [
                "run",
                "--model",
                "m1",
                "--mode",
                "replay",
                "--run-id",
                run_id,
                "--approvals",
                str(config.FIXTURES_DIR / "approvals" / "m1_demo.yaml"),
            ],
        )
        assert result.exit_code == 0, result.output[-2000:]
        assert "completed" in result.output
        assert (config.RUNS_DIR / run_id / "report.html").exists()
    finally:
        shutil.rmtree(config.RUNS_DIR / run_id, ignore_errors=True)


@needs_recording
def test_cli_records_the_approvals_source_and_refuses_a_scripted_cold_reviewer():
    """I-22, review A1-13: a scripted run records its approvals file; --cold-reviewer cannot be scripted."""
    run_id = f"R-CLI-{uuid.uuid4().hex[:8]}-m2"
    approvals = config.FIXTURES_DIR / "approvals" / "m2_demo.yaml"
    base = ["run", "--model", "m2", "--mode", "replay", "--run-id", run_id, "--approvals", str(approvals)]
    try:
        refused = CliRunner().invoke(app, [*base, "--cold-reviewer"])
        assert refused.exit_code == 2 and "cannot be scripted" in refused.output
        result = CliRunner().invoke(app, base)
        assert result.exit_code == 0, result.output[-2000:]
        meta = json.loads((config.RUNS_DIR / run_id / "run.json").read_text())
        assert meta["cold_reviewer"] is False
        assert meta["approvals"] == "scripted (tests/fixtures/approvals/m2_demo.yaml)"
    finally:
        shutil.rmtree(config.RUNS_DIR / run_id, ignore_errors=True)


def test_cli_lists_runs_and_models():
    assert CliRunner().invoke(app, ["models"]).exit_code == 0
    assert CliRunner().invoke(app, ["runs"]).exit_code == 0


def test_cli_refuses_a_run_id_that_would_break_evidence_references():
    """I-62: E-<run id>-<TYPE>-... is split at the first type word, so "R-TEST-1" garbled every short reference."""
    result = CliRunner().invoke(app, ["run", "--model", "m2", "--mode", "replay", "--run-id", "R-TEST-1"])
    assert result.exit_code == 2 and "evidence-type word" in result.output
