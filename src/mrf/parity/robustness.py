"""Parity beyond the reviewed data (S2): a reshuffled held-out split and synthetic edge cases.

Both run after G3 with the approved port, against the legacy code run again on new data:

* M2 (R): the legacy R program itself, by Rscript in the sandbox;
* M1 (SAS): the R emulation of the SAS program named in the baseline's ``RUNINFO.yaml`` (D-022), because SAS
  cannot run here. A mismatch can then come from the emulation, not the port; the result says which engine ran.

**Held-out split.** The split column is reshuffled with seed 7 (same counts per split), so both sides re-estimate
on development rows the port was never checked on, and L0–L4 are compared as for Run B.

**Edge cases.** Rows built from one template row and labelled with split ``EDGE``, so they never enter a fit:
for every transformation, a value on each break, a missing input, and for R factors each listed code and a code
never seen. A break on a derived SAS variable cannot be typed in directly, so a real row that reaches it is
borrowed (and labelled so); a case no row reaches is listed as skipped. Each case compares the transformation's
own output (its WoE) and the end result (P(event), score, decision).
"""

from __future__ import annotations

import hashlib
import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from mrf import config
from mrf.parity.baseline import read_coefficients
from mrf.parity.engine import build_comparison, evaluate, jsonable, load_tolerances, run_status
from mrf.parity.porter import BinSpec, PortVariant
from mrf.parity.r_porter import RProgram
from mrf.parity.runs import (
    ParityInputs,
    execute_port,
    file_sha,
    frozen_coefficients,
    inputs_key,
    memo_key,
    memoised,
    port_program,
    require_fix_approval,
    rerun_legacy,
)
from mrf.schemas import GateDecision, ParityRun
from mrf.tools.sandbox import run_rscript

HELD_OUT_SEED = 7
EDGE_SPLIT = "EDGE"


def legacy_engine(inputs: ParityInputs) -> tuple[Path, str] | None:
    """The R code that stands in for the legacy run: the R program, or the SAS program's R emulation (D-022)."""
    if isinstance(inputs.program, RProgram):
        return (inputs.legacy_main, "legacy R code (Rscript)") if inputs.legacy_main else None
    info_path = inputs.baseline.dir / "RUNINFO.yaml"
    info = yaml.safe_load(info_path.read_text()) if info_path.exists() else {}
    gen = str((info or {}).get("generated_by") or "")
    path = config.ROOT / gen
    if not gen.startswith("scripts/baselines/") or not path.exists():
        return None
    return path, "R emulation of the SAS program (D-022)"


def _run_legacy(script: Path, data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float], dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="mrf-legacy-") as tmp:
        work = Path(tmp)
        data.to_csv(work / "input.csv", index=False)
        (work / "legacy.R").write_bytes(script.read_bytes())
        res = run_rscript(work / "legacy.R", ["input.csv", "out"], work)
        meta = {"isolation": res.isolation, "duration_s": res.duration_s}
        if not res.ok or not (work / "out" / "scored.csv").exists():
            raise RuntimeError(f"the legacy code did not run: {(res.stderr or '; '.join(res.notes))[:300]}")
        coefs, _ = read_coefficients(work / "out" / "coefficients.csv")
        scored = pd.read_csv(work / "out" / "scored.csv", keep_default_na=False, na_values=["", "NA", "."])
    return scored, coefs, meta


def _run_port(inputs: ParityInputs, data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    with tempfile.TemporaryDirectory(prefix="mrf-port-") as tmp:
        path = Path(tmp) / "input.csv"
        data.to_csv(path, index=False)
        out = execute_port(port_program(inputs.program, PortVariant.CORRECTED).source, path)
    return out.scored, {c.term: c.estimate for c in out.result.coefficients}


# ------------------------------------------------------------------------------------------------
# Held-out split
# ------------------------------------------------------------------------------------------------


def _key(inputs: ParityInputs, name: str, *extra: Any) -> str:
    engine = legacy_engine(inputs)
    port = port_program(inputs.program, PortVariant.CORRECTED).sha256
    return memo_key(name, *inputs_key(inputs), port, file_sha(engine[0]) if engine else None, *extra)


def held_out(
    inputs: ParityInputs, approval: GateDecision | dict, *, seed: int = HELD_OUT_SEED
) -> dict[str, Any]:
    """Reshuffle the split (same counts) and compare the refitted legacy code and the approved port at L0–L4."""
    require_fix_approval(approval)
    return memoised(_key(inputs, "held_out", seed), lambda: _held_out(inputs, seed))


def _held_out(inputs: ParityInputs, seed: int) -> dict[str, Any]:
    engine = legacy_engine(inputs)
    if engine is None:
        return {"status": "NOT_RUN", "reason": "no legacy code or R emulation to run"}
    cols, tol = inputs.baseline.columns, load_tolerances()
    data = pd.read_csv(inputs.data_path)
    split = next(c for c in data.columns if c.upper() == cols.split.upper())
    data[split] = np.random.default_rng(seed).permutation(data[split].to_numpy())
    try:
        legacy, legacy_coefs, meta = _run_legacy(engine[0], data)
    except RuntimeError as err:
        return {"status": "NOT_RUN", "engine": engine[1], "reason": str(err)}
    port, port_coefs = _run_port(inputs, data)
    cmp = build_comparison(
        legacy,
        port,
        run=ParityRun.B,
        columns=cols,
        legacy_coefficients=legacy_coefs,
        rebuilt_coefficients=port_coefs,
    )
    levels = evaluate(cmp, tol, levels=tol.run_levels[ParityRun.B], positive=inputs.positive)
    return jsonable(
        {
            "status": run_status(levels),
            "seed": seed,
            "engine": engine[1],
            "n_rows": int(len(data)),
            "n_dev": int((data[split].astype(str).str.upper() == "DEV").sum()),
            "n_dev_moved": int(
                (
                    pd.read_csv(inputs.data_path, usecols=[split])[split].to_numpy() != data[split].to_numpy()
                ).sum()
            ),
            "levels": [r.model_dump(mode="json") for r in levels],
            **meta,
        }
    )


# ------------------------------------------------------------------------------------------------
# Edge cases
# ------------------------------------------------------------------------------------------------


def _transformations(inputs: ParityInputs) -> list[dict[str, Any]]:
    """Each binning step: its name, input variable, output WoE column, breaks and listed codes."""
    prog, prefix = inputs.program, inputs.baseline.columns.woe_prefix
    if isinstance(prog, RProgram):
        out = [
            {"name": f"{c.target} = cut({c.source})", "variable": c.source, "woe": prefix + c.target,
             "breaks": [b for b in c.breaks if math.isfinite(b)], "codes": [], "factor": False}
            for c in prog.cuts
        ]  # fmt: skip
        out += [
            {"name": f"{f.target} = factor({f.source})", "variable": f.source, "woe": prefix + f.target,
             "breaks": [], "codes": sorted({v for _, vals, _ in f.rules for v in vals}), "factor": True}
            for f in prog.factors
        ]  # fmt: skip
        return out
    return [
        {"name": f"{b.woe_column} = bins of {b.variable}", "variable": b.variable, "woe": b.woe_column,
         "breaks": list(b.edges), "codes": [], "factor": False}
        for b in prog.bins
        if isinstance(b, BinSpec)
    ]  # fmt: skip


def _raw_inputs(inputs: ParityInputs, variable: str, columns: set[str]) -> list[str]:
    if variable in columns:
        return [variable]
    if inputs.model_dir is None:
        raise ValueError("the model folder is needed to trace derived inputs to raw columns")
    from mrf.stages.validate import input_lineage  # the same lineage FAIR-07 uses

    code = "\n".join(
        (inputs.model_dir / "code" / name).read_text() if inputs.model_dir else ""
        for name in inputs.program.source_sha256
        if inputs.model_dir and (inputs.model_dir / "code" / name).exists()
    )
    found = input_lineage(code, columns, [variable], "")[variable]
    return [c for c in found if c in columns and c != variable]


def build_edge_cases(
    inputs: ParityInputs, data: pd.DataFrame, port_on_data: pd.DataFrame
) -> tuple[pd.DataFrame, list[dict], list[dict]]:
    """The EDGE rows, one per case, and the cases skipped (with the reason)."""
    cols = inputs.baseline.columns
    id_col = next(c for c in data.columns if c.upper() == cols.id.upper())
    split = next(c for c in data.columns if c.upper() == cols.split.upper())
    template = data[(data[split].astype(str).str.upper() == "DEV") & data.notna().all(axis=1)].iloc[0]
    port_ix = port_on_data.set_index(
        port_on_data[next(c for c in port_on_data.columns if c.upper() == cols.id.upper())]
    )
    port_up = {c.upper(): c for c in port_on_data.columns}
    columns = set(data.columns)
    next_id = int(pd.to_numeric(data[id_col]).max()) + 1
    rows, cases, skipped = [], [], []

    def add(row: pd.Series, t: dict, case: str, value: Any, kind: str) -> None:
        nonlocal next_id
        r = row.copy()
        r[id_col], r[split] = next_id, EDGE_SPLIT
        rows.append(r)
        cases.append({"id": next_id, "transformation": t["name"], "variable": t["variable"], "woe": t["woe"],
                      "case": case, "input": value, "row": kind})  # fmt: skip
        next_id += 1

    for t in _transformations(inputs):
        var = t["variable"]
        for b in t["breaks"]:
            if var in columns:
                r = template.copy()
                r[var] = b
                add(r, t, f"on break {b:g}", b, "synthetic")
            elif var.upper() in port_up:
                hit = port_ix.index[
                    np.isclose(
                        pd.to_numeric(port_ix[port_up[var.upper()]], errors="coerce"), b, rtol=0, atol=0
                    )
                ]
                if len(hit):
                    src = data[data[id_col] == hit[0]].iloc[0]
                    add(src, t, f"on break {b:g}", b, "real row on the break")
                else:
                    skipped.append(
                        {
                            "transformation": t["name"],
                            "case": f"on break {b:g}",
                            "reason": "no row reaches it",
                        }
                    )
        for code in t["codes"]:
            r = template.copy()
            r[var] = code
            add(r, t, f"listed code {code:g}", code, "synthetic")
        if t["factor"]:
            r = template.copy()
            unseen = float(pd.to_numeric(data[var]).max()) + 1
            r[var] = unseen
            add(r, t, f"unseen code {unseen:g}", unseen, "synthetic")
        raw = _raw_inputs(inputs, var, columns)
        if raw:
            r = template.copy()
            r[raw] = np.nan
            add(r, t, f"missing {', '.join(raw)}", None, "synthetic")
        else:
            skipped.append(
                {"transformation": t["name"], "case": "missing input", "reason": "no raw input traced"}
            )
    return pd.DataFrame(rows, columns=data.columns), cases, skipped


def edge_input(inputs: ParityInputs) -> tuple[pd.DataFrame, list[dict], list[dict]]:
    """The model data plus its EDGE rows (deterministic), the cases and the skipped cases."""
    data = pd.read_csv(inputs.data_path)
    port_on_data, _ = _run_port(inputs, data)
    edge, cases, skipped = build_edge_cases(inputs, data, port_on_data)
    return pd.concat([data, edge], ignore_index=True), cases, skipped


def edge_input_bytes(full: pd.DataFrame) -> bytes:
    return full.to_csv(index=False).encode("utf-8")


def sas_edge_evidence(model_key: str) -> Path:
    """Where a real SAS run of the edge-case input is committed (``scripts/edge_cases.py freeze``)."""
    return config.ROOT / "docs" / "evidence" / f"sas_oda_{model_key}_edge"


def _sas_edge_rows(inputs: ParityInputs, input_sha: str) -> tuple[pd.DataFrame, dict[str, Any]] | None:
    """SAS's own outputs for the EDGE rows, if they were produced from exactly this input file."""
    folder = sas_edge_evidence(inputs.model_key)
    info_path = folder / "RUNINFO.yaml"
    if not info_path.exists():
        return None
    info = yaml.safe_load(info_path.read_text()) or {}
    if (info.get("input") or {}).get("sha256") != input_sha:
        return None
    rows = pd.read_csv(folder / "scored_edge.csv", keep_default_na=False, na_values=["", ".", "NA"])
    return rows, {
        "engine": str(info.get("engine")),
        "run_by": info.get("run_by"),
        "run_at": info.get("run_at"),
    }


NOT_VERIFIED = (
    "not verified against SAS: the port applies SAS's documented rule for a missing value (smaller than any number; "
    "MAX and SUM skip it), and the R emulation does not; the reviewed data has no missing values"
)


def _same(a: Any, b: Any, atol: float = 0.0) -> bool:
    fa, fb = pd.to_numeric(pd.Series([a, b]), errors="coerce")
    if pd.isna(fa) or pd.isna(fb):
        if isinstance(a, str) or isinstance(b, str):
            return (
                str("" if pd.isna(a) else a).strip().upper() == str("" if pd.isna(b) else b).strip().upper()
            )
        return bool(pd.isna(fa) and pd.isna(fb))
    return bool(abs(fa - fb) <= atol)


def edge_cases(inputs: ParityInputs, approval: GateDecision | dict) -> dict[str, Any]:
    """Run every edge case through the legacy side and the approved port, per transformation.

    The legacy side is the R program (R models), or real SAS output committed for exactly this input file, or
    else the SAS program's R emulation. The emulation does not apply SAS's missing-value rules, so a mismatch on a
    missing input is reported as not verified against SAS (counted apart), never as a pass.
    """
    require_fix_approval(approval)
    info = sas_edge_evidence(inputs.model_key) / "RUNINFO.yaml"
    sas = info.read_text() if info.exists() else None
    return memoised(_key(inputs, "edge_cases", sas), lambda: _edge_cases(inputs))


def _edge_cases(inputs: ParityInputs) -> dict[str, Any]:
    engine = legacy_engine(inputs)
    if engine is None:
        return {"status": "NOT_RUN", "reason": "no legacy code or R emulation to run"}
    cols, tol = inputs.baseline.columns, load_tolerances()
    full, cases, skipped = edge_input(inputs)
    input_sha = hashlib.sha256(edge_input_bytes(full)).hexdigest()
    meta: dict[str, Any] = {}
    sas = None if isinstance(inputs.program, RProgram) else _sas_edge_rows(inputs, input_sha)
    if sas is not None:
        legacy, meta = sas
        engine_name = meta.pop("engine")
    else:
        try:
            legacy, _, meta = _run_legacy(engine[0], full)
        except RuntimeError as err:
            return {"status": "NOT_RUN", "engine": engine[1], "reason": str(err)}
        engine_name = engine[1]
    emulated = sas is None and not isinstance(inputs.program, RProgram)
    port, _ = _run_port(inputs, full)

    def by_id(frame: pd.DataFrame) -> pd.DataFrame:
        f = frame.copy()
        f.columns = [str(c).upper() for c in f.columns]
        return f.set_index(pd.to_numeric(f[cols.id.upper()]).astype(int))

    lg, pt = by_id(legacy), by_id(port)
    p, s, d = cols.p_event.upper(), cols.score.upper(), cols.decision.upper()
    for c in cases:
        a, b = lg.loc[c["id"]], pt.loc[c["id"]]
        w = c["woe"].upper()
        c["legacy"], c["port"] = a.get(w), b.get(w)
        c["step_match"] = _same(a.get(w), b.get(w))
        c["end_match"] = (
            _same(a.get(p), b.get(p), tol.l2_atol) and _same(a.get(s), b.get(s)) and _same(a.get(d), b.get(d))
        )
        c["legacy_end"] = {"p": a.get(p), "score": a.get(s), "decision": a.get(d)}
        c["port_end"] = {"p": b.get(p), "score": b.get(s), "decision": b.get(d)}
        c["match"] = c["step_match"] and c["end_match"]
        c["verified"] = not (not c["match"] and emulated and c["input"] is None)
        if not c["verified"]:
            c["cause"] = NOT_VERIFIED
    verified = [c for c in cases if c["verified"]]
    n_match = sum(c["match"] for c in verified)
    return jsonable(
        {
            "status": "PASS" if verified and n_match == len(verified) else "FAIL",
            "engine": engine_name,
            "input_sha256": input_sha,
            "n_cases": len(verified),
            "n_match": n_match,
            "n_not_verified": len(cases) - len(verified),
            "cases": cases,
            "skipped": skipped,
            **meta,
        }
    )


def warm(inputs: ParityInputs) -> None:
    """Fill the in-process cache with what Redevelop and the G3 approval compute for these inputs, so a demo
    visitor's G3 answers at once (S7). Nothing is approved, recorded or shown: the results are still used only
    after a named model developer approves at G3, exactly as without the cache."""
    for variant in PortVariant:
        port = port_program(inputs.program, variant)
        execute_port(port.source, inputs.data_path)  # Run B, both iterations
        execute_port(port.source, inputs.data_path, frozen=frozen_coefficients(inputs, port))  # Run A
    rerun_legacy(inputs)
    memoised(_key(inputs, "held_out", HELD_OUT_SEED), lambda: _held_out(inputs, HELD_OUT_SEED))
    info = sas_edge_evidence(inputs.model_key) / "RUNINFO.yaml"
    sas = info.read_text() if info.exists() else None
    memoised(_key(inputs, "edge_cases", sas), lambda: _edge_cases(inputs))
