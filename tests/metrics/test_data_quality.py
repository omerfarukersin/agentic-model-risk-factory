"""DQ-01 schema and codes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mrf.metrics import ColumnSpec, schema_and_codes
from mrf.schemas import RAG

DICTIONARY = {
    "SEX": {"kind": "integer", "codes": [1, 2]},
    "EDUCATION": {"kind": "integer", "codes": [1, 2, 3, 4]},
    "AGE": {"kind": "integer", "min": 21, "max": 79},
    "LIMIT_BAL": ColumnSpec(kind="numeric", min=0),
    "SPLIT": {"kind": "category", "codes": ["DEV", "HOLDOUT", "OOT"]},
}


def _frame(n: int = 1000) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "SEX": rng.choice([1, 2], n),
            "EDUCATION": rng.choice([1, 2, 3, 4], n),
            "AGE": rng.integers(21, 80, n),
            "LIMIT_BAL": rng.uniform(1e4, 5e5, n),
            "SPLIT": rng.choice(["DEV", "HOLDOUT", "OOT"], n),
            "EXTRA": 1,
        }
    )


def _by_group(results):
    return {r.group: r for r in results if r.group}


def test_clean_data_is_green_and_lists_extra_columns():
    summary, *columns = schema_and_codes(_frame(), DICTIONARY, model_key="t")
    assert summary.rag == RAG.GREEN and summary.value == 0 and columns == []
    assert summary.details["columns_checked"] == 5
    assert summary.details["columns_not_in_dictionary"] == ["EXTRA"]
    assert summary.metric_id == "DQ-01" and summary.threshold_ref == "DQ-01.schema_codes"


def test_undocumented_codes_are_amber_with_counts():
    df = _frame()
    df.loc[:13, "EDUCATION"] = 0  # 14 rows, like UCI 350
    df.loc[14:43, "EDUCATION"] = 5
    df.loc[44:48, "EDUCATION"] = 6
    summary, *columns = schema_and_codes(df, DICTIONARY, model_key="t")
    edu = _by_group(columns)["EDUCATION"]
    assert edu.rag == RAG.AMBER and summary.rag == RAG.AMBER
    assert edu.details["undocumented_codes"] == {"0": 14, "5": 30, "6": 5}
    assert edu.value == 49 and edu.details["rows_with_undocumented_codes"] == 49
    assert summary.details["columns_with_issues"] == {"EDUCATION": "Amber"}


def test_out_of_range_values_are_amber_without_individual_extremes():
    df = _frame()
    df.loc[:2, "AGE"] = 150
    df.loc[3, "AGE"] = 5
    (_, age) = schema_and_codes(df, DICTIONARY, model_key="t")
    assert age.group == "AGE" and age.rag == RAG.AMBER
    assert age.details["out_of_range"]["above_max"] == 3 and age.details["out_of_range"]["below_min"] == 1
    assert "max" not in age.details and "p01_p99" in age.details  # C13: percentiles, not min/max


def test_missing_column_is_red_unless_explained():
    df = _frame().drop(columns=["LIMIT_BAL"])
    summary, *columns = schema_and_codes(df, DICTIONARY, model_key="t")
    limit = _by_group(columns)["LIMIT_BAL"]
    assert limit.rag == RAG.RED and summary.rag == RAG.RED and limit.value is None
    assert limit.details["breaks"] == ["missing column"]
    summary, *columns = schema_and_codes(
        df, DICTIONARY, model_key="t", explained={"LIMIT_BAL": "renamed LIMIT in v2"}
    )
    assert _by_group(columns)["LIMIT_BAL"].rag == RAG.AMBER and summary.rag == RAG.AMBER
    optional = {**DICTIONARY, "LIMIT_BAL": {"kind": "numeric", "required": False}}
    summary, *columns = schema_and_codes(df, optional, model_key="t")
    assert summary.rag == RAG.GREEN


def test_type_breaks_are_red():
    df = _frame().astype({"AGE": object})
    df.loc[0, "AGE"] = "unknown"
    df["SEX"] = df["SEX"] + 0.5  # non-integer values in an integer column
    summary, *columns = schema_and_codes(df, DICTIONARY, model_key="t")
    by = _by_group(columns)
    assert by["AGE"].rag == RAG.RED and "non-numeric" in by["AGE"].details["breaks"][0]
    assert by["SEX"].rag == RAG.RED and "non-integer" in by["SEX"].details["breaks"][0]
    assert summary.rag == RAG.RED


def test_numbers_stored_as_text_are_accepted_with_a_note():
    df = _frame()
    df["AGE"] = df["AGE"].astype(str)
    summary, *columns = schema_and_codes(df, DICTIONARY, model_key="t")
    assert summary.rag == RAG.GREEN
    df.loc[0, "AGE"] = "200"
    _, age = schema_and_codes(df, DICTIONARY, model_key="t")
    assert age.rag == RAG.AMBER and "numbers stored as text" in age.details["notes"]


def test_dictionary_entries_are_validated():
    with pytest.raises(ValueError):
        schema_and_codes(_frame(), {"AGE": {"kind": "integer", "notes": "trap"}}, model_key="t")
