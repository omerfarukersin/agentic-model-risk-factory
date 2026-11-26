"""Performance monitoring on simulated monthly batches (S3, D-073).

No production data exists here, so each month is **simulated**: rows of the model's frozen production scores
(``baseline/scored.csv``, holdout and out-of-time rows) are resampled with a fixed, seeded drift. The applicant mix
tilts riskier month by month, and from ``ONSET`` some good outcomes turn bad, a deterioration the model does not
capture. Each month is measured with the toolkit Validate uses (STAB-01 PSI against development, DISC-01 Gini,
CAL-05 A/E) and rated against the thresholds the independent validator approves at G1.

The first Red month is a breach: :func:`run_monitoring` writes an audit event and opens a re-validation review
(the same G1–G5 pipeline, every gate signed by people) that records what opened it, never a second one while the
first is still open.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd

import mrf.metrics as mx
from mrf import config
from mrf.ingest import list_models, load_manifest
from mrf.metrics.rag import bands, parse_band, rate
from mrf.ui import list_runs, read_json, runs_dir

SEED = 42
MONTHS = 6
BATCH = 2000  # rows per month, drawn with replacement
TILT = 0.12  # per month: weight exp(TILT * k * z), z the standardised log-odds of the PD
ONSET = 3  # first month in which outcomes deteriorate
DETERIORATION = 0.04  # per month from ONSET: share of goods that turn bad
N_BOOT = 200
FILE = "monitoring.json"
GINI_DROP = "BT-02.relative_gini_drop"  # Gini is rated as its drop from development (SS1/23 4.4)
#: metric -> (MetricResult quantity, threshold reference)
METRICS = {
    "PSI": ("psi", "STAB-01.psi"),
    "Gini": ("gini", "DISC-01.gini.behavioural"),
    "A/E": ("ae_ratio", "CAL-05.ae_ratio"),
}


def months(end: date | None = None) -> list[str]:
    """The last ``MONTHS`` full months before ``end`` (default today), oldest first, as YYYY-MM."""
    end = end or date.today()
    y, m = end.year, end.month
    out = []
    for _ in range(MONTHS):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append(f"{y}-{m:02d}")
    return out[::-1]


def monitored_models() -> list[str]:
    """Models with code and a frozen baseline (the ones the factory rebuilds)."""
    out = []
    for key in list_models():
        manifest, _ = load_manifest(key)
        if manifest.ingest.baseline is not None and manifest.ingest.language in ("sas", "r"):
            out.append(key)
    return out


def model_trends(model_key: str, *, end: date | None = None) -> dict[str, Any]:
    """Six simulated months of PSI, Gini and A/E for one model, rated, with the first Red month as the breach."""
    manifest, directory = load_manifest(model_key)
    b = manifest.ingest.baseline
    cols = b.columns  # type: ignore[union-attr]
    scored = pd.read_csv(directory / b.dir / b.files["scored"])  # type: ignore[union-attr]
    up = {c.upper(): c for c in scored.columns}
    split, p_col, score_col = (
        up[cols["split"].upper()],
        up[cols["p_event"].upper()],
        up[cols["score"].upper()],
    )
    y_col = up[manifest.ingest.target.column.upper()]
    is_dev = scored[split].astype(str).str.upper() == "DEV"
    dev, pool = scored[is_dev], scored[~is_dev].reset_index(drop=True)
    p = pool[p_col].clip(1e-6, 1 - 1e-6)
    logit = np.log(p / (1 - p))
    z = ((logit - logit.mean()) / logit.std()).to_numpy()
    y_dev = dev[y_col].to_numpy().astype(int)
    gini_dev = next(
        r.value
        for r in mx.auc_gini(y_dev, dev[p_col].to_numpy(float), model_key=model_key, split="dev", n_boot=1)
        if r.details.get("result_key", "").split(".")[1:2] == ["gini"]
    )
    labels = months(end)
    series: dict[str, list[dict[str, Any]]] = {m: [] for m in METRICS}
    breach = None
    for k, month in enumerate(labels):
        rng = np.random.default_rng(SEED + k)
        w = np.exp(TILT * k * z)
        idx = rng.choice(len(pool), size=BATCH, replace=True, p=w / w.sum())
        batch = pool.iloc[idx]
        y = batch[y_col].to_numpy().astype(int).copy()
        if k >= ONSET:
            turn = (y == 0) & (rng.random(BATCH) < DETERIORATION * (k - ONSET + 1))
            y[turn] = 1
        pd_ = batch[p_col].to_numpy(float)
        res = {
            "PSI": mx.psi(
                dev[score_col], batch[score_col], model_key=model_key, split="oot", n_boot=N_BOOT, seed=SEED
            ),
            "Gini": mx.auc_gini(y, pd_, model_key=model_key, split="oot", n_boot=N_BOOT, seed=SEED),
            "A/E": mx.calibration_in_the_large(
                y, pd_, model_key=model_key, split="oot", n_boot=N_BOOT, seed=SEED
            ),
        }
        for name, (quantity, _) in METRICS.items():
            r = next(x for x in res[name] if x.details.get("result_key", "").split(".")[1:2] == [quantity])
            rag = r.rag.value
            if name == "Gini":  # rated against development, not an absolute band
                rag = rate((gini_dev - r.value) / gini_dev, GINI_DROP).rag.value
            point = {"month": month, "value": r.value, "ci": [r.ci_low, r.ci_high], "rag": rag}
            series[name].append(point)
            if breach is None and rag == "Red":
                breach = {"metric": name, **point, "label": f"{name} breach, {_month_name(month)}"}
    return {
        "model_key": model_key,
        "name": manifest.name,
        "simulated": True,
        "how": (
            f"{BATCH:,} rows a month resampled from the frozen production scores (holdout and out-of-time rows; "
            f"PD column {p_col}), seed {SEED}. Month 1 has no drift (the control); the mix then tilts riskier each "
            f"month, and from month {ONSET + 1} some goods turn bad. Gini and A/E assume the outcome window has "
            "matured. Gini is rated as its drop from development (BT-02 bands)."
        ),
        "params": {
            "seed": SEED,
            "batch": BATCH,
            "tilt": TILT,
            "onset_month": ONSET + 1,
            "deterioration": DETERIORATION,
        },
        "thresholds_sha256": config.config_hash("thresholds.yaml"),
        "gini_dev": gini_dev,
        "months": labels,
        "series": series,
        "bands": _bands(gini_dev),
        "breach": breach,
    }


def _limits(ref: str) -> dict[str, list[float | None]]:
    """A threshold's green and amber bands as [low, high] for the charts (None: unbounded)."""
    out = {}
    for k in ("green", "amber"):
        b = parse_band(bands(ref)[k])
        out[k] = [b.lo if math.isfinite(b.lo) else None, b.hi if math.isfinite(b.hi) else None]
    return out


def _bands(gini_dev: float) -> dict[str, dict[str, list[float | None]]]:
    drop = _limits(GINI_DROP)  # a drop below x is a Gini above gini_dev * (1 - x)
    return {
        "PSI": _limits(METRICS["PSI"][1]),
        "Gini": {k: [gini_dev * (1 - v[1]) if v[1] is not None else None, None] for k, v in drop.items()},
        "A/E": _limits(METRICS["A/E"][1]),
    }


def _month_name(month: str) -> str:
    return datetime.strptime(month, "%Y-%m").strftime("%b")


def _open_revalidation(model_key: str) -> str | None:
    """A re-validation review this monitoring opened that has not finished yet."""
    for r in list_runs():
        if (
            r.model_key == model_key
            and (read_json(r.run_id, "trigger.json") or {}).get("kind") == "performance_breach"
        ):
            if not (runs_dir() / r.run_id / "run_summary.json").exists():
                return r.run_id
    return None


def open_revalidation(
    model_key: str, breach: dict[str, Any], mode: str = "replay", extra: dict[str, Any] | None = None
) -> str:
    """Start a review for the model (it waits at G1 for people), record what opened it, and audit the breach."""
    from mrf.audit import AuditEvent, AuditLog
    from mrf.graph.runner import start
    from mrf.stages import build_pipeline

    run_id = f"R{datetime.now():%m%d%H%M%S}-{model_key}"
    graph, initial = build_pipeline(model_key=model_key, run_id=run_id, mode=mode)
    trigger = {"kind": "performance_breach", "simulated": True, **breach, **(extra or {})}
    (runs_dir() / run_id).mkdir(parents=True, exist_ok=True)
    (runs_dir() / run_id / "trigger.json").write_text(json.dumps(trigger, indent=2))
    AuditLog().append(
        AuditEvent(
            run_id=run_id,
            action="monitoring.breach",
            actor_type="system",
            actor_name="mrf.monitoring",
            model_id=model_key,
            rationale=f"{breach['label']} (simulated): {breach['metric']} {breach['value']:.3f} rated Red",
            data=trigger,
        )
    )
    start(graph, run_id, initial)
    return run_id


def run_monitoring(*, open_reviews: bool = True, end: date | None = None) -> dict[str, Any]:
    """Measure every monitored model, open a re-validation review for each new breach, and save the result."""
    out = []
    for key in monitored_models():
        t = model_trends(key, end=end)
        t["revalidation"] = None
        if t["breach"]:
            trace = {"params": t["params"], "thresholds_sha256": t["thresholds_sha256"]}
            t["revalidation"] = _open_revalidation(key) or (
                open_revalidation(key, t["breach"], extra=trace) if open_reviews else None
            )
        out.append(t)
    result = {"measured_at": datetime.now(UTC).isoformat(timespec="seconds"), "models": out}
    path = runs_dir() / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, default=float))
    return result


def portfolio_trend(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The portfolio by month: how many monitored models are Green, Amber and Red (a model takes its worst metric),
    the share within tolerance (not Red), and the models whose breach began that month."""
    out = []
    for month in sorted({m for t in models for m in t["months"]}):
        counts = {"green": 0, "amber": 0, "red": 0}
        for t in models:
            rags = {p["rag"] for s in t["series"].values() for p in s if p["month"] == month}
            if rags:
                counts["red" if "Red" in rags else "amber" if "Amber" in rags else "green"] += 1
        n = sum(counts.values())
        out.append(
            {
                "month": month,
                **counts,
                "within": (n - counts["red"]) / n if n else None,
                "breaches": [t["model_key"] for t in models if t["breach"] and t["breach"]["month"] == month],
            }
        )
    return out


def latest() -> dict[str, Any] | None:
    """The last measurement, each breach marked closed (with the opinion) once the re-validation it opened is
    released."""
    path = runs_dir() / FILE
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    for m in data["models"]:
        summary = read_json(m["revalidation"], "run_summary.json") if m.get("revalidation") else None
        m["revalidated"] = ((summary or {}).get("opinion") or {}).get("label")
    return data
