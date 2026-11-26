"""Drive a whole M1 run through the Streamlit UI in replay mode, signing every gate with names the recording
never saw (names stay out of prompts, so the replay still matches). Runs once a complete recording exists."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from mrf import config

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
pytestmark = pytest.mark.skipif(
    not (config.FIXTURES_DIR / "llm_cache" / "MANIFEST.yaml").exists(),
    reason="no complete recorded M1 run yet",
)
NAMES = {"model_developer": "Alex Smith", "independent_validator": "Sam Jones", "approver": "Jo Lee"}


def test_ui_signs_all_five_gates_in_replay():
    at = AppTest.from_file(APP, default_timeout=600)
    at.run()
    next(b for b in at.button if b.label == "Start run").click().run()
    run_id = at.session_state["run_id"]
    try:
        for gate in ("G1", "G2", "G3", "G4", "G5"):
            assert any(gate in s.value for s in at.subheader), [s.value for s in at.subheader]
            for role, name in NAMES.items():
                try:
                    at.text_input(key=f"{gate}-{role}-name").input(name)
                    at.radio(key=f"{gate}-{role}-dec").set_value("approve")  # no default decision (I-13)
                except KeyError:
                    pass
            if gate == "G4":
                at.selectbox(key="G4-op").set_value("fit_with_conditions")  # no default opinion (I-13)
                at.text_area(key="G4-why").input("High findings must be remediated first.")
            next(b for b in at.button if b.label == "Sign and continue").click().run()
            assert not at.exception, [e.message for e in at.exception]
        assert any("Run completed" in s.value for s in at.success)
    finally:
        shutil.rmtree(config.RUNS_DIR / run_id, ignore_errors=True)
