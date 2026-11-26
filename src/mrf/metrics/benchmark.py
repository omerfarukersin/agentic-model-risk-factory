"""Benchmark: BENCH-01 gradient-boosting challenger (spec 01 §5, feature rule BLUEPRINT C11).

C11: the challenger uses the champion's source columns only, and never SEX, MARRIAGE or EDUCATION, even if
the champion uses them. AGE stays if the champion uses it. The exclusion is explicit below and is enforced
twice: challenger_features() removes the forbidden columns and fit_challenger() refuses them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    SortedScores,
    as_binary,
    as_prob,
    auc,
    bootstrap_indices,
    bootstrap_info,
    coerce_split,
    make_result,
    need_both_classes,
    percentile_ci,
    resample_counts,
    same_length,
)
from mrf.schemas import MetricResult, Split

#: C11: never a challenger input, whatever the champion uses.
CHALLENGER_FORBIDDEN: frozenset[str] = frozenset({"SEX", "MARRIAGE", "EDUCATION"})

#: Fixed hyperparameters (spec 01 BENCH-01). random_state comes from the seed.
CHALLENGER_PARAMS: dict[str, Any] = {
    "learning_rate": 0.05,
    "max_iter": 200,
    "max_leaf_nodes": 15,
    "min_samples_leaf": 50,
    "l2_regularization": 1.0,
    "early_stopping": False,
}
CV_FOLDS = 5
#: One OpenMP thread: on tables this small the default pool is far slower (measured 6.5 s against 0.5 s per
#: fit on 18,000 rows), and pinning it removes one source of machine-to-machine variation.
CHALLENGER_THREADS = 1

_TOKEN = re.compile(r"[^A-Za-z0-9]+")


def _forbidden_set(extra_excluded: Iterable[str]) -> frozenset[str]:
    return CHALLENGER_FORBIDDEN | frozenset(str(x).upper() for x in extra_excluded)


def is_forbidden(column: str, extra_excluded: Iterable[str] = ()) -> bool:
    """True if any token of the column name (split on non-alphanumerics, case-insensitive) is forbidden,
    so 'SEX', 'sex', 'W_SEX' and 'EDUCATION_LEVEL' are all caught."""
    forbidden = _forbidden_set(extra_excluded)
    tokens = {t for t in _TOKEN.split(str(column).upper()) if t}
    return bool(tokens & forbidden)


def challenger_features(
    champion_source_columns: Sequence[str], extra_excluded: Iterable[str] = ()
) -> list[str]:
    """The champion's source columns minus the forbidden ones (C11), in the champion's order."""
    extra = list(extra_excluded)
    seen: set[str] = set()
    out = []
    for col in champion_source_columns:
        if col not in seen and not is_forbidden(col, extra):
            seen.add(col)
            out.append(col)
    return out


def assert_no_forbidden(features: Iterable[str], extra_excluded: Iterable[str] = ()) -> None:
    extra = list(extra_excluded)
    bad = [f for f in features if is_forbidden(f, extra)]
    if bad:
        raise ValueError(f"challenger features include protected or excluded columns (contract C11): {bad}")


def fit_challenger(
    X: pd.DataFrame,
    y: ArrayLike,
    features: Sequence[str],
    *,
    seed: int | None = None,
    extra_excluded: Iterable[str] = (),
) -> HistGradientBoostingClassifier:
    """Fit the fixed-hyperparameter challenger on `features` only. Refuses forbidden features."""
    assert_no_forbidden(features, extra_excluded)
    missing = [f for f in features if f not in X.columns]
    if missing:
        raise KeyError(f"challenger features missing from the data: {missing}")
    if not features:
        raise ValueError("the challenger needs at least one feature")
    model = HistGradientBoostingClassifier(**CHALLENGER_PARAMS, random_state=_rag.seed_or_default(seed))
    with threadpool_limits(limits=CHALLENGER_THREADS, user_api="openmp"):
        model.fit(X[list(features)], as_binary(y))
    return model


def predict_challenger(model: HistGradientBoostingClassifier, X: pd.DataFrame) -> np.ndarray:
    """P(default) from a fitted challenger, on the columns it was fitted with."""
    with threadpool_limits(limits=CHALLENGER_THREADS, user_api="openmp"):
        return model.predict_proba(X[list(model.feature_names_in_)])[:, 1]


def benchmark_challenger(
    X_dev: pd.DataFrame,
    y_dev: ArrayLike,
    X_eval: pd.DataFrame,
    y_eval: ArrayLike,
    champion_pd_eval: ArrayLike,
    *,
    champion_source_columns: Sequence[str],
    model_key: str,
    split: Split | str | None = Split.HOLDOUT,
    extra_excluded: Iterable[str] = (),
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """BENCH-01: delta AUC = challenger AUC - champion AUC on the evaluation rows, with a paired, outcome-
    stratified bootstrap CI. The challenger is cross-validated (5 folds) on development, then refitted on all
    development rows. Columns of X_dev outside the allowed feature list are ignored.
    """
    extra = list(extra_excluded)
    features = challenger_features(champion_source_columns, extra)
    excluded = [c for c in dict.fromkeys(champion_source_columns) if c not in features]
    yd = as_binary(y_dev, "y_dev")
    ye = as_binary(y_eval, "y_eval")
    pe = as_prob(champion_pd_eval, "champion_pd_eval")
    same_length(y_eval=ye, champion_pd_eval=pe)
    same_length(y_dev=yd, X_dev=np.empty(len(X_dev)))
    same_length(y_eval=ye, X_eval=np.empty(len(X_eval)))
    need_both_classes(yd, "y_dev")
    need_both_classes(ye, "y_eval")
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)

    Xd = X_dev.reset_index(drop=True)
    cv_auc = []
    folds = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=seed)
    for train, test in folds.split(Xd, yd):
        fold_model = fit_challenger(Xd.iloc[train], yd[train], features, seed=seed, extra_excluded=extra)
        cv_auc.append(auc(yd[test], predict_challenger(fold_model, Xd.iloc[test])))
    model = fit_challenger(Xd, yd, features, seed=seed, extra_excluded=extra)
    pc = predict_challenger(model, X_eval.reset_index(drop=True))

    auc_champ, auc_chal = auc(ye, pe), auc(ye, pc)
    delta = auc_chal - auc_champ
    s_chal, s_champ = SortedScores(ye, pc), SortedScores(ye, pe)
    boots = []
    for i in bootstrap_indices(ye, ye.size, n_boot, seed):
        w = resample_counts(i, ye.size)
        boots.append(s_chal.auc(w) - s_champ.auc(w))
    lo, hi = percentile_ci(boots, level)

    base = float(ye.mean())
    brier_chal = float(np.mean((pc - ye) ** 2))
    ref = "BENCH-01.delta_auc"
    return [
        make_result(
            metric_id="BENCH-01",
            name="Gradient-boosting challenger: AUC difference (challenger minus champion)",
            model_key=model_key,
            split=coerce_split(split),
            quantity="delta_auc",
            value=delta,
            ci=(lo, hi),
            rating=_rag.rate(delta, ref, lo, hi),
            threshold_ref=ref,
            details={
                "auc_champion": auc_champ,
                "auc_challenger": auc_chal,
                "gini_champion": 2 * auc_champ - 1,
                "gini_challenger": 2 * auc_chal - 1,
                "challenger_cv_auc_mean": float(np.mean(cv_auc)),
                "challenger_cv_auc_sd": float(np.std(cv_auc, ddof=1)),
                "cv_folds": CV_FOLDS,
                "challenger_brier": brier_chal,
                "challenger_bss": 1 - brier_chal / (base * (1 - base)),
                "features": features,
                "excluded_features": excluded,
                "forbidden_always": sorted(CHALLENGER_FORBIDDEN),
                "feature_rule": "champion's source columns only; never SEX, MARRIAGE or EDUCATION (contract C11)",
                "estimator": "sklearn.ensemble.HistGradientBoostingClassifier",
                "hyperparameters": {**CHALLENGER_PARAMS, "random_state": seed},
                "openmp_threads": CHALLENGER_THREADS,
                "n_dev": int(yd.size),
                "n_eval": int(ye.size),
                "bootstrap": bootstrap_info(
                    n_boot, seed, level, "outcome (paired: same rows for both models)"
                ),
            },
        )
    ]
