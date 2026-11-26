"""Data quality: DQ-01 schema and codes (spec 01 §5).

Checks each column against its data-dictionary entry: presence, type, documented codes and documented range.
Red: an unexplained schema break (missing required column, or values of the wrong type). Amber: any
undocumented code, any value outside the documented range, or a schema break with a recorded explanation.
Details hold counts and percentiles only, never individual minima or maxima (contract C13).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from mrf.metrics import rag as _rag
from mrf.metrics._core import coerce_split, make_result
from mrf.schemas import RAG, MetricResult, Split

REF = "DQ-01.schema_codes"


class ColumnSpec(BaseModel):
    """One data-dictionary entry. `codes` lists every documented value; `min` and `max` bound the range."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["integer", "numeric", "string", "category"] = "numeric"
    codes: list[int | float | str] | None = None
    min: float | None = None
    max: float | None = None
    required: bool = True


def _code_key(v: Any) -> str:
    if isinstance(v, float | np.floating) and float(v).is_integer():
        return str(int(v))
    if isinstance(v, int | np.integer):
        return str(int(v))
    return str(v)


def _numeric(col: pd.Series) -> tuple[pd.Series | None, bool]:
    """(numeric values of the non-missing entries or None, stored-as-text flag)."""
    present = col.dropna()
    if pd.api.types.is_bool_dtype(col):
        return present.astype(float), False
    if pd.api.types.is_numeric_dtype(col):
        return present.astype(float), False
    converted = pd.to_numeric(present, errors="coerce")
    if converted.isna().any():
        return None, False
    return converted.astype(float), True


def _check_column(col: pd.Series, spec: ColumnSpec) -> dict[str, Any]:
    out: dict[str, Any] = {"breaks": [], "notes": []}
    present = col.dropna()
    out["missing_values"] = int(col.isna().sum())
    values: pd.Series | None = None
    if spec.kind in ("integer", "numeric"):
        values, as_text = _numeric(col)
        if values is None:
            out["breaks"].append(f"non-numeric values in a {spec.kind} column")
        else:
            if as_text:
                out["notes"].append("numbers stored as text")
            if spec.kind == "integer" and not np.all(np.isclose(values, np.round(values))):
                out["breaks"].append("non-integer values in an integer column")
    if spec.codes is not None:
        documented = {_code_key(c) for c in spec.codes}
        keys = (values if values is not None else present).map(_code_key)
        counts = keys[~keys.isin(documented)].value_counts()
        if len(counts):
            out["undocumented_codes"] = {str(k): int(v) for k, v in sorted(counts.items())}
            out["rows_with_undocumented_codes"] = int(counts.sum())
    if values is not None and (spec.min is not None or spec.max is not None):
        below = int((values < spec.min).sum()) if spec.min is not None else 0
        above = int((values > spec.max).sum()) if spec.max is not None else 0
        if below or above:
            out["out_of_range"] = {"below_min": below, "above_max": above, "documented": [spec.min, spec.max]}
            out["rows_out_of_range"] = below + above
            out["p01_p99"] = [float(values.quantile(0.01)), float(values.quantile(0.99))]
    return out


def schema_and_codes(
    df: pd.DataFrame,
    dictionary: Mapping[str, ColumnSpec | Mapping[str, Any]],
    *,
    model_key: str,
    split: Split | str | None = None,
    explained: Mapping[str, str] | None = None,
) -> list[MetricResult]:
    """DQ-01: check `df` against `dictionary` (column name -> ColumnSpec or a dict with the same fields).

    `explained` maps a column to a recorded explanation of its schema break, which lowers Red to Amber.
    Returns [summary, then one result per column that is not Green].
    """
    specs = {
        str(k): (v if isinstance(v, ColumnSpec) else ColumnSpec.model_validate(v))
        for k, v in dictionary.items()
    }
    explained = dict(explained or {})
    sp = coerce_split(split)
    column_results: list[MetricResult] = []
    status: dict[str, str] = {}
    for name, spec in specs.items():
        if name not in df.columns:
            if not spec.required:
                continue
            check: dict[str, Any] = {"breaks": ["missing column"], "notes": []}
        else:
            check = _check_column(df[name], spec)
        if check["breaks"]:
            rag = RAG.AMBER if name in explained else RAG.RED
        elif "undocumented_codes" in check or "out_of_range" in check:
            rag = RAG.AMBER
        else:
            rag = RAG.GREEN
        status[name] = rag.value
        if rag == RAG.GREEN:
            continue
        affected = check.get("rows_with_undocumented_codes", 0) + check.get("rows_out_of_range", 0)
        details = {k: v for k, v in check.items() if v or k == "breaks"}
        if name in explained:
            details["explanation"] = explained[name]
        details["dictionary"] = spec.model_dump(exclude_none=True)
        column_results.append(
            make_result(
                metric_id="DQ-01",
                name=f"Schema and codes: {name}",
                model_key=model_key,
                split=sp,
                quantity="rows_affected",
                value=float(affected) if "missing column" not in check["breaks"] else None,
                rating=rag,
                threshold_ref=REF,
                group=name,
                group_kind="column",
                details=details,
            )
        )
    issues = {k: v for k, v in status.items() if v != RAG.GREEN.value}
    summary = make_result(
        metric_id="DQ-01",
        name="Schema and codes",
        model_key=model_key,
        split=sp,
        quantity="columns_with_issues",
        value=float(len(issues)),
        rating=_rag.worst(RAG(v) for v in status.values()) if status else RAG.NA,
        threshold_ref=REF,
        details={
            "rows": int(len(df)),
            "columns_checked": len(status),
            "columns_with_issues": issues,
            "columns_not_in_dictionary": [str(c) for c in df.columns if str(c) not in specs],
        },
    )
    return [summary, *column_results]
