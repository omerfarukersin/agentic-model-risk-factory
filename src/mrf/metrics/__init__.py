"""Deterministic validation metric toolkit (BLUEPRINT §5 core set; spec 01 §5; spec 03 §3).

Code computes every number and every RAG rating; LLMs never do. Every public metric function is a pure
function of numpy/pandas inputs that returns a list of MetricResult objects. Ratings come from the approved
config/thresholds.yaml (contract C17), the only file this package reads.

Conventions: y = 1 means default; PD = P(y = 1); a higher score means lower risk; in fairness tests the
favourable outcome is approve and a qualified applicant is one with y = 0. Bootstrap CIs use B = 1,000 and
seed 42 unless a caller overrides them.
"""

from mrf.metrics.backtest import out_of_sample, out_of_time
from mrf.metrics.benchmark import (
    CHALLENGER_FORBIDDEN,
    CHALLENGER_PARAMS,
    assert_no_forbidden,
    benchmark_challenger,
    challenger_features,
    fit_challenger,
    predict_challenger,
)
from mrf.metrics.calibration import (
    brier_skill,
    calibration_in_the_large,
    hosmer_lemeshow,
    jeffreys_interval,
    jeffreys_pvalue,
    jeffreys_test,
    make_grades,
)
from mrf.metrics.data_quality import ColumnSpec, schema_and_codes
from mrf.metrics.discrimination import auc_gini, ks_statistic
from mrf.metrics.explain import coefficient_signs, expected_coefficient_sign, information_value
from mrf.metrics.fairness import (
    adverse_impact_ratio,
    age_bands,
    direct_use,
    disparate_impact_ratio,
    equal_opportunity_difference,
    within_group_calibration,
)
from mrf.metrics.rag import load_thresholds, rate, worst
from mrf.metrics.sensitivity import delinquency_monotonicity
from mrf.metrics.stability import csi, psi, psi_from_counts
from mrf.metrics.tradeoffs import approve_lowest_pd, pma_impact, refit_without_feature

#: Metric IDs this package can emit: the BLUEPRINT §5 core set plus the two unrated trade-off analyses.
CORE_METRIC_IDS: frozenset[str] = frozenset(
    {
        "DQ-01",
        "DISC-01",
        "DISC-03",
        "CAL-01",
        "CAL-02",
        "CAL-04",
        "CAL-05",
        "STAB-01",
        "STAB-02",
        "BT-01",
        "BT-02",
        "BENCH-01",
        "EXPL-01",
        "EXPL-02",
        "SENS-02",
        "FAIR-02",
        "FAIR-03",
        "FAIR-04",
        "FAIR-05",
        "FAIR-07",
        "FAIR-LDA",
        "PMA-IMPACT",
    }
)

__all__ = [
    "CHALLENGER_FORBIDDEN",
    "CHALLENGER_PARAMS",
    "CORE_METRIC_IDS",
    "ColumnSpec",
    "adverse_impact_ratio",
    "age_bands",
    "approve_lowest_pd",
    "assert_no_forbidden",
    "auc_gini",
    "benchmark_challenger",
    "brier_skill",
    "calibration_in_the_large",
    "challenger_features",
    "coefficient_signs",
    "csi",
    "delinquency_monotonicity",
    "direct_use",
    "disparate_impact_ratio",
    "equal_opportunity_difference",
    "expected_coefficient_sign",
    "fit_challenger",
    "hosmer_lemeshow",
    "information_value",
    "jeffreys_interval",
    "jeffreys_pvalue",
    "jeffreys_test",
    "ks_statistic",
    "load_thresholds",
    "make_grades",
    "out_of_sample",
    "out_of_time",
    "pma_impact",
    "predict_challenger",
    "psi",
    "psi_from_counts",
    "rate",
    "refit_without_feature",
    "schema_and_codes",
    "within_group_calibration",
    "worst",
]
