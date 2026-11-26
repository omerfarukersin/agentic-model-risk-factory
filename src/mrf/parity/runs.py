"""Run A and Run B (D-017) and the ``parity.json`` content (BLUEPRINT C10).

* **Run A** (production candidate, harness test, no agent): the generated scoring code runs with the
  frozen legacy coefficients from ``baseline/coefficients.csv``. Levels from ``parity.yaml``
  ``runs.A.levels`` (L0, L2, L3, L4).
* **Run B** (the Redevelop stage and the demo): the generated module re-estimates on the DEV rows.
  Iteration 1 is the deterministic literal port, which fails on M1 by design (D-015). Any later
  iteration (the corrected port, or an agent's patched source) runs only with a Gate 3 approval from
  a named model developer: product code never approves a gate itself (docs/RULES.md rule 4).

Generated code always runs through :func:`mrf.tools.sandbox.run_python` (AST gate, then Seatbelt on
macOS or the labelled fallback elsewhere). :func:`build_parity_json` is a pure function: it returns
the dict, and the caller stores it and registers the evidence it lists.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import pickle
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field

from mrf.parity.baseline import LegacyBaseline, load_baseline, read_coefficients
from mrf.parity.detectors import Diagnosis, diagnose
from mrf.parity.engine import (
    DecisionReversal,
    ScoredColumns,
    Tolerances,
    build_comparison,
    decisions_reversed,
    evaluate,
    jsonable,
    load_tolerances,
    normalize_term,
    parity_evidence_slug,
    run_status,
)
from mrf.parity.porter import (
    PORTER_VERSION,
    PortVariant,
    SasProgram,
    parse_sas_program,
)
from mrf.parity.porter import port_program as port_sas_program
from mrf.parity.r_porter import R_PORTER_VERSION, RProgram, parse_r_program, port_r_program
from mrf.schemas import (
    EvidenceType,
    Gate,
    GateDecision,
    GateDecisionKind,
    LegacyModelManifest,
    ParityLevel,
    ParityResult,
    ParityRun,
    Role,
    evidence_id,
)
from mrf.tools.sandbox import run_python, run_rscript

PARITY_JSON_SCHEMA = "proofline.parity/v1"


class FixNotApproved(PermissionError):
    """A non-literal Run B iteration needs a Gate 3 approval by a named model developer."""


class IterationCapExceeded(RuntimeError):
    """More Run B iterations than parity.yaml ``redevelop.max_iterations``: escalate to a human."""


class PortExecutionError(RuntimeError):
    def __init__(self, message: str, details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.details = dict(details or {})


# ------------------------------------------------------------------------------------------------
# Inputs
# ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ParityInputs:
    model_key: str
    program: SasProgram | RProgram
    data_path: Path
    baseline: LegacyBaseline
    positive: str = "APPROVE"
    model_dir: Path | None = None
    legacy_main: Path | None = None  # the R entrypoint, rerun by Rscript as the real baseline


def port_program(program: SasProgram | RProgram, variant: PortVariant | str = PortVariant.LITERAL):  # noqa: ANN201
    """The generated module for a parsed SAS or R program."""
    if isinstance(program, RProgram):
        return port_r_program(program, variant)
    return port_sas_program(program, variant)


def porter_version(program: SasProgram | RProgram) -> str:
    return f"r-{R_PORTER_VERSION}" if isinstance(program, RProgram) else PORTER_VERSION


def inputs_from_files(
    *,
    sas_main: Path,
    sas_includes: Sequence[Path],
    data_path: Path,
    baseline_dir: Path,
    model_key: str = "m1",
    columns: ScoredColumns | None = None,
    positive: str = "APPROVE",
    require_checksums: bool = False,
) -> ParityInputs:
    includes = {p.name: p.read_text(encoding="utf-8") for p in sas_includes}
    program = parse_sas_program(sas_main.read_text(encoding="utf-8"), includes, main_name=sas_main.name)
    baseline = load_baseline(baseline_dir, columns=columns, require_checksums=require_checksums)
    return ParityInputs(model_key, program, Path(data_path), baseline, positive)


def inputs_from_r(
    *,
    r_main: Path,
    data_path: Path,
    baseline_dir: Path,
    model_key: str,
    columns: ScoredColumns | None = None,
    positive: str = "ACCEPT",
    require_checksums: bool = False,
) -> ParityInputs:
    program = parse_r_program(r_main.read_text(encoding="utf-8"), main_name=r_main.name)
    baseline = load_baseline(baseline_dir, columns=columns, require_checksums=require_checksums)
    return ParityInputs(model_key, program, Path(data_path), baseline, positive, legacy_main=r_main)


def load_inputs(
    model_dir: Path, *, data_path: Path | None = None, require_checksums: bool = True
) -> ParityInputs:
    """Inputs for ``legacy_models/<id>``, from ``model.yaml`` (``LegacyModelManifest``)."""
    from mrf.config import ROOT

    model_dir = Path(model_dir)
    manifest = LegacyModelManifest.model_validate(yaml.safe_load((model_dir / "model.yaml").read_text()))
    ing = manifest.ingest
    if ing.language not in ("sas", "r"):
        raise ValueError(f"{manifest.id}: the literal porters handle SAS and R programs only")
    if ing.baseline is None:
        raise ValueError(f"{manifest.id}: no baseline in model.yaml, so Redevelop and parity are disabled")
    main = model_dir / ing.entrypoint
    includes = [model_dir / f for f in ing.code_files if (model_dir / f) != main]
    if data_path is None:
        entry = next((d for d in ing.data if d.role == "model_input"), ing.data[0])
        data_path = ROOT / entry.path
    cols = ScoredColumns.from_manifest(ing.baseline.columns)
    if ing.language == "r":
        r = inputs_from_r(
            r_main=main,
            data_path=Path(data_path),
            baseline_dir=model_dir / ing.baseline.dir,
            model_key=manifest.id,
            columns=cols,
            positive=ing.baseline.decision_positive or "ACCEPT",
            require_checksums=require_checksums,
        )
        return ParityInputs(r.model_key, r.program, r.data_path, r.baseline, r.positive, model_dir, main)
    inputs = inputs_from_files(
        sas_main=main,
        sas_includes=includes,
        data_path=Path(data_path),
        baseline_dir=model_dir / ing.baseline.dir,
        model_key=manifest.id,
        columns=cols,
        positive=ing.baseline.decision_positive or "APPROVE",
        require_checksums=require_checksums,
    )
    return ParityInputs(
        inputs.model_key, inputs.program, inputs.data_path, inputs.baseline, inputs.positive, model_dir
    )


# ------------------------------------------------------------------------------------------------
# Executing a generated module
# ------------------------------------------------------------------------------------------------


class PortCoefficient(BaseModel):
    model_config = ConfigDict(extra="forbid")
    term: str
    estimate: float
    std_error: float | None = None


class PortResult(BaseModel):
    """Schema check of the module's result.json (C08: output only through a checked result file)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    schema_id: Literal["proofline.port-result/v1"] = Field(alias="schema")
    variant: str
    response: str
    n_rows: int
    coefficients: list[PortCoefficient]
    scored_file: Literal["scored.csv"]
    columns: list[str]
    mode: Literal["fit", "frozen"]
    event_value: float | None = None
    n_fit: int = 0
    method: str | None = None
    converged: bool | None = None
    iterations: int | None = None


@dataclass
class PortOutput:
    scored: pd.DataFrame
    result: PortResult
    execution: dict[str, Any]


#: Results of deterministic runs in this process, keyed on the SHA-256 of everything they read (code, data,
#: baseline, frozen coefficients). A replay recomputes nothing it has already computed; a changed input misses.
_MEMO: dict[str, Any] = {}


def file_sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def memo_key(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def memoised(key: str, compute: Any) -> Any:
    """``compute()`` once per key in this process; callers get their own copy. With ``MRF_COMPUTE_CACHE`` set (the
    demo image), results also persist in that folder, so a fresh process starts with them (S7)."""
    if key not in _MEMO:
        folder = os.environ.get("MRF_COMPUTE_CACHE", "").strip()
        file = Path(folder) / f"{key}.pkl" if folder else None
        if file is not None and file.is_file():
            _MEMO[key] = pickle.loads(
                file.read_bytes()
            )  # written by this code in the image build, never uploaded
        else:
            _MEMO[key] = compute()
            if file is not None:
                try:
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_bytes(pickle.dumps(_MEMO[key]))
                except OSError:
                    pass  # a read-only cache folder: keep the result in memory only
    return copy.deepcopy(_MEMO[key])


def inputs_key(inputs: ParityInputs) -> list[Any]:
    """What a parity run on these inputs reads: the legacy code, the data file and the baseline files."""
    return [inputs.program.source_sha256, file_sha(inputs.data_path), inputs.baseline.files]


def execute_port(
    source: str,
    data_path: Path,
    *,
    frozen: Mapping[str, float] | None = None,
    timeout_s: float = 180.0,
) -> PortOutput:
    """Run a generated module in the sandbox on ``data_path`` and read its checked outputs (memoised)."""
    key = memo_key(
        "port", hashlib.sha256(source.encode()).hexdigest(), file_sha(data_path), dict(frozen or {})
    )
    return memoised(key, lambda: _execute_port(source, data_path, frozen=frozen, timeout_s=timeout_s))


def _execute_port(
    source: str,
    data_path: Path,
    *,
    frozen: Mapping[str, float] | None = None,
    timeout_s: float = 180.0,
) -> PortOutput:
    with tempfile.TemporaryDirectory(prefix="mrf-parity-") as tmp:
        work = Path(tmp)
        files: dict[str, bytes | str | Path] = {"input.csv": Path(data_path)}
        if frozen is not None:
            files["frozen_coefficients.json"] = json.dumps(dict(frozen))
        res = run_python(source, workdir=work, files=files, timeout_s=timeout_s)
        execution = {
            "isolation": res.isolation,
            "sandboxed": res.sandboxed,
            "duration_s": res.duration_s,
            "notes": res.notes,
        }
        if not res.ok:
            raise PortExecutionError(
                "the generated module failed in the sandbox",
                {
                    **execution,
                    "violations": res.violations,
                    "stderr": res.stderr,
                    "returncode": res.returncode,
                },
            )
        if res.result_json is None:
            raise PortExecutionError("the module wrote no valid result.json", execution)
        result = PortResult.model_validate(res.result_json)
        scored = pd.read_csv(work / result.scored_file, keep_default_na=False, na_values=[""])
        if len(scored) != result.n_rows or list(scored.columns) != result.columns:
            raise PortExecutionError("scored.csv does not match result.json (rows or columns)", execution)
    return PortOutput(scored=scored, result=result, execution=execution)


def rerun_legacy(inputs: ParityInputs, *, timeout_s: float = 120.0) -> dict[str, Any] | None:
    """:func:`_rerun_legacy`, memoised on the legacy code, data and baseline."""
    return memoised(
        memo_key("rerun", *inputs_key(inputs)), lambda: _rerun_legacy(inputs, timeout_s=timeout_s)
    )


def _rerun_legacy(inputs: ParityInputs, *, timeout_s: float = 120.0) -> dict[str, Any] | None:
    """Rerun the legacy R code with Rscript in the sandbox and compare its outputs with the frozen baseline.

    The frozen baseline stays the side parity compares against (it is hashed and immutable); this check
    shows that it is what the legacy code produces today. None for SAS (run by hand on SAS OnDemand).
    """
    if not isinstance(inputs.program, RProgram) or inputs.legacy_main is None:
        return None
    tol = load_tolerances()
    with tempfile.TemporaryDirectory(prefix="mrf-legacy-r-") as tmp:
        work = Path(tmp)
        (work / "input.csv").write_bytes(Path(inputs.data_path).read_bytes())
        (work / "legacy.R").write_bytes(inputs.legacy_main.read_bytes())
        res = run_rscript(work / "legacy.R", ["input.csv", "out"], work, timeout_s=timeout_s)
        out: dict[str, Any] = {
            "engine": res.stdout.splitlines()[0].strip() if res.stdout else None,
            "isolation": res.isolation,
            "notes": res.notes,
            "duration_s": res.duration_s,
        }
        if not res.ok or not (work / "out" / "scored.csv").exists():
            return {**out, "status": "NOT_RUN", "reason": (res.stderr or "; ".join(res.notes))[:300]}
        coefs, _ = read_coefficients(work / "out" / "coefficients.csv")
        scored = pd.read_csv(work / "out" / "scored.csv", keep_default_na=False, na_values=["", "NA"])
    base, cols = inputs.baseline, inputs.baseline.columns
    leg = {normalize_term(k): v for k, v in base.coefficients.items()}
    new = {normalize_term(k): v for k, v in coefs.items()}
    if set(leg) != set(new) or len(scored) != len(base.scored):
        return {**out, "status": "DIFFERENT", "reason": "terms or row counts differ from the frozen baseline"}
    b = base.scored.set_index(base.scored[cols.id].astype(str))
    s = scored.set_index(scored[cols.id].astype(str)).reindex(b.index)
    woe = [c for c in b.columns if c.upper().startswith(cols.woe_prefix.upper())]
    max_beta = max(abs(new[t] - leg[t]) for t in leg)
    max_p = float((s[cols.p_event].astype(float) - b[cols.p_event].astype(float)).abs().max())
    woe_same = all((s[c].astype(float) == b[c].astype(float)).all() for c in woe)
    score_same = bool((s[cols.score].astype(float) == b[cols.score].astype(float)).all())
    dec_same = bool((s[cols.decision].astype(str) == b[cols.decision].astype(str)).all())
    ok = woe_same and score_same and dec_same and max_beta <= tol.l1_atol and max_p <= tol.l2_atol
    return {
        **out,
        "status": "REPRODUCED" if ok else "DIFFERENT",
        "n_rows": int(len(scored)),
        "woe_identical": woe_same,
        "scores_identical": score_same,
        "decisions_identical": dec_same,
        "max_abs_coefficient_diff": max_beta,
        "max_abs_p_diff": max_p,
    }


# ------------------------------------------------------------------------------------------------
# Runs
# ------------------------------------------------------------------------------------------------


class RunOutcome(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    model_key: str
    run: ParityRun
    variant: str
    iteration: int
    status: Literal["PASS", "FAIL"]
    results: list[ParityResult]
    diagnosis: Diagnosis | None = None
    decisions_reversed: DecisionReversal | None = None
    rebuilt_coefficients: dict[str, float] = Field(default_factory=dict)
    rebuilt_std_errors: dict[str, float | None] = Field(default_factory=dict)
    port_sha256: str
    port: dict[str, Any] = Field(default_factory=dict)
    execution: dict[str, Any] = Field(default_factory=dict)
    approval: dict[str, Any] | None = None

    def level(self, level: ParityLevel) -> ParityResult | None:
        return next((r for r in self.results if r.level is level), None)


def require_fix_approval(approval: GateDecision | Mapping[str, Any] | None) -> GateDecision:
    """Gate 3 (C2): a named model developer approved (or edited and approved) the fix."""
    if approval is None:
        raise FixNotApproved(
            "a fixed or patched port runs only after a Gate 3 approval (C2, docs/RULES.md rule 4)"
        )
    gd = approval if isinstance(approval, GateDecision) else GateDecision.model_validate(dict(approval))
    if gd.gate is not Gate.G3 or gd.role is not Role.MD:
        raise FixNotApproved(f"the fix needs Gate G3 signed by the model developer, not {gd.gate}/{gd.role}")
    if gd.decision not in (GateDecisionKind.APPROVE, GateDecisionKind.EDIT) or not gd.reviewer.strip():
        raise FixNotApproved("the Gate 3 decision is not an approval by a named reviewer")
    return gd


def _read_inputs_frame(path: Path) -> pd.DataFrame | None:
    try:
        return pd.read_csv(path)
    except (OSError, ValueError):
        return None


def _cutoff(inputs: ParityInputs) -> float | None:
    if inputs.program.cutoff is not None:
        return inputs.program.cutoff
    scaling = inputs.baseline.scaling or {}
    value = scaling.get("cutoff")
    return float(value) if isinstance(value, int | float) else None


def _score(
    inputs: ParityInputs,
    out: PortOutput,
    *,
    run: ParityRun,
    tol: Tolerances,
    run_id: str | None,
    iteration: int | None,
) -> tuple[list[ParityResult], Diagnosis | None, DecisionReversal | None]:
    fit = out.result.mode == "fit"
    rebuilt_coefs = {c.term: c.estimate for c in out.result.coefficients} if fit else None
    rebuilt_se = (
        {c.term: c.std_error for c in out.result.coefficients if c.std_error is not None} if fit else None
    )
    cmp = build_comparison(
        inputs.baseline.scored,
        out.scored,
        run=run,
        columns=inputs.baseline.columns,
        legacy_coefficients=inputs.baseline.coefficients,
        rebuilt_coefficients=rebuilt_coefs,
    )
    results = evaluate(
        cmp,
        tol,
        run_id=run_id,
        iteration=iteration,
        positive=inputs.positive,
        legacy_se=inputs.baseline.std_errors,
        rebuilt_se=rebuilt_se,
    )
    diagnosis = None
    prog = inputs.program
    r_context: dict[str, Any] = {}
    if isinstance(prog, RProgram):
        r_context = {
            "cuts": prog.cuts,
            "legacy_bins": inputs.baseline.r_bins,
            "na_columns": [c.source for c in prog.cuts] + [f.source for f in prog.factors],
            "factors": [f.target for f in prog.factors],
            "language": "r",
        }
    if run_status(results) == "FAIL":
        diagnosis = diagnose(
            cmp,
            results,
            bins=inputs.program.bins,
            cutoff=_cutoff(inputs),
            sas_log=inputs.baseline.log_text,
            inputs=_read_inputs_frame(inputs.data_path),
            positive=inputs.positive,
            rebuilt_event=out.result.event_value,
            **r_context,
        )
    try:
        reversal = decisions_reversed(cmp, positive=inputs.positive)
    except KeyError:
        reversal = None
    return results, diagnosis, reversal


def _port_meta(out: PortOutput, porter_variant: str, version: str = PORTER_VERSION) -> dict[str, Any]:
    r = out.result
    return {
        "porter_version": version,
        "variant": porter_variant,
        "mode": r.mode,
        "response": r.response,
        "event_value": r.event_value,
        "n_rows": r.n_rows,
        "n_fit": r.n_fit,
        "method": r.method,
        "converged": r.converged,
        "iterations": r.iterations,
    }


def frozen_coefficients(inputs: ParityInputs, port: Any) -> dict[str, float]:
    """The legacy estimates for the port's terms (Run A scores with these)."""
    legacy = {normalize_term(k): v for k, v in inputs.baseline.coefficients.items()}
    missing = [t for t in port.model_terms if normalize_term(t) not in legacy]
    if missing:
        raise ValueError(f"baseline coefficients.csv has no estimate for: {missing}")
    return {t: legacy[normalize_term(t)] for t in port.model_terms}


def run_a(
    inputs: ParityInputs,
    *,
    variant: PortVariant | str = PortVariant.LITERAL,
    approval: GateDecision | Mapping[str, Any] | None = None,
    run_id: str | None = None,
    tolerances: Tolerances | None = None,
    timeout_s: float = 180.0,
) -> RunOutcome:
    """Run A: the generated scoring code with the frozen legacy coefficients (production candidate).

    A non-literal variant (the approved fix, when it changes the scoring code as R1 does) needs the
    Gate 3 approval, as Run B does.
    """
    tol = tolerances or load_tolerances()
    if PortVariant(variant) is not PortVariant.LITERAL:
        require_fix_approval(approval)
    port = port_program(inputs.program, variant)
    frozen = frozen_coefficients(inputs, port)
    out = execute_port(port.source, inputs.data_path, frozen=frozen, timeout_s=timeout_s)
    results, diagnosis, reversal = _score(
        inputs, out, run=ParityRun.A, tol=tol, run_id=run_id, iteration=None
    )
    return RunOutcome(
        model_key=inputs.model_key,
        run=ParityRun.A,
        variant=port.variant.value,
        iteration=1,
        status=run_status(results),  # type: ignore[arg-type]
        results=results,
        diagnosis=diagnosis,
        decisions_reversed=reversal,
        rebuilt_coefficients=frozen,
        port_sha256=port.sha256,
        port=_port_meta(out, port.variant.value, porter_version(inputs.program)),
        execution=out.execution,
    )


def run_b(
    inputs: ParityInputs,
    *,
    variant: PortVariant | str = PortVariant.LITERAL,
    source: str | None = None,
    approval: GateDecision | Mapping[str, Any] | None = None,
    iteration: int = 1,
    run_id: str | None = None,
    tolerances: Tolerances | None = None,
    timeout_s: float = 180.0,
) -> RunOutcome:
    """Run B: re-estimate on the DEV rows with the generated module and compare at L0–L4.

    ``variant="literal"`` is iteration 1 of the Redevelop stage. ``variant="corrected"`` (the
    deterministic G1 fix) or ``source=`` (an agent's patched module) need ``approval``: the Gate 3
    decision of a named model developer.
    """
    tol = tolerances or load_tolerances()
    if iteration < 1 or iteration > tol.max_iterations:
        raise IterationCapExceeded(
            f"iteration {iteration} is outside 1..{tol.max_iterations} (parity.yaml redevelop.max_iterations)"
        )
    approved: GateDecision | None = None
    if source is not None:
        label = "patched"
        approved = require_fix_approval(approval)
        code = source
    else:
        pv = PortVariant(variant)
        label = pv.value
        if pv is not PortVariant.LITERAL:
            approved = require_fix_approval(approval)
        code = port_program(inputs.program, pv).source
    sha = hashlib.sha256(code.encode("utf-8")).hexdigest()
    out = execute_port(code, inputs.data_path, timeout_s=timeout_s)
    if out.result.mode != "fit":
        raise PortExecutionError("Run B expects the module to fit the model, not to use frozen coefficients")
    results, diagnosis, reversal = _score(
        inputs, out, run=ParityRun.B, tol=tol, run_id=run_id, iteration=iteration
    )
    return RunOutcome(
        model_key=inputs.model_key,
        run=ParityRun.B,
        variant=label,
        iteration=iteration,
        status=run_status(results),  # type: ignore[arg-type]
        results=results,
        diagnosis=diagnosis,
        decisions_reversed=reversal,
        rebuilt_coefficients={c.term: c.estimate for c in out.result.coefficients},
        rebuilt_std_errors={c.term: c.std_error for c in out.result.coefficients},
        port_sha256=sha,
        port=_port_meta(out, label, porter_version(inputs.program)),
        execution=out.execution,
        approval=approved.model_dump(mode="json") if approved is not None else None,
    )


# ------------------------------------------------------------------------------------------------
# parity.json
# ------------------------------------------------------------------------------------------------


def _fmt(x: float | None) -> str | None:
    if x is None:
        return None
    return "0" if x == 0 else f"{x:.3g}" if abs(x) < 1e-3 or abs(x) >= 1e6 else f"{x:.6g}"


def _level_value(r: ParityResult) -> float | None:
    if r.level is ParityLevel.L4:
        return float(r.details.get("match_rate")) if "match_rate" in r.details else None
    return r.max_abs_diff


def _canonical(r: ParityResult, run_id: str | None) -> ParityResult:
    slug = parity_evidence_slug(r.run, r.level)
    return r.model_copy(
        update={"evidence_id": evidence_id(run_id, EvidenceType.PAR, slug) if run_id else None}
    )


def build_parity_json(
    inputs: ParityInputs,
    outcomes: Sequence[RunOutcome],
    *,
    run_id: str | None = None,
    tolerances: Tolerances | None = None,
    legacy_rerun: Mapping[str, Any] | None = None,
    checks: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The ``parity.json`` content for these outcomes (and the legacy rerun, when there was one).

    No clock and no writes, so the same outcomes always give the same dict. It reads
    ``config/parity.yaml`` only when ``tolerances`` is not passed.
    """
    tol = tolerances or load_tolerances()
    evidence: list[dict[str, Any]] = []

    def add(slug: str, title: str, value: Any, display: str | None = None, unit: str | None = None) -> None:
        evidence.append(
            {
                "id": evidence_id(run_id, EvidenceType.PAR, slug) if run_id else None,
                "slug": slug,
                "ref": f"PAR-{slug}",
                "title": title,
                "value": value,
                "display": display if display is not None else (None if value is None else str(value)),
                "unit": unit,
            }
        )

    runs: dict[str, Any] = {}
    for run in (ParityRun.A, ParityRun.B):
        its = sorted((o for o in outcomes if o.run is run), key=lambda o: o.iteration)
        if not its:
            continue
        final = its[-1]
        final_levels = [_canonical(r, run_id) for r in final.results]
        iterations = []
        for o in its:
            iterations.append(
                {
                    "iteration": o.iteration,
                    "variant": o.variant,
                    "status": o.status,
                    "port_sha256": o.port_sha256,
                    "port": o.port,
                    "execution": o.execution,
                    "levels": [r.model_dump(mode="json") for r in o.results],
                    "diagnosis": o.diagnosis.model_dump(mode="json") if o.diagnosis else None,
                    "decisions_reversed": o.decisions_reversed.model_dump() if o.decisions_reversed else None,
                    "approval": o.approval,
                    "rebuilt_coefficients": o.rebuilt_coefficients,
                }
            )
            if run is ParityRun.B:
                add(
                    f"B-IT{o.iteration}-STATUS",
                    f"Run B iteration {o.iteration} ({o.variant}) parity status",
                    o.status,
                )
                if o.decisions_reversed is not None:
                    n = o.decisions_reversed.n_reversed
                    add(
                        f"B-IT{o.iteration}-REVERSED",
                        f"Decisions Run B iteration {o.iteration} ({o.variant}) would reverse against the legacy model",
                        n,
                        f"{n:,}",
                        "decisions",
                    )
                if o.diagnosis is not None and o.diagnosis.primary is not None:
                    m = o.diagnosis.primary
                    add(
                        f"B-IT{o.iteration}-DIAGNOSIS",
                        f"Deterministic diagnosis of Run B iteration {o.iteration}",
                        m.gotcha_id,
                        f"{m.gotcha_id} (confidence {m.confidence:.2f})",
                    )
        runs[run.value] = {
            "status": final.status,
            "first_pass_status": its[0].status,
            "final_iteration": final.iteration,
            "levels": [r.model_dump(mode="json") for r in final_levels],
            "iterations": iterations,
        }
        add(f"{run.value}-STATUS", f"Run {run.value} parity status (final iteration)", final.status)
        for r in final_levels:
            value = _level_value(r)
            add(
                parity_evidence_slug(run, r.level),
                f"Run {run.value} {r.level.value} {r.metric}: {'pass' if r.passed else 'FAIL'}",
                value,
                _fmt(value),
                "match rate" if r.level is ParityLevel.L4 else "max abs diff",
            )
    if legacy_rerun is not None:
        s = legacy_rerun.get("status")
        dp = legacy_rerun.get("max_abs_p_diff")
        add(
            "LEGACY-RERUN",
            "Legacy R code rerun by Rscript in the sandbox against the frozen baseline",
            s,
            f"{str(s).lower()} (max |Δp| {_fmt(dp)})" if dp is not None else str(s).lower().replace("_", " "),
        )
    ho = (checks or {}).get("held_out")
    if ho:
        add(
            "HELDOUT-STATUS",
            f"Held-out split (seed {ho.get('seed')}) against the {ho.get('engine')}",
            ho["status"],
        )
        for lv in ho.get("levels") or []:
            r = ParityResult.model_validate(lv)
            value = _level_value(r)
            add(
                f"HELDOUT-{r.level.value}",
                f"Held-out split {r.level.value} {r.metric}: {'pass' if r.passed else 'FAIL'}",
                value,
                _fmt(value),
                "match rate" if r.level is ParityLevel.L4 else "max abs diff",
            )
    ec = (checks or {}).get("edge_cases")
    if ec:
        add("EDGE-STATUS", f"Edge cases against the {ec.get('engine')}", ec["status"])
        if "n_cases" in ec:
            add(
                "EDGE-MATCH",
                f"Edge cases where the port matches the {ec.get('engine')}",
                ec["n_match"],
                f"{ec['n_match']} of {ec['n_cases']}"
                + (f" · {ec['n_not_verified']} not verified against SAS" if ec.get("n_not_verified") else ""),
                "cases",
            )
    statuses = [v["status"] for v in runs.values()]
    overall = (
        "INCOMPLETE" if set(runs) != {"A", "B"} else "PASS" if all(s == "PASS" for s in statuses) else "FAIL"
    )
    metrics: dict[str, Any] = {}
    if "B" in runs:
        b = {r["level"]: r for r in runs["B"]["levels"]}
        if "L1" in b:
            metrics["parity.max_abs_beta_diff"] = b["L1"]["max_abs_diff"]
        if "L2" in b:
            metrics["parity.max_abs_pd_diff"] = b["L2"]["max_abs_diff"]
        if "L3" in b and b["L3"]["n_compared"]:
            metrics["parity.points_mismatch_rate"] = b["L3"]["n_mismatch"] / b["L3"]["n_compared"]
        if "L4" in b:
            metrics["parity.decision_agreement"] = b["L4"]["details"].get("match_rate")
    program = inputs.program
    return jsonable(
        {
            "schema": PARITY_JSON_SCHEMA,
            "model_key": inputs.model_key,
            "run_id": run_id,
            "status": {"overall": overall, **{k: v["status"] for k, v in runs.items()}},
            "tolerances": tol.as_dict(),
            "baseline": inputs.baseline.summary(),
            "legacy_program": {
                "entrypoint": program.main_name,
                "sha256": program.source_sha256,
                "language": "r" if isinstance(program, RProgram) else "sas",
                "not_ported": program.notes,
                "porter_version": porter_version(program),
            },
            "legacy_rerun": dict(legacy_rerun) if legacy_rerun is not None else None,
            "checks": dict(checks) if checks is not None else None,
            "runs": runs,
            "metrics": metrics,
            "kpis": {
                "run_b_first_pass": runs.get("B", {}).get("first_pass_status"),
                "run_b_iterations": runs.get("B", {}).get("final_iteration"),
            },
            "evidence": evidence,
        }
    )
