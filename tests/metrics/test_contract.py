"""Toolkit-wide contract checks: every result is a valid, serialisable MetricResult whose threshold_ref exists in
config/thresholds.yaml, and the package neither calls an LLM nor reads any file except thresholds.yaml."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import mrf.metrics as m
from mrf.metrics import rag
from mrf.schemas import RAG, SLUG_RE, MetricResult

from .conftest import make_portfolio

PACKAGE_DIR = Path(m.__file__).parent


@pytest.fixture(scope="module")
def every_result() -> list[MetricResult]:
    pf = make_portfolio(1500, seed=11)
    oot = make_portfolio(1500, seed=12)
    y, p, X = pf.y, pf.pd, pf.X
    approve = (p < np.quantile(p, 0.8)).astype(int)
    groups = np.repeat(["A", "B", "C"], [700, 700, 100])
    kw = {"model_key": "t", "n_boot": 30}
    out: list[MetricResult] = []
    out += m.schema_and_codes(
        pd.DataFrame({"g": groups}), {"g": {"kind": "category", "codes": ["A", "B"]}}, model_key="t"
    )
    out += m.auc_gini(y, p, split="dev", **kw)
    out += m.ks_statistic(y, p, split="dev", **kw)
    out += m.hosmer_lemeshow(y, p, model_key="t", split="dev")
    out += m.brier_skill(y, p, model_key="t", split="dev", challenger_bss=0.5)
    out += m.jeffreys_test(y, p, model_key="t", split="dev")
    out += m.calibration_in_the_large(y, p, split="dev", **kw)
    out += m.psi(p, oot.pd, split="oot", **kw)
    out += m.csi(X, oot.X, split="oot", **kw)
    out += m.out_of_sample(y, p, oot.y, oot.pd, **kw)
    out += m.out_of_time(y, p, oot.y, oot.pd, synthetic=True, **kw)
    out += m.benchmark_challenger(
        X, y, oot.X, oot.y, oot.pd, champion_source_columns=["x1", "x2", "SEX"], **kw
    )
    out += m.information_value(X, y, model_key="t")
    out += m.coefficient_signs(
        {"const": -1, "x1": -0.5},
        model_key="t",
        woe_tables={"x1": [1, 0]},
        expected_monotone={"x1": "decreasing"},
    )
    out += m.delinquency_monotonicity(
        lambda d: np.full(len(d), 0.2), X, columns=["x1"], model_key="t", split="dev"
    )
    out += m.equal_opportunity_difference(y, approve, groups, split="dev", attribute="G", **kw)
    out += m.disparate_impact_ratio(y, approve, groups, split="dev", attribute="G", **kw)
    out += m.adverse_impact_ratio(y, approve, groups, split="dev", attribute="G", **kw)
    out += m.within_group_calibration(y, p, groups, split="dev", attribute="G", **kw)
    out += m.direct_use(["x1", "W_AGE"], {"SEX": "sex", "AGE": "age"}, model_key="t")
    out += m.refit_without_feature(X, y, oot.X, oot.y, groups, feature="x2", attribute="G", **kw)
    out += m.pma_impact(p, overlay=1.15, decide=lambda q: (q < 0.3).astype(int), model_key="t", split="dev")
    return out


def test_every_core_metric_is_produced(every_result):
    assert {r.metric_id for r in every_result} == m.CORE_METRIC_IDS


def test_results_are_valid_serialisable_and_traceable(every_result):
    metrics = rag.load_thresholds()["metrics"]
    for r in every_result:
        assert isinstance(r, MetricResult)
        if r.threshold_ref is not None:
            assert r.threshold_ref in metrics, r.threshold_ref
        if r.rag in (RAG.GREEN, RAG.AMBER, RAG.RED):
            assert r.threshold_ref is not None, f"{r.metric_id} {r.name}: a rating needs its threshold"
        dumped = json.loads(r.model_dump_json())  # numpy types must not leak into details
        assert dumped["model_key"] == "t"
        assert SLUG_RE.match(r.details["result_key"]), r.details["result_key"]
        assert r.details["quantity"]


def test_result_keys_are_unique(every_result):
    keys = [r.details["result_key"] for r in every_result]
    assert len(keys) == len(set(keys))


def test_metric_package_calls_no_llm_and_reads_only_thresholds():
    banned_imports = re.compile(
        r"^\s*(?:import|from)\s+(google|genai|openai|langgraph|langchain|mlflow|mrf\.llm)\b", re.M
    )
    file_io = re.compile(
        r"\b(open|read_csv|read_parquet|read_text|read_bytes|to_csv|to_parquet|write_text)\s*\("
    )
    for path in PACKAGE_DIR.glob("*.py"):
        text = path.read_text()
        assert not banned_imports.search(text), f"{path.name} imports an LLM or pipeline library"
        assert not file_io.search(text), f"{path.name} does file I/O"
    loads = re.findall(r"load_yaml\(([^)]*)\)", (PACKAGE_DIR / "rag.py").read_text())
    assert loads == ["THRESHOLDS_FILE"]
    assert rag.THRESHOLDS_FILE == "thresholds.yaml"
    assert sum("load_yaml(" in p.read_text() for p in PACKAGE_DIR.glob("*.py")) == 1
