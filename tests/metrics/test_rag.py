"""RAG ratings against config/thresholds.yaml: band grammar, exact boundaries, CI rules, file validation."""

from __future__ import annotations

import copy
import math

import pytest

from mrf.config import SEED, load_yaml
from mrf.metrics import rag
from mrf.schemas import RAG

G, A, R, NA = RAG.GREEN, RAG.AMBER, RAG.RED, RAG.NA


def test_thresholds_file_is_valid_labelled_and_sourced():
    data = rag.load_thresholds()
    assert data["metrics"], "no thresholds"
    for key, spec in data["metrics"].items():
        assert spec["label"] in {"R", "S", "J"}, key
        assert spec["source"], key
    for key, spec in data["conventions"].items():
        assert spec["label"] in {"R", "S", "J"}, key
    assert data["conventions"]["seed"]["value"] == SEED == 42
    assert data["conventions"]["bootstrap"]["n_resamples"] == 1000
    fairness = data["conventions"]["fairness"]
    assert (fairness["min_group_n"], fairness["min_group_events"]) == (100, 20)


def test_parse_band_grammar():
    b = rag.parse_band(">= 0.5")
    assert b.contains(0.5) and not b.contains(0.4999)
    b = rag.parse_band("< 0.1")
    assert b.contains(0.0999) and not b.contains(0.1)
    b = rag.parse_band("<= 0.05")
    assert b.contains(0.05) and not b.contains(0.0501)
    b = rag.parse_band("> 0")
    assert b.contains(1e-12) and not b.contains(0.0)
    b = rag.parse_band("[0.9, 1.1]")
    assert b.contains(0.9) and b.contains(1.1) and not b.contains(1.1000001) and not b.contains(0.8999)
    b = rag.parse_band("(0.8, 1.25)")
    assert not b.contains(0.8) and not b.contains(1.25) and b.contains(1.0)
    assert rag.parse_band("[0, inf)").contains(1e300)
    assert rag.parse_band("otherwise").contains(-1e9)
    for bad in ("about 0.5", "=> 0.5", "[1.1, 0.9]", ""):
        with pytest.raises(ValueError):
            rag.parse_band(bad)


@pytest.mark.parametrize(
    "ref,value,expected",
    [
        ("DISC-01.gini.behavioural", 0.50, G),
        ("DISC-01.gini.behavioural", 0.4999, A),
        ("DISC-01.gini.behavioural", 0.40, A),
        ("DISC-01.gini.behavioural", 0.3999, R),
        ("DISC-01.gini.application", 0.40, G),
        ("DISC-01.gini.application", 0.30, A),
        ("DISC-01.gini.application", 0.2999, R),
        ("DISC-03.ks", 0.30, G),
        ("DISC-03.ks", 0.2999, A),
        ("DISC-03.ks", 0.20, A),
        ("DISC-03.ks", 0.1999, R),
        ("CAL-02.bss", 0.0001, G),
        ("CAL-02.bss", 0.0, R),
        ("CAL-02.bss", -0.2, R),
        ("CAL-02.bss_gap_vs_challenger", 0.02, G),
        ("CAL-02.bss_gap_vs_challenger", 0.0201, A),
        ("CAL-04.jeffreys_pvalue", 0.05, G),
        ("CAL-04.jeffreys_pvalue", 0.0499, A),
        ("CAL-04.jeffreys_pvalue", 0.01, A),
        ("CAL-04.jeffreys_pvalue", 0.0099, R),
        ("CAL-05.ae_ratio", 0.90, G),
        ("CAL-05.ae_ratio", 1.10, G),
        ("CAL-05.ae_ratio", 1.1001, A),
        ("CAL-05.ae_ratio", 0.80, A),
        ("CAL-05.ae_ratio", 1.20, A),
        ("CAL-05.ae_ratio", 1.2001, R),
        ("CAL-05.ae_ratio", 0.7999, R),
        ("CAL-05.slope", 1.0, G),
        ("CAL-05.slope", 0.3, A),
        ("CAL-05.slope", 2.5, A),
        ("STAB-01.psi", 0.0999, G),
        ("STAB-01.psi", 0.10, A),
        ("STAB-01.psi", 0.2499, A),
        ("STAB-01.psi", 0.25, R),
        ("STAB-02.csi", 0.25, R),
        ("BT-01.relative_gini_drop", -0.30, G),
        ("BT-01.relative_gini_drop", 0.0499, G),
        ("BT-01.relative_gini_drop", 0.05, A),
        ("BT-01.relative_gini_drop", 0.10, A),
        ("BT-01.relative_gini_drop", 0.1001, R),
        ("BT-02.relative_gini_drop", 0.1001, R),
        ("BENCH-01.delta_auc", 0.0199, G),
        ("BENCH-01.delta_auc", 0.02, A),
        ("BENCH-01.delta_auc", 0.05, A),
        ("EXPL-01.iv", 0.0199, A),
        ("EXPL-01.iv", 0.02, G),
        ("EXPL-01.iv", 0.50, G),
        ("EXPL-01.iv", 0.5001, A),
        ("FAIR-02.eod", 0.05, G),
        ("FAIR-02.eod", 0.0501, A),
        ("FAIR-02.eod", 0.10, A),
        ("FAIR-03.dir", 0.90, G),
        ("FAIR-03.dir", 0.8999, A),
        ("FAIR-03.dir", 0.80, A),
        ("FAIR-04.air", 0.80, A),
        ("FAIR-05.oe_ratio", 1.10, G),
        ("FAIR-05.oe_ratio", 1.25, A),
        ("FAIR-05.oe_ratio", 0.80, A),
        ("FAIR-05.auc_gap", 0.03, G),
        ("FAIR-05.auc_gap", 0.05, A),
        ("FAIR-05.auc_gap", -0.20, G),
    ],
)
def test_rag_boundaries(ref, value, expected):
    assert rag.rate(value, ref).rag == expected


def test_fairness_red_needs_the_whole_ci_beyond_the_threshold():
    # disparate impact ratio below the 0.80 red line
    assert rag.rate(0.75, "FAIR-03.dir", 0.70, 0.79).rag == R
    inconclusive = rag.rate(0.75, "FAIR-03.dir", 0.70, 0.85)
    assert inconclusive.rag == A and inconclusive.inconclusive
    assert rag.rate(0.75, "FAIR-03.dir", 0.70, 0.80).rag == A  # 0.80 itself is amber, so the CI reaches it
    assert rag.rate(0.75, "FAIR-03.dir").rag == A  # no CI: never Red
    assert rag.rate(0.75, "FAIR-04.air", 0.6, 0.7999).rag == R
    # equal opportunity difference above 0.10
    assert rag.rate(0.12, "FAIR-02.eod", 0.1001, 0.15).rag == R
    assert rag.rate(0.12, "FAIR-02.eod", 0.10, 0.15).rag == A
    # two-sided O/E band: the CI must sit wholly above 1.25 or wholly below 0.80
    assert rag.rate(1.40, "FAIR-05.oe_ratio", 1.30, 1.50).rag == R
    assert rag.rate(1.40, "FAIR-05.oe_ratio", 1.25, 1.50).rag == A
    assert rag.rate(0.70, "FAIR-05.oe_ratio", 0.60, 0.79).rag == R
    assert rag.rate(0.70, "FAIR-05.oe_ratio", 0.60, 0.85).rag == A
    assert rag.rate(0.70, "FAIR-05.oe_ratio", 0.10, 3.00).rag == A
    # the rule never touches Green or Amber point estimates
    assert rag.rate(0.95, "FAIR-03.dir", 0.10, 0.99).rag == G


def test_benchmark_red_needs_a_ci_excluding_zero():
    assert rag.rate(0.06, "BENCH-01.delta_auc", 0.01, 0.10).rag == R
    weak = rag.rate(0.06, "BENCH-01.delta_auc", -0.01, 0.10)
    assert weak.rag == A and weak.inconclusive
    assert rag.rate(0.06, "BENCH-01.delta_auc").rag == A


def test_not_rated_cases():
    assert rag.rate(0.0001, "CAL-01.hl_pvalue").rag == NA  # information only, despite p < 0.01
    assert rag.rate(0.9, "DISC-01.gini.fraud").rag == NA
    assert rag.rate(None, "DISC-03.ks").rag == NA
    assert rag.rate(math.nan, "DISC-03.ks").rag == NA
    with pytest.raises(KeyError):
        rag.threshold("NOT-A-METRIC")
    with pytest.raises(ValueError):
        rag.rate(1.0, "FAIR-07.direct_use")  # rule-based: applied in code, not by bands


def test_worst():
    assert rag.worst([G, A, NA]) == A
    assert rag.worst([G, R, A]) == R
    assert rag.worst([NA, NA]) == NA
    assert rag.worst([]) == NA


def _mutated(path: list[str], value):
    data = copy.deepcopy(load_yaml("thresholds.yaml"))
    node = data
    for key in path[:-1]:
        node = node[key]
    if value is None:
        node.pop(path[-1])
    else:
        node[path[-1]] = value
    return data


@pytest.mark.parametrize(
    "path,value",
    [
        (["metrics", "DISC-03.ks", "label"], "X"),
        (["metrics", "DISC-03.ks", "source"], None),
        (["metrics", "DISC-03.ks", "amber"], ">= 0.35"),  # amber no longer contains green
        (["metrics", "DISC-03.ks", "green"], "about 0.3"),
        (["metrics", "FAIR-03.dir", "red_needs_ci"], "sometimes"),
        (["conventions", "seed", "value"], 7),
    ],
)
def test_validation_rejects_malformed_threshold_files(path, value):
    with pytest.raises(ValueError):
        rag.validate_thresholds(_mutated(path, value))


def test_validation_accepts_the_approved_file():
    rag.validate_thresholds(load_yaml("thresholds.yaml"))
