"""The deterministic literal porter (D-015): parsing, generated code, and what it refuses."""

from __future__ import annotations

import difflib
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mrf.parity.porter import (
    PortError,
    PortVariant,
    corrected_port,
    literal_port,
    parse_sas_program,
    port_diff,
    port_program,
)
from mrf.tools.sandbox import check_source, run_python


@pytest.fixture(scope="module")
def sources(m1_sources) -> tuple[str, dict[str, str]]:
    main, bins = m1_sources
    return main.read_text(), {bins.name: bins.read_text()}


def test_parse_reads_constants_bins_and_proc_logistic(sources):
    prog = parse_sas_program(*sources)
    assert prog.macro_number("FACTOR") == 28.8539 and prog.macro_number("OFFSET") == 487.1229
    assert prog.cutoff == 520.0 and prog.macro_number("PMA_F") == 1.15
    assert [b.variable for b in prog.bins][:3] == ["DLQ_CUR", "DLQ_MAX5", "DLQ_CNT6"] and len(prog.bins) == 12
    assert all(b.operator == "<" for b in prog.bins)  # IF x < edge chains: intervals [lo, hi)
    age = next(b for b in prog.bins if b.variable == "AGE")
    assert age.edges == (25, 30, 35, 45, 55) and age.woes[-1] == -0.3676 and age.woe_column == "W_AGE"
    lg = prog.logistic
    assert lg.response == "BAD_DEV" and len(lg.covariates) == 12 and lg.intercept
    assert not lg.descending and lg.event is None and lg.out == "SCORED" and lg.phat == "PHAT"
    assert prog.scored_export[0] == "SCORED" and "W_:" in prog.scored_export[1]
    assert any("PROC SQL" in n for n in prog.notes)  # reporting step listed as not ported


def test_generated_modules_pass_the_ast_gate_and_are_deterministic(sources):
    lit, cor = literal_port(*sources), corrected_port(*sources)
    for mod in (lit, cor):
        assert check_source(mod.source) == []
        compile(mod.source, mod.variant.value, "exec")
    assert literal_port(*sources).sha256 == lit.sha256  # same input, same bytes
    assert lit.model_terms[0] == "Intercept" and len(lit.model_terms) == 13
    assert "SCORE__UNROUNDED" in lit.output_columns and "AGE" in lit.output_columns


def test_the_fix_changes_only_the_response_coding(sources):
    lit, cor = literal_port(*sources), corrected_port(*sources)
    changed = [
        line[1:].strip()
        for line in difflib.unified_diff(lit.source.splitlines(), cor.source.splitlines(), lineterm="", n=0)
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]
    code = [c for c in changed if c and not c.startswith("#") and not c.startswith("Variant:")]
    assert set(code) == {
        "VARIANT = 'literal'",
        "VARIANT = 'corrected'",
        "_event = 1.0",
        "_endog = _y[_fit]",
        "_event = float(np.unique(_y[_fit])[0])",
        "_endog = (_y[_fit] == _event).astype(np.float64)",
    }
    assert "lowest ordered" not in lit.source  # the literal port carries no hint (D-015)
    assert "G1 fix" in port_diff(lit, cor)


def test_event_options_are_honoured_by_the_corrected_port(sources):
    main, inc = sources
    event = main.replace("model BAD_DEV = &MODVARS;", "model BAD_DEV(event='1') = &MODVARS;")
    assert "_event = float('1')" in corrected_port(event, inc).source
    desc = main.replace("proc logistic data=BASE;", "proc logistic data=BASE descending;")
    assert "np.unique(_y[_fit])[-1]" in corrected_port(desc, inc).source
    assert "_endog = _y[_fit]" in literal_port(desc, inc).source  # the literal port ignores ordering


def test_woe_macro_operator_is_read_from_the_macro_body(sources):
    main, inc = sources
    le = {k: v.replace("if &V < %scan", "if &V <= %scan") for k, v in inc.items()}
    prog = parse_sas_program(main, le)
    assert {b.operator for b in prog.bins} == {"<="}
    assert "sas_if_chain(v[\"AGE\"], '<='" in port_program(prog, PortVariant.LITERAL).source


@pytest.mark.parametrize(
    "edit, message",
    [
        (("proc logistic data=BASE;", "proc logistic data=BASE; class EDUCATION;"), "CLASS"),
        (("drop I;", "drop I; retain X 0;"), "RETAIN"),
        (("drop I;", "drop I; X = lag(PD);"), "LAG"),
        (("drop I;", "drop I; if AGE > 30;"), "subsetting IF"),
        (("model BAD_DEV = &MODVARS;", "model BAD_DEV = &MODVARS / selection=stepwise;"), "G11"),
        (("DLQ_CNT6 = 0;", ""), "RETAIN"),  # a sum statement with no reset accumulates across rows
    ],
)
def test_unsupported_sas_is_refused_not_guessed(sources, edit, message):
    main, inc = sources
    with pytest.raises(PortError, match=message):
        literal_port(main.replace(*edit), inc)


def test_missing_include_is_refused(sources):
    with pytest.raises(PortError, match="not provided"):
        literal_port(sources[0], {})


def test_port_keeps_sas_missing_semantics_for_division_by_zero(sources, synthetic_raw):
    """M1-V style: without the guard, BILL_AMT2 = 0 gives a missing ratio, which SAS bins first (G4)."""
    main, inc = sources
    unguarded = main.replace(
        "if BILL_AMT2 > 0 then PAYR_M1 = PAY_AMT1 / BILL_AMT2; else PAYR_M1 = -1;",
        "PAYR_M1 = PAY_AMT1 / BILL_AMT2;",
    )
    mod = literal_port(unguarded, inc)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        data = work / "data.csv"
        synthetic_raw.to_csv(data, index=False)
        res = run_python(mod.source, workdir=work / "w", files={"input.csv": data})
        assert res.ok, res.stderr
        out = pd.read_csv(work / "w" / "scored.csv")
    zero = synthetic_raw["BILL_AMT2"].to_numpy() == 0
    assert zero.sum() > 0
    assert out.loc[zero, "PAYR_M1"].isna().all()
    np.testing.assert_array_equal(out.loc[zero, "W_PAYR_M1"].unique(), [-0.0949])  # first bin, not last
