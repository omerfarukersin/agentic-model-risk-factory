from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from mrf.audit import Action, AuditEvent, AuditLog
from mrf.evidence.factcheck import FactCheckLog, check_text
from mrf.kpis import (
    RunData,
    build_kpis,
    defect_recall,
    doc_completeness,
    factcheck_live,
    factcheck_seeded,
    llm_cost,
    mutant_detection,
    parity_levels,
    reproducibility,
    run_timings,
    time_per_stage,
    write_kpis,
)
from mrf.schemas import Approval, Gate, GateDecisionKind, LLMCost, Role, Stage

ALL_KEYS = {
    "defect_recall_self",
    "defect_recall_outsider",
    "mutant_detection",
    "factcheck_seeded",
    "factcheck_live",
    "doc_completeness",
    "parity_levels",
    "time_per_stage",
    "llm_cost",
    "reproducibility",
}

M1_KEY = {
    "model_id": "m1",
    "planted_by": "SL (team)",
    "seeds": [
        {"id": "M1-S1", "type": "DRIFT"},
        {"id": "M1-S4", "type": "DRIFT"},
        {"id": "M1-S5", "type": "DRIFT"},
        {"id": "M1-T1", "type": "TRAP"},
        {"id": "M1-N1", "type": "NEG"},
    ],
}


def test_defect_recall_separates_agents_human_and_negative_controls():
    scores = {
        "scored_by": "A. Scorer",
        "run_ids": ["0007"],
        "matches": {
            "M1-S1": {"found": True, "by": "agent", "finding_ids": ["DRIFT-01"]},
            "M1-S4": {"found": True},  # "by" defaults to agent
            "M1-S5": {"found": True, "by": "human"},
            "M1-T1": {"found": False},
            "M1-N1": {"found": True},  # the negative control was wrongly flagged
        },
        "false_positives": ["DRIFT-09"],
        "findings_total": 8,
    }
    k = defect_recall([M1_KEY], scores, key="defect_recall_self", label="Self")
    assert (k.status, k.numerator, k.denominator, k.value) == ("measured", 2, 4, 0.5)
    assert k.details["found_with_human"] == 3 and k.details["missed"] == ["M1-T1"]
    assert k.details["negative_controls_flagged"] == ["M1-N1"]
    assert k.details["precision"] == pytest.approx((8 - 2) / 8)
    assert "SL (team)" in k.method and "A. Scorer" in k.method  # who planted, who scored (§9.4 rule 2)
    assert k.display.startswith("2/4 (50%) found by agents alone; 3/4 with the human reviewer")


def test_defect_recall_missing_inputs_give_reasons():
    assert defect_recall([], None, key="k", label="l").reason == "no answer keys with seeds for this set"
    k = defect_recall([M1_KEY], None, key="k", label="l")
    assert k.status == "n/a" and "4 planted defects" in k.reason
    partial = defect_recall([M1_KEY], {"matches": {"M1-S1": {"found": True}}}, key="k", label="l")
    assert partial.details["unscored"] == ["M1-S4", "M1-S5", "M1-T1"] and partial.numerator == 1


def test_mutant_detection_has_its_own_denominator():
    results = {
        "planted_by": "PE (team)",
        "mutants": [
            {"id": "sign_flip", "detected": True, "severity": "High", "expected_severity": "High"},
            {"id": "leak", "detected": True, "severity": "High", "expected_severity": "Critical"},
            {"id": "sex_input", "detected": True, "severity": "Critical", "expected_severity": "Critical"},
            {"id": "intercept_shift", "detected": True, "severity": "High", "expected_severity": "High"},
            {"id": "drift", "detected": False, "expected_severity": "High"},
        ],
    }
    k = mutant_detection(results)
    assert (k.numerator, k.denominator) == (4, 5) and k.details["missed"] == ["drift"]
    assert k.details["severity_as_expected"] == ["sign_flip", "sex_input", "intercept_shift"]
    assert mutant_detection(None).status == "n/a" and mutant_detection({"mutants": []}).status == "n/a"
    assert "the plan has 5" in mutant_detection(results["mutants"][:3]).details["note"]


def test_factcheck_seeded_reruns_the_checker():
    doc = {
        "planted_by": "PE (team)",
        "evidence": [
            {"ref": "MET-GINI-HOLDOUT", "display": "0.488"},
            {"ref": "MET-KS-HOLDOUT", "display": "0.371"},
        ],
        "cases": [
            {"id": "FC-01", "text": "Holdout Gini is 0.52 [E:MET-GINI-HOLDOUT]."},
            {"id": "FC-02", "text": "Holdout Gini is {{E:MET-KS-HOLDOUT}}.", "allowed": ["MET-GINI-*"]},
            {"id": "FC-03", "text": "Gini is {{E:MET-GINI-DEV}}."},
            {"id": "FC-04", "text": "Gini is fine {{E:MET-GINI-HOLDOUT}}."},  # not a wrong number: a miss
            {"id": "NC-01", "text": "Holdout Gini is {{E:MET-GINI-HOLDOUT}}.", "expect": "pass"},
            {"id": "NC-02", "text": "Validated under SS1/23 3.5(a) in 2019.", "expect": "pass"},
        ],
    }
    k = factcheck_seeded(doc)
    assert (k.numerator, k.denominator) == (3, 4)
    assert k.details["missed"] == ["FC-04"] and k.details["negative_controls_flagged"] == []
    assert "the plan has 20" in k.details["note"]
    assert factcheck_seeded(None).status == "n/a"


def test_factcheck_live_reports_what_reached_the_report():
    a = FactCheckLog("0007")
    a.record(check_text("Gini is 0.52."), section="exec")
    a.record(check_text("Gini is {{E:MET-GINI-HOLDOUT}}."), section="exec")
    b = FactCheckLog("0008")
    b.record(check_text("No numbers."), section="exec")
    k = factcheck_live([a, b])
    assert k.value == 0 and k.details["totals"]["drafts_blocked"] == 1
    assert k.display.startswith("0 free-typed numbers reached a report; 1 drafts blocked (1 typed numbers)")
    assert factcheck_live([]).status == "n/a"


def test_doc_completeness_before_and_after():
    before = {"m1": {"scored_by": "Blind Scorer", "blind": True, "items": {"SS-1.2c1": True, "SS-3.6": True}}}
    after = {"m1": {"numerator": 14, "denominator": 16, "run_id": "0007"}}
    k = doc_completeness(before, after)
    assert k.display == "m1: 2/16 before → 14/16 after"
    assert (k.numerator, k.denominator) == (14, 16)
    assert (
        k.details["models"]["m1"]["before_blind"] is True
        and len(k.details["models"]["m1"]["before_unscored"]) == 14
    )
    with pytest.raises(ValueError, match="unknown documentation items"):
        doc_completeness({"m1": {"items": {"SS-9.9": True}}}, {})
    assert doc_completeness({}, {}).status == "n/a"


def _parity(run: str, level: str, passed: bool) -> dict:
    return {
        "run": run,
        "level": level,
        "metric": "m",
        "n_compared": 10,
        "n_mismatch": 0 if passed else 1,
        "passed": passed,
    }


def test_parity_levels_headline_is_run_b_l1_to_l4():
    results = [_parity("B", lvl, True) for lvl in ("L0", "L1", "L2", "L3", "L4")]
    results += [_parity("A", lvl, True) for lvl in ("L0", "L2", "L3", "L4")]
    k = parity_levels({"results": results, "iterations": 2})
    assert (k.numerator, k.denominator) == (4, 4) and k.display == "Run B 4/4 (L1–L4); Run A 4/4"
    assert k.details["iterations"] == 2
    results.append({**_parity("B", "L3", False), "metric": "points"})
    assert parity_levels(results).numerator == 3
    assert parity_levels(None).status == "n/a"


def _records(
    run_id: str, model_key: str, stage_secs: dict[str, float], gate_secs: dict[Gate, float], db: Path, **meta
):
    log = AuditLog(db)
    t0 = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
    log.append(
        AuditEvent(run_id=run_id, action=Action.RUN_STARTED, ts_utc=t0, data={"model_key": model_key, **meta})
    )
    for i, (stage, secs) in enumerate(stage_secs.items()):
        log.append(
            AuditEvent(
                run_id=run_id, action=Action.STAGE_STARTED, stage=Stage(stage), ts_utc=t0 + timedelta(hours=i)
            )
        )
        log.append(
            AuditEvent(
                run_id=run_id,
                action=Action.STAGE_FINISHED,
                stage=Stage(stage),
                ts_utc=t0 + timedelta(hours=i, seconds=secs),
            )
        )
    roles = {Gate.G1: Role.MD, Gate.G2: Role.MD, Gate.G3: Role.MD, Gate.G4: Role.IV, Gate.G5: Role.AP}
    names = {Gate.G4: "Aoife Byrne", Gate.G5: "Ciara Walsh"}
    for gate, secs in gate_secs.items():
        log.record_approval(
            run_id,
            Approval(
                gate=gate,
                role=roles[gate],
                reviewer=names.get(gate, "Omer Ersin"),
                decision=GateDecisionKind.APPROVE,
                seconds_spent=secs,
            ),
        )
    return log


def test_time_per_stage_medians_and_cold_reviewer(tmp_path):
    db = tmp_path / "f.db"
    runs = []
    for rid, scale in (("r1", 1.0), ("r2", 2.0), ("r3", 3.0)):
        log = _records(
            rid, "m1", {"discover": 60 * scale, "report": 30 * scale}, {Gate.G1: 100, Gate.G3: 50}, db
        )
        runs.append(
            RunData(
                run_id=rid, meta={"model_key": "m1", "approvals": "interactive"}, records=log.records(rid)
            )
        )
    log = _records("cold", "m1", {"discover": 600}, {Gate.G1: 900}, db)
    runs.append(
        RunData(
            run_id="cold",
            meta={"model_key": "m1", "cold_reviewer": True, "approvals": "interactive"},
            records=log.records("cold"),
        )
    )
    t = run_timings(runs[0].records)
    assert t["stages"] == {"discover": 60.0, "report": 30.0} and t["gates"] == {"G1": 100.0, "G3": 50.0}
    assert t["total_s"] == 240.0
    k = time_per_stage(runs)
    m1 = k.details["models"]["m1"]
    assert m1["n"] == 3 and m1["median_total_s"] == 330.0 and m1["median_human_review_s"] == 150.0
    assert m1["median_stage_s"] == {"discover": 120.0, "report": 60.0}
    assert list(m1["cold_reviewer_runs"]) == ["cold"]
    assert "n=3" in k.display and "cold-reviewer" in k.display
    assert time_per_stage([]).status == "n/a"


def test_scripted_sign_offs_are_not_human_review_time(tmp_path):
    """I-22: seconds typed into an approvals fixture must never be reported as human review."""
    db = tmp_path / "f.db"
    log = _records("live", "m1", {"discover": 60}, {Gate.G1: 300}, db)
    scripted = _records("demo", "m1", {"discover": 80}, {}, db)
    scripted.record_approval(
        "demo",
        Approval(
            gate=Gate.G1,
            role=Role.MD,
            reviewer="Demo Developer",
            decision=GateDecisionKind.APPROVE,
            scripted=True,
        ),
    )
    runs = [
        RunData(
            run_id="live", meta={"model_key": "m1", "approvals": "interactive"}, records=log.records("live")
        ),
        RunData(
            run_id="demo",
            meta={"model_key": "m1", "approvals": "scripted (m1_demo.yaml)"},
            records=scripted.records("demo"),
        ),
    ]
    assert runs[1].scripted and not runs[0].scripted
    m1 = time_per_stage(runs).details["models"]["m1"]
    assert m1["median_human_review_s"] == 300.0 and m1["n_human_review"] == 1  # the interactive run only
    assert m1["review_not_measured"] == ["demo"]
    two_models = [
        *runs[:1],
        RunData(
            run_id="live2", meta={"model_key": "m2", "approvals": "interactive"}, records=log.records("live")
        ),
    ]
    old_format = RunData(
        run_id="old", meta={"model_key": "m1"}, records=log.records("live")
    )  # no label (A1-01)
    assert not old_format.review_measured
    assert "median_human_review_s" not in time_per_stage([old_format]).details["models"]["m1"]
    assert time_per_stage(two_models).value is None  # never pooled across models (I-38)
    only_scripted = time_per_stage(runs[1:])
    m1 = only_scripted.details["models"]["m1"]
    assert "median_human_review_s" not in m1 and only_scripted.value is None
    assert "not measured" in only_scripted.display and "scripted" in only_scripted.display


def test_llm_cost_counts_unknown_prices():
    def c(run, usd, tokens=1000):
        return LLMCost(
            run_id=run,
            agent="report",
            provider="gemini",
            model="gemini-3.5-flash",
            input_tokens=tokens,
            usd_list_price=usd,
        )

    k = llm_cost({"r1": [c("r1", 0.0), c("r1", 0.0)], "r2": [c("r2", 0.0)], "r3": [c("r3", None)]})
    assert k.value == 0.0 and k.details["runs"]["r3"]["calls_without_price"] == 1
    assert "median $0.00 per recorded run (n=2)" in k.display
    assert "not verified" in llm_cost({"r": [c("r", None)]}).display
    assert llm_cost({}).status == "n/a"


def test_llm_cost_is_per_model_and_skips_replays():
    """I-38: "60,018 tokens per run (n=6)" pooled M1 with M2 and counted replays, which make no new calls."""

    def c(run, tokens, hit=False):
        return LLMCost(
            run_id=run,
            agent="report",
            provider="gemini",
            model="gemini-3.5-flash",
            input_tokens=tokens,
            cache_hit=hit,
        )

    costs = {
        "rec1": [c("rec1", 82_105)],
        "rec2": [c("rec2", 37_932)],
        "rep1": [c("rep1", 82_105, hit=True)],
        "rep2": [c("rep2", 37_932, hit=True)],
    }
    k = llm_cost(costs, model_of={"rec1": "m1", "rep1": "m1", "rec2": "m2", "rep2": "m2"})
    m = k.details["models"]
    assert m["m1"]["n"] == 1 and m["m1"]["median_tokens"] == 82_105
    assert m["m2"]["n"] == 1 and m["m2"]["median_tokens"] == 37_932
    assert k.details["replays"] == ["rep1", "rep2"]
    assert "m1: median 82,105 tokens" in k.display and "m2: median 37,932 tokens" in k.display
    assert "60,018" not in k.display and "2 replay runs" in k.display


def test_reproducibility_ignores_run_ids_and_timestamps(tmp_path):
    def run_dir(name: str, body: str) -> Path:
        d = tmp_path / name
        d.mkdir()
        (d / "report.md").write_text(body)
        return d

    a = run_dir("0010", "Gini 0.488 [E-0010-MET-GINI-HOLDOUT] generated 2026-11-10T09:00:00Z")
    b = run_dir("0011", "Gini 0.488 [E-0011-MET-GINI-HOLDOUT] generated 2026-11-10T11:30:00Z")
    c = run_dir("0012", "Gini 0.489 [E-0012-MET-GINI-HOLDOUT] generated 2026-11-10T12:00:00Z")
    assert reproducibility({"m1": [a, b]}).display == "1/1 replay groups identical"
    k = reproducibility({"m1": [a, b], "m1-bis": [a, c]})
    assert (k.numerator, k.denominator) == (1, 2) and k.details["groups"]["m1-bis"]["identical"] is False
    assert reproducibility({"m1": [a]}).status == "n/a"


def test_build_kpis_with_no_inputs_reports_every_kpi_as_na(tmp_path):
    data = build_kpis(
        runs_dir=tmp_path / "runs",
        drift_dir=tmp_path / "drift",
        scoring_dir=tmp_path / "scoring",
        mutants_path=tmp_path / "mutants.json",
        factcheck_cases_path=tmp_path / "cases.yaml",
        now=datetime(2026, 11, 11, 20, 0, tzinfo=UTC),
    )
    assert set(data["kpis"]) == ALL_KEYS
    assert all(v["status"] == "n/a" and v["reason"] for v in data["kpis"].values())
    path = write_kpis(data, tmp_path / "results" / "kpis.json")
    again = json.loads(path.read_text())
    assert again["digest"] == data["digest"] and again["generated_at"].startswith("2026-11-11T20:00")
    assert "Separate denominators" in again["policy"]


def test_build_kpis_end_to_end_from_run_artifacts(tmp_path):
    runs, drift, scoring = tmp_path / "runs", tmp_path / "drift", tmp_path / "scoring"
    drift.mkdir()
    scoring.mkdir()
    (drift / "m1_answer_key.yaml").write_text(yaml.safe_dump(M1_KEY))
    outsider = {
        "model_id": "m2",
        "set": "outsider",
        "planted_by": "a classmate",
        "seeds": [{"id": f"O-{i}"} for i in range(5)],
    }
    (drift / "m2_outsider_answer_key.yaml").write_text(yaml.safe_dump(outsider))
    (scoring / "defects_self.yaml").write_text(
        yaml.safe_dump({"scored_by": "S", "matches": {"M1-S1": {"found": True}, "M1-S4": {"found": True}}})
    )
    (scoring / "defects_outsider.yaml").write_text(
        yaml.safe_dump({"scored_by": "T", "matches": {"O-0": {"found": True}, "O-1": {"found": False}}})
    )
    (scoring / "completeness_before_m1.yaml").write_text(
        yaml.safe_dump({"model_key": "m1", "scored_by": "Blind", "blind": True, "items": {"SS-3.6": True}})
    )

    db = tmp_path / "factory.db"
    for rid, mode in (("0010", "record"), ("0011", "replay")):
        log = _records(
            rid, "m1", {"discover": 60, "report": 30}, {Gate.G1: 100}, db, mode=mode, replay_of="0010"
        )
        log.export_jsonl(rid, runs / rid / "audit.jsonl")
        (runs / rid / "report.md").write_text(f"Gini 0.488 [E-{rid}-MET-GINI-HOLDOUT]\n")
        fc = FactCheckLog(rid)
        fc.record(check_text("Gini {{E:MET-GINI-HOLDOUT}}"), section="exec")
        fc.write(runs)
        (runs / rid / "coverage.json").write_text(
            json.dumps({"documentation": {"numerator": 13, "denominator": 16}})
        )
        cost = LLMCost(
            run_id=rid, agent="report", provider="gemini", model="gemini-3.5-flash", input_tokens=500
        )
        (runs / rid / "llm_costs.jsonl").write_text(cost.model_dump_json() + "\n")
    (runs / "0010" / "parity.json").write_text(
        json.dumps([_parity("B", lvl, True) for lvl in ("L1", "L2", "L3", "L4")])
    )

    data = build_kpis(
        runs_dir=runs,
        drift_dir=drift,
        scoring_dir=scoring,
        mutants_path=tmp_path / "none.json",
        factcheck_cases_path=tmp_path / "none.yaml",
    )
    k = data["kpis"]
    assert (k["defect_recall_self"]["numerator"], k["defect_recall_self"]["denominator"]) == (2, 4)
    assert (k["defect_recall_outsider"]["numerator"], k["defect_recall_outsider"]["denominator"]) == (1, 5)
    assert k["defect_recall_outsider"]["details"]["planted_by"] == ["a classmate"]
    assert k["doc_completeness"]["display"] == "m1: 1/16 before → 13/16 after"
    assert k["parity_levels"]["numerator"] == 4 and k["parity_levels"]["details"]["run_id"] == "0010"
    assert k["factcheck_live"]["value"] == 0
    m1_time = k["time_per_stage"]["details"]["models"]["m1"]
    assert m1_time["n"] == 1 and m1_time["replay_runs"] == ["0011"]  # a replay is not a measurement (A3-11)
    assert k["llm_cost"]["details"]["runs"]["0010"]["input_tokens"] == 500
    assert k["reproducibility"]["display"] == "1/1 replay groups identical"
    assert k["reproducibility"]["details"]["groups"]["0010"]["runs"] == ["0010", "0011"]
    assert k["mutant_detection"]["status"] == "n/a"


def test_defect_recall_edge_cases():
    only_neg = {"planted_by": "SL", "seeds": [{"id": "M4-N1", "type": "NEG"}]}
    assert defect_recall([only_neg], {"matches": {}}, key="k", label="l").reason == (
        "the answer keys hold only negative controls"
    )
    k = defect_recall(
        [M1_KEY], {"matches": {"M1-S1": {"found": True}, "M9-X": {"found": True}}}, key="k", label="l"
    )
    assert k.details["unknown_in_sheet"] == ["M9-X"] and k.numerator == 1


def test_normalised_digest_leaves_short_run_ids_inside_text_alone(tmp_path):
    from mrf.kpis import normalised_digest

    a, b = tmp_path / "a.md", tmp_path / "b.md"
    a.write_text("Tier 1 model, evidence E-1-MET-GINI")
    b.write_text("Tier 1 model, evidence E-2-MET-GINI")
    assert normalised_digest(a, "1") == normalised_digest(b, "2")
    a.write_text('{"run_id": "0010", "id": "E-0010-MET-X", "created_at": "2026-11-10T09:00:00Z"}')
    b.write_text('{"run_id": "0011", "id": "E-0011-MET-X", "created_at": "2026-11-10T09:05:00.5+00:00"}')
    assert normalised_digest(a, "0010") == normalised_digest(b, "0011")


def test_source_paths_are_relative_to_the_repo(tmp_path):
    from mrf.config import ROOT
    from mrf.kpis import _rel

    assert (
        _rel(ROOT / "tests" / "fixtures" / "drift" / "m1_answer_key.yaml")
        == "tests/fixtures/drift/m1_answer_key.yaml"
    )
    assert _rel(tmp_path / "x.json") == (tmp_path / "x.json").as_posix()


def test_defect_recall_reads_the_layouts_used_by_the_real_answer_keys():
    """M1 lists not_drift_seeds (measured by parity and fairness); M2/M3 list negative_controls and an author."""
    m1 = {
        "planted_by": "SL (team)",
        "seeds": [{"id": "M1-S1", "type": "DRIFT"}, {"id": "M1-S4", "type": "DRIFT"}],
        "not_drift_seeds": [{"id": "M1-T1", "type": "TRAP"}, {"id": "M1-F1", "type": "FAIR"}],
    }
    m2 = {
        "author": "SL (team)",
        "seeds": [{"id": "M2-S1", "type": "DRIFT"}, {"id": "M2-L1", "type": "LEAK"}],
        "negative_controls": [{"id": "M2-N1", "type": "NEG"}],
    }
    sheet = {
        "scored_by": "A. Scorer",
        "matches": {
            "M1-S1": {"found": True},
            "M2-L1": {"found": True, "by": "human"},
            "M1-T1": {"found": True},
            "M2-N1": {"found": True},
        },
        "findings_total": 4,
    }
    k = defect_recall([m1, m2], sheet, key="k", label="l")
    assert (k.numerator, k.denominator) == (1, 4)  # not_drift_seeds and negative controls are outside it
    assert k.details["measured_elsewhere"] == {"M1-T1": True, "M1-F1": None}
    assert k.details["negative_controls_flagged"] == ["M2-N1"] and k.details["unknown_in_sheet"] == []
    assert k.details["precision"] == 0.75 and k.details["planted_by"] == ["SL (team)"]


def test_parity_levels_reads_the_parity_module_layout():
    from mrf.kpis import parity_levels

    def lvl(run, level, passed=True):
        return {
            "run": run,
            "level": level,
            "metric": "m",
            "n_compared": 10,
            "n_mismatch": 0,
            "max_abs_diff": 0.0,
            "tolerance_abs": 0.0,
            "passed": passed,
        }

    doc = {
        "runs": {
            "B": {"levels": [lvl("B", x) for x in ("L0", "L1", "L2", "L3", "L4")]},
            "A": {"levels": [lvl("A", x) for x in ("L0", "L2", "L3", "L4")]},
        }
    }
    k = parity_levels(doc)
    assert k.status == "measured" and k.numerator == 4 and "Run A 4/4" in k.display


def test_replays_are_not_measurements_in_the_time_kpi(tmp_path):
    """Review A3-11: a replay reuses cached answers, so its machine time is not a measurement."""
    db = tmp_path / "f.db"
    rec = _records("rec", "m2", {"discover": 100}, {Gate.G1: 300}, db)
    rep = _records("rep", "m2", {"discover": 1}, {Gate.G1: 300}, db)
    runs = [
        RunData(
            run_id="rec",
            meta={"model_key": "m2", "mode": "record", "approvals": "interactive"},
            records=rec.records("rec"),
        ),
        RunData(
            run_id="rep",
            meta={"model_key": "m2", "mode": "replay", "approvals": "interactive"},
            records=rep.records("rep"),
        ),
    ]
    m2 = time_per_stage(runs).details["models"]["m2"]
    assert m2["n"] == 1 and m2["median_machine_s"] == 100.0 and m2["replay_runs"] == ["rep"]


def test_the_cost_headline_is_never_pooled_across_models():
    """Review A3-13: with verified prices, the USD headline pooled M1 and M2 again."""

    def c(run, usd):
        return LLMCost(
            run_id=run,
            agent="report",
            provider="gemini",
            model="gemini-3.5-flash",
            input_tokens=1,
            usd_list_price=usd,
        )

    k = llm_cost({"a": [c("a", 1.0)], "b": [c("b", 3.0)]}, model_of={"a": "m1", "b": "m2"})
    assert k.value is None and k.details["models"]["m1"]["median_usd"] == 1.0
    assert llm_cost({"a": [c("a", 1.0)]}, model_of={"a": "m1"}).value == 1.0


def test_factcheck_live_counts_recorded_runs_only():
    """Review A3-11: replays re-check the same drafts, so they would count each blocked draft again."""
    from mrf.evidence.factcheck import FactCheckLog, check_text
    from mrf.kpis import factcheck_live

    def log(run_id):
        lg = FactCheckLog(run_id, stage="document")
        lg.record(check_text("It has 12 inputs."), section="D4")
        return lg

    k = factcheck_live([log("rec"), log("rep")], mode_of={"rec": "record", "rep": "replay"})
    assert k.details["totals"]["drafts_blocked"] == 1 and "1 recorded run" in k.display


def test_only_real_run_folders_count(tmp_path):
    """Review A3-19 (I-84): leftover folders and the prune script's _cache_backups inflated "across N runs"."""
    from mrf.kpis import _run_dirs

    for name, files in (
        ("R1", ["run.json"]),
        ("R2", ["audit.jsonl"]),
        ("stray", ["factcheck.json"]),
        ("_cache_backups", ["run.json"]),
    ):
        (tmp_path / name).mkdir()
        for f in files:
            (tmp_path / name / f).write_text("{}")
    assert [p.name for p in _run_dirs(tmp_path)] == ["R1", "R2"]


def test_recall_splits_defects_found_by_rule_and_by_the_agent() -> None:
    """S11: from the scored runs, each matched drift or finding says who found it."""
    keys = [{"model_id": "m1", "seeds": [{"id": "S1"}, {"id": "S2"}, {"id": "S3"}]}]
    sheet = {
        "matches": {
            "S1": {"found": True, "by": "agent", "finding_ids": ["DRIFT-01"]},
            "S2": {"found": True, "by": "agent", "finding_ids": ["F-09"]},
            "S3": {"found": False},
        }
    }
    found_by = {"m1": {"DRIFT-01": "both", "F-09": "agent"}}
    k = defect_recall(keys, sheet, key="r", label="r", found_by=found_by)
    assert (k.details["found_by_rule"], k.details["found_by_agent_draft"]) == (1, 2)
