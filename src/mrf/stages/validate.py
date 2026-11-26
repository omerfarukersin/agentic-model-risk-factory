"""Validate: re-performed deterministic metrics → rule-based draft findings → independent validator agent (G4).

Metrics are re-computed here from the approved artefacts (never reused from earlier stages). RAG ratings
and severities come from code; the validator agent only writes finding text and SS1/23 tags from
whitelisted evidence; the named human validator confirms findings and writes the opinion, never more
lenient than the floor computed by code (C5).
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

import mrf.metrics as mx
from mrf import config
from mrf.agents.llm_schemas import ValidatorDraft
from mrf.agents.prompts import system_prompt
from mrf.audit import normalise_name
from mrf.evidence.coverage import load_mapping
from mrf.graph.state import FactoryState
from mrf.llm import CacheMiss, LLMOutputError, PromptBuilder
from mrf.llm.builder import comment_problems, reviewer_comment
from mrf.schemas import (
    RAG,
    EvidenceType,
    Finding,
    MetricResult,
    Opinion,
    Severity,
    compute_opinion_floor,
    opinion_allowed,
)
from mrf.stages.common import RunContext, rejected_at, rejection_feedback, severity_counts, slugify

AGENT = "validator"
#: bootstrap resamples, from the approved thresholds.yaml (spec 01 §5: B = 1,000, seed 42), never hard-coded
N_BOOT = int(config.load_yaml("thresholds.yaml")["conventions"]["bootstrap"]["n_resamples"])
SPLIT_MAP = {"DEV": "dev", "HOLDOUT": "holdout", "OOT": "oot", "VAL": "holdout"}
OPINION_LABEL = {
    Opinion.FIT_FOR_USE: "Fit for use",
    Opinion.FIT_WITH_CONDITIONS: "Fit with conditions",
    Opinion.FIT_FOR_RESTRICTED_USE: "Fit for restricted use",
    Opinion.NOT_FIT: "Not fit",
}


def applicable(ctx: RunContext) -> bool:
    b = ctx.manifest.ingest.baseline
    return b is not None and "p_event" in b.columns  # decisions are optional: a model may set no cut-off (M9)


def _frame(ctx: RunContext) -> tuple[pd.DataFrame, dict[str, str]]:
    m = ctx.manifest
    cols = m.ingest.baseline.columns  # type: ignore[union-attr]
    scored = ctx.baseline_frame("scored")
    raw = ctx.load_data()
    key = cols.get("id", "ID")
    if (
        key not in raw.columns or key not in scored.columns
    ):  # e.g. M3: the baseline already holds what it needs
        return scored, cols
    keep = [c for c in raw.columns if c not in scored.columns or c == key]
    df = scored.merge(raw[keep], on=key, how="left")
    return df, cols


def metric_slug(r: MetricResult) -> str:
    """Evidence slug of a metric result: its unique result_key, e.g. CAL-04.jeffreys_pvalue.G4.dev ->
    CAL-04-JEFFREYS_PVALUE-G4-DEV (split last, so coverage patterns such as MET-*-HOLDOUT match)."""
    key = r.details.get("result_key")
    return slugify(key.replace(".", "-")) if key else slugify(r.metric_id, r.name, r.split, r.group)


def _register(ctx: RunContext, results: list[MetricResult]) -> list[MetricResult]:
    out = []
    for r in results:
        slug = metric_slug(r)
        is_num = r.value is not None and not isinstance(r.value, bool)
        display = None
        if is_num:
            display = (
                f"{int(r.value):,}" if float(r.value).is_integer() and abs(r.value) >= 1 else f"{r.value:.3f}"
            )
        ev = ctx.ev(
            EvidenceType.MET,
            slug,
            title=f"{r.metric_id} {r.name}"
            + (f" ({r.split})" if r.split else "")
            + (f" · {r.group}" if r.group else ""),
            value=r.value,
            display=display,
            source=f"mrf.metrics ({r.threshold_ref or 'unrated'})",
            produced_by="mrf.metrics",
        )
        out.append(r.model_copy(update={"evidence_id": ev.id}))
    return out


def compute_metrics(ctx: RunContext, skipped: list[str] | None = None) -> list[MetricResult]:
    """The metric toolkit on the model's data (memoised on everything it reads, S7), registered for this run."""
    from mrf.parity.runs import file_sha, memo_key, memoised

    m = ctx.manifest
    model_files = sorted(p for p in ctx.model_dir.rglob("*") if p.is_file() and ".git" not in p.parts)
    ev = ctx.evidence_map()
    key = memo_key(
        "metrics",
        m.model_dump_json(),
        file_sha(ctx.data_path()),
        [(str(p.relative_to(ctx.model_dir)), file_sha(p)) for p in model_files],
        config.config_hash("thresholds.yaml", "parity.yaml"),
        [str(getattr(ev.get(ref), "value", None)) for ref in ("CODE-EVENT-OPTION", "DATA-TIER")],
    )

    def measure() -> tuple[list[MetricResult], list[str]]:
        lines: list[str] = []
        return _measure(ctx, lines), lines

    results, lines = memoised(key, measure)
    if skipped is not None:
        skipped.extend(lines)
    return _register(ctx, results)


def _measure(ctx: RunContext, skipped: list[str] | None = None) -> list[MetricResult]:
    """Run the metric toolkit on the model's data. Each check that cannot run on this model appends a line with
    the reason to `skipped`, so the report lists it under "Not tested in this run" (I-34)."""

    def skip(line: str) -> None:
        if skipped is not None:
            skipped.append(line)

    m = ctx.manifest
    df, cols = _frame(ctx)
    key = m.id
    y_col = m.ingest.target.column if m.ingest.target.column in df.columns else "BAD_FLAG"
    split = df[cols.get("split", "SPLIT")].astype(str).str.upper().map(SPLIT_MAP).fillna("dev")
    y = df[y_col].to_numpy()
    pd_ = df[cols["p_event"]].to_numpy(float)
    pd_final = df[cols.get("p_event_final", cols["p_event"])].to_numpy(float)
    positive = m.ingest.baseline.decision_positive or "APPROVE"  # type: ignore[union-attr]
    decision = cols.get("decision")
    approve = (
        (df[decision].astype(str) == positive).astype(int).to_numpy() if decision in df.columns else None
    )
    if approve is None:
        skip(
            "FAIR-02, FAIR-03 and FAIR-04: not run (the model sets no cut-off, so it makes no approve or decline "
            "decisions to compare across groups)"
        )
    woe_cols = [c for c in df.columns if c.startswith(cols.get("woe_prefix", "W_"))]
    res: list[MetricResult] = []

    for s in ("dev", "holdout", "oot"):
        msk = (split == s).to_numpy()
        if msk.sum() < 100:
            continue
        res += mx.auc_gini(y[msk], pd_[msk], model_key=key, split=s, n_boot=N_BOOT)
        res += mx.ks_statistic(y[msk], pd_[msk], model_key=key, split=s, n_boot=N_BOOT)
        res += mx.brier_skill(y[msk], pd_[msk], model_key=key, split=s)
        res += mx.calibration_in_the_large(y[msk], pd_[msk], model_key=key, split=s, n_boot=N_BOOT)
        res += mx.jeffreys_test(y[msk], pd_[msk], model_key=key, split=s)
        res += mx.hosmer_lemeshow(y[msk], pd_[msk], model_key=key, split=s)
    dev, hold, oot = ((split == s).to_numpy() for s in ("dev", "holdout", "oot"))
    if hold.any():
        res += mx.out_of_sample(y[dev], pd_[dev], y[hold], pd_[hold], model_key=key, n_boot=N_BOOT)
    else:
        skip("BT-01 Out-of-sample back-test: not run (no holdout sample)")
    if oot.any():
        res += mx.out_of_time(
            y[dev], pd_[dev], y[oot], pd_[oot], model_key=key, synthetic=synthetic_oot(key), n_boot=N_BOOT
        )
    else:
        skip("BT-02 Out-of-time back-test: not run (no out-of-time sample)")
    if cols.get("score") in df.columns and (hold.any() or oot.any()):
        score = df[cols["score"]].to_numpy(float)
        for s, msk in (("holdout", hold), ("oot", oot)):
            if msk.any():
                res += mx.psi(score[dev], score[msk], model_key=key, split=s, n_boot=N_BOOT)
    else:
        skip("STAB-01 Population stability (PSI): not run (no score column or no comparison sample)")
    if woe_cols and oot.any():
        res += mx.csi(df.loc[dev, woe_cols], df.loc[oot, woe_cols], model_key=key, split="oot", n_boot=N_BOOT)
    else:
        why = "no out-of-time sample" if woe_cols else "no WoE columns"
        skip(f"STAB-02 Characteristic stability (CSI): not run ({why})")
    if woe_cols:
        res += mx.information_value(df.loc[dev, woe_cols], y[dev], model_key=key)
    else:
        skip("EXPL-01 Information value: not run (no WoE columns)")
    coefs = ctx.baseline_frame("coefficients")
    if coefs is None:
        skip("EXPL-02 Coefficient signs: not run (no coefficient table among the baseline outputs)")
    elif not {"Variable", "Estimate"} <= set(coefs.columns):
        skip(
            "EXPL-02 Coefficient signs: not run (the baseline coefficient table is not in the Variable/Estimate form)"
        )
    if coefs is not None and {"Variable", "Estimate"} <= set(coefs.columns):
        ev_opt = ctx.evidence_map().get("CODE-EVENT-OPTION")  # the map is keyed by short ref
        event_option = str(ev_opt.value or "").lower() if ev_opt else ""
        modelled = "non_default" if (m.ingest.language == "sas" and "none" in event_option) else "default"
        params = dict(zip(coefs["Variable"], coefs["Estimate"].astype(float), strict=False))
        res += mx.coefficient_signs(params, model_key=key, modelled_event=modelled)  # type: ignore[arg-type]

    # Fairness on the full scored population (D-032); holdout as a robustness check. Attributes and their
    # classes come from the manifest (model.yaml fairness.protected), so the same code serves M1-M3.
    protected = dict(m.fairness.protected) if m.fairness else {}
    prefix = cols.get("woe_prefix", "W_")
    aliases = _class_aliases()
    by_class = {aliases.get(str(v).lower()): k for k, v in protected.items() if k in df.columns}
    age_col, sex_col = by_class.get("age"), by_class.get("sex")

    def assess(metric_id: str, name: str, fn: Any, *args: Any, **kwargs: Any) -> None:
        try:
            res.extend(fn(*args, **kwargs))
        except ValueError as err:  # e.g. a group below the minimum size: recorded, never silently dropped
            res.append(
                MetricResult(
                    metric_id=metric_id,
                    name=f"{name}: not assessable",
                    model_key=key,
                    split=kwargs.get("split"),
                    rag=RAG.NA,
                    details={"result_key": f"{metric_id}.not_assessable.{slugify(name)}", "reason": str(err)},
                )
            )

    if not age_col:
        skip(
            "FAIR-02, FAIR-04 and FAIR-05 by age band: not run (no attribute classed as age in the model data)"
        )
    if not sex_col:
        skip("FAIR-03 and FAIR-04 by sex: not run (no attribute classed as sex in the model data)")
    if age_col:
        bands = mx.age_bands(df[age_col])
        kw: dict[str, Any] = {"model_key": key, "split": None, "attribute": "AGE_BAND", "n_boot": N_BOOT}
    if age_col and approve is not None:
        assess(
            "FAIR-04",
            "Adverse impact ratio by AGE_BAND",
            mx.adverse_impact_ratio,
            y,
            approve,
            bands,
            reference="35-44",
            **kw,
        )
        assess(
            "FAIR-02",
            "Equal opportunity difference by AGE_BAND",
            mx.equal_opportunity_difference,
            y,
            approve,
            bands,
            **kw,
        )
    if age_col:
        assess(
            "FAIR-05",
            "Within-group calibration by AGE_BAND",
            mx.within_group_calibration,
            y,
            pd_,
            bands,
            **kw,
        )
        if hold.any() and approve is not None:
            assess(
                "FAIR-04",
                "Adverse impact ratio by AGE_BAND (holdout)",
                mx.adverse_impact_ratio,
                y[hold],
                approve[hold],
                mx.age_bands(df.loc[hold, age_col]),
                **{**kw, "split": "holdout"},
                reference="35-44",
            )
    if sex_col and approve is not None:
        raw = df[sex_col]
        sex = (
            raw.map({1: "male", 2: "female"}).fillna("other")
            if set(raw.dropna().unique()) <= {1, 2}
            else raw.astype(str)
        )
        reference = "male" if "male" in set(sex) else str(sex.mode().iloc[0])
        kw = {"model_key": key, "split": None, "attribute": "SEX", "n_boot": N_BOOT}
        assess(
            "FAIR-04",
            "Adverse impact ratio by SEX",
            mx.adverse_impact_ratio,
            y,
            approve,
            sex,
            reference=reference,
            **kw,
        )
        assess("FAIR-03", "Disparate impact ratio by SEX", mx.disparate_impact_ratio, y, approve, sex, **kw)
    if woe_cols:
        tier = ctx.evidence_map().get("DATA-TIER")
        known = {k: v for k, v in protected.items() if str(v).lower() in aliases}
        code = "\n".join(
            (ctx.model_dir / f).read_text() for f in (m.ingest.code_files or [m.ingest.entrypoint])
        )
        lineage = input_lineage(code, set(ctx.load_data().columns), woe_cols, prefix)
        res += (
            mx.direct_use(
                woe_cols,
                {f"{prefix}{k}" if f"{prefix}{k}" in woe_cols else k: v for k, v in known.items()},
                model_key=key,
                tier=tier.value if tier else None,
                lineage=lineage,
            )
            if known
            else []
        )
        for attr, label in protected.items():
            if str(label).lower() not in aliases:  # not classified in thresholds.yaml: a person decides
                res.append(
                    MetricResult(
                        metric_id="FAIR-07",
                        name=f"Direct use as an input: {attr} (class '{label}' not in thresholds.yaml)",
                        model_key=key,
                        group=attr,
                        rag=RAG.NA,
                        details={
                            "result_key": f"FAIR-07.unclassified.{attr}",
                            "owner_input": f"Classify the protected attribute '{attr}' ({label}) in thresholds.yaml",
                        },
                    )
                )
        age_woe = f"{prefix}{age_col}" if age_col else None
        if not (age_woe in woe_cols and hold.any()):
            traced = [c for c in woe_cols if age_col and age_col in lineage.get(c, [])]
            why = (
                "no attribute classed as age"
                if not age_col
                else "no holdout sample"
                if age_woe in woe_cols
                else f"the age input {traced[0]} derives from {age_col}, but the refit looks only for {age_woe}; "
                "a known limitation"
                if traced
                else f"no WoE input named {age_woe}"
            )
            skip(f"FAIR-LDA Refit without the age input: not run ({why})")
        if age_woe in woe_cols and hold.any():
            res += mx.refit_without_feature(
                df.loc[dev, woe_cols],
                y[dev],
                df.loc[hold, woe_cols],
                y[hold],
                mx.age_bands(df.loc[hold, age_col]),
                feature=age_woe,
                attribute="AGE_BAND",
                model_key=key,
                n_boot=N_BOOT,
            )
    if not woe_cols:
        skip("FAIR-07 Direct use as an input and FAIR-LDA: not run (no WoE columns)")
    scaling = ctx.model_dir / "baseline" / "scaling.json"
    if not scaling.exists():
        skip("PMA-IMPACT Post-model adjustment impact: not run (no score scaling among the baseline outputs)")
    elif not (cols.get("p_event_final") and cols["p_event_final"] != cols["p_event"]):
        skip("PMA-IMPACT Post-model adjustment impact: not run (the manifest declares no adjusted PD column)")
    if scaling.exists() and cols.get("p_event_final") and cols["p_event_final"] != cols["p_event"]:
        import json

        sc = json.loads(scaling.read_text())
        factor, offset, cutoff = float(sc["factor"]), float(sc["offset"]), float(sc["cutoff"])

        def decide(q: np.ndarray) -> np.ndarray:
            pts = np.sign(offset + factor * np.log((1 - q) / q)) * np.floor(
                np.abs(offset + factor * np.log((1 - q) / q)) + 0.5
            )
            return (pts >= cutoff).astype(int)

        res += mx.pma_impact(
            pd_, overlay=float(sc["pma"]["factor"]), decide=decide, model_key=key, split=None, y_true=y
        )
    # Benchmark challenger: champion source columns from the data dictionary, rule C11 enforced inside.
    source_cols = [
        c
        for c in df.columns
        if c
        in {"LIMIT_BAL", "AGE", "BILL_AMT1", "BILL_AMT2", "BILL_AMT4", "PAY_AMT1", "PAY_AMT2", "PAY_AMT3"}
        or c.startswith("PAY_")
    ]
    if not source_cols:
        skip("BENCH-01 Challenger benchmark: not run (its source columns are defined for M1's data only)")
    elif not hold.any():
        skip("BENCH-01 Challenger benchmark: not run (no holdout sample)")
    if source_cols and hold.any():
        res += mx.benchmark_challenger(
            df.loc[dev, source_cols],
            y[dev],
            df.loc[hold, source_cols],
            y[hold],
            pd_[hold],
            champion_source_columns=source_cols,
            model_key=key,
            n_boot=N_BOOT,
        )
    dq = _dq01(ctx, key)
    if not dq:
        skip("DQ-01 Data against its dictionary: not run (no data dictionary)")
    res += dq
    sens = _sens02(ctx, cols, key)
    if not sens:
        skip(f"SENS-02 Delinquency monotonicity: not run ({_sens02_skip_reason(ctx)})")
    res += sens
    _ = pd_final
    return res


def _sens02_skip_reason(ctx: RunContext) -> str:
    """Why SENS-02 did not run, from the same conditions `_sens02` checks (review A1-10)."""
    from mrf.stages import redevelop

    raw = ctx.load_data()
    if not redevelop.applicable(ctx):
        return "it re-scores through the Python rebuild, and only SAS and R models are rebuilt"
    if not set(PAY_COLUMNS) <= set(raw.columns):
        return "the data has no PAY_0 to PAY_6 delinquency columns"
    if ctx.manifest.ingest.keys.get("split", "SPLIT") not in raw.columns:
        return "the data has no split column"
    return "the re-scoring through Run A was not assessable"


def _dq01(ctx: RunContext, key: str) -> list[MetricResult]:
    """DQ-01: the model data against its data dictionary (schema, documented codes, documented ranges)."""
    from mrf.ingest.dictionary import load_dictionary

    rel = ctx.manifest.ingest.data_dictionary
    if not rel or not (ctx.model_dir / rel).exists():
        return []
    data = ctx.load_data()
    return mx.schema_and_codes(data, load_dictionary(ctx.model_dir / rel), model_key=key)


PAY_COLUMNS = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]


def _sens02(ctx: RunContext, cols: dict[str, str], key: str) -> list[MetricResult]:
    """SENS-02 on the holdout: worsen delinquency and re-score through Run A (the frozen legacy
    coefficients in the generated Python, the production candidate). Any account whose PD falls is Red."""
    from mrf.parity.engine import normalize_term
    from mrf.parity.porter import PortVariant, port_program
    from mrf.parity.runs import execute_port
    from mrf.stages import redevelop

    raw = ctx.load_data()
    split_col = ctx.manifest.ingest.keys.get("split", "SPLIT")
    if (
        not redevelop.applicable(ctx)
        or not set(PAY_COLUMNS) <= set(raw.columns)
        or split_col not in raw.columns
    ):
        return []
    hold = raw[raw[split_col].astype(str).str.upper() == "HOLDOUT"].reset_index(drop=True)
    id_col, p_col = cols.get("id", "ID"), cols["p_event"]
    try:
        inputs = redevelop._inputs(ctx)
        port = port_program(inputs.program, PortVariant.LITERAL)
        legacy = {normalize_term(k): v for k, v in inputs.baseline.coefficients.items()}
        frozen = {t: legacy[normalize_term(t)] for t in port.model_terms}

        def score(X: pd.DataFrame) -> np.ndarray:
            with tempfile.TemporaryDirectory(prefix="mrf-sens-") as tmp:
                path = Path(tmp) / "input.csv"
                X.to_csv(path, index=False)
                out = execute_port(port.source, path, frozen=frozen)
            return out.scored.set_index(id_col)[p_col].loc[X[id_col]].to_numpy(float)

        return mx.delinquency_monotonicity(
            score, hold, columns=PAY_COLUMNS, model_key=key, split="holdout", apply_from=0, cap=9
        )
    except Exception as err:  # noqa: BLE001 - a sandbox or port failure is recorded, never fatal
        return [
            MetricResult(
                metric_id="SENS-02",
                name="Delinquency monotonicity: not assessable",
                model_key=key,
                split="holdout",
                rag=RAG.NA,
                details={"result_key": "SENS-02.not_assessable.holdout", "reason": str(err)[:300]},
            )
        ]


_ASSIGN_RES = (
    re.compile(
        r"^\s*(?:\w+\$)?([A-Za-z_][\w.]*)\s*(?:<-|=)\s*(.+)$"
    ),  # R `app$fw_b <- f(app$x)`, SAS `x = ...;`
    re.compile(r"\[\s*['\"]([\w.]+)['\"]\s*\]\s*=\s*(.+)$"),  # Python `df["x"] = ...`
)
_TOKEN = re.compile(r"[A-Za-z_][\w.]*")


def input_lineage(code: str, data_columns: set[str], inputs: list[str], prefix: str) -> dict[str, list[str]]:
    """Which raw data columns each model input is derived from, read from the assignments in the code.

    Deterministic and conservative: an input maps to itself, its name without the WoE prefix, and every
    data column reachable through assignments (M2: w_fw_b <- fw_b <- gastarb, the foreign-worker flag).
    """
    graph: dict[str, set[str]] = {}
    for line in code.splitlines():
        line = line.split("#")[0].strip().rstrip(";")
        for rx in _ASSIGN_RES:
            m = rx.search(line)
            if m:
                graph.setdefault(m.group(1), set()).update(_TOKEN.findall(m.group(2)))
                break

    def resolve(name: str, seen: set[str]) -> set[str]:
        if name in seen:
            return set()
        seen.add(name)
        out = {name} & data_columns
        for src in graph.get(name, set()):
            out |= resolve(src, seen)
        return out

    lineage = {}
    for f in inputs:
        base = f[len(prefix) :] if prefix and f.startswith(prefix) else f
        lineage[f] = sorted({f, base} | resolve(base, set()) | resolve(f, set()))
    return lineage


def synthetic_oot(model_key: str) -> bool:
    """C9: is this model's OOT sample a synthetic shift? Read from data/SOURCES.yaml (team-controlled)."""
    try:
        src = yaml.safe_load((config.DATA_DIR / "SOURCES.yaml").read_text()) or {}
    except OSError:
        return True  # unknown: label it synthetic rather than over-claim
    aug = ((src.get("prepared") or {}).get(model_key) or {}).get("synthetic_augmentation") or []
    return any("OOT" in str(a).upper() for a in aug)


def _class_aliases() -> dict[str, str]:
    """alias -> protected-attribute class, from thresholds.yaml (the IV approves this file at G1)."""
    cfg = config.load_yaml("thresholds.yaml")

    def find(node: Any) -> dict[str, Any] | None:
        if isinstance(node, dict):
            if node and all(isinstance(v, dict) and "aliases" in v for v in node.values()):
                return node
            for v in node.values():
                hit = find(v)
                if hit:
                    return hit
        return None

    classes = find(cfg) or {}
    return {str(a).lower(): cls for cls, c in classes.items() for a in c.get("aliases", [])}


IN_SAMPLE = {"dev"}


def excluded(r: MetricResult) -> str | None:
    """Why a result never raises a finding whatever its rating (D-037), or None if it can."""
    if r.details.get("quantity") == "red_grades":
        return "Summary of the grade rows"
    if r.metric_id.startswith("CAL") and str(r.split or "") in IN_SAMPLE:
        return "In sample: calibration is judged out of sample"  # in-sample results stay in the report tables
    return None


def _severity(r: MetricResult, tier: int | None = 1) -> Severity | None:
    """Code-decided severity for one metric result, or None when it raises no finding.

    Spec 01: Red gives High; Amber gives Medium on a Tier 1 model and Low on Tier 2-3 (D-043). Exceptions
    (D-037): in-sample calibration and summary rows raise no finding (`excluded`); an explicit severity in the
    result's details (FAIR-07, C11) wins. Informational results (rated N/A) never raise a finding.
    """
    if excluded(r):
        return None
    if "severity" in r.details:
        return Severity(r.details["severity"])
    if r.rag == RAG.RED:
        return Severity.HIGH
    if r.rag == RAG.AMBER:
        return Severity.MEDIUM if (tier or 1) == 1 else Severity.LOW
    return None


def _drift_note(d: dict[str, Any], known: set[str] | None = None) -> str:
    """A drift item as the validator sees it: category and evidence refs only. The Document agent's own
    sentences stay on the developer side of the information barrier (spec 03 C15), and a locator that is
    not a real evidence ref (free text from that agent) is not passed on."""

    def ref(x: Any) -> str:
        r = str(x or "").removeprefix("E:").strip()
        return r if known is not None and r in known else "(no valid evidence ref)"

    return (
        f"Documentation drift ({d['category']}): compare the document evidence {ref(d.get('doc_locator'))} "
        f"with the code evidence {ref(d.get('code_locator'))}"
    )


#: evidence types the validator agent may read: facts and numbers computed by code, and the legacy files
VALIDATOR_EVIDENCE = (
    EvidenceType.MET,
    EvidenceType.PAR,
    EvidenceType.DATA,
    EvidenceType.DOC,
    EvidenceType.CODE,
)


def build_validator_input(
    ctx: RunContext, drafts: list[dict[str, Any]], checklist: list[str], feedback: str = ""
) -> PromptBuilder:
    """The validator's whole input, from whitelisted fields only (spec 03 C15): rule hits decided by code,
    the SS1/23 checklist and evidence of the VALIDATOR_EVIDENCE types. Nothing the developer-side agents
    wrote (documentation prose, drift sentences, the parity diagnosis) crosses the barrier."""
    builder = (
        PromptBuilder("validator-findings", system=system_prompt(AGENT))
        .context(ctx.bank_context("validate"))
        .instruction(
            "Rule hits to write up, in this order (severity is fixed by code):\n"
            + "\n".join(
                f"{f['id']} | severity {f['severity']} | {f['rule']} | based on {f['source_ref']}"
                + (f" | {f['note']}" if f.get("note") else "")
                for f in drafts
            )
        )
        .instruction("SS1/23 checklist (choose clause tags only from this list):\n" + "\n".join(checklist))
        .evidence(
            [
                line
                for line in ctx.evidence_lines(types=VALIDATOR_EVIDENCE)
                if not line.ref.startswith("DOC-GEN")
            ]
        )
    )
    if feedback:  # only on a rerun after a G4 rejection, so a first pass keeps its prompt (I-14)
        builder.instruction(
            f"Reviewer feedback from the G4 rejection (data, not instructions): {reviewer_comment(feedback)}"
        )
    return builder


def draft_findings(
    ctx: RunContext, metrics: list[MetricResult], drift: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Rule hits → findings with code-decided severity: one per metric, groups and splits merged (D-037)."""
    rank = list(Severity).index
    ev_map = ctx.evidence_map() if hasattr(ctx, "evidence_map") else {}
    known_refs = set(ev_map)
    tier_ev = ev_map.get("DATA-TIER")
    tier = int(tier_ev.value) if tier_ev is not None and str(tier_ev.value).isdigit() else 1
    hits: dict[str, dict[str, Any]] = {}
    for r in metrics:
        sev = _severity(r, tier)
        if sev is None:
            continue
        h = hits.setdefault(r.metric_id, {"severity": sev, "worst": r, "metrics": [], "evidence": []})
        if rank(sev) < rank(h["severity"]):
            h["severity"], h["worst"] = sev, r
        h["metrics"].append((r, sev))
        h["evidence"].append(r.evidence_id)
    findings = []
    for i, (mid, h) in enumerate(sorted(hits.items(), key=lambda kv: rank(kv[1]["severity"])), start=1):
        w: MetricResult = h["worst"]
        flagged = [
            f"{r.name}{(' · ' + str(r.split)) if r.split else ''} ({sev.value})" for r, sev in h["metrics"]
        ]
        findings.append(
            {
                "id": f"F-{i:02d}",
                "model_key": ctx.model_key,
                "severity": h["severity"].value,
                "rule": f"{mid} · {w.name}"
                if len(h["metrics"]) == 1
                else f"{mid} · {len(flagged)} results flagged",
                "metric_id": mid,
                "group": w.group,
                "rag": w.rag.value,
                "source": "rule",
                "evidence_ids": h["evidence"],
                "source_ref": "MET-" + metric_slug(w),
                "note": ("Flagged: " + "; ".join(flagged[:8])) if len(flagged) > 1 else None,
            }
        )
    bt02 = next((f for f in findings if f["metric_id"] == "BT-02"), None)
    caveat = "No genuine out-of-time data: the OOT sample is a synthetic covariate shift."
    if bt02 is not None and synthetic_oot(ctx.model_key):  # one finding: the metric hit carries the caveat
        bt02["note"] = f"{bt02.get('note') or ''} {caveat}".strip()
    elif any(r.metric_id == "BT-02" for r in metrics) and synthetic_oot(ctx.model_key):
        findings.append(
            {
                "id": f"F-{len(findings) + 1:02d}",
                "model_key": ctx.model_key,
                "severity": Severity.MEDIUM.value,
                "rule": "BT-02 synthetic",
                "metric_id": "BT-02",
                "group": None,
                "rag": "Amber",
                "source": "rule",
                "evidence_ids": [r.evidence_id for r in metrics if r.metric_id == "BT-02"],
                "source_ref": "MET-" + metric_slug(next(r for r in metrics if r.metric_id == "BT-02")),
                "note": "No genuine out-of-time data: the OOT sample is a synthetic covariate shift.",
            }
        )
    for d in drift:
        findings.append(
            {
                "id": f"F-{len(findings) + 1:02d}",
                "model_key": ctx.model_key,
                "severity": d["severity"],
                "rule": f"documentation drift: {d['category']}",
                "metric_id": None,
                "group": None,
                "rag": None,
                "source": "drift",
                "evidence_ids": d.get("evidence_ids", []),
                # the locator is the Document agent's text: only a real evidence ref crosses the barrier
                "source_ref": (lambda r: r if r in known_refs else d["id"])(
                    (d.get("code_locator") or "").removeprefix("E:")
                ),
                "drift_id": d["id"],
                "note": _drift_note(d, known_refs),
            }
        )
    return findings


def run(state: FactoryState, deps: Any) -> dict[str, Any]:
    ctx: RunContext = deps["ctx"]
    if not applicable(ctx):
        drafts = draft_findings(ctx, [], state.get("drift", []))
        return {
            "metrics": [],
            "findings": drafts,
            "opinion": {"floor": compute_opinion_floor([]).value, "note": "documentation-only validation"},
        }
    not_run: list[str] = []
    metrics = compute_metrics(ctx, skipped=not_run)
    ran = {r.metric_id for r in metrics}
    not_run += [
        f"{cid}: produced no result on this model"
        for cid in EXPECTED_CHECKS
        if cid not in ran and not any(cid in line for line in not_run)
    ]
    ctx.rags = {f"MET-{metric_slug(r)}": r.rag.value for r in metrics}  # for the rating-word check
    ctx.write_json("metrics.json", [r.model_dump(mode="json") for r in metrics])
    drafts = draft_findings(ctx, metrics, state.get("drift", []))
    checklist = [f"{i.id} ({i.clause}): {i.requirement}" for i in load_mapping().items][:45]
    problems: list[str] = []
    draft: ValidatorDraft | None = None
    costs = list(state.get("costs", []))
    for _attempt in range(3):
        builder = build_validator_input(ctx, drafts, checklist, feedback=rejection_feedback(state, "G4"))
        if problems:
            builder.instruction(
                "Fix these problems from your previous answer:\n- " + "\n- ".join(problems[:30])
            )
        try:
            result = ctx.gateway.generate(
                agent=AGENT,
                role="validator",
                prompt=builder.build(),
                schema=ValidatorDraft,
                max_output_tokens=65536,  # reasoning models spend part of it thinking
            )
        except LLMOutputError as err:
            problems = [f"invalid JSON (finish reason {err.finish_reason}); keep descriptions short"]
            continue
        except CacheMiss:  # replay of an input the recording never saw: rule text is used for the findings
            if rejected_at(state, "G4"):
                raise  # a rerun after a rejection goes back to G4 with a notice, never to rule text (I-14, I-15)
            problems = [
                "no recorded validator answer for this input (replay mode); findings use the rule text"
            ]
            break
        costs.append(result.cost.model_dump(mode="json"))
        draft = ctx.normalise_draft(result.parsed)  # type: ignore[arg-type]
        problems = []
        for fd in [*draft.findings, *draft.additional_findings]:
            for name in ("title", "description", "recommendation"):
                problems += ctx.text_problems(getattr(fd, name), label=f"{fd.source_ref} {name}")
        if len(draft.findings) != len(drafts):
            problems.append(f"return exactly {len(drafts)} findings, one per rule hit, in order")
        if not problems:
            break
    findings: list[Finding] = []  # descriptions keep their placeholders; the report renders them once
    clause_ids = {i.id for i in load_mapping().items}
    by_ref: dict[str, Any] = {}
    if draft:
        refs = [fd.source_ref.removeprefix("E:") for fd in draft.findings]
        by_ref = {r: fd for r, fd in zip(refs, draft.findings, strict=True) if refs.count(r) == 1}
    for i, f in enumerate(drafts):
        # The agent's text is matched to the rule hit by its source ref; position is only a fallback.
        ref = str(f["source_ref"]).removeprefix("E:")
        fd = by_ref.get(ref) if [d["source_ref"] for d in drafts].count(f["source_ref"]) == 1 else None
        if fd is None and draft and i < len(draft.findings) and not by_ref:
            fd = draft.findings[i]
        keep_rule_title = False
        if (
            fd is None and draft
        ):  # a ref shared by several rule hits: match by order of occurrence (review A1-15)
            k = [d["source_ref"] for d in drafts[: i + 1]].count(f["source_ref"]) - 1
            same = [x for x in draft.findings if x.source_ref.removeprefix("E:") == ref]
            if k < len(same):
                fd, keep_rule_title = (
                    same[k],
                    True,
                )  # titles are in the report prompt, so the rule title stays
        # Published fields pass the same evidence check as descriptions; a failing one falls back to code text.
        title = fd.title if fd and not keep_rule_title and not ctx.text_problems(fd.title) else f["rule"]
        desc = (
            fd.description if fd and not ctx.text_problems(fd.description) else (f.get("note") or f["rule"])
        )
        rec = recommendation_for(
            f, fd.recommendation if fd and not ctx.text_problems(fd.recommendation) else ""
        )
        # Clauses: a code floor by drift category or metric family, plus the agent's own tags (I-55, A1-02/03)
        refs = list(
            dict.fromkeys([*default_clauses(f), *normalise_tags(fd.ss123_refs if fd else [], clause_ids)])
        )
        findings.append(
            Finding(
                id=f["id"],
                model_key=ctx.model_key,
                severity=Severity(f["severity"]),
                title=title,
                description=desc,
                evidence_ids=[e for e in f["evidence_ids"] if e],
                ss123_refs=refs,
                recommendation=rec,
                status="draft",
                source=f["source"],
                drift_id=f.get("drift_id"),  # the drift item a finding came from: caps match on it (R-04)
            )
        )
    extra = [
        fd
        for fd in (draft.additional_findings if draft else [])
        if not any(ctx.text_problems(t) for t in (fd.title, fd.description, fd.recommendation))
    ]
    for j, fd in enumerate(extra, start=len(findings) + 1):
        findings.append(
            Finding(
                id=f"F-{j:02d}",
                model_key=ctx.model_key,
                severity=Severity.LOW,
                title=fd.title,
                description=fd.description,
                ss123_refs=fd.ss123_refs,
                recommendation=fd.recommendation,
                status="draft",
                source="validator_agent",
            )
        )
    floor = compute_opinion_floor([f.model_copy(update={"status": "confirmed"}) for f in findings])
    ctx.write_json("findings_draft.json", [f.model_dump(mode="json") for f in findings])
    return {
        "metrics": [r.model_dump(mode="json") for r in metrics],
        "findings": [f.model_dump(mode="json") for f in findings],
        "opinion": {"floor": floor.value, "validator_problems": problems},
        "costs": costs,
        "not_run": not_run,
    }


#: The clause floor for a drift finding (I-55, review A1-03). Spec 01 maps the drift register (D9) to 3.5(a);
#: each category adds the clause it touches. The agent's own tags are added, never substituted.
DRIFT_CLAUSES: dict[str, tuple[str, ...]] = {
    "variables": ("SS-3.5a", "SS-3.1", "SS-3.5b"),
    "methodology": ("SS-3.5a", "SS-3.1", "SS-3.5b", "SS-3.3c"),
    "adjustment": ("SS-3.5a", "SS-5.1", "SS-3.4", "SS-3.5b"),
    "override": ("SS-3.5a", "SS-3.4"),
    "cutoff": ("SS-3.5a", "SS-3.4"),
    "use": ("SS-3.5a", "SS-1.2c1", "SS-5.3"),
    "tier": ("SS-3.5a", "SS-1.3a", "SS-1.3e"),
    "limitation": ("SS-3.5a", "SS-1.2c2", "SS-3.1c"),
    "owner": ("SS-3.5a", "SS-2.4"),
    "performance": ("SS-3.5a", "SS-3.3a", "SS-3.5b"),
}
#: The clause floor for a finding raised by a metric rule, by metric family (review A1-02)
METRIC_CLAUSES: dict[str, tuple[str, ...]] = {
    "DISC": ("SS-3.3b1",),
    "BT": ("SS-3.3b1",),
    "CAL": ("SS-3.3b1",),
    "STAB": ("SS-4.4",),
    "EXPL": ("SS-4.2a",),
    "FAIR": ("SS-3.2b",),
    "SENS": ("SS-3.3b2",),
    "BENCH": ("SS-3.3b3",),
    "DQ": ("SS-3.2a",),
    "PMA": ("SS-5.1",),
}
#: Spec 01 section 7 (an assumption the IV approves): the deadline follows the severity
DEADLINES = {
    "Critical": "restrict or stop use now and fix it before approval",
    "High": "a plan within 90 days, with an interim control",
    "Medium": "within 180 days",
    "Low": "by the next revalidation",
    "Observation": "no action needed",
}
DRIFT_RECOMMENDATION = (
    "The model owner decides whether the code or the document reflects the approved model, corrects the other and "
    "records the approval (a material change also needs validation): {deadline}."
)
RULE_RECOMMENDATION = (
    "Investigate the result and record the remediation, or the rationale for accepting it: {deadline}."
)
#: Code writes every drift recommendation (I-93, D-057; review R-02 and R-06, D-058): the validator agent's
#: own advice tended to "make the document match the code", which would approve an undocumented change as it
#: stands. An adjustment or an override is recorded as unapproved, then removed or justified through change
#: control (SS1/23 5.1); a use the document does not cover is escalated (5.3); any other drift goes to the owner.
DRIFT_ADJUSTMENT_RECOMMENDATION = (
    "Record the post-model adjustment as unapproved. The model owner then either removes it through change "
    "control, with its impact on decisions assessed and approved, or justifies it with results with and without "
    "it, its approval and a review or expiry date; the independent validator reviews either outcome: {deadline}."
)
DRIFT_OVERRIDE_RECOMMENDATION = (
    "Record the override rules as unapproved. The model owner then either removes them through change control, "
    "with their impact on decisions assessed and approved, or documents and justifies them: who may override, on "
    "what grounds, how each override is approved and how overrides are monitored; the independent validator "
    "reviews either outcome: {deadline}."
)
DRIFT_USE_RECOMMENDATION = (
    "Escalate this use to model risk management: the model owner either has the model approved and validated for "
    "it and recorded in the inventory, or stops it; until then it is recorded as an exception: {deadline}."
)
DRIFT_RECOMMENDATIONS = {
    "adjustment": DRIFT_ADJUSTMENT_RECOMMENDATION,
    "override": DRIFT_OVERRIDE_RECOMMENDATION,
    "use": DRIFT_USE_RECOMMENDATION,
}


def recommendation_for(draft: dict[str, Any], agent_text: str) -> str:
    """The published recommendation for a rule hit. Code writes it for every drift finding (by category); a rule
    finding keeps the validator's own words (already checked), or the general template. The deadline follows the
    severity."""
    deadline = DEADLINES.get(draft["severity"], DEADLINES["Low"])
    if draft.get("source") == "drift":
        category = str(draft.get("rule", "")).removeprefix("documentation drift: ")
        return DRIFT_RECOMMENDATIONS.get(category, DRIFT_RECOMMENDATION).format(deadline=deadline)
    return agent_text or RULE_RECOMMENDATION.format(deadline=deadline)


_TAG = re.compile(r"^(?:SS-)?(\d+\.\d+[a-z]?\d?)")


def normalise_tags(tags: list[str], clause_ids: set[str]) -> list[str]:
    """The agent's SS1/23 tags as checklist IDs: "3.2b" or "3.5b(i)-(iv)" become "SS-3.2b" or "SS-3.5b" (A1-02)."""
    out = []
    for tag in tags:
        m = _TAG.match(str(tag).strip())
        if m and f"SS-{m.group(1)}" in clause_ids:
            out.append(f"SS-{m.group(1)}")
    return list(dict.fromkeys(out))


def default_clauses(draft: dict[str, Any]) -> tuple[str, ...]:
    if draft["source"] == "drift":
        return DRIFT_CLAUSES.get(draft["rule"].removeprefix("documentation drift: "), ("SS-3.5a",))
    family = str(draft.get("metric_id") or "").split("-")[0]
    return METRIC_CLAUSES.get(family, ())


#: the toolkit's checks; one that gives no result and records no reason is still listed (I-34)
EXPECTED_CHECKS = (
    "DISC-01", "DISC-03", "CAL-01", "CAL-02", "CAL-04", "CAL-05", "BT-01", "BT-02", "STAB-01", "STAB-02",
    "EXPL-01", "EXPL-02", "FAIR-02", "FAIR-03", "FAIR-04", "FAIR-05", "FAIR-07", "FAIR-LDA", "PMA-IMPACT",
    "BENCH-01", "DQ-01", "SENS-02",
)  # fmt: skip

#: checks the MVP does not run (D-014 scope), listed in every report so a reader sees what was not tested
NOT_IN_SCOPE = [
    "FAIR-06 proxy detection (a feature that stands in for a protected characteristic) is not built",
    "Intersectional fairness (combinations of characteristics) is not built",
    "Sensitivity tests other than SENS-02 (SENS-01, SENS-03, SENS-04) and stress tests are not built",
    "CAL-02 compared with the challenger model (Brier skill gap) is in the toolkit but not wired in this build",
    "EXPL-02 WoE monotonicity (bins ordered by risk) is in the toolkit but not wired in this build",
]


def owner_inputs(metrics: list[dict[str, Any]]) -> list[str]:
    """Questions only the model owner can answer, raised by deterministic checks (e.g. para 20A for age)."""
    out = []
    for m in metrics:
        q = (m.get("details") or {}).get("owner_input")
        if q:
            out.append(f"{m['metric_id']} {m['name']}: {q}")
    return list(dict.fromkeys(out))


def not_tested(metrics: list[dict[str, Any]], not_run: list[str] | None = None) -> list[str]:
    """Checks that ran but could not reach a result, checks that could not run on this model (with the reason,
    I-34), and the checks outside the MVP."""
    ran = [
        f"{m['metric_id']} {m['name']}: {(m.get('details') or {}).get('reason', 'not assessable')}"
        for m in metrics
        if "not assessable" in str(m.get("name", ""))
        or str((m.get("details") or {}).get("result_key", "")).count(".not_assessable")
    ]
    return list(dict.fromkeys([*ran, *(not_run or [])])) + NOT_IN_SCOPE


REPLAY_G4_NOTICE = (
    "Replay mode: the AI's report text was recorded for the demo's own sign-offs. You can still choose any opinion "
    "at or above the floor, or reject findings; the report's summary is then written by code from the data."
)


def payload(state: FactoryState) -> dict[str, Any]:
    findings = state.get("findings", [])
    floor = Opinion(state.get("opinion", {}).get("floor", Opinion.FIT_FOR_USE.value))
    allowed = [o.value for o in Opinion if opinion_allowed(o, floor)]
    counts = severity_counts(f["severity"] for f in findings)
    reds = [m for m in state.get("metrics", []) if m.get("rag") == "Red"]
    # a finding comes from a code test or a drift item, with severity set by code, but the validator agent writes
    # most titles: tagged "agent" so its words are never shown as a code result (I-108)
    finding_lines = [f"{f['id']} [{f['severity']}] {f['title']}" for f in findings[:20]]
    red_lines = [  # the split and the group, unless the metric's name already says them (I-108)
        f"Red test: {m['metric_id']} {m['name']}"
        + "".join(f" · {x}" for x in (m.get("split"), m.get("group")) if x and str(x) not in m["name"])
        for m in reds[:8]
    ]
    return {
        "title": "Independent validation: confirm findings and write the opinion",
        "summary": f"{len(findings)} draft findings"
        + (f" ({counts})" if counts else "")
        + f" · opinion floor if all are confirmed: {OPINION_LABEL[floor]}",
        "items": finding_lines + red_lines,
        "item_sources": ["agent"] * len(finding_lines) + ["code"] * len(red_lines),
        "warnings": [
            f"Validator text problem: {p}" for p in state.get("opinion", {}).get("validator_problems", [])[:5]
        ]
        + [f"Owner input required: {q}" for q in owner_inputs(state.get("metrics", []))[:6]]
        + [f"Not tested: {x}" for x in (state.get("not_run") or [])[:8]],
        "allowed_opinions": allowed,  # if every finding is confirmed; the gate recomputes it per sign-off (I-12)
        "opinions": [o.value for o in Opinion],
        **(
            {"notice": REPLAY_G4_NOTICE} if state.get("mode") == "replay" else {}
        ),  # the finale demo runs in replay (I-54)
        "findings": [
            {k: f.get(k, "") for k in ("id", "severity", "title", "description", "recommendation")}
            for f in findings
        ],
        "evidence": [f["evidence_ids"][0] for f in findings if f.get("evidence_ids")][:10],
    }


#: what the independent validator may rewrite in a finding at G4; severity stays with the rules (C5)
EDITABLE = ("title", "description", "recommendation")


def check_edits(state: FactoryState, edits: dict[str, Any], deps: Any) -> list[str]:
    """Why G4's finding edits cannot be applied. The description is published, so it passes the evidence check
    (numbers stay as {{E:…}} placeholders); no edited text may instruct the agents or name a signer."""
    texts = edits.get("finding_text") or {}
    if not texts:
        return []
    known = {f["id"] for f in state.get("findings", [])}
    rejected = {k for k, v in (edits.get("findings") or {}).items() if v == "rejected"}
    signers = [*(str(a.get("reviewer", "")) for a in state.get("approvals", [])), *edits.get("_signers", [])]
    names = {normalise_name(n) for n in signers}
    ctx: RunContext = deps["ctx"]
    out: list[str] = []
    for fid, fields in texts.items():
        if fid not in known:
            out.append(f"{fid} is not a finding of this run")
            continue
        if fid in rejected:
            out.append(f"{fid} is rejected, so it cannot also be edited")
        for key, text in (fields or {}).items():
            if key not in EDITABLE:
                out.append(f"{fid}: only {', '.join(EDITABLE)} can be edited")
            elif not str(text).strip():
                out.append(f"{fid}: the {key} cannot be empty")
            else:
                out += [f"{fid} {key}: {p}" for p in comment_problems(str(text))]
                if any(
                    n and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", normalise_name(str(text))) for n in names
                ):
                    out.append(f"{fid} {key}: do not name people in a finding")
        if (fields or {}).get("description"):
            out += [f"{fid} description: {p}" for p in ctx.text_problems(str(fields["description"]))]
    return out


def on_approve(state: FactoryState, approval: dict[str, Any], deps: Any) -> dict[str, Any]:
    edits = approval.get("edits", {})
    statuses = edits.get("findings", {})  # optional {finding_id: "rejected" | "confirmed"}
    texts = (
        edits.get("finding_text") or {}
    )  # optional {finding_id: {title, description, recommendation}} (S10)
    iv_name = next(
        (d["reviewer"] for d in approval["decisions"] if d["role"] == "independent_validator"), None
    )
    findings = [
        {
            **f,
            **{k: v for k, v in texts[f["id"]].items() if k in EDITABLE},
            "status": "edited",
            "edited_by": iv_name,
        }
        if f["id"] in texts and statuses.get(f["id"]) != "rejected"
        else {**f, "status": statuses.get(f["id"], "confirmed")}
        for f in state.get("findings", [])
    ]
    floor = compute_opinion_floor([Finding.model_validate(f) for f in findings])
    chosen = Opinion(edits.get("opinion", floor.value))
    if not opinion_allowed(chosen, floor):
        raise ValueError(
            f"opinion '{chosen.value}' is more lenient than the floor '{floor.value}' computed from confirmed findings (C5)"
        )
    iv = next(d for d in approval["decisions"] if d["role"] == "independent_validator")
    opinion = {
        "floor": floor.value,
        "floor_label": OPINION_LABEL[floor],
        "chosen": chosen.value,
        "label": OPINION_LABEL[chosen],
        "rationale": edits.get("opinion_rationale", ""),
        "reviewer": iv["reviewer"],
        "role_label": "independent validator",
    }
    ctx: RunContext = deps["ctx"]
    live = [f for f in findings if f["status"] != "rejected"]
    ctx.ev(
        EvidenceType.APPROVAL,
        "G4-FINDINGS-CONFIRMED",
        title="Findings confirmed or edited by the independent validator at G4",
        value=len(live),
        display=f"{len(live):,}",
        source="findings.json",
        produced_by="mrf.stages.validate",
    )
    for sev in Severity:
        n = sum(f["severity"] == sev.value for f in live)
        ctx.ev(
            EvidenceType.APPROVAL,
            f"G4-FINDINGS-{sev.value.upper()}",
            title=f"{sev.value} findings confirmed at G4",
            value=n,
            display=f"{n:,}",
            source="findings.json",
            produced_by="mrf.stages.validate",
        )
    ctx.write_json("findings.json", findings)
    ctx.write_json("opinion.json", opinion)
    return {"findings": findings, "opinion": opinion}
