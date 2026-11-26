"""The parity panel's data (S2b): first pass only while G3 waits; every row, the fix and the sign-off after it."""

from __future__ import annotations

from typing import Any

import pytest

from mrf.repo import parity_view as pv


def _level(level: str, passed: bool) -> dict[str, Any]:
    return {"level": level, "passed": passed, "metric": "woe_per_row", "n_mismatch": 0 if passed else 5,
            "n_compared": 10, "max_abs_diff": 0.0 if passed else 0.4, "tolerance_abs": 0.0, "evidence_id": f"E-{level}"}  # fmt: skip


def _levels(passed: bool) -> list[dict[str, Any]]:
    return [_level(lv, passed) for lv in pv.LEVELS]


DIFF = """--- port_literal.py
+++ port_corrected.py
@@ -1,3 +1,3 @@
-Variant: literal
+Variant: corrected
 Sources:
@@ -9,3 +9,3 @@
 # R: app$x <- cut(app$y, c(-Inf, 9, Inf))
-v["x"] = _interval_code(v["y"], [-np.inf, 9.0, np.inf], right=False)
+v["x"] = _interval_code(v["y"], [-np.inf, 9.0, np.inf], right=True)"""

FIRST = {
    "legacy_program": {"language": "r"},
    "legacy_rerun": {"status": "REPRODUCED", "isolation": "seatbelt", "max_abs_p_diff": 8.9e-16},
    "evidence": [{"slug": "LEGACY-RERUN", "id": "E-RERUN"}],
    "runs": {"B": {"iterations": [{
        "status": "FAIL", "levels": _levels(False),
        "diagnosis": {"matches": [{"gotcha_id": "R1", "confidence": 0.95, "explanation": "Boundary moved."}]},
        "decisions_reversed": {"n_reversed": 33, "n_compared": 1000},
    }]}},
}  # fmt: skip
STATE = {"port_diff": DIFF, "diagnosis_plain_md": "The port moved break values.", "diagnosis_problems": []}


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    store: dict[str, Any] = {"parity_first_pass.json": FIRST, "parity_state.json": STATE}
    monkeypatch.setattr(pv, "read_json", lambda run_id, name: store.get(name))
    return store


def test_before_g3_only_the_first_port_and_its_diagnosis(files: dict[str, Any]) -> None:
    v = pv.parity_view("R-1")
    assert v is not None and v["label"] == "R → Python" and v["status"] == "FAIL"
    assert [r["key"] for r in v["rows"]] == ["first"] and v["sign_off"] is None and v["edge"] is None
    assert v["diagnosis"]["gotcha"] == "R1" and v["diagnosis"]["reversed"] == 33
    assert v["diagnosis"]["agent"] == "The port moved break values."
    assert v["rerun"]["evidence_id"] == "E-RERUN"


def test_the_fix_shows_only_the_hunks_that_change_code(files: dict[str, Any]) -> None:
    diff = pv.parity_view("R-1")["diff"]  # type: ignore[index]
    assert "right=True" in diff and "Variant" not in diff and "+++" not in diff


def test_after_g3_every_row_the_edge_cases_and_the_sign_off(files: dict[str, Any]) -> None:
    approved = {**FIRST["runs"]["B"]["iterations"][0]}, {"status": "PASS", "levels": _levels(True),
                "approval": {"reviewer": "Ann Dev", "comment": "ok", "scripted": False}}  # fmt: skip
    files["parity.json"] = {
        **FIRST,
        "status": {"overall": "PASS"},
        "runs": {"B": {"iterations": list(approved)}, "A": {"levels": _levels(True)}},
        "checks": {
            "held_out": {"seed": 7, "levels": _levels(True)},
            "edge_cases": {
                "status": "PASS",
                "engine": "legacy R",
                "n_match": 1,
                "n_cases": 1,
                "n_not_verified": 0,
                "cases": [
                    {
                        "transformation": "x = cut(y)",
                        "case": "on break 9",
                        "legacy": 0.1,
                        "port": 0.1,
                        "match": True,
                        "verified": True,
                    }
                ],
            },  # fmt: skip
        },
    }
    v = pv.parity_view("R-1")
    assert [r["label"] for r in v["rows"]] == [
        "First port",
        "Approved fix",
        "Frozen coefficients",
        "Held-out split (seed 7)",
    ]  # type: ignore[index]
    assert v["edge"]["cases"][0]["legacy"] == "0.1" and v["sign_off"]["reviewer"] == "Ann Dev"  # type: ignore[index]
    assert v["status"] == "PASS"  # type: ignore[index]


def test_no_rebuild_gives_no_panel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pv, "read_json", lambda run_id, name: None)
    assert pv.parity_view("R-3") is None
