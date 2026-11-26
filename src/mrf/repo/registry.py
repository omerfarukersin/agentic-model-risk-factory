"""Log Proofline runs to MLflow and keep the model registry in step with the gates (PLATFORM_draft §4E).

Reads finished outputs from runs/<run id>/, so the pipeline is unchanged. One experiment per model; one
registered model per inventory ID; one model version per completed run. The alias `validated` moves to a version
only when G5 released the report and the opinion is not "not fit". Signers' names never reach MLflow.

The tracking URI comes from MLFLOW_TRACKING_URI (an Azure ML workspace serves the same API), else a local
SQLite file.
"""

from __future__ import annotations

import json
import math
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from mrf import config
from mrf.ingest import list_models, load_manifest
from mrf.metrics.rag import rate
from mrf.repo.sources import COMMIT_TAG

VALIDATED = "validated"
IN_USE = ("production", "champion")
REVIEW_RUN = (
    "proofline.mlflow_run"  # on a bank version: the MLflow run of its review, which holds the metrics
)
GINI = ("DISC-01.gini.holdout", "DISC-01.gini.oot", "DISC-01.gini.dev")
PSI = ("STAB-01.psi.oot", "STAB-01.psi.holdout")
ARTEFACTS = (
    "report.html",
    "model_doc.html",
    "parity.json",
    "findings.json",
    "drift.json",
    "coverage.json",
    "inventory.json",
    "opinion.json",
    "audit.jsonl",
)


def tracking_uri() -> str:
    uri = os.environ.get("MLFLOW_TRACKING_URI") or config.env().get("MLFLOW_TRACKING_URI")
    return uri or f"sqlite:///{config.mlflow_db()}"


def _read(run_dir: Path, name: str) -> Any:
    try:
        return json.loads((run_dir / name).read_text())
    except (OSError, ValueError):
        return None


def summarise(run_dir: Path) -> dict[str, Any]:
    """What MLflow records for one run, read from its outputs. No names, no data rows."""
    meta = _read(run_dir, "run.json") or {}
    summary = _read(run_dir, "run_summary.json")
    inv = _read(run_dir, "inventory.json") or {}
    opinion = (summary or {}).get("opinion") or _read(run_dir, "opinion.json") or {}
    findings = _read(run_dir, "findings.json") or []
    drift = _read(run_dir, "drift.json") or []
    parity = _read(run_dir, "parity.json") or {}
    coverage = ((summary or {}).get("report") or {}).get("coverage") or {}
    released = bool(((summary or {}).get("report") or {}).get("released_by"))
    open_findings = [f for f in findings if f.get("status") != "rejected"]

    metrics: dict[str, float] = {}
    for m in _read(run_dir, "metrics.json") or []:
        key = (m.get("details") or {}).get("result_key")
        value = m.get("value")
        if key and isinstance(value, int | float) and math.isfinite(value):
            metrics[key] = float(value)
    for sev, n in Counter(f.get("severity") for f in open_findings).items():
        metrics[f"findings.{str(sev).lower()}"] = n
    metrics["drift.items"] = len(drift)
    if coverage.get("denominator"):
        metrics["ss123.evidenced"] = coverage.get("evidenced", 0)
        metrics["ss123.assessable"] = coverage["denominator"]

    return {
        "run_id": run_dir.name,
        "model_key": meta.get("model_key"),
        "params": {
            "tier": inv.get("tier"),
            "claimed_tier": inv.get("claimed_tier"),
            "materiality": inv.get("materiality"),
            "complexity": inv.get("complexity"),
            "llm_mode": meta.get("mode"),
        },
        "tags": {
            "proofline.run_id": run_dir.name,
            "proofline.status": "completed" if summary else "in progress",
            "proofline.released_at_g5": str(released).lower(),
            "proofline.opinion": opinion.get("chosen") or "",
            "proofline.opinion_floor": opinion.get("floor") or "",
            "proofline.parity": (parity.get("status") or {}).get("overall", "not run"),
            "proofline.scripted_signoffs": str(str(meta.get("approvals", "")).startswith("scripted")).lower(),
            **({COMMIT_TAG: meta["model_commit"]} if meta.get("model_commit") else {}),
        },
        "metrics": metrics,
        "completed": summary is not None,
        "released": released,
        "opinion": opinion.get("chosen"),
    }


def _model_files(model_key: str) -> tuple[str, Path | None]:
    """The registered model's name (the inventory ID) and the model folder, if it is still on disk."""
    try:
        manifest, directory = load_manifest(list_models()[model_key])
        return manifest.inventory_id or model_key, directory
    except (KeyError, OSError, ValueError):
        return model_key, None


def sync_run(run_dir: Path) -> dict[str, Any]:
    """Log one run, once. Returns what was done."""
    import mlflow
    from mlflow import MlflowClient

    mlflow.set_tracking_uri(tracking_uri())
    client = MlflowClient()
    s = summarise(run_dir)
    if not s["model_key"]:
        return {"run_id": run_dir.name, "action": "skipped: no run.json"}
    if (_read(run_dir, "run.json") or {}).get("mode") == "demo":
        return {"run_id": run_dir.name, "action": "skipped: seeded history"}
    experiment = mlflow.set_experiment(f"proofline/{s['model_key']}")
    found = client.search_runs(
        [experiment.experiment_id], filter_string=f"tags.`proofline.run_id` = '{s['run_id']}'"
    )
    if found and found[0].data.tags.get("proofline.status") == "completed":
        return {"run_id": s["run_id"], "action": "already logged"}
    if found:  # an in-progress run logged earlier: replace it
        client.delete_run(found[0].info.run_id)

    name, model_dir = _model_files(s["model_key"])
    with mlflow.start_run(run_name=s["run_id"]) as run:
        mlflow.log_params({k: v for k, v in s["params"].items() if v is not None})
        mlflow.set_tags(s["tags"])
        if s["metrics"]:
            mlflow.log_metrics(s["metrics"])
        for artefact in ARTEFACTS:
            if (run_dir / artefact).is_file():
                mlflow.log_artifact(str(run_dir / artefact), artifact_path="proofline")
        if model_dir is not None:
            mlflow.log_artifacts(str(model_dir), artifact_path="model")

    result: dict[str, Any] = {"run_id": s["run_id"], "action": "logged", "registered_model": name}
    if not s["completed"] or model_dir is None:
        return result
    try:
        client.get_registered_model(name)
    except mlflow.exceptions.MlflowException:
        client.create_registered_model(name, tags={"proofline.model_key": s["model_key"]})
    version = _bank_version(client, name, s["tags"].get(COMMIT_TAG))
    if version is None:
        version = client.create_model_version(
            name, source=f"runs:/{run.info.run_id}/model", run_id=run.info.run_id, tags=s["tags"]
        )
    else:  # the bank's own build of the reviewed code: the review is recorded on it
        for k, v in {**s["tags"], REVIEW_RUN: run.info.run_id}.items():
            client.set_model_version_tag(name, version.version, k, v)
    result["version"] = str(version.version)
    if s["released"] and s["opinion"] and s["opinion"] != "not_fit":
        client.set_registered_model_alias(name, VALIDATED, version.version)
        result["alias"] = VALIDATED
    return result


def _bank_version(client: Any, name: str, commit: str | None) -> Any:
    """The newest version the bank registered from the reviewed commit, if any."""
    if not commit:
        return None
    for v in sorted(client.search_model_versions(f"name = '{name}'"), key=lambda v: -int(v.version)):
        if "proofline.run_id" in v.tags:
            continue
        built = v.tags.get(COMMIT_TAG) or (
            client.get_run(v.run_id).data.tags.get(COMMIT_TAG) if v.run_id else None
        )
        if built == commit:
            return v
    return None


def _first(values: dict[str, float], keys: tuple[str, ...]) -> float | None:
    return next((values[k] for k in keys if k in values), None)


_registry_cache: dict[str, tuple[tuple[int, ...], dict[str, dict[str, Any]]]] = {}


def read_registry() -> dict[str, dict[str, Any]]:
    """Every registered model: its title and versions, oldest first (commit, review, aliases, Gini, PSI).
    Empty if no registry is reachable. A local SQLite registry is re-read only when its file changes; callers
    must not change the result."""
    uri = tracking_uri()
    if not uri.startswith("sqlite:///"):
        return _read_registry(uri) or {}
    db = Path(uri.removeprefix("sqlite:///"))
    if not db.exists():
        return {}
    wal = db.with_name(db.name + "-wal")
    stamp = (db.stat().st_mtime_ns, wal.stat().st_mtime_ns if wal.exists() else 0)
    hit = _registry_cache.get(uri)
    if hit and hit[0] == stamp:
        return hit[1]
    out = _read_registry(uri)
    if out is None:
        return {}
    _registry_cache[uri] = (stamp, out)
    return out


def _read_registry(uri: str) -> dict[str, dict[str, Any]] | None:
    try:
        from mlflow import MlflowClient

        client = MlflowClient(uri)
        out: dict[str, dict[str, Any]] = {}
        for rm in client.search_registered_models():
            aliases: dict[str, str] = {k: str(v) for k, v in (rm.aliases or {}).items()}
            rows = []
            for v in client.search_model_versions(f"name = '{rm.name}'"):
                run = client.get_run(v.run_id) if v.run_id else None
                review = client.get_run(v.tags[REVIEW_RUN]) if REVIEW_RUN in v.tags else run
                metrics = review.data.metrics if review else {}
                tags = {**(run.data.tags if run else {}), **v.tags}
                held = [a for a, n in aliases.items() if n == str(v.version)]
                rows.append(
                    {
                        "version": str(v.version),
                        "created": datetime.fromtimestamp(v.creation_timestamp / 1000).isoformat(
                            timespec="minutes"
                        ),
                        "commit": tags.get(COMMIT_TAG) or None,
                        "run_id": v.tags.get("proofline.run_id"),
                        "opinion": v.tags.get("proofline.opinion") or None,
                        "validated": VALIDATED in held,
                        "in_use": any(a in IN_USE for a in held),
                        "gini": _first(metrics, GINI),
                        "psi": (psi := _first(metrics, PSI)),
                        "psi_rag": rate(psi, "STAB-01.psi").rag.value if psi is not None else None,
                    }
                )
            title = (
                (rm.description or "").strip().splitlines()[0] if (rm.description or "").strip() else rm.name
            )
            out[rm.name] = {"title": title, "versions": sorted(rows, key=lambda r: int(r["version"]))}
        return out
    except Exception:  # noqa: BLE001 - the registry is optional; pages never fail on it
        return None


def sync_all(runs_dir: Path | None = None) -> list[dict[str, Any]]:
    """Log every run on disk, oldest first, so the newest validated version holds the alias."""
    base = runs_dir or config.runs_dir()
    dirs = [d for d in base.iterdir() if (d / "run.json").is_file()] if base.is_dir() else []
    dirs.sort(key=lambda d: (_read(d, "run.json") or {}).get("started_at", ""))
    return [sync_run(d) for d in dirs]
