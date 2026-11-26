"""Fairness: FAIR-02 equal opportunity difference, FAIR-03 disparate impact ratio, FAIR-04 adverse impact ratio,
FAIR-05 within-group calibration and discrimination, FAIR-07 direct use of a protected attribute
(spec 01 §5, spec 03 §3, contract C11).

Orientation (spec 03 §3.2): the favourable outcome is approve, and a qualified applicant is one with y = 0
(did not default). A group is assessed only with n >= 100 and >= 20 defaults; otherwise it is reported as
"insufficient sample". Every rated value has a 95% bootstrap CI, and a RED needs the whole CI beyond the
threshold; otherwise the result is AMBER "inconclusive". A flag is a screening signal, not a legal finding.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from statsmodels.stats.multitest import multipletests

from mrf.metrics import rag as _rag
from mrf.metrics._core import (
    ArrayLike,
    SortedScores,
    as_binary,
    as_prob,
    assign_bins,
    auc,
    bootstrap_indices,
    bootstrap_info,
    coerce_split,
    float_array,
    make_result,
    percentile_ci,
    resample_counts,
    same_length,
)
from mrf.schemas import RAG, MetricResult, Severity, Split

AGE_BAND_EDGES = (25, 35, 45, 55)
AGE_BAND_LABELS = ("<25", "25-34", "35-44", "45-54", "55+")
SCREENING_NOTE = (
    "A screening signal, not a legal conclusion: indirect discrimination can be objectively justified as a "
    "proportionate means of achieving a legitimate aim (Equality Act 2010 s.19)."
)


def age_bands(age: ArrayLike) -> pd.Categorical:
    """Spec 03 §3.1 age bands <25, 25-34, 35-44, 45-54, 55+, as an ordered categorical (missing age -> NaN),
    so fairness tables list the bands in age order."""
    a = float_array(age, "age")
    codes = assign_bins(a, AGE_BAND_EDGES)
    return pd.Categorical.from_codes(codes, categories=list(AGE_BAND_LABELS), ordered=True)


# --------------------------------------------------------------------------------------------
# Groups and eligibility
# --------------------------------------------------------------------------------------------


def _label(v: object) -> str:
    if isinstance(v, float | np.floating) and float(v).is_integer():
        return str(int(v))
    return str(v)


@dataclass(frozen=True)
class _Groups:
    codes: np.ndarray  # -1 where the group is missing
    labels: list[str]
    n: np.ndarray
    events: np.ndarray
    eligible: np.ndarray
    min_n: int
    min_events: int

    @property
    def k(self) -> int:
        return len(self.labels)

    def eligible_codes(self) -> list[int]:
        return [i for i in range(self.k) if self.eligible[i]]

    def table(self) -> dict[str, dict[str, object]]:
        return {
            self.labels[i]: {
                "n": int(self.n[i]),
                "events": int(self.events[i]),
                "assessed": bool(self.eligible[i]),
            }
            for i in range(self.k)
        }


def _groups(groups: ArrayLike | Sequence[object], y: np.ndarray) -> _Groups:
    conv = _rag.convention("fairness")
    min_n, min_events = int(conv["min_group_n"]), int(conv["min_group_events"])
    if isinstance(groups, pd.Categorical | pd.Series) and isinstance(groups.dtype, pd.CategoricalDtype):
        codes, uniques = pd.factorize(groups, sort=True)  # keeps the category order, e.g. age bands
    else:
        codes, uniques = pd.factorize(pd.Series(np.asarray(groups, dtype=object)), sort=True)
    codes = np.asarray(codes, dtype=np.int64)
    if codes.size != y.size:
        raise ValueError("groups must have one label per row")
    labels = [_label(u) for u in uniques]
    k = len(labels)
    valid = codes >= 0
    n = np.bincount(codes[valid], minlength=k)
    events = np.bincount(codes[valid], weights=y[valid], minlength=k).astype(np.int64)
    eligible = (n >= min_n) & (events >= min_events)
    return _Groups(codes, labels, n, events, eligible, min_n, min_events)


def _rates(codes: np.ndarray, values: np.ndarray, mask: np.ndarray, k: int) -> np.ndarray:
    """Mean of `values` within each group code, over rows where `mask` holds (NaN for empty groups)."""
    m = mask & (codes >= 0)
    num = np.bincount(codes[m], weights=values[m], minlength=k)
    den = np.bincount(codes[m], minlength=k)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, num / np.maximum(den, 1), np.nan)


def _group_name(attribute: str, label: str) -> str:
    return f"{attribute}={label}"


def _insufficient(
    metric_id: str,
    name: str,
    quantity: str,
    ref: str,
    attribute: str,
    label: str,
    g: _Groups,
    i: int,
    model_key: str,
    split: Split | None,
    reason: str = "insufficient sample",
) -> MetricResult:
    return make_result(
        metric_id=metric_id,
        name=f"{name}: {_group_name(attribute, label)}",
        model_key=model_key,
        split=split,
        quantity=quantity,
        value=None,
        rating=RAG.NA,
        threshold_ref=ref,
        group=_group_name(attribute, label),
        group_kind="fairness_group",
        details={
            "status": reason,
            "attribute": attribute,
            "group_value": label,
            "n": int(g.n[i]),
            "events": int(g.events[i]),
            "min_group_n": g.min_n,
            "min_group_events": g.min_events,
        },
    )


def _prepare(
    y_true: ArrayLike, second: ArrayLike, groups: ArrayLike, second_kind: str
) -> tuple[np.ndarray, np.ndarray, _Groups]:
    y = as_binary(y_true)
    s = as_binary(second, "approve") if second_kind == "approve" else as_prob(second, "pd")
    same_length(y_true=y, **{second_kind: s})
    return y, s, _groups(groups, y)


def _bootstrap(
    strata: np.ndarray, n_boot: int, seed: int, stat: Callable[[np.ndarray], float]
) -> tuple[np.ndarray, int]:
    boots = np.array([stat(idx) for idx in bootstrap_indices(strata, strata.size, n_boot, seed)], dtype=float)
    return boots, int(np.sum(~np.isfinite(boots)))


def _not_enough_groups(
    metric_id: str,
    name: str,
    quantity: str,
    ref: str,
    attribute: str,
    g: _Groups,
    model_key: str,
    split: Split | None,
) -> MetricResult:
    return make_result(
        metric_id=metric_id,
        name=f"{name} by {attribute}",
        model_key=model_key,
        split=split,
        quantity=quantity,
        value=None,
        rating=RAG.NA,
        threshold_ref=ref,
        group=attribute,
        group_kind="attribute",
        details={
            "status": "insufficient sample: fewer than two groups meet the minimum size",
            "attribute": attribute,
            "groups": g.table(),
            "min_group_n": g.min_n,
            "min_group_events": g.min_events,
        },
    )


# --------------------------------------------------------------------------------------------
# FAIR-02 equal opportunity difference
# --------------------------------------------------------------------------------------------


def equal_opportunity_difference(
    y_true: ArrayLike,
    approve: ArrayLike,
    groups: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    attribute: str,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """FAIR-02: max minus min over assessed groups of P(approve | y = 0). Bootstrap stratified by group x outcome."""
    y, a, g = _prepare(y_true, approve, groups, "approve")
    sp = coerce_split(split)
    ref, name = "FAIR-02.eod", "Equal opportunity difference"
    goods = y == 0
    good_n = np.bincount(g.codes[(g.codes >= 0) & goods], minlength=g.k)
    elig = [i for i in g.eligible_codes() if good_n[i] > 0]
    if len(elig) < 2:
        return [_not_enough_groups("FAIR-02", name, "eod", ref, attribute, g, model_key, sp)]
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    rates = _rates(g.codes, a.astype(float), goods, g.k)
    eod = float(np.nanmax(rates[elig]) - np.nanmin(rates[elig]))
    strata = np.where(g.codes >= 0, g.codes * 2 + y, -1)

    def stat(idx: np.ndarray) -> float:
        r = _rates(g.codes[idx], a[idx].astype(float), goods[idx], g.k)[elig]
        return float(np.max(r) - np.min(r))

    boots, failed = _bootstrap(strata, n_boot, seed, stat)
    lo, hi = percentile_ci(boots, level)
    per_group = {
        g.labels[i]: {"approval_rate_qualified": rates[i], "n_qualified": int(good_n[i])} for i in elig
    }
    return [
        make_result(
            metric_id="FAIR-02",
            name=f"{name} by {attribute}",
            model_key=model_key,
            split=sp,
            quantity="eod",
            value=eod,
            ci=(lo, hi),
            rating=_rag.rate(eod, ref, lo, hi),
            threshold_ref=ref,
            group=attribute,
            group_kind="attribute",
            details={
                "attribute": attribute,
                "per_group": per_group,
                "groups": g.table(),
                "highest": g.labels[elig[int(np.nanargmax(rates[elig]))]],
                "lowest": g.labels[elig[int(np.nanargmin(rates[elig]))]],
                "orientation": "P(approve | y = 0): favourable outcome = approve, qualified = did not default",
                "bootstrap": bootstrap_info(n_boot, seed, level, "group x outcome", failed),
                "note": SCREENING_NOTE,
            },
        )
    ]


# --------------------------------------------------------------------------------------------
# FAIR-03 disparate impact ratio and FAIR-04 adverse impact ratio
# --------------------------------------------------------------------------------------------


def disparate_impact_ratio(
    y_true: ArrayLike,
    approve: ArrayLike,
    groups: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    attribute: str,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """FAIR-03: min over assessed groups of the approval rate / max. Bootstrap stratified by group."""
    y, a, g = _prepare(y_true, approve, groups, "approve")
    sp = coerce_split(split)
    ref, name = "FAIR-03.dir", "Disparate impact ratio"
    elig = g.eligible_codes()
    if len(elig) < 2:
        return [_not_enough_groups("FAIR-03", name, "dir", ref, attribute, g, model_key, sp)]
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    everyone = np.ones(y.size, dtype=bool)
    rates = _rates(g.codes, a.astype(float), everyone, g.k)

    def ratio(r: np.ndarray) -> float:
        top = float(np.max(r))
        return float(np.min(r)) / top if top > 0 else float("nan")

    value = ratio(rates[elig])
    strata = g.codes  # -1 (missing group) is its own stratum

    def stat(idx: np.ndarray) -> float:
        return ratio(_rates(g.codes[idx], a[idx].astype(float), everyone, g.k)[elig])

    boots, failed = _bootstrap(strata, n_boot, seed, stat)
    lo, hi = percentile_ci(boots, level)
    return [
        make_result(
            metric_id="FAIR-03",
            name=f"{name} by {attribute}",
            model_key=model_key,
            split=sp,
            quantity="dir",
            value=value,
            ci=(lo, hi),
            rating=_rag.rate(value, ref, lo, hi),
            threshold_ref=ref,
            group=attribute,
            group_kind="attribute",
            details={
                "attribute": attribute,
                "approval_rates": {g.labels[i]: rates[i] for i in elig},
                "groups": g.table(),
                "most_favoured": g.labels[elig[int(np.argmax(rates[elig]))]],
                "least_favoured": g.labels[elig[int(np.argmin(rates[elig]))]],
                "bootstrap": bootstrap_info(n_boot, seed, level, "group", failed),
                "note": "The 0.80 red line is the US four-fifths rule (29 CFR 1607.4(D)), used only as a screening flag. "
                + SCREENING_NOTE,
            },
        )
    ]


def adverse_impact_ratio(
    y_true: ArrayLike,
    approve: ArrayLike,
    groups: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    attribute: str,
    reference: object | None = None,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """FAIR-04: approval rate of each group / approval rate of the reference group (the designated `reference`,
    else the most-favoured assessed group). One result per group, including the reference and any group
    with too little data."""
    y, a, g = _prepare(y_true, approve, groups, "approve")
    sp = coerce_split(split)
    ref, name = "FAIR-04.air", "Adverse impact ratio"
    elig = g.eligible_codes()
    everyone = np.ones(y.size, dtype=bool)
    rates = _rates(g.codes, a.astype(float), everyone, g.k)
    if reference is not None:
        ref_label = _label(reference)
        if ref_label not in g.labels:
            raise ValueError(f"reference group {ref_label!r} is not among the groups {g.labels}")
        ref_i = g.labels.index(ref_label)
        if not g.eligible[ref_i]:
            raise ValueError(
                f"reference group {ref_label!r} is too small to assess (n >= {g.min_n}, >= {g.min_events} defaults)"
            )
        how = "designated"
    elif elig:
        ref_i = elig[int(np.argmax(rates[elig]))]
        how = "most favoured assessed group"
    else:
        ref_i = -1
        how = "none"
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    results: list[MetricResult] = []
    others = [i for i in elig if i != ref_i]
    boots_by_group: dict[int, np.ndarray] = {}
    failed = 0
    if others and ref_i >= 0 and rates[ref_i] > 0:

        def stat_all(idx: np.ndarray) -> np.ndarray:
            r = _rates(g.codes[idx], a[idx].astype(float), everyone, g.k)
            return r / r[ref_i] if r[ref_i] > 0 else np.full(g.k, np.nan)

        mat = np.array([stat_all(idx) for idx in bootstrap_indices(g.codes, g.codes.size, n_boot, seed)])
        boots_by_group = {i: mat[:, i] for i in others}
        failed = int((~np.isfinite(mat[:, others])).any(axis=1).sum())
    for i in range(g.k):
        label = g.labels[i]
        if not g.eligible[i]:
            results.append(_insufficient("FAIR-04", name, "air", ref, attribute, label, g, i, model_key, sp))
            continue
        common = {
            "attribute": attribute,
            "group_value": label,
            "n": int(g.n[i]),
            "events": int(g.events[i]),
            "approval_rate": rates[i],
            "reference_group": g.labels[ref_i],
            "reference_approval_rate": rates[ref_i],
            "reference_choice": how,
        }
        if i == ref_i:
            results.append(
                make_result(
                    metric_id="FAIR-04",
                    name=f"{name}: {_group_name(attribute, label)} (reference)",
                    model_key=model_key,
                    split=sp,
                    quantity="air",
                    value=1.0,
                    rating=RAG.NA,
                    threshold_ref=ref,
                    group=_group_name(attribute, label),
                    group_kind="fairness_group",
                    details={**common, "reference": True},
                )
            )
            continue
        value = rates[i] / rates[ref_i] if rates[ref_i] > 0 else float("nan")
        lo, hi = percentile_ci(boots_by_group.get(i, np.array([])), level)
        results.append(
            make_result(
                metric_id="FAIR-04",
                name=f"{name}: {_group_name(attribute, label)}",
                model_key=model_key,
                split=sp,
                quantity="air",
                value=value,
                ci=(lo, hi),
                rating=_rag.rate(value, ref, lo, hi),
                threshold_ref=ref,
                group=_group_name(attribute, label),
                group_kind="fairness_group",
                details={
                    **common,
                    "bootstrap": bootstrap_info(n_boot, seed, level, "group", failed),
                    "note": SCREENING_NOTE,
                },
            )
        )
    return results


# --------------------------------------------------------------------------------------------
# FAIR-05 within-group calibration and discrimination
# --------------------------------------------------------------------------------------------


def within_group_calibration(
    y_true: ArrayLike,
    pd_: ArrayLike,
    groups: ArrayLike,
    *,
    model_key: str,
    split: Split | str | None,
    attribute: str,
    n_boot: int | None = None,
    seed: int | None = None,
) -> list[MetricResult]:
    """FAIR-05: per assessed group, O/E = observed / expected defaults (bootstrap stratified by group) and the
    AUC shortfall against the overall AUC = overall AUC - group AUC (bootstrap stratified by group x outcome).
    Two results per group: O/E then AUC gap."""
    y, p, g = _prepare(y_true, pd_, groups, "pd")
    sp = coerce_split(split)
    n_boot, seed, level = _rag.bootstrap_settings(n_boot, seed)
    oe_ref, gap_ref = "FAIR-05.oe_ratio", "FAIR-05.auc_gap"
    elig = g.eligible_codes()
    valid = g.codes >= 0
    obs = np.bincount(g.codes[valid], weights=y[valid], minlength=g.k)
    exp = np.bincount(g.codes[valid], weights=p[valid], minlength=g.k)
    overall_auc = auc(y, p)
    group_auc = {i: auc(y[g.codes == i], p[g.codes == i]) for i in elig}

    oe_boot: dict[int, list[float]] = {i: [] for i in elig}
    for idx in bootstrap_indices(g.codes, g.codes.size, n_boot, seed):
        c, yy, pp = g.codes[idx], y[idx], p[idx]
        v = c >= 0
        o = np.bincount(c[v], weights=yy[v], minlength=g.k)
        e = np.bincount(c[v], weights=pp[v], minlength=g.k)
        for i in elig:
            oe_boot[i].append(o[i] / e[i] if e[i] > 0 else np.nan)
    gap_boot: dict[int, list[float]] = {i: [] for i in elig}
    strata = np.where(g.codes >= 0, g.codes * 2 + y, -1 - y)
    overall_scorer = SortedScores(y, p)
    group_scorers = {i: SortedScores(y, p, rows=np.flatnonzero(g.codes == i)) for i in elig}
    for idx in bootstrap_indices(strata, strata.size, n_boot, seed):
        w = resample_counts(idx, y.size)
        overall = overall_scorer.auc(w)
        for i in elig:
            gap_boot[i].append(overall - group_scorers[i].auc(w))

    elig_p = [binomtest(int(obs[i]), int(g.n[i]), float(exp[i] / g.n[i])).pvalue for i in elig]
    holm = multipletests(elig_p, method="holm")[1] if len(elig_p) > 1 else np.asarray(elig_p)
    holm_by = dict(zip(elig, holm, strict=True))
    raw_by = dict(zip(elig, elig_p, strict=True))

    results: list[MetricResult] = []
    for i in range(g.k):
        label = g.labels[i]
        if not g.eligible[i]:
            results.append(
                _insufficient(
                    "FAIR-05",
                    "Observed/expected defaults",
                    "oe_ratio",
                    oe_ref,
                    attribute,
                    label,
                    g,
                    i,
                    model_key,
                    sp,
                )
            )
            results.append(
                _insufficient("FAIR-05", "AUC gap", "auc_gap", gap_ref, attribute, label, g, i, model_key, sp)
            )
            continue
        common = {"attribute": attribute, "group_value": label, "n": int(g.n[i]), "events": int(g.events[i])}
        oe = float(obs[i] / exp[i]) if exp[i] > 0 else float("nan")
        oe_lo, oe_hi = percentile_ci(oe_boot[i], level)
        gap = overall_auc - group_auc[i]
        gap_lo, gap_hi = percentile_ci(gap_boot[i], level)
        results.append(
            make_result(
                metric_id="FAIR-05",
                name=f"Observed/expected defaults: {_group_name(attribute, label)}",
                model_key=model_key,
                split=sp,
                quantity="oe_ratio",
                value=oe,
                ci=(oe_lo, oe_hi),
                rating=_rag.rate(oe, oe_ref, oe_lo, oe_hi),
                threshold_ref=oe_ref,
                group=_group_name(attribute, label),
                group_kind="fairness_group",
                details={
                    **common,
                    "observed_defaults": int(obs[i]),
                    "expected_defaults": float(exp[i]),
                    "binomial_p_value": float(raw_by[i]),
                    "binomial_p_value_holm": float(holm_by[i]),
                    "bootstrap": bootstrap_info(n_boot, seed, level, "group"),
                },
            )
        )
        results.append(
            make_result(
                metric_id="FAIR-05",
                name=f"AUC gap: {_group_name(attribute, label)}",
                model_key=model_key,
                split=sp,
                quantity="auc_gap",
                value=gap,
                ci=(gap_lo, gap_hi),
                rating=_rag.rate(gap, gap_ref, gap_lo, gap_hi),
                threshold_ref=gap_ref,
                group=_group_name(attribute, label),
                group_kind="fairness_group",
                details={
                    **common,
                    "auc_group": group_auc[i],
                    "auc_overall": overall_auc,
                    "definition": "overall AUC minus group AUC (positive = the model ranks this group less well)",
                    "bootstrap": bootstrap_info(n_boot, seed, level, "group x outcome"),
                },
            )
        )
    return results


# --------------------------------------------------------------------------------------------
# FAIR-07 direct use of a protected attribute as an input
# --------------------------------------------------------------------------------------------

LEGAL_NOTES = {
    "sex": "Sex is protected (Equality Act 2010 s.11); using it as an input is direct discrimination (s.13). "
    "We found no financial-services exception for sex in credit.",
    "nationality": "Race includes nationality (Equality Act 2010 s.9); using it as an input is direct discrimination (s.13).",
    "other_protected": "A protected characteristic under the Equality Act 2010; using it as an input is direct "
    "discrimination (s.13) unless an exception applies.",
    "age": "Age is protected (s.5). Financial services may use it only where the risk assessment relies on relevant "
    "information from a source on which it is reasonable to rely (Sch. 3 para 20A).",
    "marital_status": "Marriage and civil partnership are outside Part 3 (services) by s.28(1)(b): a proxy for sex or "
    "age and a Consumer Duty outcome dimension, so it goes to proxy review (FAIR-06), not a direct-use finding.",
    "proxy": "Not a protected characteristic; assess it as a possible proxy (FAIR-06), not as direct use.",
}
_TOKEN = re.compile(r"[^A-Za-z0-9]+")


def _tokens(name: str) -> set[str]:
    return {t for t in _TOKEN.split(str(name).upper()) if t}


def _uses(feature: str, attribute: str, lineage: Mapping[str, Sequence[str]] | None) -> bool:
    if lineage and feature in lineage:
        return attribute.upper() in {str(s).upper() for s in lineage[feature]}
    attr = _tokens(attribute)
    return bool(attr) and attr <= _tokens(feature)


def direct_use(
    model_inputs: Sequence[str],
    protected: Mapping[str, str],
    *,
    model_key: str,
    tier: int | None = None,
    lineage: Mapping[str, Sequence[str]] | None = None,
) -> list[MetricResult]:
    """FAIR-07: static scan of the model's inputs for each protected attribute (contract C11).

    `protected` maps an attribute (a data column such as 'SEX') to its class, e.g. the model.yaml fairness
    block {SEX: sex, AGE: age, MARRIAGE: marriage_civil_partnership, EDUCATION: socioeconomic_proxy}.
    An input uses an attribute if `lineage` lists the attribute among its source columns or, without
    lineage, if its name contains the attribute as a token (W_AGE, age_b). SEX or nationality: Red,
    Critical. AGE: Amber, Medium on Tier 1 (Low otherwise) plus an OWNER INPUT for para 20A evidence.
    Marital status and other proxies: not a direct-use finding (N/A, routed to proxy review).
    """
    spec = _rag.threshold("FAIR-07.direct_use")
    classes: Mapping[str, Mapping[str, object]] = spec["classes"]
    alias_to_class = {str(alias).lower(): cls for cls, c in classes.items() for alias in c["aliases"]}  # type: ignore[union-attr]
    ref = "FAIR-07.direct_use"
    results: list[MetricResult] = []
    for attribute, cls_label in protected.items():
        cls = alias_to_class.get(str(cls_label).strip().lower())
        if cls is None:
            raise ValueError(
                f"unknown protected-attribute class {cls_label!r} for {attribute!r}; known: {sorted(alias_to_class)}"
            )
        rule = classes[cls]
        used_by = [f for f in model_inputs if _uses(str(f), str(attribute), lineage)]
        details: dict[str, object] = {
            "attribute": attribute,
            "class": cls,
            "declared_class": cls_label,
            "used_by": used_by,
            "legal_note": LEGAL_NOTES[cls],
            "match": "lineage" if lineage else "name tokens",
        }
        if not used_by:
            rating: RAG = RAG.GREEN
        else:
            rating = RAG(str(rule["rag"]))
            if cls == "age":
                severity = rule["severity_tier1"] if tier in (None, 1) else rule["severity_other_tiers"]
                # the key owner_inputs() and the report read (I-01)
                details["owner_input"] = rule["owner_input"]
            else:
                severity = rule["severity"]
            details["severity"] = Severity(str(severity)).value
            details["tier"] = tier
            if rule.get("treat_as") == "proxy":
                details["route_to"] = "proxy review (FAIR-06) and Consumer Duty outcome monitoring"
        results.append(
            make_result(
                metric_id="FAIR-07",
                name=f"Direct use as an input: {attribute}",
                model_key=model_key,
                split=None,
                quantity="direct_use",
                value=1.0 if used_by else 0.0,
                rating=rating,
                threshold_ref=ref,
                group=str(attribute),
                group_kind="protected_attribute",
                details=details,
            )
        )
    return results
