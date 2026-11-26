"""The R path (S1, D-071): the R porter, M2's planted cut() trap, the R1-R4 detectors and the legacy rerun."""

from __future__ import annotations

import difflib
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mrf.config import ROOT
from mrf.parity import runs
from mrf.parity.detectors import detect_r1, detect_r2, detect_r3, detect_r4, diagnose
from mrf.parity.engine import build_comparison, evaluate, load_tolerances
from mrf.parity.porter import PortError, PortVariant
from mrf.parity.r_porter import R_RUNTIME, RCut, parse_r_program, port_r_program
from mrf.schemas import Gate, GateDecision, GateDecisionKind, ParityLevel, ParityRun, Role
from mrf.tools.sandbox import check_source

M2 = ROOT / "legacy_models" / "m2_german_r"
DATA = ROOT / "data" / "prepared" / "m2_south_german_prepared.csv"
TOL = load_tolerances()
G3 = GateDecision(gate=Gate.G3, role=Role.MD, decision=GateDecisionKind.APPROVE, reviewer="Test Developer")


def _runtime() -> dict:
    ns: dict = {"np": np, "math": math, "json": json, "Path": Path}
    exec(R_RUNTIME, ns)  # noqa: S102 - the helpers embedded in every generated module
    return ns


@pytest.fixture(scope="module")
def inputs() -> runs.ParityInputs:
    return runs.load_inputs(M2, data_path=DATA)


@pytest.fixture(scope="module")
def first_pass(inputs: runs.ParityInputs) -> runs.RunOutcome:
    return runs.run_b(inputs)


# ---- porter ------------------------------------------------------------------------------------


def test_m2_parses_into_cuts_factors_and_the_glm(inputs: runs.ParityInputs) -> None:
    p = inputs.program
    assert [(c.target, c.source) for c in p.cuts] == [
        ("dur_b", "laufzeit"),
        ("amt_b", "hoehe"),
        ("age_b", "alter"),
    ]
    assert len(p.factors) == 7 and p.response == "bad" and len(p.covariates) == 10
    assert p.cutoff == 450.0 and p.model_terms[0] == "(Intercept)"


def test_both_variants_pass_the_sandbox_gate_and_differ_only_in_cut(inputs: runs.ParityInputs) -> None:
    lit, cor = (port_r_program(inputs.program, v) for v in PortVariant)
    assert check_source(lit.source) == [] and check_source(cor.source) == []
    added = [x[1:] for x in difflib.ndiff(lit.source.splitlines(), cor.source.splitlines()) if x[:2] == "+ "]
    assert all("right=True" in x or "R1 fix" in x or "Variant" in x or "VARIANT" in x for x in added)
    assert lit.source.count(", right=False)") == 3 and cor.source.count(", right=True)") == 3


@pytest.mark.parametrize(
    "line",
    [
        "x <- sapply(app$hoehe, sqrt)",
        "app$y <- cut(app$hoehe, c(0, 1, 2), right = FALSE)",
        "app$y <- merge(app, other)",
    ],
)
def test_an_unsupported_statement_escalates(line: str) -> None:
    src = 'app <- read.csv("x.csv")\n' + line + "\n"
    with pytest.raises(PortError):
        parse_r_program(src, main_name="t.R")


def test_a_program_without_a_glm_escalates() -> None:
    with pytest.raises(PortError, match="glm"):
        parse_r_program('app <- read.csv("x.csv")\nPDO <- 50\n', main_name="t.R")


# ---- runtime semantics (R defaults kept in both variants) ---------------------------------------


def test_cut_codes_follow_right_and_give_na_outside_the_breaks() -> None:
    rt = _runtime()
    x = np.array([9.0, 10.0, np.nan, 0.0, 20.0])
    right = rt["_interval_code"](x, [0.0, 9.0, 20.0], True)
    left = rt["_interval_code"](x, [0.0, 9.0, 20.0], False)
    assert right[0] == 0 and left[0] == 1  # the break value: lower bin (a, b] vs upper bin [a, b)
    assert np.isnan(right[2]) and np.isnan(right[3])  # NA in, and 0 is outside (0, 9] without include.lowest
    assert right[4] == 1 and np.isnan(left[4])  # 20 is in (9, 20] but outside [9, 20)


def test_ifelse_labels_keep_r_na_rules() -> None:
    rt = _runtime()
    x = np.array([0.0, 2.0, np.nan, 7.0])
    lab = rt["_labels"](x, [("in", [0.0, 1.0], "0-1"), ("eq", [2.0], "2")], "3-4")
    assert list(lab) == ["0-1", "2", None, "3-4"]  # NA %in% is FALSE, then NA == 2 is NA
    assert list(rt["_labels"](np.array([np.nan]), [("in", [0.0], "a")], "b")) == ["b"]  # %in% alone: FALSE


def test_woe_drops_na_and_smooths_each_cell() -> None:
    rt = _runtime()
    codes, y = np.array([0.0, 0.0, 1.0, np.nan]), np.array([1.0, 0.0, 0.0, 1.0])
    w = rt["_woe"](codes, y, 2, 0.5, 1.0)
    assert w[0] == pytest.approx(math.log((1.5 / 1) / (1.5 / 2))) and w[1] == pytest.approx(
        math.log(0.5 / 0.75)
    )


# ---- M2: the planted trap, the fix, Run A --------------------------------------------------------


def test_the_literal_port_fails_and_r1_explains_every_level(first_pass: runs.RunOutcome) -> None:
    assert first_pass.status == "FAIL"
    d = first_pass.diagnosis
    assert d is not None and not d.escalate and d.primary.gotcha_id == "R1"
    assert d.primary.confidence == 0.95
    sig = d.primary.signature
    assert set(sig["variables"]) == {"laufzeit", "alter"} and sig["variables"]["laufzeit"]["breaks_hit"] == [
        9.0,
        15.0,
        24.0,
        36.0,
    ]
    assert first_pass.decisions_reversed.n_reversed > 0


def test_the_fix_needs_g3_and_then_passes_every_level(inputs: runs.ParityInputs) -> None:
    with pytest.raises(runs.FixNotApproved):
        runs.run_b(inputs, variant="corrected", iteration=2)
    with pytest.raises(runs.FixNotApproved):
        runs.run_a(inputs, variant="corrected")
    b2 = runs.run_b(inputs, variant="corrected", iteration=2, approval=G3)
    a = runs.run_a(inputs, variant="corrected", approval=G3)
    assert b2.status == "PASS" and a.status == "PASS"
    l0 = b2.level(ParityLevel.L0)
    assert l0 is not None and l0.max_abs_diff == 0.0  # WoE bit-identical to R's


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="R is not installed")
def test_the_legacy_r_rerun_reproduces_the_frozen_baseline(inputs: runs.ParityInputs) -> None:
    r = runs.rerun_legacy(inputs)
    assert r is not None and r["status"] == "REPRODUCED"
    assert r["woe_identical"] and r["scores_identical"] and r["decisions_identical"]


def test_parity_json_records_the_rerun_as_evidence(inputs: runs.ParityInputs, first_pass) -> None:
    rerun = {"status": "REPRODUCED", "max_abs_p_diff": 8.9e-16}
    pj = runs.build_parity_json(inputs, [first_pass], legacy_rerun=rerun)
    assert pj["legacy_rerun"] == rerun and pj["legacy_program"]["language"] == "r"
    ev = next(e for e in pj["evidence"] if e["slug"] == "LEGACY-RERUN")
    assert ev["value"] == "REPRODUCED" and "8.9e-16" in ev["display"]


# ---- detectors on synthetic cases ---------------------------------------------------------------


def _frames(legacy: dict, rebuilt: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.DataFrame(legacy), pd.DataFrame(rebuilt)


def test_r1_ignores_moves_that_are_not_on_a_break() -> None:
    leg, reb = _frames(
        {"ID": [1, 2], "W_B": [0.1, 0.2], "PD": [0.1, 0.2]},
        {"ID": [1, 2], "W_B": [0.2, 0.2], "B": [1.0, 1.0], "X": [3.0, 12.0], "PD": [0.1, 0.2]},
    )
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    cut = RCut("b", "x", (-math.inf, 10.0, math.inf), 1)
    assert detect_r1(cmp, cuts=[cut], legacy_bins={"b": [("(-Inf,10]", 0.1), ("(10, Inf]", 0.2)]}) is None


def test_r2_names_the_alphabetical_reference_level() -> None:
    leg, _ = _frames({"ID": [1, 2], "PD": [0.2, 0.3]}, {})
    cmp = build_comparison(leg, leg.copy(), run=ParityRun.B)
    cmp.legacy_coefficients = {"(Intercept)": -1.0, "purpused": 0.4, "purpradio": 0.2}  # reference: car
    cmp.rebuilt_coefficients = {"(Intercept)": -0.6, "purpcar": -0.4, "purpradio": -0.2}  # reference: used
    results = evaluate(cmp, TOL, levels=[ParityLevel.L1, ParityLevel.L2])
    m = detect_r2(cmp, results, factors=["purp"])
    assert m is not None and m.confidence == 0.95
    assert m.signature["factors"]["PURP"] == {
        "legacy_reference": "CAR",
        "rebuilt_reference": "USED",
        "n_levels": 3,
    }
    assert not diagnose(cmp, results, factors=["purp"], language="r").escalate


def test_r3_identifies_type_7_against_another_definition() -> None:
    rng = np.random.default_rng(42)
    x = rng.normal(50, 10, 200)
    probs = [0.25, 0.5, 0.75]
    lb, rb = np.quantile(x, probs, method="linear"), np.quantile(x, probs, method="higher")
    legacy_bin = np.digitize(x, lb, right=True).astype(float)
    rebuilt_bin = np.digitize(x, rb, right=True).astype(float)
    assert (legacy_bin != rebuilt_bin).any()
    leg, reb = _frames({"ID": range(200), "B": legacy_bin}, {"ID": range(200), "B": rebuilt_bin, "X": x})
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    q = {
        "target": "B",
        "source": "X",
        "probs": probs,
        "legacy_breaks": lb,
        "rebuilt_breaks": rb,
        "fit_values": x,
    }
    m = detect_r3(cmp, quantile_cuts=[q])
    assert m is not None and m.confidence == 0.95
    assert m.signature["variables"]["X"]["legacy_definition"] == "type 7 (linear)"


def test_r4_matches_rows_left_unscored_by_r() -> None:
    raw = pd.DataFrame({"ID": [1, 2, 3], "x": [1.0, np.nan, 3.0]})
    leg, reb = _frames(
        {"ID": [1, 2, 3], "W_X": [0.1, np.nan, 0.3], "PD": [0.1, np.nan, 0.3]},
        {
            "ID": [1, 2, 3],
            "W_X": [0.1, 0.3, 0.3],
            "PD": [0.1, 0.3, 0.3],
        },  # np.digitize put NaN in the last bin
    )
    cmp = build_comparison(leg, reb, run=ParityRun.B)
    m = detect_r4(cmp, inputs=raw, na_columns=["x"])
    assert m is not None and m.confidence == 0.95 and m.signature["n_rows_mismatch"] == 1
    reb.loc[0, "PD"] = 0.5  # a mismatch on a complete row: not an NA problem
    assert detect_r4(build_comparison(leg, reb, run=ParityRun.B), inputs=raw, na_columns=["x"]) is None


def test_port_runs_are_memoised_and_a_changed_input_misses(tmp_path, monkeypatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(runs, "_MEMO", {})
    monkeypatch.setattr(runs, "_execute_port", lambda source, data, **kw: calls.append(1) or {"rows": 1})
    data = tmp_path / "input.csv"
    data.write_text("x\n1\n")
    first = runs.execute_port("source", data)
    first["rows"] = 99  # callers get their own copy
    assert runs.execute_port("source", data) == {"rows": 1} and len(calls) == 1
    data.write_text("x\n2\n")
    runs.execute_port("source", data)
    runs.execute_port("other source", data)
    assert len(calls) == 3
