"""RAG ratings from config/thresholds.yaml (BLUEPRINT contract C17).

Every threshold is pre-registered in config/thresholds.yaml, labelled (R) rule of thumb, (S) statistical
convention or (J) our judgement, and approved at Gate 1 before any results exist. This module only reads
that file. Code rates; nobody types a rating.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from mrf.config import SEED, load_yaml
from mrf.schemas import RAG

THRESHOLDS_FILE = "thresholds.yaml"
LABELS = frozenset({"R", "S", "J"})
CI_RULES = frozenset({"whole_ci_beyond_amber", "ci_excludes_zero"})

_NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_OP_RE = re.compile(rf"^\s*(<=|>=|<|>)\s*({_NUM})\s*$")
_INTERVAL_RE = re.compile(rf"^\s*([\[(])\s*({_NUM}|-inf)\s*,\s*({_NUM}|\+?inf)\s*([\])])\s*$")

_RAG_ORDER = {RAG.NA: 0, RAG.GREEN: 1, RAG.AMBER: 2, RAG.RED: 3}


@dataclass(frozen=True)
class Band:
    """An interval of the real line, parsed from a threshold string such as '>= 0.50' or '[0.9, 1.1]'."""

    lo: float
    hi: float
    lo_closed: bool
    hi_closed: bool
    text: str

    def contains(self, x: float) -> bool:
        above = x > self.lo or (self.lo_closed and x == self.lo)
        below = x < self.hi or (self.hi_closed and x == self.hi)
        return above and below

    def contains_band(self, other: Band) -> bool:
        lo_ok = self.lo < other.lo or (self.lo == other.lo and (self.lo_closed or not other.lo_closed))
        hi_ok = self.hi > other.hi or (self.hi == other.hi and (self.hi_closed or not other.hi_closed))
        return lo_ok and hi_ok

    def misses(self, lo: float, hi: float) -> bool:
        """True if the closed interval [lo, hi] shares no point with this band."""
        below = hi < self.lo or (hi == self.lo and not self.lo_closed)
        above = lo > self.hi or (lo == self.hi and not self.hi_closed)
        return below or above


def parse_band(text: str) -> Band:
    """Parse '<op> x', an interval such as '[0.9, 1.1]' or '(0, inf)', or 'otherwise'."""
    raw = str(text).strip()
    if raw.lower() == "otherwise":
        return Band(-math.inf, math.inf, False, False, raw)
    m = _OP_RE.match(raw)
    if m:
        op, x = m.group(1), float(m.group(2))
        if op == "<":
            return Band(-math.inf, x, False, False, raw)
        if op == "<=":
            return Band(-math.inf, x, False, True, raw)
        if op == ">":
            return Band(x, math.inf, False, False, raw)
        return Band(x, math.inf, True, False, raw)
    m = _INTERVAL_RE.match(raw)
    if m:
        lo, hi = float(m.group(2)), float(m.group(3))
        if lo > hi:
            raise ValueError(f"empty interval in threshold band {raw!r}")
        return Band(
            lo, hi, m.group(1) == "[" and math.isfinite(lo), m.group(4) == "]" and math.isfinite(hi), raw
        )
    raise ValueError(f"cannot parse threshold band {raw!r}")


@dataclass(frozen=True)
class Rating:
    rag: RAG
    note: str = ""
    inconclusive: bool = False


# --------------------------------------------------------------------------------------------
# Loading and validation
# --------------------------------------------------------------------------------------------


def validate_thresholds(data: Mapping[str, Any]) -> None:
    """Fail fast on a malformed thresholds file: labels, sources, band syntax, amber containing green."""
    metrics = data.get("metrics")
    conventions = data.get("conventions")
    if not isinstance(metrics, Mapping) or not isinstance(conventions, Mapping):
        raise ValueError("thresholds.yaml needs 'metrics' and 'conventions' mappings")
    for section, entries in (("metrics", metrics), ("conventions", conventions)):
        for key, spec in entries.items():
            if not isinstance(spec, Mapping):
                raise ValueError(f"{section}.{key} must be a mapping")
            if spec.get("label") not in LABELS:
                raise ValueError(f"{section}.{key}: label must be one of R, S, J")
            if not spec.get("source"):
                raise ValueError(f"{section}.{key}: a short source note is required")
            if "amber_label" in spec and spec["amber_label"] not in LABELS:
                raise ValueError(f"{section}.{key}: amber_label must be one of R, S, J")
    for key, spec in metrics.items():
        has_green, has_amber = "green" in spec, "amber" in spec
        if has_green != has_amber:
            raise ValueError(f"metrics.{key}: give both green and amber bands, or neither")
        if has_green:
            green, amber = parse_band(spec["green"]), parse_band(spec["amber"])
            if not amber.contains_band(green):
                raise ValueError(f"metrics.{key}: the amber band must contain the green band")
        elif not spec.get("informational") and "rule" not in spec and "red_min_red_grades" not in spec:
            raise ValueError(f"metrics.{key}: needs bands, a rule, or informational: true")
        rule = spec.get("red_needs_ci")
        if rule is not None and rule not in CI_RULES:
            raise ValueError(f"metrics.{key}: unknown red_needs_ci rule {rule!r}")
    if conventions.get("seed", {}).get("value") != SEED:
        raise ValueError("conventions.seed.value must equal mrf.config.SEED")


@lru_cache(maxsize=1)
def load_thresholds() -> dict[str, Any]:
    """The approved thresholds file, validated once per process."""
    data = load_yaml(THRESHOLDS_FILE)
    validate_thresholds(data)
    return data


def threshold(ref: str) -> Mapping[str, Any]:
    """The entry that MetricResult.threshold_ref points to."""
    metrics = load_thresholds()["metrics"]
    if ref not in metrics:
        raise KeyError(f"{ref!r} is not a key under metrics: in config/{THRESHOLDS_FILE}")
    return metrics[ref]


def convention(name: str) -> Mapping[str, Any]:
    conventions = load_thresholds()["conventions"]
    if name not in conventions:
        raise KeyError(f"{name!r} is not a key under conventions: in config/{THRESHOLDS_FILE}")
    return conventions[name]


def seed_or_default(seed: int | None = None) -> int:
    return int(convention("seed")["value"]) if seed is None else int(seed)


def bootstrap_settings(n_boot: int | None = None, seed: int | None = None) -> tuple[int, int, float]:
    """(number of resamples, seed, CI level), defaulting to the approved conventions."""
    boot = convention("bootstrap")
    n = int(boot["n_resamples"]) if n_boot is None else int(n_boot)
    if n < 1:
        raise ValueError("n_boot must be at least 1")
    return n, seed_or_default(seed), float(boot["ci_level"])


def bands(ref: str) -> dict[str, Any]:
    """The bands and labels of a threshold, for MetricResult.details."""
    spec = threshold(ref)
    out: dict[str, Any] = {"label": spec["label"]}
    for key in ("green", "amber", "red_needs_ci", "amber_label", "informational", "rule"):
        if key in spec:
            out[key] = spec[key]
    return out


# --------------------------------------------------------------------------------------------
# Rating
# --------------------------------------------------------------------------------------------


def _finite(x: float | None) -> bool:
    return x is not None and math.isfinite(x)


def rate(value: float | None, ref: str, ci_low: float | None = None, ci_high: float | None = None) -> Rating:
    """Rate a value against the approved bands of `ref`.

    For entries with `red_needs_ci`, a point estimate in the red band is Red only if its 95% CI satisfies the
    rule; otherwise it is Amber "inconclusive" (spec 03 §3.2; spec 01 BENCH-01).
    """
    spec = threshold(ref)
    if spec.get("informational"):
        return Rating(RAG.NA, "information only: not rated")
    if "green" not in spec:
        raise ValueError(f"{ref} is rule-based; apply its rule in code instead of rate()")
    if not _finite(value):
        return Rating(RAG.NA, "not computable")
    assert value is not None
    green, amber = parse_band(spec["green"]), parse_band(spec["amber"])
    if green.contains(value):
        return Rating(RAG.GREEN)
    if amber.contains(value):
        return Rating(RAG.AMBER)
    rule = spec.get("red_needs_ci")
    if rule is None:
        return Rating(RAG.RED)
    have_ci = _finite(ci_low) and _finite(ci_high)
    if rule == "whole_ci_beyond_amber":
        if have_ci and amber.misses(float(ci_low), float(ci_high)):  # type: ignore[arg-type]
            return Rating(RAG.RED, "the whole 95% CI lies in the red band")
        return Rating(
            RAG.AMBER,
            "inconclusive: the point estimate is in the red band but the 95% CI reaches the amber band",
            inconclusive=True,
        )
    if have_ci and (float(ci_low) > 0 or float(ci_high) < 0):  # type: ignore[arg-type]
        return Rating(RAG.RED, "the 95% CI excludes 0")
    return Rating(
        RAG.AMBER,
        "inconclusive: the point estimate is in the red band but the 95% CI includes 0",
        inconclusive=True,
    )


def worst(rags: Iterable[RAG]) -> RAG:
    """The most severe rating (Red > Amber > Green > N/A); N/A only if nothing was rated."""
    result = RAG.NA
    for r in rags:
        if _RAG_ORDER[RAG(r)] > _RAG_ORDER[result]:
            result = RAG(r)
    return result
