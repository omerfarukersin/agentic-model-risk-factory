"""SAS DATA-step semantics used by the engine and embedded in every generated module."""

from __future__ import annotations

import numpy as np

from mrf.parity.sas_runtime import (
    round_half_even,
    runtime_source,
    sas_ceq,
    sas_char,
    sas_div,
    sas_eq,
    sas_gt,
    sas_if_chain,
    sas_log,
    sas_lt,
    sas_max,
    sas_mean,
    sas_not,
    sas_round,
    sas_sum,
    sas_true,
)

NAN = np.nan


def test_missing_is_smaller_than_any_number():
    assert sas_lt(NAN, -1e300) == 1.0
    assert sas_gt(NAN, -1e300) == 0.0
    assert sas_eq(NAN, NAN) == 1.0  # two missing values are equal
    assert sas_lt(1.0, NAN) == 0.0


def test_missing_is_false_and_not_missing_is_true():
    assert not sas_true(NAN)
    assert not sas_true(0.0)
    assert sas_true(-2.0)
    assert sas_not(NAN) == 1.0


def test_functions_skip_missing_values():
    assert sas_max(NAN, 0.0) == 0.0
    assert np.isnan(sas_max(NAN, NAN))
    assert sas_mean(1000.0, NAN, 3000.0) == 2000.0
    assert np.isnan(sas_sum(NAN, NAN))
    assert sas_sum(NAN, 2.0) == 2.0


def test_division_by_zero_and_log_of_zero_give_missing():
    assert np.isnan(sas_div(1.0, 0.0))
    assert sas_div(1.0, 4.0) == 0.25
    assert np.isnan(sas_log(0.0))


def test_round_halves_away_from_zero_unlike_python():
    x = np.array([0.5, 1.5, 2.5, -0.5, -1.5, 518.5, 520.5, 519.4999])
    np.testing.assert_array_equal(sas_round(x), [1, 2, 3, -1, -2, 519, 521, 519])
    np.testing.assert_array_equal(round_half_even(x), [0, 2, 2, 0, -2, 518, 520, 519])
    assert sas_round(0.25, 0.5) == 0.5


def test_if_chain_first_true_branch_and_missing_in_first_bin():
    edges, woes = [25.0, 30.0], [-0.1666, 0.0756, 0.1855]
    out = sas_if_chain(np.array([24.0, 25.0, 29.9, 30.0, NAN]), "<", edges, woes)
    np.testing.assert_array_equal(out, [-0.1666, 0.0756, 0.0756, 0.1855, -0.1666])
    out_le = sas_if_chain(np.array([25.0, 30.0]), "<=", edges, woes)
    np.testing.assert_array_equal(out_le, [-0.1666, 0.0756])


def test_character_comparison_ignores_trailing_blanks_and_length_truncates():
    assert sas_ceq(np.array(["DEV  ", "OOT"], dtype=object), "DEV").tolist() == [1.0, 0.0]
    assert sas_char("APPROVE", 2, 3).tolist() == ["APP", "APP"]


def test_runtime_block_is_self_contained():
    src = runtime_source()
    assert src.startswith("# --- BEGIN SAS RUNTIME ---") and src.rstrip().endswith(
        "# --- END SAS RUNTIME ---"
    )
    ns: dict = {"np": np}
    exec(compile(src, "runtime", "exec"), ns)  # the block needs nothing but numpy
    assert ns["sas_round"](2.5) == 3.0
