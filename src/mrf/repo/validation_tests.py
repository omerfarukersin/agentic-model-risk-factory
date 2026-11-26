"""A model's validation tests for the web app: one entry per test, its latest results and its history across reviews.

Read from the files each review wrote (metrics.json, parity.json) and the evidence store; nothing is recomputed.
Values are the evidence store's display strings, so the page shows exactly what the report cites.
"""

from __future__ import annotations

import math
from typing import Any

from mrf import config
from mrf.evidence.store import EvidenceStore
from mrf.metrics.rag import bands
from mrf.schemas import MetricResult
from mrf.stages.validate import excluded
from mrf.ui import list_runs, read_json

#: test id -> (title, what it checks, why it matters). Order is the report's order.
TESTS: dict[str, tuple[str, str, str]] = {
    "DQ-01": (
        "Data quality",
        "Do the data's columns and codes match the data dictionary?",
        "Wrong or unknown codes make every later result unreliable.",
    ),
    "PARITY": (
        "Rebuild parity",
        "Does the Python rebuild give the same outputs as the legacy model?",
        "A rebuild that differs is a different model and needs its own approval.",
    ),
    "DISC-01": (
        "Gini",
        "How well does the score separate customers who repay from those who default?",
        "A weak score approves bad risks and declines good customers.",
    ),
    "DISC-03": (
        "KS statistic",
        "How far apart are the scores of customers who repay and those who default?",
        "A second view of how well the score separates the two.",
    ),
    "CAL-01": (
        "Hosmer-Lemeshow",
        "Do predicted defaults match observed defaults across score groups? Information only.",
        "A formal calibration test; on large samples it rejects for trivial gaps.",
    ),
    "CAL-02": (
        "Brier score",
        "How close are the predicted probabilities to what happened?",
        "Probabilities feed pricing and provisions, so they must be accurate.",
    ),
    "CAL-04": (
        "Calibration by grade",
        "Does each grade default as often as predicted?",
        "A grade that defaults more than predicted understates risk.",
    ),
    "CAL-05": (
        "Calibration",
        "Does the portfolio default as often as the model predicts?",
        "Predicting too few defaults understates losses; too many declines good customers.",
    ),
    "STAB-01": (
        "Score stability",
        "Has the mix of scores changed since the model was built?",
        "A model is reliable only on customers like those it learned from.",
    ),
    "STAB-02": (
        "Characteristic stability",
        "Has any input's distribution changed since the model was built?",
        "Shows which input is behind a shift in the population.",
    ),
    "BT-01": (
        "Out-of-sample back-test",
        "How much accuracy is lost on data the model never saw?",
        "A large loss means the model learned noise.",
    ),
    "BT-02": (
        "Out-of-time back-test",
        "How much accuracy is lost on a later or shifted sample?",
        "Shows whether the model still works as conditions change.",
    ),
    "BENCH-01": (
        "Challenger benchmark",
        "Does a machine-learning challenger predict better on the same data?",
        "A large gap means the model leaves predictive power unused.",
    ),
    "EXPL-01": (
        "Information value",
        "How much does each input help predict default?",
        "A very weak input adds nothing; a very strong one can dominate the score.",
    ),
    "EXPL-02": (
        "Coefficient signs",
        "Does each input move risk in the direction credit logic expects?",
        "A wrong direction cannot be explained to a customer or a regulator.",
    ),
    "SENS-02": (
        "Sensitivity",
        "Does the risk estimate rise when a customer's arrears get worse?",
        "A risk estimate that falls when arrears worsen contradicts credit logic.",
    ),
    "FAIR-02": (
        "Equal opportunity",
        "Among customers who repaid, is each group approved as often?",
        "Good customers should not be declined more often because of their group.",
    ),
    "FAIR-03": (
        "Disparate impact",
        "Is the least approved group approved nearly as often as the most approved?",
        "A large gap can indicate indirect discrimination.",
    ),
    "FAIR-04": (
        "Adverse impact",
        "Is each group approved as often as the reference group?",
        "A large gap can indicate indirect discrimination.",
    ),
    "FAIR-05": (
        "Fairness by group",
        "Does the model rank and predict as well within each group?",
        "A model that is less accurate for one group treats it less fairly.",
    ),
    "FAIR-07": (
        "Protected inputs",
        "Does the model use a protected characteristic directly as an input?",
        "The Equality Act 2010 restricts decisions based on protected characteristics.",
    ),
    "FAIR-LDA": (
        "Less discriminatory alternative",
        "Would the model work as well without the protected input?",
        "If little accuracy is lost, a less discriminatory model exists.",
    ),
    "PMA-IMPACT": (
        "Post-model adjustment",
        "How many decisions change because of adjustments applied after the model?",
        "Adjustments change outcomes outside the model, so they need their own approval.",
    ),
}
#: drift category -> what the document and the code disagree on
DRIFT = {
    "variables": "inputs",
    "cutoff": "approval cut-off",
    "adjustment": "post-model adjustment",
    "override": "override rules",
    "use": "model use",
    "limitation": "limitations",
    "tier": "risk tier",
}
RANK = {"Red": 0, "Amber": 1, "Green": 2, "N/A": 3}
SPLITS = {"holdout": 0, "oot": 1, "dev": 2}


def _status(rows: list[dict[str, Any]]) -> str:
    """The worst rating among the results that can raise a finding."""
    rated = [r["rag"] for r in rows if r["rag"] in ("Red", "Amber", "Green") and not r.get("excluded")]
    return min(rated, key=RANK.__getitem__) if rated else "N/A"


def _fmt(x: Any) -> str | None:
    if not isinstance(x, int | float) or not math.isfinite(x):
        return None
    return f"{x:.2e}" if x and abs(x) < 1e-3 else f"{x:,.3f}".rstrip("0").rstrip(".")


def _target(ref: str | None) -> str | None:
    if not ref:
        return None
    try:
        b = bands(ref)
    except (KeyError, ValueError):
        return None
    if b.get("informational"):
        return "Information only"
    green = b.get("green")
    return green.replace(">=", "≥").replace("<=", "≤") if isinstance(green, str) else None


def _parity_rows(parity: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for run, r in sorted((parity.get("runs") or {}).items()):
        for lv in r.get("levels") or []:
            tol = lv.get("tolerance_abs")
            rows.append(
                {
                    "name": f"Run {run} · {lv['level']} {str(lv.get('metric', '')).replace('_', ' ')}",
                    "split": None,
                    "value": _fmt(lv.get("max_abs_diff")),
                    "ci": None,
                    "target": "identical" if tol == 0 else (f"≤ {_fmt(tol)}" if tol is not None else None),
                    "rag": "Green" if lv.get("passed") else "Red",
                    "evidence_id": lv.get("evidence_id"),
                    "excluded": None,
                }
            )
    ev_ids = {e.get("slug"): e.get("id") for e in parity.get("evidence") or []}
    checks = parity.get("checks") or {}
    ho = checks.get("held_out") or {}
    for lv in ho.get("levels") or []:
        tol = lv.get("tolerance_abs")
        rows.append(
            {
                "name": f"Held-out split (seed {ho.get('seed')}) · {lv['level']} {str(lv.get('metric', '')).replace('_', ' ')}",
                "split": None,
                "value": _fmt(lv.get("max_abs_diff")),
                "ci": None,
                "target": "identical" if tol == 0 else (f"≤ {_fmt(tol)}" if tol is not None else None),
                "rag": "Green" if lv.get("passed") else "Red",
                "evidence_id": ev_ids.get(f"HELDOUT-{lv['level']}"),
                "excluded": None,
            }
        )
    ec = checks.get("edge_cases") or {}
    if "n_cases" in ec:
        rows.append(
            {
                "name": "Edge cases · breaks, missing and unseen values",
                "split": None,
                "value": f"{ec['n_match']} of {ec['n_cases']}"
                + (f" · {ec['n_not_verified']} not verified against SAS" if ec.get("n_not_verified") else ""),
                "ci": None,
                "target": "all match",
                "rag": "Green" if ec.get("status") == "PASS" else "Red",
                "evidence_id": ev_ids.get("EDGE-MATCH"),
                "excluded": None,
            }
        )
    rerun = parity.get("legacy_rerun")
    if rerun:
        ev = next((e for e in parity.get("evidence") or [] if e.get("slug") == "LEGACY-RERUN"), {})
        rows.insert(
            0,
            {
                "name": "Legacy R rerun · Rscript against the frozen baseline",
                "split": None,
                "value": _fmt(rerun.get("max_abs_p_diff")),
                "ci": None,
                "target": f"≤ {_fmt((parity.get('tolerances') or {}).get('L2', {}).get('atol'))}",
                "rag": "Green" if rerun.get("status") == "REPRODUCED" else "Red",
                "evidence_id": ev.get("id"),
                "excluded": None,
            },
        )
    return rows


def _label(m: dict[str, Any]) -> str:
    """What a result is about, in words: the group or input it covers, else the metric's name."""
    d = m.get("details") or {}
    attribute = str(d.get("attribute") or "").replace("_", " ").capitalize()
    if attribute and d.get("group_value") is not None:
        return f"{attribute} {d['group_value']}"
    if attribute and d.get("group_kind") == "attribute":
        return f"By {attribute.lower()}"
    if d.get("group_kind") in ("characteristic", "protected_attribute") and m.get("group"):
        return str(m["group"])  # an input keeps its name in the code
    name = str(m.get("name") or m["metric_id"])
    tail = name.split(": ", 1)[-1]
    return tail[0].upper() + tail[1:]


def _reading(m: dict[str, Any]) -> str | None:
    """A result in plain words, from the numbers the metric stored beside it; None when it has none."""
    d = m.get("details") or {}
    try:
        if d.get("status") == "insufficient sample":
            return f"Too few cases to assess: {d['n']:,} accounts, {d['events']:,} defaults"
        if d.get("reason"):
            return str(d["reason"]).capitalize()
        match d.get("quantity"):
            case "air" if d.get("reference"):
                return f"Reference group: {d['approval_rate']:.1%} approved"
            case "air":
                return (
                    f"{d['approval_rate']:.1%} approved, against {d['reference_approval_rate']:.1%} "
                    f"for {d['reference_group']}"
                )
            case "eod":
                rate = {g: v["approval_rate_qualified"] for g, v in d["per_group"].items()}
                lo, hi = d["lowest"], d["highest"]
                return f"Of customers who repaid, {rate[lo]:.1%} of {lo} were approved, against {rate[hi]:.1%} of {hi}"
            case "dir":
                lo, hi = d["least_favoured"], d["most_favoured"]
                rates = d["approval_rates"]
                return f"{rates[lo]:.1%} of {lo} approved, against {rates[hi]:.1%} of {hi}"
            case "oe_ratio":
                return (
                    f"{d['observed_defaults']:,} defaults observed, {d['expected_defaults']:,.0f} predicted"
                )
            case "auc_gap":
                return f"AUC {d['auc_group']:.3f} in this group, {d['auc_overall']:.3f} overall"
            case "accounts_pd_fell":
                return f"{m['value']:,.0f} of {d['n']:,} accounts got a lower risk estimate when their arrears were worsened"
            case "relative_gini_drop":
                later = "gini_holdout" if "gini_holdout" in d else "gini_oot"
                sample = "holdout" if later == "gini_holdout" else "the out-of-time sample"
                return f"Gini {d['gini_dev']:.3f} at development, {d[later]:.3f} on {sample}"
            case "delta_auc":
                return f"Challenger AUC {d['auc_challenger']:.3f}, model {d['auc_champion']:.3f}"
            case "delta_gini":
                return f"Gini {d['gini_with']:.3f} with the input, {d['gini_without']:.3f} without"
            case "decisions_flipped":
                return (
                    f"{d['flipped']:,} of {d['n']:,} decisions changed: {d['approve_to_decline']:,} approvals "
                    f"became declines, {d['decline_to_approve']:,} declines became approvals"
                )
            case "approval_rate_change":
                return (
                    f"{d['approval_rate_with']:.1%} approved with the adjustment, "
                    f"{d['approval_rate_without']:.1%} without"
                )
            case "direct_use":
                return "Used as an input" if m.get("value") else "Not used as an input"
    except (KeyError, TypeError, ValueError):
        return None
    return None


def row(m: dict[str, Any], shown: dict[str, Any]) -> dict[str, Any]:
    """One result as the app shows it: the evidence store's display string, and the result in plain words."""
    d = m.get("details") or {}
    lo, hi = _fmt(m.get("ci_low")), _fmt(m.get("ci_high"))
    return {
        "name": m.get("name") or m["metric_id"],
        "label": _label(m),
        "note": _reading(m),
        "why_rating": d.get("rag_note") or (d.get("thresholds") or {}).get("rule") or d.get("legal_note"),
        "split": m.get("split"),
        "value": shown.get(m.get("evidence_id")) or _fmt(m.get("value")),
        "ci": [lo, hi] if lo and hi else None,
        "target": _target(m.get("threshold_ref")),
        "rag": m.get("rag") or "N/A",
        "evidence_id": m.get("evidence_id"),
        "excluded": excluded(MetricResult.model_validate(m)),
    }


def run_tests(run_id: str) -> dict[str, list[dict[str, Any]]]:
    """Test id -> result rows of one review."""
    shown = {e.id: e.display for e in EvidenceStore().list_run(run_id)}
    out: dict[str, list[dict[str, Any]]] = {}
    for m in read_json(run_id, "metrics.json") or []:
        out.setdefault(m["metric_id"], []).append(row(m, shown))
    if rows := _parity_rows(read_json(run_id, "parity.json") or {}):
        out["PARITY"] = rows
    return out


def explain(
    run_id: str | None, rows: list[dict[str, Any]], drift: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Each finding with a `plain` title for the app: the test it came from, or what the document and the code
    disagree on. Stored findings are not changed; a finding a validator rewrote at G4 keeps their words."""
    if not run_id or not rows:
        return rows
    stored = {
        f["id"]: f
        for f in read_json(run_id, "findings.json") or read_json(run_id, "findings_draft.json") or []
    }
    test_of = {m.get("evidence_id"): m["metric_id"] for m in read_json(run_id, "metrics.json") or []}
    drifts = {d["id"]: d for d in drift}
    out = []
    for r in rows:
        f = {**stored.get(r["id"], {}), **r}
        plain: dict[str, Any] | None = None
        tests = [t for e in f.get("evidence_ids") or [] if (t := test_of.get(e)) in TESTS]
        d = drifts.get(f.get("drift_id") or "")
        if f.get("status") == "edited":
            pass
        elif f.get("source") == "rule" and tests:
            plain = {"title": TESTS[tests[0]][0], "count": len(tests)}
        elif d:
            plain = {
                "title": f"Document and code disagree: {DRIFT.get(d.get('category'), d.get('category'))}",
                "doc_says": d.get("doc_says"),
                "code_does": d.get("code_does"),
            }
        out.append({**r, "plain": plain})
    return out


def _headline(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The row a history line shows: the worst result that counts, holdout first."""
    counted = [r for r in rows if not r.get("excluded")] or rows
    return min(counted, key=lambda r: (RANK.get(r["rag"], 3), SPLITS.get(r["split"], 3)))


def _finding(rows: list[dict[str, Any]], findings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The rule finding a test raised: the one that cites any of its results."""
    ids = {r["evidence_id"] for r in rows if r.get("evidence_id")}
    for f in findings:
        if f.get("source") == "rule" and ids & set(f.get("evidence_ids") or []):
            return {"id": f["id"], "severity": f["severity"], "status": f.get("status")}
    return None


def model_tests(model_key: str) -> dict[str, Any]:
    """The latest completed review's tests, worst first, each with its history across completed reviews."""
    runs = [
        r
        for r in list_runs(config.runs_dir())
        if r.model_key == model_key and r.status == "completed" and read_json(r.run_id, "metrics.json")
    ]
    if not runs:
        return {"run_id": None, "tests": []}
    results = {r.run_id: run_tests(r.run_id) for r in runs}
    latest = results[runs[0].run_id]
    findings = read_json(runs[0].run_id, "findings.json") or []
    tests = []
    for tid, rows in latest.items():
        title, about, why = TESTS.get(tid, (tid, "", ""))
        history = []
        for r in runs:
            past = results[r.run_id].get(tid)
            if past:
                head = _headline(past)
                history.append(
                    {
                        "run_id": r.run_id,
                        "started_at": r.started_at,
                        "rag": _status(past),
                        "value": head["value"],
                        "name": head["name"],
                    }  # fmt: skip
                )
        tests.append({"id": tid, "title": title, "about": about, "why": why, "rag": _status(rows),
                      "finding": _finding(rows, findings), "rows": rows, "history": history})  # fmt: skip
    order = list(TESTS)
    tests.sort(key=lambda t: (RANK[t["rag"]], order.index(t["id"]) if t["id"] in order else len(order)))
    return {"run_id": runs[0].run_id, "tests": tests}
