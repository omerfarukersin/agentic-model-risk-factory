"""Deterministic detectors for the gotcha catalogue (BLUEPRINT C10: G1, G4, G5, G7, G9).

Each detector looks at an aligned :class:`~mrf.parity.engine.Comparison` and returns a
:class:`~mrf.schemas.DetectorMatch` with:

* ``confidence``: a deterministic score built from the signature checks listed in each function;
* ``signature``: what was observed, as **aggregates only** (counts, rates, correlations, model
  constants such as bin edges and the cut-off). No row values or record IDs, so a signature can be
  passed to the Redevelop agent's LLM under contract C13;
* ``explanation`` and ``fix_hint``: the plain-English text and the fix from
  ``docs/parity_gotchas.md`` (copied verbatim; a test keeps them in sync),
  with the fix made specific to what was observed.

:func:`diagnose` runs the implemented detectors in the catalogue's diagnosis order (G4, then G1,
then G5, G7 and G9). If nothing matches, or a failed level is not explained by any match, the result
says ``escalate=True`` with the signature summary for a human: the engine never guesses.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from mrf.parity.engine import Comparison, jsonable, normalize_ids, normalize_term, tie_mask
from mrf.parity.porter import BinSpec
from mrf.parity.r_porter import RCut
from mrf.parity.sas_runtime import round_half_even, sas_round
from mrf.schemas import DetectorMatch, ParityLevel, ParityResult, ParityRun

L0, L1, L2, L3, L4 = ParityLevel.L0, ParityLevel.L1, ParityLevel.L2, ParityLevel.L3, ParityLevel.L4
HIGH_CONFIDENCE = 0.9
MIN_CONFIDENCE = 0.5
#: Diagnosis order from gotchas.md: row counts, signs, coding conventions, rounding and edge cases,
#: then numerical issues. Only G1, G4, G5, G7 and G9 are implemented (D-014, C10).
DIAGNOSIS_ORDER = ("G4", "R4", "G1", "G2", "R2", "G6", "G5", "G7", "R1", "R3", "G9", "G3", "G8", "G10", "G12")
IMPLEMENTED = ("G1", "G4", "G5", "G7", "G9", "R1", "R2", "R3", "R4")


@dataclass(frozen=True)
class GotchaEntry:
    gotcha_id: str
    signature: str
    explanation: str
    fix: str
    explains: tuple[ParityLevel, ...]


#: Verbatim from docs/parity_gotchas.md (tests/parity check the text).
CATALOGUE: dict[str, GotchaEntry] = {
    "G1": GotchaEntry(
        "G1",
        "Every coefficient has the opposite sign; p_py ≈ 1 − p_legacy (correlation ≈ −1); intercept flipped",
        "The old SAS model was predicting the chance of *not* defaulting. Python predicts the chance of "
        "defaulting. Same model, opposite question.",
        "Model P(Y=1) in Python and compare against 1 − p_legacy, **or** refit SAS with `EVENT='1'`. "
        "Document which convention the bank's score uses.",
        (L1, L2, L3, L4),
    ),
    "G4": GotchaEntry(
        "G4",
        "Row counts differ; parity fails on a subset of rows",
        "The old model quietly skipped incomplete applications.",
        "Apply the legacy missing-value rule explicitly before fitting and scoring. Assert the row counts.",
        (L0, L1, L2, L3, L4),
    ),
    "G5": GotchaEntry(
        "G5",
        "Scores differ by exactly 1 point on some rows",
        "Different rules for rounding 0.5.",
        "Use `decimal` with `ROUND_HALF_UP`, or `np.floor(x + 0.5)` for positive values. Match where the "
        "legacy code rounds (per attribute or on the total).",
        (L3, L4),
    ),
    "G7": GotchaEntry(
        "G7",
        "Bin assignment differs only at bin edges",
        "The old code put the boundary value in the next bin.",
        "Match `right=` and `include_lowest=` to the legacy rules. Test the exact edge values.",
        (L0, L1, L2, L3, L4),
    ),
    "G9": GotchaEntry(
        "G9",
        "Decisions differ only for scores exactly at the cut-off",
        "Applicants exactly on the line were treated differently.",
        "Match the legacy comparison operator",
        (L4,),
    ),
    "R1": GotchaEntry(
        "R1",
        "Bin assignment differs only for values exactly on a `cut()` break, each moved to the neighbouring bin",
        "R counts a value on the boundary in the lower band; the port counted it in the upper band.",
        "Use `right=True` (`np.digitize(x, breaks, right=True)` or `pd.cut(x, breaks, right=True)`) and keep "
        "`include.lowest` as the legacy code sets it. Test the break values.",
        (L0, L1, L2, L3, L4),
    ),
    "R2": GotchaEntry(
        "R2",
        "Factor terms differ (each side lacks a different level's term) but predictions match",
        "Same model, measured against a different baseline category.",
        "Use the same reference level: `C(x, Treatment(reference=...))` in Python or `relevel()` in R, then "
        "compare L1 term by term",
        (L1,),
    ),
    "R3": GotchaEntry(
        "R3",
        "Bin assignment differs only for values between a legacy quantile break and the rebuilt one",
        "Two textbook ways of finding a percentile give slightly different cut points.",
        'Use `np.quantile(x, probs, method="linear")` on the same rows, after the same NA removal',
        (L0, L1, L2, L3, L4),
    ),
    "R4": GotchaEntry(
        "R4",
        "Mismatches only on rows with a missing input, where one side gives NA and the other a value",
        "The old model left incomplete applications unscored; the port gave them a score.",
        "Mirror the R rule step by step: keep NaN through binning and lookups, use `isin` only where the R code "
        "uses `%in%`, and leave NA rows unscored",
        (L0, L1, L2, L3, L4),
    ),
}

_SAS_EVENT_RES = (
    re.compile(r"model(?:l)?ing the probability that\s+(\w+)\s*=\s*'?([^'.\s]+)'?", re.I),
    re.compile(r"Probability model(?:l)?ed is\s+(\w+)\s*=\s*'?([^'.\s]+)'?", re.I),
)


class Diagnosis(BaseModel):
    """The deterministic diagnosis of one failing parity run."""

    run: ParityRun
    failed_levels: list[ParityLevel]
    matches: list[DetectorMatch] = Field(default_factory=list)
    unexplained_levels: list[ParityLevel] = Field(default_factory=list)
    escalate: bool = False
    escalation_reason: str | None = None
    checked: list[str] = Field(default_factory=list)
    not_implemented: list[str] = Field(default_factory=list)
    signature_summary: dict[str, Any] = Field(default_factory=dict)

    @property
    def primary(self) -> DetectorMatch | None:
        return self.matches[0] if self.matches else None


# ------------------------------------------------------------------------------------------------
# Small helpers
# ------------------------------------------------------------------------------------------------


def _match(gid: str, confidence: float, signature: dict[str, Any], specific_fix: str = "") -> DetectorMatch:
    entry = CATALOGUE[gid]
    fix = entry.fix if not specific_fix else f"{entry.fix} {specific_fix}"
    sig = {"catalogue_signature": entry.signature, **signature}
    return DetectorMatch(
        gotcha_id=gid,
        confidence=round(min(max(confidence, 0.0), 1.0), 4),
        signature=jsonable(sig),
        explanation=entry.explanation,
        fix_hint=fix,
    )


def _corr(a: np.ndarray, b: np.ndarray) -> float | None:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return None
    x, y = a[ok], b[ok]
    if np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def _equal(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a == b) | (np.isnan(a) & np.isnan(b))


def _raw(cmp: Comparison, variable: str) -> np.ndarray | None:
    """Raw characteristic values (pre-WoE), from the rebuilt output first, else the legacy output."""
    for side in ("rebuilt", "legacy"):
        v = cmp.num(side, variable)
        if v is not None:
            return v
    return None


def _woe_index(spec: BinSpec, values: np.ndarray) -> np.ndarray:
    """0-based bin index for WoE values (-1 when the value is not a unique WoE of this spec)."""
    woes = np.asarray(spec.woes, dtype=np.float64)
    out = np.full(values.shape, -1, dtype=int)
    for k, w in enumerate(woes):
        if np.sum(woes == w) == 1:
            out[values == w] = k
    return out


def find_sas_event_line(log_text: str | None) -> dict[str, Any] | None:
    """The SAS log line that says which response level PROC LOGISTIC modelled, when there is one."""
    if not log_text:
        return None
    for i, line in enumerate(log_text.splitlines(), start=1):
        for rx in _SAS_EVENT_RES:
            m = rx.search(line)
            if m:
                return {
                    "line": i,
                    "text": line.strip()[:300],
                    "response": m.group(1),
                    "modelled_level": m.group(2),
                }
    return None


def _fmt_level(x: Any) -> str:
    try:
        f = float(x)
        return str(int(f)) if f == int(f) else repr(f)
    except (TypeError, ValueError):
        return str(x)


# ------------------------------------------------------------------------------------------------
# G1: event level (SAS models the lowest ordered response by default)
# ------------------------------------------------------------------------------------------------


def detect_g1(
    cmp: Comparison, *, sas_log: str | None = None, rebuilt_event: Any = None
) -> DetectorMatch | None:
    """Every slope flipped, intercept flipped, same magnitudes, and p_rebuilt ≈ 1 − p_legacy.

    Confidence: slopes flipped 0.30 (scaled by the flipped share, needs ≥ 90%), intercept flipped
    0.15, magnitudes equal within 0.1% 0.15, corr(p_rebuilt, 1 − p_legacy) ≥ 0.9999 0.20, and
    max |p_rebuilt − (1 − p_legacy)| ≤ 1e-4 0.20. With no coefficients (Run A) the probability checks
    alone give at most 0.75. A SAS log line naming a different modelled level adds 0.10.
    """
    sig: dict[str, Any] = {}
    score, coef_core, coef_available = 0.0, False, False
    lc, rc = cmp.legacy_coefficients, cmp.rebuilt_coefficients
    if lc and rc:
        leg = {normalize_term(k): float(v) for k, v in lc.items()}
        reb = {normalize_term(k): float(v) for k, v in rc.items()}
        common = [t for t in leg if t in reb]
        if common:
            coef_available = True
            slopes = [t for t in common if t != "INTERCEPT" and abs(leg[t]) > 1e-12]
            flipped = [t for t in slopes if np.sign(reb[t]) == -np.sign(leg[t])]
            frac = len(flipped) / len(slopes) if slopes else 0.0
            icpt = (
                "INTERCEPT" in common
                and abs(leg["INTERCEPT"]) > 1e-12
                and np.sign(reb["INTERCEPT"]) == -np.sign(leg["INTERCEPT"])
            )
            rel = [abs(abs(reb[t]) - abs(leg[t])) / abs(leg[t]) for t in common if abs(leg[t]) > 1e-12]
            max_rel = max(rel) if rel else None
            sig.update(
                n_terms=len(common),
                n_slopes=len(slopes),
                slopes_flipped=len(flipped),
                intercept_flipped=bool(icpt),
                max_rel_magnitude_diff=max_rel,
            )
            if slopes and frac >= 0.9:
                score += 0.30 * frac
                coef_core = True
            if icpt:
                score += 0.15
            if coef_core and max_rel is not None and max_rel <= 1e-3:
                score += 0.15
    p_score = 0.0
    a, b = cmp.num("legacy", cmp.columns.p_event), cmp.num("rebuilt", cmp.columns.p_event)
    if a is not None and b is not None:
        both = cmp.both
        a2, b2 = a[both], b[both]
        ok = np.isfinite(a2) & np.isfinite(b2)
        c_same, c_comp = _corr(b2, a2), _corr(b2, 1.0 - a2)
        max_comp = float(np.max(np.abs(b2[ok] - (1.0 - a2[ok])))) if ok.any() else None
        max_same = float(np.max(np.abs(b2[ok] - a2[ok]))) if ok.any() else None
        sig.update(
            corr_p_vs_legacy=c_same,
            corr_p_vs_one_minus_legacy=c_comp,
            max_abs_diff_vs_legacy=max_same,
            max_abs_diff_vs_one_minus_legacy=max_comp,
        )
        if c_comp is not None and c_comp >= 0.9999:
            p_score += 0.20
        if max_comp is not None and max_comp <= 1e-4:
            p_score += 0.20
    score = score + p_score if coef_available else 0.75 * (p_score / 0.40)
    ev = find_sas_event_line(sas_log)
    if ev is not None:
        sig["sas_log"] = ev
        if rebuilt_event is None or ev["modelled_level"] != _fmt_level(rebuilt_event):
            score += 0.10
    if rebuilt_event is not None:
        sig["rebuilt_event_value"] = _fmt_level(rebuilt_event)
    if not (coef_core or p_score >= 0.40) or score < MIN_CONFIDENCE:
        return None
    where = f' The SAS log says: "{ev["text"]}" (line {ev["line"]}).' if ev else ""
    specific = (
        "For a faithful rebuild, fit the response level the legacy PROC LOGISTIC modelled (the lowest "
        "ordered value unless DESCENDING or EVENT= is set), so the coefficients keep their legacy sign "
        f"and the legacy scoring formula keeps its meaning.{where}"
    )
    return _match("G1", score, sig, specific)


# ------------------------------------------------------------------------------------------------
# G4: missing values and row counts (incl. SAS missing-as-smallest)
# ------------------------------------------------------------------------------------------------


def _rows_with_missing_inputs(cmp: Comparison, inputs: pd.DataFrame | None) -> set[str] | None:
    if inputs is None:
        return None
    id_col = next((c for c in inputs.columns if str(c).upper() == cmp.columns.id.upper()), None)
    if id_col is None:
        return None
    ids = normalize_ids(inputs[id_col])
    miss = inputs.drop(columns=[id_col]).isna().any(axis=1).to_numpy()
    return set(ids[miss])


def detect_g4(
    cmp: Comparison, *, bins: Sequence[BinSpec] | None = None, inputs: pd.DataFrame | None = None
) -> DetectorMatch | None:
    """Row counts differ, or WoE/PD mismatches sit only on rows with missing values.

    Confidence: row-count difference 0.80 (0.95 when every dropped row has a missing input);
    L0 mismatches where the raw value is missing and the legacy WoE is the first bin (SAS compares a
    missing value as smaller than any number) 0.95, 0.85 if the legacy bin is not the first, 0.70 when
    inferred from bin positions alone; P(event) or decision mismatches confined to rows with missing
    raw characteristics 0.85.
    """
    sig: dict[str, Any] = {
        "n_legacy": int(cmp.present_legacy.sum()),
        "n_rebuilt": int(cmp.present_rebuilt.sum()),
        "n_missing_in_rebuilt": int(cmp.missing_in_rebuilt.sum()),
        "n_extra_in_rebuilt": int(cmp.extra_in_rebuilt.sum()),
    }
    conf = 0.0
    fixes: list[str] = []
    gone = cmp.missing_in_rebuilt | cmp.extra_in_rebuilt
    if gone.any():
        c = 0.80
        with_missing = _rows_with_missing_inputs(cmp, inputs)
        if with_missing is not None:
            k = sum(1 for i in cmp.ids[gone] if i in with_missing)
            sig["dropped_rows_with_missing_inputs"] = k
            if k == int(gone.sum()):
                c = 0.95
        conf = max(conf, c)
        fixes.append("Keep every legacy row: score rows with missing inputs the way the legacy code does.")
    mas: dict[str, Any] = {}
    raw_missing_any = np.zeros(cmp.n, dtype=bool)
    for spec in bins or []:
        raw = _raw(cmp, spec.variable)
        if raw is not None:
            raw_missing_any |= ~np.isfinite(raw)
        col = spec.woe_column.upper()
        a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
        if a is None or b is None:
            continue
        bad = cmp.both & ~_equal(a, b)
        if not bad.any():
            continue
        legacy_first = bool(np.all(a[bad] == spec.woes[0]))
        rebuilt_idx = _woe_index(spec, b[bad])
        rebuilt_bin = (
            "missing"
            if np.all(np.isnan(b[bad]))
            else "last"
            if np.all(rebuilt_idx == len(spec.woes) - 1)
            else "other"
        )
        if raw is not None:
            if np.all(~np.isfinite(raw[bad])):
                mas[spec.variable] = {
                    "n_rows": int(bad.sum()),
                    "raw_value": "missing",
                    "legacy_bin": "first" if legacy_first else "other",
                    "rebuilt_bin": rebuilt_bin,
                }
                conf = max(conf, 0.95 if legacy_first else 0.85)
        elif legacy_first and rebuilt_bin in ("missing", "last"):
            mas[spec.variable] = {
                "n_rows": int(bad.sum()),
                "raw_value": "not available",
                "legacy_bin": "first",
                "rebuilt_bin": rebuilt_bin,
            }
            conf = max(conf, 0.70)
    if mas:
        sig["missing_as_smallest"] = mas
        fixes.append(
            "SAS compares a missing value as smaller than any number, so `if x < edge` puts a missing x in "
            "the first bin (and dividing by zero gives missing): treat NaN as minus infinity in the bin chain."
        )
    if raw_missing_any.any():
        for level, col, kind in ((L2, cmp.columns.p_event, "num"), (L4, cmp.columns.decision, "text")):
            if kind == "num":
                a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
                bad = None if a is None or b is None else cmp.both & ~(_equal(a, b) | (np.abs(a - b) <= 1e-6))
            else:
                ta, tb = cmp.text("legacy", col), cmp.text("rebuilt", col)
                bad = None if ta is None or tb is None else cmp.both & (ta != tb)
            if bad is not None and bad.any() and np.all(raw_missing_any[bad]):
                sig.setdefault("subset_failure", {})[level.value] = {
                    "n_mismatch": int(bad.sum()),
                    "share_on_rows_with_missing_inputs": 1.0,
                }
                conf = max(conf, 0.85)
    if conf < MIN_CONFIDENCE:
        return None
    return _match("G4", conf, sig, " ".join(fixes))


# ------------------------------------------------------------------------------------------------
# G5: rounding of .5 (SAS ROUND half away from zero vs Python half to even)
# ------------------------------------------------------------------------------------------------


def detect_g5(cmp: Comparison, *, tie_eps: float = 1e-6) -> DetectorMatch | None:
    """Score mismatches are all exactly ±1 point, at .5 ties, with SAS vs banker's rounding.

    Confidence: all mismatches ±1 gives 0.60; all of them at an unrounded .5 tie 0.85; and the legacy
    value equals SAS ROUND while the rebuilt value equals round-half-even (or the reverse) 0.95.
    Without unrounded values: all rebuilt values even (banker's rounding) 0.75, minus 0.10 when more
    than 20% of rows differ (ties are rare, so that looks more like an offset).
    """
    col = cmp.columns.score
    a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
    if a is None or b is None:
        return None
    both = cmp.both & np.isfinite(a) & np.isfinite(b)
    mism = both & (a != b)
    if not mism.any():
        return None
    d = b[mism] - a[mism]
    if not np.all(np.abs(d) == 1):
        return None
    share = float(mism.sum() / max(int(both.sum()), 1))
    sig: dict[str, Any] = {
        "n_mismatch": int(mism.sum()),
        "share_of_rows": share,
        "diff_counts": {"-1": int((d == -1).sum()), "+1": int((d == 1).sum())},
    }
    conf = 0.60
    u = None
    for side in ("rebuilt", "legacy"):
        u = cmp.num(side, col + cmp.columns.unrounded_suffix)
        if u is not None:
            sig["unrounded_from"] = side
            break
    if u is not None:
        um = u[mism]
        ties = tie_mask(um, tie_eps)
        sig["n_at_half_ties"] = int(ties.sum())
        if ties.all():
            conf = 0.85
            half_up, half_even = sas_round(um), round_half_even(um)
            if np.all(a[mism] == half_up) and np.all(b[mism] == half_even):
                sig["legacy_rule"] = "half away from zero (SAS ROUND)"
                sig["rebuilt_rule"] = "half to even (Python round / numpy.round)"
                conf = 0.95
            elif np.all(a[mism] == half_even) and np.all(b[mism] == half_up):
                sig["legacy_rule"] = "half to even"
                sig["rebuilt_rule"] = "half away from zero"
                conf = 0.95
        else:
            sig["note"] = "some differences are not at .5 ties: rounding at another stage, or truncation"
    else:
        if np.all(b[mism] % 2 == 0):
            sig["rebuilt_values_all_even"] = True
            conf = 0.75
        if share > 0.2:
            conf -= 0.10
    specific = "SAS ROUND(x, 1) is sign(x) * floor(|x| + 0.5)."
    return _match("G5", conf, sig, specific)


# ------------------------------------------------------------------------------------------------
# G7: bin-edge inclusivity
# ------------------------------------------------------------------------------------------------


def detect_g7(cmp: Comparison, *, bins: Sequence[BinSpec] | None) -> DetectorMatch | None:
    """WoE mismatches only where the raw value equals a bin edge, in adjacent bins.

    Confidence: every mismatching row with a known raw value sits exactly on an edge and the legacy
    and rebuilt bins are adjacent with a consistent rule 0.95 (0.85 if the rule is mixed, 0.80 if some
    mismatching rows have a missing raw value, which is G4); raw values unavailable but every
    mismatch is between adjacent bins 0.60.
    """
    if not bins:
        return None
    per_var: dict[str, Any] = {}
    total_bad = total_known = total_edge = 0
    adjacent_all, rules_consistent, raw_missing_rows = True, True, 0
    legacy_rules: set[str] = set()
    rebuilt_rules: set[str] = set()
    for spec in bins:
        col = spec.woe_column.upper()
        a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
        if a is None or b is None:
            continue
        bad = cmp.both & ~_equal(a, b)
        if not bad.any():
            continue
        total_bad += int(bad.sum())
        li, ri = _woe_index(spec, a[bad]), _woe_index(spec, b[bad])
        adjacent = bool(np.all((li >= 0) & (ri >= 0) & (np.abs(li - ri) == 1)))
        adjacent_all &= adjacent
        entry: dict[str, Any] = {"n_rows": int(bad.sum()), "adjacent_bins": adjacent}
        raw = _raw(cmp, spec.variable)
        if raw is not None:
            x = raw[bad]
            known = np.isfinite(x)
            raw_missing_rows += int((~known).sum())
            edges = np.asarray(spec.edges, dtype=np.float64)
            on_edge = known & np.isin(x, edges)
            total_known += int(known.sum())
            total_edge += int(on_edge.sum())
            entry["n_on_edge"] = int(on_edge.sum())
            entry["edges_hit"] = sorted({float(v) for v in x[on_edge]})
            if on_edge.any() and adjacent:
                k = np.searchsorted(edges, x[on_edge])
                lu = li[on_edge] == k + 1
                ru = ri[on_edge] == k + 1
                lrule = "upper" if lu.all() else "lower" if (~lu).all() else "mixed"
                rrule = "upper" if ru.all() else "lower" if (~ru).all() else "mixed"
                rules_consistent &= "mixed" not in (lrule, rrule)
                legacy_rules.add(lrule)
                rebuilt_rules.add(rrule)
                entry["legacy_edge_bin"], entry["rebuilt_edge_bin"] = lrule, rrule
        per_var[spec.variable] = entry
    if total_bad == 0:
        return None
    rule_text = {
        "upper": "x < edge: an edge value goes to the upper bin, intervals [lo, hi)",
        "lower": "x <= edge: an edge value goes to the lower bin, intervals (lo, hi]",
    }
    sig: dict[str, Any] = {"variables": per_var, "n_rows_total": total_bad}
    if total_known:
        if total_edge != total_known or not adjacent_all:
            return None
        conf = 0.95 if rules_consistent else 0.85
        if raw_missing_rows:
            sig["n_rows_with_missing_raw"] = raw_missing_rows
            conf = min(conf, 0.80)
        if len(legacy_rules) == 1 and len(rebuilt_rules) == 1:
            lr, rr = next(iter(legacy_rules)), next(iter(rebuilt_rules))
            sig["legacy_rule"] = rule_text.get(lr, lr)
            sig["rebuilt_rule"] = rule_text.get(rr, rr)
    elif adjacent_all:
        conf = 0.60
        sig["note"] = "raw characteristic values not available; inferred from adjacent WoE bins"
    else:
        return None
    specific = ""
    if sig.get("legacy_rule"):
        specific = f"The legacy chain uses {sig['legacy_rule']}."
    return _match("G7", conf, sig, specific)


# ------------------------------------------------------------------------------------------------
# G9: cut-off operator
# ------------------------------------------------------------------------------------------------


def detect_g9(
    cmp: Comparison,
    *,
    cutoff: float | None,
    positive: str = "APPROVE",
    extra_thresholds: Sequence[float] = (),
) -> DetectorMatch | None:
    """Decision mismatches only where both scores are equal and exactly on the cut-off.

    Confidence: every mismatching row has the same score on both sides, at the cut-off, and each side
    treats the cut-off consistently (approve or decline) 0.95; mismatches at the cut-off or another
    listed decision threshold 0.85.
    """
    if cutoff is None:
        return None
    da, db = cmp.text("legacy", cmp.columns.decision), cmp.text("rebuilt", cmp.columns.decision)
    sa, sb = cmp.num("legacy", cmp.columns.score), cmp.num("rebuilt", cmp.columns.score)
    if da is None or db is None or sa is None or sb is None:
        return None
    mism = cmp.both & (da != db)
    if not mism.any():
        return None
    if not np.all(sa[mism] == sb[mism]):
        return None
    thresholds = [float(cutoff), *[float(t) for t in extra_thresholds]]
    at_cut = np.isclose(sa[mism], float(cutoff), rtol=0.0, atol=1e-9)
    at_any = np.zeros(int(mism.sum()), dtype=bool)
    for t in thresholds:
        at_any |= np.isclose(sa[mism], t, rtol=0.0, atol=1e-9)
    if not at_any.all():
        return None
    pos = positive.strip().upper()

    def op(approves: np.ndarray) -> str:
        return ">=" if approves.all() else ">" if (~approves).all() else "mixed"

    lop = op(da[mism][at_cut] == pos) if at_cut.any() else "n/a"
    rop = op(db[mism][at_cut] == pos) if at_cut.any() else "n/a"
    sig = {
        "cutoff": float(cutoff),
        "n_mismatch": int(mism.sum()),
        "n_at_cutoff": int(at_cut.sum()),
        "n_at_other_thresholds": int((at_any & ~at_cut).sum()),
        "legacy_operator": f"approve if score {lop} cut-off" if lop in (">=", ">") else lop,
        "rebuilt_operator": f"approve if score {rop} cut-off" if rop in (">=", ">") else rop,
    }
    conf = 0.95 if at_cut.all() and lop in (">=", ">") and rop in (">=", ">") else 0.85
    specific = f"The legacy rule approves when score {lop} {cutoff:g}." if lop in (">=", ">") else ""
    return _match("G9", conf, sig, specific)


# ------------------------------------------------------------------------------------------------
# R1-R4: R's silent defaults (D-071)
# ------------------------------------------------------------------------------------------------


def _legacy_bin_index(values: np.ndarray, woes: Sequence[float]) -> np.ndarray:
    """Legacy bin per row from its WoE (bins.csv lists each bin's WoE in level order); -1 if not unique."""
    w = np.asarray(woes, dtype=np.float64)
    out = np.full(values.shape, -1, dtype=int)
    for k, x in enumerate(w):
        if np.sum(w == x) == 1:
            out[values == x] = k
    return out


def detect_r1(
    cmp: Comparison, *, cuts: Sequence[RCut] | None, legacy_bins: dict[str, list[tuple[str, float]]] | None
) -> DetectorMatch | None:
    """Rows whose ``cut()`` bin differs all sit exactly on a break, in adjacent bins.

    The legacy bin comes from the row's legacy WoE and bins.csv; the rebuilt bin from the port's bin code.
    Confidence: every moved row is on a break and the legacy side puts break values in the lower bin
    (R's ``right = TRUE``) while the port puts them in the upper bin 0.95; on a break with the rules
    reversed 0.85.
    """
    if not cuts or not legacy_bins:
        return None
    per_var: dict[str, Any] = {}
    total = 0
    rules: set[tuple[str, str]] = set()
    for cut in cuts:
        woes = [w for _, w in legacy_bins.get(cut.target, [])]
        a = cmp.num("legacy", cmp.columns.woe_prefix + cut.target)
        rb, raw = cmp.num("rebuilt", cut.target), cmp.num("rebuilt", cut.source)
        if a is None or rb is None or raw is None or len(woes) != len(cut.breaks) - 1:
            continue
        li = _legacy_bin_index(a, woes)
        ok = cmp.both & (li >= 0) & np.isfinite(rb)
        moved = ok & (li != np.where(np.isfinite(rb), rb, -1).astype(int))
        if not moved.any():
            continue
        x, lm, rm = raw[moved], li[moved], rb[moved].astype(int)
        j = np.searchsorted(np.asarray(cut.breaks), x)
        on_break = np.isin(x, np.asarray(cut.breaks[1:-1]))
        lower = on_break & (lm == j - 1) & (rm == j)
        upper = on_break & (lm == j) & (rm == j - 1)
        if not (lower.all() or upper.all()):
            return None
        total += int(moved.sum())
        rule = (
            ("lower bin, (a, b]", "upper bin, [a, b)")
            if lower.all()
            else ("upper bin, [a, b)", "lower bin, (a, b]")
        )
        rules.add(rule)
        per_var[cut.source] = {
            "bin": cut.target,
            "n_rows_moved": int(moved.sum()),
            "breaks_hit": sorted({float(v) for v in x}),
            "n_rows_same_bin": int((ok & ~moved).sum()),
        }
    if total == 0 or len(rules) != 1:
        return None
    legacy_rule, rebuilt_rule = next(iter(rules))
    sig = {
        "variables": per_var,
        "n_rows_moved": total,
        "legacy_rule": f"a break value goes to the {legacy_rule}",
        "rebuilt_rule": f"a break value goes to the {rebuilt_rule}",
        "note": "every other row is in the same bin; WoE differences elsewhere come from re-estimating WoE on the moved bins",
    }
    conf = 0.95 if legacy_rule.startswith("lower") else 0.85
    return _match("R1", conf, sig, "The legacy cut() keeps R's default right = TRUE.")


def detect_r2(
    cmp: Comparison, results: Sequence[ParityResult], *, factors: Sequence[str] = ()
) -> DetectorMatch | None:
    """Each side lacks a different level's term of the same factor, and predictions agree.

    Confidence: the pairs are found, L2 passed and the legacy reference is the factor's first level in
    sorted order (R's default) 0.95; L2 passed but the reference is not the first level 0.80.
    """
    l1 = next((r for r in results if r.level is L1), None)
    l2 = next((r for r in results if r.level is L2), None)
    if l1 is None or l1.passed or not cmp.legacy_coefficients or not cmp.rebuilt_coefficients:
        return None
    leg = {normalize_term(k) for k in cmp.legacy_coefficients}
    reb = {normalize_term(k) for k in cmp.rebuilt_coefficients}
    only_l, only_r = sorted(leg - reb), sorted(reb - leg)
    if not only_l or len(only_l) != len(only_r):
        return None
    names = sorted((normalize_term(f) for f in factors), key=len, reverse=True)
    pairs: dict[str, Any] = {}
    first_level = True
    for a in only_l:
        prefix = next((f for f in names if a.startswith(f)), None)
        if prefix is None:
            cands = [b for b in only_r if b[:2] == a[:2]]
            prefix = max((_common_prefix(a, b) for b in cands), key=len, default="")
        b = next((x for x in only_r if x.startswith(prefix) and len(prefix) >= 2), None)
        if b is None:
            return None
        legacy_ref, rebuilt_ref = b[len(prefix) :], a[len(prefix) :]
        levels = sorted({t[len(prefix) :] for t in leg | reb if t.startswith(prefix)})
        first_level &= legacy_ref == levels[0]
        pairs[prefix] = {
            "legacy_reference": legacy_ref,
            "rebuilt_reference": rebuilt_ref,
            "n_levels": len(levels),
        }
    if l2 is None or not l2.passed:
        return None
    sig = {"factors": pairs, "predictions_match": True}
    return _match(
        "R2", 0.95 if first_level else 0.80, sig, "R's reference is the first level in sorted order."
    )


def _common_prefix(a: str, b: str) -> str:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return a[:n]


#: numpy quantile methods named by their Hyndman-Fan type (R's quantile(type = k))
QUANTILE_TYPES = {
    "inverted_cdf": 1, "averaged_inverted_cdf": 2, "closest_observation": 3, "interpolated_inverted_cdf": 4,
    "hazen": 5, "weibull": 6, "linear": 7, "median_unbiased": 8, "normal_unbiased": 9,
    "lower": None, "higher": None, "nearest": None, "midpoint": None,
}  # fmt: skip


def quantile_method(x: np.ndarray, probs: Sequence[float], breaks: Sequence[float]) -> str | None:
    """The numpy quantile method (R type) that reproduces ``breaks`` from ``x``, or None."""
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    for method, rtype in QUANTILE_TYPES.items():
        q = np.quantile(x, list(probs), method=method)  # type: ignore[call-overload]
        if np.allclose(q, breaks, rtol=0.0, atol=1e-9):
            return f"type {rtype} ({method})" if rtype else method
    return None


def detect_r3(
    cmp: Comparison,
    *,
    quantile_cuts: Sequence[Mapping[str, Any]] | None,
) -> DetectorMatch | None:
    """Quantile breaks differ, the legacy breaks are R's type 7, and moved rows sit between the two.

    Each entry: ``target``, ``source``, ``probs``, ``legacy_breaks``, ``rebuilt_breaks`` and ``fit_values``
    (the values the quantiles were computed on). Confidence: legacy breaks are type 7, the rebuilt breaks
    another named definition, and every moved row lies between a legacy and a rebuilt break 0.95; the
    definitions are not identified but the rows fit 0.70.
    """
    per_var: dict[str, Any] = {}
    conf = 1.0
    for q in quantile_cuts or []:
        lb, rbk = np.asarray(q["legacy_breaks"], float), np.asarray(q["rebuilt_breaks"], float)
        if lb.shape != rbk.shape or np.allclose(lb, rbk, rtol=0.0, atol=1e-12):
            continue
        raw = cmp.num("rebuilt", q["source"])
        li = cmp.num("legacy", q["target"])
        ri = cmp.num("rebuilt", q["target"])
        if raw is None or li is None or ri is None:
            return None
        moved = cmp.both & np.isfinite(li) & np.isfinite(ri) & (li != ri)
        lo, hi = np.minimum(lb, rbk), np.maximum(lb, rbk)
        x = raw[moved]
        between = np.zeros(x.shape, dtype=bool)
        for k in np.flatnonzero(lb != rbk):
            between |= (x >= lo[k]) & (x <= hi[k])
        if not between.all():
            return None
        lm = quantile_method(q["fit_values"], q["probs"], lb)
        rm = quantile_method(q["fit_values"], q["probs"], rbk)
        conf = min(conf, 0.95 if lm and lm.startswith("type 7") and rm else 0.70)
        per_var[q["source"]] = {
            "n_rows_moved": int(moved.sum()),
            "n_breaks_differ": int(np.sum(lb != rbk)),
            "legacy_definition": lm or "not identified",
            "rebuilt_definition": rm or "not identified",
        }
    if not per_var:
        return None
    return _match("R3", conf, {"variables": per_var}, "R quantile() defaults to type = 7.")


def detect_r4(
    cmp: Comparison, *, inputs: pd.DataFrame | None, na_columns: Sequence[str] = ()
) -> DetectorMatch | None:
    """Every mismatching row has a missing model input, and on those rows one side is NA and the other not.

    Confidence: every mismatching row has a missing input and differs in NA status (WoE or P(event))
    0.95; every mismatching row has a missing input but some differ only in value 0.80.
    """
    if inputs is None or not na_columns:
        return None
    id_col = next((c for c in inputs.columns if str(c).upper() == cmp.columns.id.upper()), None)
    cols = [c for c in inputs.columns if c in set(na_columns)]
    if id_col is None or not cols:
        return None
    na_ids = set(normalize_ids(inputs[id_col])[inputs[cols].isna().any(axis=1).to_numpy()])
    if not na_ids:
        return None
    on_na = np.array([i in na_ids for i in cmp.ids], dtype=bool)
    targets = [*cmp.woe_columns, cmp.columns.p_event]
    mism = np.zeros(cmp.n, dtype=bool)
    na_diff = np.zeros(cmp.n, dtype=bool)
    for col in targets:
        a, b = cmp.num("legacy", col), cmp.num("rebuilt", col)
        if a is None or b is None:
            continue
        both_nan = np.isnan(a) & np.isnan(b)
        mism |= cmp.both & ~both_nan & ~(np.abs(a - b) <= 1e-6)
        na_diff |= cmp.both & (np.isnan(a) != np.isnan(b))
    if not mism.any() or not on_na[mism].all():
        return None
    status = na_diff[mism]
    sig = {
        "n_rows_mismatch": int(mism.sum()),
        "n_rows_with_missing_inputs": int(on_na.sum()),
        "n_rows_na_on_one_side": int(status.sum()),
    }
    return _match("R4", 0.95 if status.all() else 0.80, sig)


# ------------------------------------------------------------------------------------------------
# Diagnosis
# ------------------------------------------------------------------------------------------------


def signature_summary(cmp: Comparison, results: Sequence[ParityResult]) -> dict[str, Any]:
    """Aggregate failure signature (sign pattern, p vs 1 − p, offsets, row counts). No row values."""
    out: dict[str, Any] = {
        "run": cmp.run.value,
        "row_counts": {
            "legacy": int(cmp.present_legacy.sum()),
            "rebuilt": int(cmp.present_rebuilt.sum()),
            "missing_in_rebuilt": int(cmp.missing_in_rebuilt.sum()),
            "extra_in_rebuilt": int(cmp.extra_in_rebuilt.sum()),
        },
        "levels": {
            r.level.value: {"passed": r.passed, "n_mismatch": r.n_mismatch, "max_abs_diff": r.max_abs_diff}
            for r in results
        },
    }
    if cmp.legacy_coefficients and cmp.rebuilt_coefficients:
        leg = {normalize_term(k): v for k, v in cmp.legacy_coefficients.items()}
        reb = {normalize_term(k): v for k, v in cmp.rebuilt_coefficients.items()}
        common = [t for t in leg if t in reb]
        flips = [t for t in common if leg[t] and reb[t] and np.sign(leg[t]) != np.sign(reb[t])]
        out["coefficients"] = {
            "n_terms": len(common),
            "n_sign_flips": len(flips),
            "intercept_flipped": "INTERCEPT" in flips,
        }
    a, b = cmp.num("legacy", cmp.columns.p_event), cmp.num("rebuilt", cmp.columns.p_event)
    if a is not None and b is not None:
        a2, b2 = a[cmp.both], b[cmp.both]
        ok = np.isfinite(a2) & np.isfinite(b2)
        out["probabilities"] = {
            "corr_vs_legacy": _corr(b2, a2),
            "corr_vs_one_minus_legacy": _corr(b2, 1.0 - a2),
            "max_abs_diff": float(np.max(np.abs(b2[ok] - a2[ok]))) if ok.any() else None,
            "max_abs_diff_vs_one_minus_legacy": float(np.max(np.abs(b2[ok] - (1 - a2[ok]))))
            if ok.any()
            else None,
        }
    sa, sb = cmp.num("legacy", cmp.columns.score), cmp.num("rebuilt", cmp.columns.score)
    if sa is not None and sb is not None:
        ok = cmp.both & np.isfinite(sa) & np.isfinite(sb)
        d = sb[ok] - sa[ok]
        nz = d[d != 0]
        out["scores"] = {
            "n_mismatch": int((d != 0).sum()),
            "median_diff_when_different": float(np.median(nz)) if nz.size else None,
            "constant_offset": bool(nz.size and np.all(nz == nz[0]) and nz.size == d.size),
            "all_diffs_plus_minus_one": bool(nz.size and np.all(np.abs(nz) == 1)),
        }
    da, db = cmp.text("legacy", cmp.columns.decision), cmp.text("rebuilt", cmp.columns.decision)
    if da is not None and db is not None:
        mism = cmp.both & (da != db)
        out["decisions"] = {"n_mismatch": int(mism.sum())}
    return jsonable(out)


def diagnose(
    cmp: Comparison,
    results: Sequence[ParityResult],
    *,
    bins: Sequence[BinSpec] | None = None,
    cutoff: float | None = None,
    sas_log: str | None = None,
    inputs: pd.DataFrame | None = None,
    positive: str = "APPROVE",
    rebuilt_event: Any = None,
    extra_thresholds: Sequence[float] = (),
    min_confidence: float = MIN_CONFIDENCE,
    cuts: Sequence[RCut] | None = None,
    legacy_bins: dict[str, list[tuple[str, float]]] | None = None,
    factors: Sequence[str] = (),
    quantile_cuts: Sequence[Mapping[str, Any]] | None = None,
    na_columns: Sequence[str] = (),
    language: str = "sas",
) -> Diagnosis:
    """Run the implemented detectors in catalogue order; escalate when nothing explains a failure."""
    failed = [r.level for r in results if not r.passed]
    summary = signature_summary(cmp, results)
    not_impl = [
        g for g in DIAGNOSIS_ORDER if g not in IMPLEMENTED and (language == "r" or not g.startswith("R"))
    ]
    if not failed:
        return Diagnosis(run=cmp.run, failed_levels=[], not_implemented=not_impl, signature_summary=summary)
    tie_eps = next(
        (float(r.details.get("tie_eps")) for r in results if r.level is L3 and "tie_eps" in r.details), 1e-6
    )
    detectors: dict[str, Callable[[], DetectorMatch | None]] = {
        "G4": lambda: detect_g4(cmp, bins=bins, inputs=inputs),
        "G1": lambda: detect_g1(cmp, sas_log=sas_log, rebuilt_event=rebuilt_event),
        "G5": lambda: detect_g5(cmp, tie_eps=max(tie_eps, 1e-6)),
        "G7": lambda: detect_g7(cmp, bins=bins),
        "G9": lambda: detect_g9(cmp, cutoff=cutoff, positive=positive, extra_thresholds=extra_thresholds),
        "R1": lambda: detect_r1(cmp, cuts=cuts, legacy_bins=legacy_bins),
        "R2": lambda: detect_r2(cmp, results, factors=factors),
        "R3": lambda: detect_r3(cmp, quantile_cuts=quantile_cuts),
        "R4": lambda: detect_r4(cmp, inputs=inputs, na_columns=na_columns),
    }
    matches: list[DetectorMatch] = []
    checked: list[str] = []
    for gid in DIAGNOSIS_ORDER:
        if gid not in detectors or (gid.startswith("R") and language != "r"):
            continue
        checked.append(gid)
        m = detectors[gid]()
        if m is not None and m.confidence >= min_confidence:
            matches.append(m)
    explained: set[ParityLevel] = set()
    for m in matches:
        explained.update(CATALOGUE[m.gotcha_id].explains)
    unexplained = [lv for lv in failed if lv not in explained]
    reason = None
    if not matches:
        reason = "no catalogue signature matched: escalate to a human with the signature summary"
    elif unexplained:
        reason = (
            f"{', '.join(lv.value for lv in unexplained)} failed but no matched signature "
            f"({', '.join(m.gotcha_id for m in matches)}) explains it: escalate to a human"
        )
    return Diagnosis(
        run=cmp.run,
        failed_levels=failed,
        matches=matches,
        unexplained_levels=unexplained,
        escalate=reason is not None,
        escalation_reason=reason,
        checked=checked,
        not_implemented=not_impl,
        signature_summary=summary,
    )
