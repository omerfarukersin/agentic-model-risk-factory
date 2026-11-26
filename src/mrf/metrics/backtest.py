"""Back-testing: BT-01 out-of-sample and BT-02 out-of-time (spec 01 §5).

BT-01 compares development with the holdout: the relative Gini drop is the overfit measure.
BT-02 repeats the discrimination and calibration tests on the sample labelled `oot` and rates them "as
DISC/CAL". It works on any OOT sample; the caller says whether it is synthetic. M1's OOT is a synthetic
covariate shift (contract C9), so its results carry that label everywhere they appear.
"""

from __future__ import annotations

import numpy as np

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    SortedScores,
    as_binary,
    as_prob,
    auc,
    bootstrap_indices,
    bootstrap_info,
    ks,
    make_result,
    need_both_classes,
    percentile_ci,
    resample_counts,
    same_length,
)
from mrf.metrics.discrimination import Portfolio
from mrf.schemas import MetricResult, Split

SYNTHETIC_OOT_LABEL = "synthetic covariate shift (not genuine out-of-time data)"


def _pair(y_true: ArrayLike, pd_: ArrayLike, name: str) -> tuple[np.ndarray, np.ndarray]:
    y = as_binary(y_true, f"y_{name}")
    p = as_prob(pd_, f"pd_{name}")
    same_length(**{f"y_{name}": y, f"pd_{name}": p})
    need_both_classes(y, f"y_{name}")
    return y, p


def _relative_drop(
    y_dev: np.ndarray,
    p_dev: np.ndarray,
    y_tgt: np.ndarray,
    p_tgt: np.ndarray,
    n_boot: int,
    seed: int,
    level: float,
) -> tuple[float, float, float, float | None, float | None]:
    """(relative Gini drop, Gini dev, Gini target, CI low, CI high); dev and target resampled independently."""
    g_dev = 2 * auc(y_dev, p_dev) - 1
    g_tgt = 2 * auc(y_tgt, p_tgt) - 1
    drop = (g_dev - g_tgt) / g_dev if g_dev != 0 else float("nan")
    boots = []
    s_dev, s_tgt = SortedScores(y_dev, p_dev), SortedScores(y_tgt, p_tgt)
    dev_idx = bootstrap_indices(y_dev, y_dev.size, n_boot, seed)
    tgt_idx = bootstrap_indices(y_tgt, y_tgt.size, n_boot, seed + 1)
    for i_dev, i_tgt in zip(dev_idx, tgt_idx, strict=True):
        gd = 2 * s_dev.auc(resample_counts(i_dev, y_dev.size)) - 1
        gt = 2 * s_tgt.auc(resample_counts(i_tgt, y_tgt.size)) - 1
        boots.append((gd - gt) / gd if gd != 0 else float("nan"))
    lo, hi = percentile_ci(boots, level)
    return drop, g_dev, g_tgt, lo, hi


def out_of_sample(
    y_dev: ArrayLike,
    pd_dev: ArrayLike,
    y_holdout: ArrayLike,
    pd_holdout: ArrayLike,
    *,
    model_key: str,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """BT-01: relative Gini drop from development to holdout = (Gini_dev - Gini_holdout) / Gini_dev.

    A negative value means the holdout Gini is higher. DISC and CAL on the holdout are separate calls.
    """
    yd, pdv = _pair(y_dev, pd_dev, "dev")
    yh, ph = _pair(y_holdout, pd_holdout, "holdout")
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    drop, g_dev, g_hold, lo, hi = _relative_drop(yd, pdv, yh, ph, n_boot, seed, level)
    ref = "BT-01.relative_gini_drop"
    return [
        make_result(
            metric_id="BT-01",
            name="Out-of-sample back-test: relative Gini drop (dev to holdout)",
            model_key=model_key,
            split=Split.HOLDOUT,
            quantity="relative_gini_drop",
            value=drop,
            ci=(lo, hi),
            rating=_rag.rate(drop, ref),
            threshold_ref=ref,
            details={
                "gini_dev": g_dev,
                "gini_holdout": g_hold,
                "n_dev": int(yd.size),
                "n_holdout": int(yh.size),
                "event_rate_dev": float(yd.mean()),
                "event_rate_holdout": float(yh.mean()),
                "bootstrap": bootstrap_info(
                    n_boot, seed, level, "outcome, dev and holdout resampled independently"
                ),
            },
        )
    ]


def out_of_time(
    y_dev: ArrayLike,
    pd_dev: ArrayLike,
    y_oot: ArrayLike,
    pd_oot: ArrayLike,
    *,
    model_key: str,
    synthetic: bool,
    label: str | None = None,
    portfolio: Portfolio = "behavioural",
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """BT-02: discrimination and calibration on the OOT sample, rated as DISC/CAL.

    The rating is the worst of: the relative Gini drop from development (BT-02 band), the OOT Gini level
    (DISC-01 band) and the OOT A/E (CAL-05 band). `synthetic=True` labels the result as a synthetic shift.
    """
    yd, pdv = _pair(y_dev, pd_dev, "dev")
    yo, po = _pair(y_oot, pd_oot, "oot")
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    drop, g_dev, g_oot, lo, hi = _relative_drop(yd, pdv, yo, po, n_boot, seed, level)
    ks_oot = ks(yo, po)
    ae_oot = float(yo.sum() / po.sum())

    ref = "BT-02.relative_gini_drop"
    gini_ref, ae_ref = f"DISC-01.gini.{portfolio}", "CAL-05.ae_ratio"
    components = {
        "relative_gini_drop": {"value": drop, "rag": _rag.rate(drop, ref).rag, "threshold_ref": ref},
        "gini_oot": {"value": g_oot, "rag": _rag.rate(g_oot, gini_ref).rag, "threshold_ref": gini_ref},
        "ae_oot": {"value": ae_oot, "rag": _rag.rate(ae_oot, ae_ref).rag, "threshold_ref": ae_ref},
    }
    overall = _rag.worst(c["rag"] for c in components.values())
    oot_label = label or (SYNTHETIC_OOT_LABEL if synthetic else "out-of-time sample")
    name = "Out-of-time back-test" + (" (synthetic covariate shift)" if synthetic else "")
    return [
        make_result(
            metric_id="BT-02",
            name=name,
            model_key=model_key,
            split=Split.OOT,
            quantity="relative_gini_drop",
            value=drop,
            ci=(lo, hi),
            rating=overall,
            threshold_ref=ref,
            details={
                "synthetic_oot": bool(synthetic),
                "oot_label": oot_label,
                "footnote_required": bool(synthetic),
                "gini_dev": g_dev,
                "gini_oot": g_oot,
                "ks_oot": ks_oot,
                "ae_oot": ae_oot,
                "observed_dr_oot": float(yo.mean()),
                "mean_pd_oot": float(po.mean()),
                "n_dev": int(yd.size),
                "n_oot": int(yo.size),
                "components": components,
                "rating_rule": "worst of the relative Gini drop, the OOT Gini level and the OOT A/E",
                "bootstrap": bootstrap_info(
                    n_boot, seed, level, "outcome, dev and OOT resampled independently"
                ),
            },
        )
    ]
