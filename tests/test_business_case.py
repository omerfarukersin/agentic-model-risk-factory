"""The business-case notebook (I-30, D-018, review A3): ranges hold, costs are complete, nothing measured is faked."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def bc():
    spec = importlib.util.spec_from_file_location("_business_case", ROOT / "notebooks" / "business_case.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module  # dataclasses look their module up while the class is built
    spec.loader.exec_module(module)
    yield module
    sys.modules.pop(spec.name, None)


def test_the_central_case_is_pinned(bc):
    """Review A3-09: computed by hand from the central inputs, so an arithmetic slip cannot pass."""
    c = bc.compute(bc.CENTRAL, agents={1: 2, 2: 3, 3: 0})
    # in scope: 125 models; validations 25 + 25 + 16.67 = 66.67 a year
    assert c["validations_in_scope_per_year"] == pytest.approx(25 + 25 + 125 * 0.4 / 3)
    # effort 25*50 + 25*25 + 16.67*10 = 2041.7 days; freed 375 + 250 + 75 = 700 days
    assert c["days_freed_per_year"] == pytest.approx(
        25 * 50 * 0.30 + 25 * 25 * 0.40 + (125 * 0.4 / 3) * 10 * 0.45
    )
    assert c["capacity_value_gbp_per_year"] == pytest.approx(c["days_freed_per_year"] * 500)
    agents = (2 * 50 / 1 + 3 * 25 / 2) * 500  # Tier 1 agents yearly, Tier 2 every two years
    run = agents + 220 * 500 + 30_000 + c["validations_in_scope_per_year"] * 4
    assert c["net_gbp_per_year"] == pytest.approx(c["capacity_value_gbp_per_year"] - run)


def test_the_central_case_sits_inside_the_range_and_low_is_pessimistic(bc):
    low, central, high = (bc.compute(x) for x in (bc.LOW, bc.CENTRAL, bc.HIGH))
    for key in ("capacity_value_gbp_per_year", "net_gbp_per_year", "days_freed_per_year"):
        assert low[key] < central[key] < high[key], key
    assert sum(low["run_costs_gbp_per_year"].values()) > sum(central["run_costs_gbp_per_year"].values())


def test_the_cost_side_has_run_and_one_off_costs_including_our_own_agents(bc):
    agents = bc.own_agents_by_tier()
    assert agents[1] == 2 and agents[2] == 3  # redevelop and validator are Tier 1 (config/agent_cards.yaml)
    c = bc.compute(bc.CENTRAL)
    assert set(c["run_costs_gbp_per_year"]) >= {
        "validating_our_own_agents",
        "running_the_platform",
        "hosting_and_licences",
    }
    assert c["one_off_costs_gbp"] > 0 and c["payback_months"] is not None


def test_the_published_json_matches_the_code(bc):
    """Review A3-07/A3-09: results/business_case.json is the notebook's output, labelled as estimates."""
    published = json.loads((ROOT / "results/business_case.json").read_text())
    assert published == json.loads(json.dumps(bc.report()))
    assert "every figure is labelled" in published["status"]


def test_scripted_or_old_review_seconds_are_never_read(bc, tmp_path):
    """Review A3-10: only a KPI file from after A1-01 (with review_not_measured) can give review minutes."""

    def kpis(models: dict) -> Path:
        path = tmp_path / f"k{len(list(tmp_path.iterdir()))}.json"
        path.write_text(json.dumps({"kpis": {"time_per_stage": {"details": {"models": models}}}}))
        return path

    old = kpis({"m1": {"n": 3, "median_human_review_s": 2640.0}})  # before I-22: fixture seconds
    after_d053 = kpis({"m1": {"n_human_review": 3, "median_human_review_s": 2640.0, "scripted_runs": []}})
    current = kpis({
        "m1": {"n_human_review": 2, "median_human_review_s": 1800.0, "review_not_measured": []},
        "m2": {"n_human_review": 0, "review_not_measured": ["R-M2-DEMO"]},
    })  # fmt: skip
    assert bc.measured_review_minutes(old) == {"m1": None}
    assert bc.measured_review_minutes(after_d053) == {"m1": None}
    assert bc.measured_review_minutes(current) == {"m1": 30.0, "m2": None}


def test_the_manual_control_is_reported_for_its_slice_only(bc):
    assert bc.manual_control_slice(None) is None and bc.manual_control_slice({"manual_minutes": 90}) is None
    out = bc.manual_control_slice({"manual_minutes": 90, "proofline_minutes": 120})
    assert out["share_of_time_saved_on_the_slice"] == pytest.approx(-1 / 3)  # slower is shown, not hidden
    assert "not scaled up" in out["scope"]


def test_the_decision_rule_outputs(bc):
    """Jury N-J12: the break-even share of in-scope effort, against the assumption and the pilot's threshold."""
    c = bc.compute(bc.CENTRAL)
    assert c["break_even_share_of_in_scope_effort"] == pytest.approx(
        c["break_even_days_freed_per_year"] / c["effort_days_in_scope_per_year"]
    )
    assert (
        c["break_even_share_of_in_scope_effort"] < c["assumed_share_of_in_scope_effort"]
    )  # central case pays
    assert c["fixed_costs_gbp_per_year"] > 100 * c["per_validation_costs_gbp_per_year"]  # almost all fixed


def _fake_run(root: Path, name: str, model: str) -> None:
    run = root / name
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"model_key": model}))
    (run / "run_summary.json").write_text(json.dumps({"timings": {"discover": 30, "G1": 0, "validate": 90}}))
    (run / "llm_costs.jsonl").write_text(
        "\n".join(
            json.dumps({"agent": a, "usd_list_price": 0.01}) for a in ("discover", "validator", "validator")
        )
    )
    (run / "inventory.json").write_text(
        json.dumps({"a": 1, "b": "OWNER INPUT REQUIRED: x", "c": 2, "d": None})
    )
    (run / "findings.json").write_text(json.dumps([{"id": "F-01"}, {"id": "F-02"}]))
    (run / "metrics.json").write_text(json.dumps([{"metric_id": "DISC-01"}, {"metric_id": "CAL-05"}]))
    (run / "coverage.json").write_text(json.dumps({"overall": {"denominator": 10},
        "documentation": {"counts": {"Evidenced": 4, "Partial": 2}}, "validation": {"counts": {"Evidenced": 2}}}))  # fmt: skip
    (run / "report.md").write_text("# R\n## 1\n## 2\n")


def test_the_benchmark_measures_time_cost_retries_and_what_was_produced(bc, tmp_path):
    """S8: machine minutes exclude gates, a repeated agent is a retry, placeholders are not produced."""
    _fake_run(tmp_path, "R-BENCH-m1-1", "m1")
    m = bc.benchmark(tmp_path)["models"]["m1"]
    assert m["median_machine_minutes"] == pytest.approx(2.0) and m["median_llm_usd"] == pytest.approx(0.03)
    assert m["median_retries"] == 1
    produced = m["median_produced"]
    assert produced["gathering"] == pytest.approx(0.5)  # a and c of four fields
    assert produced["drafting"] == pytest.approx((6 + 0.5 * 2) / 10)
    assert produced["judgement and committee"] == 0.0
    assert m["median_gate_items"]["G4"] == 3 and m["median_gate_items"]["G5"] == 2


def test_the_share_absorbed_is_derived_and_review_time_is_subtracted(bc, tmp_path):
    _fake_run(tmp_path, "R-BENCH-m1-1", "m1")
    bench = bc.benchmark(tmp_path)
    d = bc.derived_share(bench, minutes_per_item=6, effort_days=10)
    gross = sum(bc.TASK_SPLIT[t] * (v or 0) for t, v in d["produced_by_task"].items()) * bc.REALISATION[1]
    assert d["gross_share"] == pytest.approx(gross)
    assert d["share"] == pytest.approx(gross - d["review_items"] * 6 / 60 / bc.HOURS_PER_DAY / 10)


def test_the_simulation_is_reproducible_and_reports_the_break_even_probability(bc, tmp_path):
    _fake_run(tmp_path, "R-BENCH-m1-1", "m1")
    bench = bc.benchmark(tmp_path)
    a, b = bc.simulate(bench, n=300), bc.simulate(bench, n=300)
    assert a == b and 0.0 <= a["probability_break_even"] <= 1.0
    assert sum(a["histogram"]["counts"]) == 300
