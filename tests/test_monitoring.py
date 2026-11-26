"""S3 (D-073): simulated monthly monitoring, its ratings, and the re-validation a breach opens (once)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from mrf import monitoring as mon
from mrf import ui

END = date(2026, 11, 15)


@pytest.fixture(scope="module")
def m1() -> dict:
    return mon.model_trends("m1", end=END)


def test_six_months_before_the_end_date() -> None:
    assert mon.months(END) == ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    assert mon.months(date(2026, 2, 1))[-2:] == ["2025-12", "2026-01"]


def test_labelled_simulated_and_reproducible(m1: dict) -> None:
    assert m1["simulated"] and "resampled" in m1["how"] and m1["params"]["seed"] == mon.SEED
    assert mon.model_trends("m1", end=END)["series"] == m1["series"]


def test_the_control_month_has_no_drift_and_is_green(m1: dict) -> None:
    assert all(s[0]["rag"] == "Green" for s in m1["series"].values())


def test_the_breach_is_the_first_red_month(m1: dict) -> None:
    reds = [(i, name) for name, s in m1["series"].items() for i, p in enumerate(s) if p["rag"] == "Red"]
    first = min(reds)
    assert m1["breach"]["metric"] == first[1] and m1["breach"]["month"] == m1["months"][first[0]]
    assert m1["breach"]["label"] == "PSI breach, Aug"


def test_gini_is_rated_against_development(m1: dict) -> None:
    low = m1["bands"]["Gini"]["green"][0]
    assert low == pytest.approx(m1["gini_dev"] * 0.95)
    for p in m1["series"]["Gini"]:
        assert (p["rag"] == "Green") == (p["value"] > low)


def test_a_breach_opens_one_review_until_it_finishes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mon, "runs_dir", lambda: tmp_path)
    monkeypatch.setattr(mon, "list_runs", lambda: ui.list_runs(tmp_path))
    monkeypatch.setattr(mon, "read_json", lambda run_id, name: ui.read_json(run_id, name, base=tmp_path))
    opened: list[str] = []

    def fake_open(key: str, breach: dict, mode: str = "replay", extra: dict | None = None) -> str:
        run_id = f"R-{key}-{len(opened)}"
        (tmp_path / run_id).mkdir()
        (tmp_path / run_id / "run.json").write_text(
            json.dumps(
                {"run_id": run_id, "model_key": key, "mode": "replay", "started_at": "2026-11-15T00:00:00"}
            )
        )
        (tmp_path / run_id / "trigger.json").write_text(
            json.dumps({"kind": "performance_breach", **breach, **(extra or {})})
        )
        opened.append(run_id)
        return run_id

    monkeypatch.setattr(mon, "open_revalidation", fake_open)
    first = mon.run_monitoring(end=END)
    opened_by_model = {m["model_key"]: m["revalidation"] for m in first["models"]}
    assert opened_by_model["m1"] == "R-m1-0" and opened_by_model["m2"] == "R-m2-1"
    n = len(opened)  # every breaching model (M9 too) opened one review
    trigger = json.loads((tmp_path / "R-m1-0" / "trigger.json").read_text())
    assert trigger["thresholds_sha256"] and trigger["params"]["seed"] == mon.SEED
    mon.run_monitoring(end=END)
    assert len(opened) == n  # still open: no second review
    (tmp_path / "R-m1-0" / "run_summary.json").write_text("{}")
    mon.run_monitoring(end=END)
    assert len(opened) == n + 1 and opened[-1].startswith(
        "R-m1-"
    )  # finished: the next breach opens a new one
    assert mon.latest()["models"][0]["revalidation"] == opened[-1]


def test_a_breach_is_closed_once_its_revalidation_is_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mon, "runs_dir", lambda: tmp_path)
    monkeypatch.setattr(mon, "read_json", lambda run_id, name: ui.read_json(run_id, name, base=tmp_path))
    (tmp_path / mon.FILE).write_text(json.dumps({"models": [{"model_key": "m1", "revalidation": "R-1"}]}))
    (tmp_path / "R-1").mkdir()
    assert mon.latest()["models"][0]["revalidated"] is None  # still in review
    summary = {"opinion": {"label": "Fit with conditions"}}
    (tmp_path / "R-1" / "run_summary.json").write_text(json.dumps(summary))
    assert mon.latest()["models"][0]["revalidated"] == "Fit with conditions"


def test_the_portfolio_counts_each_model_by_its_worst_metric(m1: dict) -> None:
    trend = mon.portfolio_trend([m1])
    assert [t["month"] for t in trend] == m1["months"]
    assert trend[0] == {"month": "2026-05", "green": 1, "amber": 0, "red": 0, "within": 1.0, "breaches": []}
    aug = trend[3]
    assert aug["red"] == 1 and aug["within"] == 0.0 and aug["breaches"] == ["m1"]
    assert all(t["red"] == 1 and not t["breaches"] for t in trend[4:])
