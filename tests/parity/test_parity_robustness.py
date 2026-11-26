"""S2: the held-out split (seed 7) and the edge cases, against the legacy R (M2) and SAS or its R emulation (M1)."""

from __future__ import annotations

import hashlib
import shutil

import pandas as pd
import pytest
import yaml

from mrf.config import ROOT
from mrf.parity import robustness, runs
from mrf.report.render import edge_case_table
from mrf.schemas import Gate, GateDecision, GateDecisionKind, Role

pytestmark = pytest.mark.skipif(shutil.which("Rscript") is None, reason="R is not installed")

DATA = ROOT / "data" / "prepared"
G3 = GateDecision(gate=Gate.G3, role=Role.MD, decision=GateDecisionKind.APPROVE, reviewer="Test Developer")


@pytest.fixture(scope="module")
def m2() -> runs.ParityInputs:
    return runs.load_inputs(
        ROOT / "legacy_models" / "m2_german_r", data_path=DATA / "m2_south_german_prepared.csv"
    )


@pytest.fixture(scope="module")
def m1() -> runs.ParityInputs:
    return runs.load_inputs(
        ROOT / "legacy_models" / "m1_cc_pd_sas", data_path=DATA / "m1_taiwan_prepared.csv"
    )


@pytest.fixture(scope="module")
def m1_edges(m1: runs.ParityInputs) -> dict:
    return robustness.edge_cases(m1, G3)


def test_both_checks_need_the_g3_approval(m2: runs.ParityInputs) -> None:
    with pytest.raises(runs.FixNotApproved):
        robustness.held_out(m2, None)  # type: ignore[arg-type]
    with pytest.raises(runs.FixNotApproved):
        robustness.edge_cases(m2, None)  # type: ignore[arg-type]


def test_m2_passes_on_a_split_it_never_saw(m2: runs.ParityInputs) -> None:
    h = robustness.held_out(m2, G3)
    assert h["status"] == "PASS" and h["seed"] == 7 and h["engine"] == "legacy R code (Rscript)"
    assert h["n_dev"] == 700 and h["n_dev_moved"] > 0  # same counts, different rows
    assert [lv["level"] for lv in h["levels"]] == ["L0", "L1", "L2", "L3", "L4"]


def test_m2_edge_cases_cover_breaks_codes_unseen_and_missing(m2: runs.ParityInputs) -> None:
    e = robustness.edge_cases(m2, G3)
    assert e["status"] == "PASS" and e["n_match"] == e["n_cases"] and e["skipped"] == []
    kinds = {c["case"].split(" ")[0] for c in e["cases"]}
    assert kinds == {"on", "listed", "unseen", "missing"}
    on_break = [
        c for c in e["cases"] if c["transformation"] == "dur_b = cut(laufzeit)" and c["case"] == "on break 24"
    ]
    assert on_break and on_break[0]["row"] == "synthetic"
    missing = {c["transformation"]: c for c in e["cases"] if c["case"].startswith("missing")}
    assert pd.isna(missing["dur_b = cut(laufzeit)"]["port_end"]["p"])  # NA flows through cut() to the score
    purpose = missing[
        "purp_b = factor(verw)"
    ]  # only %in% tests: NA %in% ... is FALSE, so it falls to "other"
    assert (
        purpose["legacy"]
        == purpose["port"]
        == next(w for lv, w in m2.baseline.r_bins["purp_b"] if lv == "other")
    )


def test_m1_held_out_passes_against_the_emulation(m1: runs.ParityInputs) -> None:
    h = robustness.held_out(m1, G3)
    assert h["status"] == "PASS" and h["engine"] == "R emulation of the SAS program (D-022)"


def test_m1_missing_cases_are_not_verified_rather_than_passed(m1_edges: dict) -> None:
    """The port follows SAS (missing is smallest, MAX skips it); the R emulation does not, so only those differ.
    They are counted apart as not verified against SAS, and every other case must match."""
    unverified = [c for c in m1_edges["cases"] if not c["verified"]]
    assert unverified and all(
        c["input"] is None and c["cause"] == robustness.NOT_VERIFIED for c in unverified
    )
    assert m1_edges["n_not_verified"] == len(unverified) and not any(c["match"] for c in unverified)
    assert m1_edges["status"] == "PASS" and m1_edges["n_match"] == m1_edges["n_cases"]


def test_committed_sas_output_replaces_the_emulation(m1: runs.ParityInputs, tmp_path, monkeypatch) -> None:
    """A SAS run of exactly this input is the legacy side; here faked from the port's own output."""
    full, cases, _ = robustness.edge_input(m1)
    sha = hashlib.sha256(robustness.edge_input_bytes(full)).hexdigest()
    port, _ = robustness._run_port(m1, full)
    ids = {c["id"] for c in cases}
    port[port["ID"].isin(ids)].to_csv(tmp_path / "scored_edge.csv", index=False)
    (tmp_path / "RUNINFO.yaml").write_text(
        yaml.safe_dump({"engine": "SAS 9.4 (test)", "input": {"sha256": sha}})
    )
    monkeypatch.setattr(robustness, "sas_edge_evidence", lambda key: tmp_path)
    e = robustness.edge_cases(m1, G3)
    assert e["engine"] == "SAS 9.4 (test)" and e["status"] == "PASS" and e["n_not_verified"] == 0
    (tmp_path / "RUNINFO.yaml").write_text(yaml.safe_dump({"engine": "SAS", "input": {"sha256": "other"}}))
    assert robustness.edge_cases(m1, G3)["engine"].startswith("R emulation")  # a different input is not used


def test_parity_json_and_the_report_carry_both_checks(m2: runs.ParityInputs, m1_edges: dict) -> None:
    checks = {"held_out": {"status": "PASS", "seed": 7, "engine": "x", "levels": []}, "edge_cases": m1_edges}
    pj = runs.build_parity_json(m2, [runs.run_b(m2)], checks=checks)
    slugs = {e["slug"]: e for e in pj["evidence"]}
    assert slugs["HELDOUT-STATUS"]["value"] == "PASS" and slugs["EDGE-STATUS"]["value"] == "PASS"
    n = m1_edges["n_not_verified"]
    assert (
        slugs["EDGE-MATCH"]["display"]
        == f"{m1_edges['n_match']} of {m1_edges['n_cases']} · {n} not verified against SAS"
    )
    table = edge_case_table(m1_edges["cases"])
    assert "`W_AGE = bins of AGE`" in table and "missing AGE" in table
