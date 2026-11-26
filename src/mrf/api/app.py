"""Proofline web API for the React app (web/). Run: uv run mrf serve

A thin layer over the same code the CLI and the Streamlit app use: the runner and its gates (every sign-off rule is
enforced by the pipeline, not here), health, the MLflow registry and the repo settings. It binds to localhost and has
no login: names typed at the gates are not authenticated, as in the rest of the prototype.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationError

from mrf import config, workspaces
from mrf.audit import NON_HUMAN_NAMES, Action, AuditEvent, AuditLog, normalise_name
from mrf.graph.runner import Step, current, past_gates, record_starter, resume, retry, start
from mrf.ingest import list_models, load_manifest
from mrf.llm.builder import comment_problems
from mrf.repo import metrics, remediation, sources
from mrf.repo.category import category
from mrf.repo.context import STAGES
from mrf.repo.health import pending_gate, portfolio
from mrf.repo.registry import read_registry, tracking_uri
from mrf.repo.settings import (
    SETTINGS_FILE,
    RepoSettings,
    apply_threshold_overrides,
    load_settings,
    settings_hash,
)
from mrf.repo.team import Team, assign, load_team, save_team
from mrf.schemas import GATE_ROLES, DriftFinding, Gate, Role, Severity
from mrf.ui import list_runs, read_json

WEB_DIST = config.ROOT / "web" / "dist"
#: run files the app may open; everything else in a run folder stays on disk
RUN_FILES = {
    "report.html": "text/html",
    "model_doc.html": "text/html",
    "report.md": "text/markdown",
    "model_doc.md": "text/markdown",
}
RUN_JSON = {
    "inventory",
    "drift",
    "findings",
    "metrics",
    "parity",
    "coverage",
    "opinion",
    "run_summary",
    "run",
}

app = FastAPI(title="Proofline", docs_url="/api/docs", openapi_url="/api/openapi.json")
_graphs: dict[tuple[str, str], Any] = {}


class WorkspaceMiddleware:
    """Demo mode (S5): every request runs inside the visitor's workspace, named by a cookie. API calls without one
    get 401, so the app shows its welcome; static files are served to everyone."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD"):
            _portfolio_memo.clear()
            try:
                await self._serve(scope, receive, send)
            finally:
                _portfolio_memo.clear()
            return
        await self._serve(scope, receive, send)

    async def _serve(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not workspaces.enabled():
            await self.inner(scope, receive, send)
            return
        cookies = {}
        for name, value in scope.get("headers", []):
            if name == b"cookie":
                for part in value.decode("latin-1").split(";"):
                    k, _, v = part.strip().partition("=")
                    cookies[k] = v
        ws = workspaces.path(cookies.get(workspaces.COOKIE))
        api = scope["path"].startswith("/api/") and not scope["path"].startswith("/api/workspace")
        if ws is None and api:
            await JSONResponse({"detail": "no workspace"}, status_code=401)(scope, receive, send)
            return
        token = config.use_workspace(ws)
        try:
            await self.inner(scope, receive, send)
        finally:
            config.reset_workspace(token)


app.add_middleware(WorkspaceMiddleware)


def _warm_parity() -> None:
    """Demo mode: compute each rebuildable model's parity results once, in the background, at start-up (S7)."""
    from mrf.parity import robustness, runs

    for key in list_models():
        try:
            manifest, directory = load_manifest(key)
            entry = next(d for d in manifest.ingest.data if d.role == "model_input")
            robustness.warm(runs.load_inputs(directory, data_path=config.data_root() / entry.path))
        except Exception:  # noqa: BLE001 - a model without a rebuild simply has nothing to warm
            continue


if workspaces.enabled():
    app.router.on_startup.append(lambda: threading.Thread(target=_warm_parity, daemon=True).start())


# ------------------------------------------------------------------------------------------------ demo workspaces


def _workspace_info() -> dict[str, Any]:
    ws = config.workspace()
    return {"demo": True, "ready": ws is not None, **(workspaces.status(ws) if ws else {})}


@app.get("/api/workspace")
def get_workspace() -> dict[str, Any]:
    """Demo mode, and this visitor's live reviews left (S5)."""
    return _workspace_info() if workspaces.enabled() else {"demo": False}


@app.post("/api/workspace")
def new_workspace(response: Response) -> dict[str, Any]:
    """The first visit: a fresh copy of the seeded template, named by a cookie."""
    if not workspaces.enabled():
        raise HTTPException(404, "workspaces are off")
    return _use_workspace(response, workspaces.create())


def _use_workspace(response: Response, workspace_id: str) -> dict[str, Any]:
    secure = config.env().get("MRF_SECURE_COOKIE", "") == "1"
    response.set_cookie(
        workspaces.COOKIE, workspace_id, max_age=30 * 86400, httponly=True, samesite="lax", secure=secure
    )
    ws = workspaces.path(workspace_id)
    return {"demo": True, "ready": True, **workspaces.status(ws)}  # type: ignore[arg-type]


@app.post("/api/workspace/reset")
def reset_workspace(request: Request, response: Response) -> dict[str, Any]:
    """Start over: the visitor's reviews, team and sign-offs go back to the seeded template."""
    workspace_id = request.cookies.get(workspaces.COOKIE)
    if not workspaces.enabled() or workspaces.path(workspace_id) is None:
        raise HTTPException(404, "no workspace")
    ws = str(workspaces.path(workspace_id))
    for key in [k for k in _graphs if k[0] == ws]:
        del _graphs[key]
    return _use_workspace(response, workspaces.reset(workspace_id))  # type: ignore[arg-type]


# ------------------------------------------------------------------------------------------------ helpers


def _graph(model_key: str, run_id: str, mode: str) -> Any:
    from mrf.stages import build_pipeline

    key = (str(config.workspace()), run_id)
    if key not in _graphs:
        _graphs[key], _ = build_pipeline(model_key=model_key, run_id=run_id, mode=mode)
    return _graphs[key]


def _sandbox_github() -> None:
    """In the demo, GitHub issues go only to an explicitly set sandbox repo, never to the model repo's own remote."""
    if workspaces.enabled() and not config.env().get("MRF_GITHUB_REPO", "").strip():
        raise HTTPException(403, "GitHub issues are off in this demo")


def _shared_write() -> None:
    """Settings, sources and agent context are shared by every visitor: read-only in the demo."""
    if workspaces.enabled():
        raise HTTPException(403, "read-only in the demo: this setting is shared by every visitor")


def _run_dir(run_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id) or not (config.runs_dir() / run_id).is_dir():
        raise HTTPException(404, f"no run {run_id}")
    return config.runs_dir() / run_id


def _clean_payload(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """Gate payloads name files by absolute path; the app links to them instead."""
    if not payload:
        return payload
    items = list(payload.get("items") or [])
    sources = list(payload.get("item_sources") or [])
    for i, src in enumerate(sources):
        if src == "file" and i < len(items):
            name = Path(str(items[i]).split(": ", 1)[-1]).name
            items[i] = {"file": name, "label": str(items[i]).split(": ", 1)[0]}
    return {**payload, "items": items}


def _step(graph: Any, run_id: str, step: Step | None) -> dict[str, Any]:
    meta = read_json(run_id, "run.json") or {}
    if step is None:
        status = "no checkpoint"
    elif step.done:
        status = step.state.get("status") or "completed"
    elif step.gate_payload is None:
        status = "stopped in a stage"
    else:
        status = "awaiting gate"
    state = step.state if step else {}
    at = (step.gate_payload or {}).get("gate") if step else None
    trigger = read_json(run_id, "trigger.json")  # what opened the review, when monitoring did
    approvals = [
        {k: a.get(k) for k in ("gate", "role", "reviewer", "decision", "comment", "scripted")}
        for a in state.get("approvals", [])
    ]
    return {
        "run_id": run_id,
        "model_key": meta.get("model_key"),
        "model_name": _model_name(meta["model_key"])[0] if meta.get("model_key") else None,
        "mode": meta.get("mode"),
        "started_at": meta.get("started_at"),
        "scripted": str(meta.get("approvals", "")).startswith("scripted"),
        "status": status,
        "gate": _plain_findings(run_id, _clean_payload(step.gate_payload if step else None)),
        "history": [_clean_payload(p) for p in past_gates(graph, run_id) if p["gate"] != at],
        "approvals": approvals,
        "pending": [
            {k: d.get(k) for k in ("gate", "role", "reviewer", "decision", "comment")}
            for d in _pending(run_id, at)
        ],
        "thread": _thread(run_id, meta, at),
        **(_routing(run_id, meta["model_key"], at, approvals) if meta.get("model_key") else {}),
        "opinion": (state.get("opinion") or {}).get("label"),
        "files": [f for f in RUN_FILES if (config.runs_dir() / run_id / f).is_file()],
        "trigger": {k: trigger.get(k) for k in ("label", "metric", "month", "value", "simulated")}
        if (trigger or {}).get("kind") == "performance_breach"
        else None,
        "started_by": (trigger or {}).get("by"),
    }


def _filled(run_id: str | None, rows: list[dict[str, Any]], fields: tuple[str, ...]) -> list[dict[str, Any]]:
    """Fill {{E:...}} placeholders with the values code stored for that run; citations are dropped from the text
    (each row keeps its evidence IDs)."""
    if not run_id or not rows:
        return rows
    from mrf.evidence.refs import scan_references
    from mrf.evidence.render import display_text
    from mrf.evidence.store import EvidenceStore

    emap = EvidenceStore().evidence_map(run_id)

    def fill(text: str) -> str:
        out, pos = [], 0
        for m in scan_references(text):
            out.append(text[pos : m.start])
            if m.kind == "placeholder":
                ev = emap.get(m.ref or "")
                out.append(display_text(ev) if ev else f"[{m.ref}]")
            pos = m.end
        out.append(text[pos:])
        return re.sub(r"\s+([.,;:])", r"\1", "".join(out)).strip()

    return [{**r, **{f: fill(str(r[f])) for f in fields if isinstance(r.get(f), str)}} for r in rows]


def _explained(run_id: str | None, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Findings with their plain title: the test each came from, or what the document and the code disagree on."""
    from mrf.repo.validation_tests import explain

    if not run_id:
        return findings
    return explain(
        run_id, findings, _filled(run_id, read_json(run_id, "drift.json") or [], ("doc_says", "code_does"))
    )


def _plain_findings(run_id: str, payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if not payload or not payload.get("findings"):
        return payload
    return {**payload, "findings": _explained(run_id, payload["findings"])}


def _routing(
    run_id: str, model_key: str, gate: str | None, approvals: list[dict[str, Any]]
) -> dict[str, Any]:
    """Who the gate is assigned to (by the team's rules) and who owns the model; advisory only (D-062)."""
    team = load_team()
    if gate is None:
        return {"assigned": {}, "owner": team.owners.get(model_key)}
    tier = (read_json(run_id, "inventory.json") or {}).get("tier")
    _, language = _model_name(model_key)
    return {
        "assigned": assign(team, gate, model_key, tier, language, approvals),
        "owner": team.owners.get(model_key),
    }


def _model_name(key: str) -> tuple[str, str]:
    try:
        m, _ = load_manifest(key)
        return m.name, m.ingest.language
    except (KeyError, OSError, ValueError):
        return key, ""


# ------------------------------------------------------------------------------------------------ repo


@app.get("/api/repo")
def repo() -> dict[str, Any]:
    r = config.model_repo()
    return {
        "connected": r is not None,
        "name": r.name if r else None,
        "registry": sources.registry_kind(tracking_uri()),
        "settings_hash": settings_hash(r) if r else None,
        "llm_mode": config.llm_mode(),
        "has_gemini_key": bool(config.env().get("GEMINI_API_KEY")),
    }


def _description(key: str, run_id: str | None) -> str | None:
    """The intended use the latest inventory found, else the old inventory's claim."""
    found = (read_json(run_id, "inventory.json") or {}).get("intended_use") if run_id else None
    if found:
        return found
    try:
        m, _ = load_manifest(key)
        return m.claimed.intended_use if m.claimed else None
    except (KeyError, OSError, ValueError):
        return None


def _model_type(key: str, run_id: str | None) -> str | None:
    """The model type the latest inventory found, else the old inventory's claim."""
    found = (read_json(run_id, "inventory.json") or {}).get("model_type") if run_id else None
    if found:
        return found
    try:
        m, _ = load_manifest(key)
        return m.claimed.model_type if m.claimed else None
    except (KeyError, OSError, ValueError):
        return None


PORTFOLIO_TTL = 5.0  # seconds; any write through the API clears it sooner
_portfolio_memo: dict[tuple[str, ...], tuple[float, list[dict[str, Any]]]] = {}


@app.get("/api/portfolio")
def get_portfolio() -> list[dict[str, Any]]:
    """Every model's health. Several pages and endpoints ask for it at once, so it is kept for a few seconds."""
    key = (str(config.runs_dir()), str(config.model_repo()), str(config.team_db()))
    hit = _portfolio_memo.get(key)
    if hit and time.monotonic() - hit[0] < PORTFOLIO_TTL:
        return hit[1]
    out = _portfolio()
    _portfolio_memo[key] = (time.monotonic(), out)
    return out


def _portfolio() -> list[dict[str, Any]]:
    team = load_team()
    approvals = AuditLog(runs_dir=config.runs_dir()).approvals_by_run()
    registered = set(read_registry())
    out = []
    for h in portfolio():
        name, language = _model_name(h.model_key)
        assigned: dict[str, str] = {}
        if h.pending_gate and h.latest_run:
            signed = [
                {"gate": a.gate.value, "decision": a.decision.value, "reviewer": a.reviewer}
                for a in approvals.get(h.latest_run, [])
            ]
            assigned = assign(team, h.pending_gate, h.model_key, h.tier, language, signed)
            for d in _pending(h.latest_run, h.pending_gate):  # signed, waiting for the others
                assigned.pop(d["role"], None)
        model_type = _model_type(h.model_key, h.latest_run)
        out.append(
            {
                **h.__dict__,
                "components": [c.__dict__ for c in h.components],
                "name": name,
                "language": language,
                "model_type": model_type,
                "description": _description(h.model_key, h.latest_run),
                "category": category(model_type),
                "owner": team.owners.get(h.model_key),
                "assigned": assigned,
                "demo": _is_demo(h.model_key),
                "provenance": _provenance(h.model_key),
                "sources": ["git"] + (["mlflow"] if _inventory_id(h.model_key) in registered else []),
                "remediation": remediation.summary(
                    config.runs_dir() / h.validated_run, read_json(h.validated_run, "findings.json") or []
                )
                if h.validated_run
                else None,
            }
        )
    return out


def _provenance(key: str) -> dict[str, Any]:
    """Who wrote the model's code and under which licence (model.yaml provenance)."""
    try:
        return load_manifest(key)[0].provenance.model_dump(mode="json")
    except (KeyError, OSError, ValueError):
        return {}


def _inventory_id(key: str) -> str:
    """The registered model's name in MLflow: the inventory ID, else the key."""
    try:
        return load_manifest(key)[0].inventory_id or key
    except (KeyError, OSError, ValueError):
        return key


def _is_demo(key: str) -> bool:
    """A demo model has a manifest but no code, so it cannot be reviewed."""
    try:
        m, d = load_manifest(key)
    except (KeyError, OSError, ValueError):
        return False
    return not (d / m.ingest.entrypoint).is_file()


@app.get("/api/models/{key}")
def model(key: str) -> dict[str, Any]:
    if key not in list_models():
        raise HTTPException(404, f"no model {key}")
    manifest, directory = load_manifest(key)
    health = next(h for h in get_portfolio() if h["model_key"] == key)
    runs_ = [r for r in runs() if r["model_key"] == key]

    def latest(name: str, run_id: str | None) -> Any:
        return read_json(run_id, f"{name}.json") if run_id else None

    drift_run = next((r["run_id"] for r in runs_ if latest("drift", r["run_id"]) is not None), None)
    return {
        "key": key,
        "name": manifest.name,
        "inventory_id": manifest.inventory_id,
        "language": manifest.ingest.language,
        "provenance": manifest.provenance.model_dump(mode="json"),
        "claimed": manifest.claimed.model_dump(mode="json") if manifest.claimed else {},  # untrusted
        "health": health,
        "inventory": next((i for r in runs_ if (i := latest("inventory", r["run_id"]))), None),
        "drift": _filled(drift_run, latest("drift", drift_run) or [], ("doc_says", "code_does")),
        "drift_run": drift_run,
        "findings": [
            {**f, "remediation": _fix(health["validated_run"], f)}
            for f in _explained(
                health["validated_run"],
                _filled(
                    health["validated_run"],
                    latest("findings", health["validated_run"]) or [],
                    ("title", "description", "recommendation"),
                ),
            )
        ],
        "runs": runs_,
        "git_commit": sources.folder_commit(directory),
        "registry": lineage(manifest.inventory_id or key, directory),
        "owner": load_team().owners.get(key),
    }


class OwnerBody(BaseModel):
    owner: str | None = None


@app.get("/api/models/{key}/tests")
def model_tests(key: str) -> dict[str, Any]:
    """The latest review's validation tests, worst first, each with its history."""
    from mrf.repo.validation_tests import model_tests as tests

    if key not in list_models():
        raise HTTPException(404, f"no model {key}")
    return tests(key)


@app.put("/api/models/{key}/owner")
def set_owner(key: str, body: OwnerBody) -> dict[str, Any]:
    """Set or clear a model's owner; the owner must be on the team (D-062)."""
    if key not in list_models():
        raise HTTPException(404, f"no model {key}")
    team = load_team()
    owners = {k: v for k, v in team.owners.items() if k != key} | ({key: body.owner} if body.owner else {})
    try:
        team = Team.model_validate({**team.model_dump(mode="json"), "owners": owners})
    except ValidationError as err:
        raise HTTPException(
            422, "; ".join(e["msg"].removeprefix("Value error, ") for e in err.errors())
        ) from err
    save_team(team)
    return {"owner": team.owners.get(key)}


def lineage(name: str, directory: Path | None) -> list[dict[str, Any]]:
    """Registry versions, newest first, each with its flags: code changed in Git since the build, or in use without
    a passing review. Without a Git folder only the second can be told."""
    out = []
    for v in reversed((read_registry().get(name) or {}).get("versions", [])):
        flags = []
        if directory and sources.changed_since(directory, v["commit"]):
            flags.append("changed")
        if v["in_use"] and (not v["run_id"] or v["opinion"] == "not_fit"):
            flags.append("unvalidated")
        out.append({**v, "flags": flags})
    return out


@app.get("/api/sources")
def get_sources() -> dict[str, Any]:
    """The two places models come from, and whether each is reachable."""
    r = config.model_repo()
    uri = tracking_uri()
    registry = read_registry()
    return {
        "git": {
            "connected": r is not None,
            "path": str(r) if r else None,
            "name": r.name if r else "legacy_models",
            "remote": sources.remote(r) if r else None,
            "models": len(list_models()),
        },
        "registry": {
            "connected": bool(registry),
            "uri": re.sub(r"//[^@/]+@", "//", uri),
            "kind": sources.registry_kind(uri),
            "models": len(registry),
        },
    }


class SourceBody(BaseModel):
    kind: Literal["git", "mlflow"]
    value: str | None = None


@app.put("/api/sources")
def put_source(body: SourceBody) -> dict[str, Any]:
    """Connect, change or remove a source. Kept in .env, so it holds after a restart; None disconnects."""
    _shared_write()
    value = (body.value or "").strip() or None
    if body.kind == "git":
        if value and not (Path(value).expanduser() / "models").is_dir():
            raise HTTPException(422, f"{value} has no models/ folder")
        config.set_env("MRF_MODEL_REPO", value)
    else:
        config.set_env("MLFLOW_TRACKING_URI", value)
    return get_sources()


@app.get("/api/registry")
def get_registry() -> list[dict[str, Any]]:
    """Every registered model, linked to its Git model where the inventory IDs match, oldest version first, each
    with its flags (see lineage)."""
    keys = {_inventory_id(k): k for k in list_models()}
    out = []
    for n, m in read_registry().items():
        key = keys.get(n)
        directory = load_manifest(key)[1] if key else None
        out.append({"name": n, "title": m["title"], "key": key, "versions": lineage(n, directory)[::-1]})
    return out


def _log_run(run_dir: Path) -> None:
    """Log a review to the registry. The registry is optional, so a failure is left for `mrf mlflow-sync`."""
    from mrf.repo.registry import sync_run

    try:
        sync_run(run_dir)
    except Exception:  # noqa: BLE001 - the registry never blocks a sign-off
        pass


def _log_when_done(step: Step | None, run_id: str, tasks: BackgroundTasks) -> None:
    """A finished review reaches the registry on its own, after the response is sent (D-066)."""
    if step and step.done:
        tasks.add_task(_log_run, config.runs_dir() / run_id)


# ------------------------------------------------------------------------------------------------ runs


class StartRun(BaseModel):
    model_key: str
    mode: str = "replay"
    started_by: str = Field(default="", max_length=80)


class Decisions(BaseModel):
    decisions: list[dict[str, Any]]


@app.get("/api/runs")
def runs() -> list[dict[str, Any]]:
    """Every run, newest first; an unfinished run also says which gate it waits at and for whom."""
    audit = AuditLog(runs_dir=config.runs_dir())
    out = []
    for r in list_runs():
        if r.mode == "demo":  # seeded history: counts in the metrics only
            continue
        name, _ = _model_name(r.model_key)
        gate, roles, escalated = None, [], False
        signed: list[dict[str, Any]] = []
        if r.status != "completed":
            signed = [
                {"gate": a.gate.value, "decision": a.decision.value, "reviewer": a.reviewer}
                for a in audit.approvals(r.run_id)
            ]
            gate, escalated = pending_gate(signed)
            roles = [role.value for role in GATE_ROLES[Gate(gate)]]
        out.append(
            {
                **r.__dict__,
                "model_name": name,
                "gate": gate,
                "roles": roles,
                "escalated": escalated,
                **_routing(r.run_id, r.model_key, gate, signed),
            }
        )
    return out


@app.post("/api/runs")
def start_run(body: StartRun) -> dict[str, Any]:
    if body.model_key not in list_models():
        raise HTTPException(404, f"no model {body.model_key}")
    if _is_demo(body.model_key):
        raise HTTPException(422, f"{body.model_key} is a demo model with no code")
    if body.mode not in ("replay", "record", "live"):
        raise HTTPException(422, "mode must be replay, record or live")
    if body.mode != "replay" and not config.env().get("GEMINI_API_KEY"):
        raise HTTPException(422, "record and live modes need a Gemini key in .env")
    mode, notice = body.mode, None
    if workspaces.enabled() and mode != "replay":
        ws = config.workspace()
        if mode == "record" or ws is None or not workspaces.spend_live(ws):
            mode, notice = "replay", "No live reviews left, so this review replays recorded answers."
    from mrf.stages import build_pipeline

    run_id = f"R{datetime.now():%m%d%H%M%S}-{body.model_key}"
    graph, initial = build_pipeline(model_key=body.model_key, run_id=run_id, mode=mode)
    _graphs[(str(config.workspace()), run_id)] = graph
    if by := body.started_by.strip():
        record_starter(run_id, body.model_key, by)
    out = _step(graph, run_id, start(graph, run_id, initial))
    return {**out, "notice": notice} if notice else out


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    _run_dir(run_id)
    meta = read_json(run_id, "run.json") or {}
    if not meta:
        raise HTTPException(404, "run has no run.json")
    if meta.get("mode") == "demo":  # seeded history: no pipeline behind it
        opinion = (read_json(run_id, "run_summary.json") or {}).get("opinion") or {}
        return {
            "run_id": run_id,
            "model_key": meta["model_key"],
            "model_name": _model_name(meta["model_key"])[0],
            "mode": "demo",
            "started_at": meta.get("started_at"),
            "scripted": True,
            "status": "completed",
            "gate": None,
            "history": [],
            "approvals": meta.get("signoffs", []),
            "thread": _thread(run_id, meta, None),
            "assigned": {},
            "owner": load_team().owners.get(meta["model_key"]),
            "opinion": opinion.get("label"),
            "files": [],
        }
    graph = _graph(meta["model_key"], run_id, meta.get("mode", "replay"))
    return _step(graph, run_id, current(graph, run_id))


@app.post("/api/runs/{run_id}/decisions")
def decide(run_id: str, body: Decisions, tasks: BackgroundTasks) -> dict[str, Any]:
    """Sign a gate. The pipeline checks every rule; a refused sign-off comes back with the gate and its error."""
    run_dir = _run_dir(run_id)
    meta = read_json(run_id, "run.json") or {}
    graph = _graph(meta["model_key"], run_id, meta.get("mode", "replay"))
    step = current(graph, run_id)
    payload = (step.gate_payload if step else None) or {}
    if not payload:
        raise HTTPException(409, "this run is not waiting at a gate")
    held = _pending(run_id, payload["gate"])
    for d in body.decisions:
        if d.get("decision") == "reject" and (problems := comment_problems(str(d.get("comment") or ""))):
            # a rejection's comment reaches the rerun's prompt, quoted as data; an instruction is refused (I-73)
            raise HTTPException(422, f"Comment not sent: {problems[0]}. Say what is wrong instead.")
    for d in body.decisions:
        d["scripted"] = False  # typed in the app by a person
        if d.get("gate") != payload["gate"]:
            raise HTTPException(409, f"the run waits at {payload['gate']}, not {d.get('gate')}")
        if d.get("role") in {h["role"] for h in held}:
            raise HTTPException(409, f"{ROLE_LABEL.get(d['role'], d['role'])} has already signed {d['gate']}")
        if _norm(d.get("reviewer")) in {_norm(h["reviewer"]) for h in held}:
            raise HTTPException(422, "one person signs one role at a gate (separation of duties)")
    for d in body.decisions:
        d["at"] = datetime.now(UTC).isoformat()
    merged = held + body.decisions
    rejecting = any(d.get("decision") == "reject" for d in merged)
    file = run_dir / PENDING_FILE
    if not rejecting and {d["role"] for d in merged} < set(payload["roles"]):
        # Each person signs their own role; the gate resumes once every role has signed (or one rejects).
        file.write_text(json.dumps({"gate": payload["gate"], "decisions": merged}, indent=1))
        return _step(graph, run_id, step)
    file.unlink(missing_ok=True)
    merged = [{k: v for k, v in d.items() if k != "at"} for d in merged]
    try:
        step = resume(graph, run_id, merged if len(merged) > 1 else merged[0])
    except (ValueError, ValidationError) as err:
        raise HTTPException(422, str(err)) from err
    if (
        held
        and step
        and (step.gate_payload or {}).get("gate") == payload["gate"]
        and step.gate_payload.get("error")
    ):
        file.write_text(
            json.dumps({"gate": payload["gate"], "decisions": held}, indent=1)
        )  # keep earlier signers
    _log_when_done(step, run_id, tasks)
    return _step(graph, run_id, step)


def _thread(run_id: str, meta: dict[str, Any], gate: str | None) -> list[dict[str, Any]]:
    """Every gate's conversation, oldest first: comments, sign-offs, and sign-offs held until the others sign."""
    if meta.get("mode") == "demo":
        return [
            {
                "kind": s["decision"],
                "gate": s["gate"],
                "author": s["reviewer"],
                "role": s["role"],
                "text": s.get("comment"),
                "at": s.get("at"),
            }
            for s in meta.get("signoffs", [])
        ]
    out = []
    for r in AuditLog(runs_dir=config.runs_dir()).records(run_id):
        e = r.event
        if e.action == Action.GATE_DECISION:
            a = e.data.get("approval") or {}
            out.append(
                {
                    "kind": a.get("decision"),
                    "gate": a.get("gate"),
                    "author": a.get("reviewer"),
                    "role": a.get("role"),
                    "text": a.get("comment"),
                    "at": a.get("timestamp"),
                    "scripted": a.get("scripted", False),
                }
            )
        elif e.action == Action.GATE_COMMENT:
            out.append(
                {
                    "kind": "comment",
                    "gate": e.gate.value if e.gate else None,
                    "author": e.actor_name,
                    "role": e.role.value if e.role else None,
                    "text": e.rationale,
                    "at": e.ts_utc.isoformat(),
                }
            )
    out += [
        {
            "kind": "approve",
            "gate": d["gate"],
            "author": d["reviewer"],
            "role": d["role"],
            "text": d.get("comment"),
            "at": d.get("at"),
            "held": True,
        }
        for d in _pending(run_id, gate)
    ]
    return sorted(out, key=lambda x: x["at"] or "")


class CommentBody(BaseModel):
    gate: Gate
    author: str
    text: str
    role: str | None = None


@app.post("/api/runs/{run_id}/comments")
def comment(run_id: str, body: CommentBody) -> list[dict[str, Any]]:
    """Add a comment to a gate's thread. Comments stay with the reviewers; they are never sent to an agent."""
    _run_dir(run_id)
    meta = read_json(run_id, "run.json") or {}
    if meta.get("mode") == "demo":
        raise HTTPException(409, "demo reviews are read-only")
    author, text = " ".join(body.author.split()), body.text.strip()
    if not author or not text:
        raise HTTPException(422, "a comment needs your name and some text")
    if normalise_name(author) in NON_HUMAN_NAMES:
        raise HTTPException(422, f"{author!r} is not a person")
    AuditLog(runs_dir=config.runs_dir()).append(
        AuditEvent(
            run_id=run_id,
            action=Action.GATE_COMMENT,
            actor_type="human",
            actor_name=author,
            role=body.role if body.role in {r.value for r in Role} else None,
            gate=body.gate,
            model_id=meta.get("model_key"),
            rationale=text,
        )
    )
    return _thread(run_id, meta, body.gate.value)


def _fix(run_id: str | None, finding: dict[str, Any]) -> dict[str, Any] | None:
    """A finding's remediation: its status and GitHub links; None for a finding that is not a condition."""
    if not run_id:
        return None
    finding_id = finding["id"]
    data = remediation.load(config.runs_dir() / run_id)
    if finding_id not in remediation.tracked_ids(data, [finding]):
        return None
    pr = (data["items"].get(finding_id) or {}).get("pr") or {}
    return {
        "status": remediation.status(data, finding_id),
        "issue": (data.get("issue") or {}).get("url"),
        "pr": pr.get("url"),
    }


def _repo_runs() -> list[Path]:
    """Run folders of the connected model repo."""
    repo = config.model_repo()
    out = []
    for d in config.runs_dir().iterdir() if config.runs_dir().is_dir() else []:
        meta = read_json(d.name, "run.json") or {}
        if meta.get("model_key") and meta.get("model_repo") == (repo.name if repo else None):
            out.append(d)
    return out


def _validated(key: str) -> tuple[dict[str, Any], str, list[dict[str, Any]]]:
    """A model's health, its latest validated run and that run's findings."""
    h = next((x for x in get_portfolio() if x["model_key"] == key), None)
    if h is None or not h["validated_run"]:
        raise HTTPException(404, f"{key} has no validation")
    run_id = h["validated_run"]
    findings = _filled(
        run_id, read_json(run_id, "findings.json") or [], ("title", "description", "recommendation")
    )
    return h, run_id, findings


@app.get("/api/models/{key}/remediation/draft")
def remediation_draft(key: str) -> dict[str, str]:
    """The issue Proofline proposes for the latest validation, for a person to edit."""
    h, run_id, findings = _validated(key)
    return remediation.draft(config.runs_dir() / run_id, key, h["name"], findings)


class IssueBody(BaseModel):
    title: str
    body: str


@app.post("/api/models/{key}/remediation")
def open_remediation(key: str, issue: IssueBody) -> dict[str, Any]:
    """Open the latest validation's GitHub issue as a person wrote it (a person clicks; never automatic)."""
    _sandbox_github()
    _, run_id, findings = _validated(key)
    title = " ".join(issue.title.split())
    if not title:
        raise HTTPException(422, "the issue needs a title")
    try:
        number = remediation.open_issue(config.runs_dir() / run_id, key, title, issue.body, findings)
    except remediation.GitHubError as err:
        raise HTTPException(502, str(err)) from err
    return {"issue": number}


@app.post("/api/remediation/sync")
def sync_remediation() -> dict[str, Any]:
    """Refresh issue and PR states from GitHub."""
    _sandbox_github()
    try:
        return {"changed": remediation.sync(_repo_runs()), "repo": remediation.repo_slug()}
    except remediation.GitHubError as err:
        raise HTTPException(502, str(err)) from err


@app.get("/api/metrics")
def get_metrics() -> dict[str, Any]:
    validated = [config.runs_dir() / h["validated_run"] for h in get_portfolio() if h["validated_run"]]
    out = metrics.compute(_repo_runs(), validated, AuditLog(runs_dir=config.runs_dir()))
    repo = config.model_repo()
    out["review_target_days"] = load_settings(repo).review_target_days if repo else None
    return out


PENDING_FILE = "pending_signoffs.json"
ROLE_LABEL = {"model_developer": "The model developer", "independent_validator": "The independent validator"}


def _norm(name: Any) -> str:
    return " ".join(str(name or "").split()).lower()


def _pending(run_id: str, gate: str | None) -> list[dict[str, Any]]:
    """Sign-offs held at a gate until every role has signed."""
    held = read_json(run_id, PENDING_FILE) or {}
    return held.get("decisions", []) if gate and held.get("gate") == gate else []


@app.post("/api/runs/{run_id}/retry")
def retry_run(run_id: str, tasks: BackgroundTasks) -> dict[str, Any]:
    _run_dir(run_id)
    meta = read_json(run_id, "run.json") or {}
    graph = _graph(meta["model_key"], run_id, meta.get("mode", "replay"))
    step = retry(graph, run_id)
    _log_when_done(step, run_id, tasks)
    return _step(graph, run_id, step)


@app.get("/api/runs/{run_id}/data/{name}")
def run_data(run_id: str, name: str) -> Any:
    _run_dir(run_id)
    if name not in RUN_JSON:
        raise HTTPException(404, f"{name} is not shared")
    return read_json(run_id, f"{name}.json")


@app.get("/api/runs/{run_id}/files/{name}")
def run_file(run_id: str, name: str) -> FileResponse:
    path = _run_dir(run_id) / name
    if name not in RUN_FILES or not path.is_file():
        raise HTTPException(404, f"{name} is not available")
    return FileResponse(path, media_type=RUN_FILES[name])


@app.get("/api/runs/{run_id}/evidence")
def evidence(run_id: str) -> list[dict[str, Any]]:
    from mrf.evidence.store import EvidenceStore

    _run_dir(run_id)
    return [{**e.model_dump(mode="json"), "ref": e.ref} for e in EvidenceStore().list_run(run_id)]


@app.get("/api/impact")
def impact() -> dict[str, Any]:
    """The business case (notebooks/business_case.py) and the KPIs (mrf kpis), as published in results/ (S8)."""

    def load(name: str) -> Any:
        path = config.RESULTS_DIR / name
        return json.loads(path.read_text()) if path.exists() else None

    return {"business_case": load("business_case.json"), "kpis": (load("kpis.json") or {}).get("kpis")}


@app.get("/api/monitoring")
def monitoring(model: str | None = None) -> dict[str, Any]:
    """The latest performance monitoring (simulated monthly batches); measured without opening reviews if none."""
    from mrf.monitoring import latest, portfolio_trend, run_monitoring

    data = latest() or run_monitoring(open_reviews=False)
    data["portfolio"] = portfolio_trend(data["models"])
    if model:
        data = {**data, "models": [m for m in data["models"] if m["model_key"] == model]}
    return data


@app.get("/api/runs/{run_id}/parity")
def run_parity(run_id: str) -> dict[str, Any]:
    """The parity panel of a review: L0–L4 per port, the diagnosis, the fix, the extra checks and the sign-off."""
    from mrf.repo.parity_view import parity_view

    _run_dir(run_id)
    view = parity_view(run_id)
    if view is None:
        raise HTTPException(404, f"{run_id} has no rebuild")
    return view


@app.get("/api/runs/{run_id}/findings/{finding_id}/proof")
def finding_proof(run_id: str, finding_id: str) -> dict[str, Any]:
    """The document passages, code lines and values a finding rests on, at the commit the review ran on."""
    from mrf.evidence.store import EvidenceStore
    from mrf.repo.proof import proof

    _run_dir(run_id)
    findings = read_json(run_id, "findings.json") or read_json(run_id, "findings_draft.json") or []
    drift = read_json(run_id, "drift.json") or []  # a drift item carries the same evidence links (S7)
    finding = next((f for f in [*findings, *drift] if f.get("id") == finding_id), None)
    if finding is None:
        raise HTTPException(404, f"no finding {finding_id} in {run_id}")
    meta = read_json(run_id, "run.json") or {}
    try:
        manifest, directory = load_manifest(meta["model_key"])
    except (KeyError, OSError, ValueError) as err:
        raise HTTPException(404, "the reviewed model is not in the connected repo") from err
    evidence = {e.id: e for e in EvidenceStore().list_run(run_id)}
    return proof(
        finding,
        evidence,
        read_json(run_id, "metrics.json") or [],
        directory,
        manifest.ingest.code_files or [manifest.ingest.entrypoint],
        meta.get("model_commit"),
    )


# ------------------------------------------------------------------------------------------------ settings


def _require_repo() -> Path:
    r = config.model_repo()
    if r is None:
        raise HTTPException(409, "no model repo connected (set MRF_MODEL_REPO)")
    return r


class TextBody(BaseModel):
    text: str


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    r = _require_repo()
    path = r / SETTINGS_FILE
    return {"text": path.read_text() if path.exists() else "", "hash": settings_hash(r)}


@app.put("/api/settings")
def put_settings(body: TextBody) -> dict[str, Any]:
    """Validate, then write. A new run's G1 approves the changed file through the config hash."""
    _shared_write()
    r = _require_repo()
    try:
        RepoSettings.model_validate(yaml.safe_load(body.text) or {})
    except (yaml.YAMLError, ValidationError, ValueError) as err:
        raise HTTPException(422, str(err)) from err
    (r / SETTINGS_FILE).write_text(body.text)
    config.env.cache_clear()
    return get_settings()


def _default_thresholds() -> dict[str, Any]:
    """config/thresholds.yaml without the repo's overrides."""
    return yaml.safe_load((config.CONFIG_DIR / "thresholds.yaml").read_text())


def _settings_options() -> dict[str, Any]:
    """What the settings form offers: each agent role's default model, the metrics that have bands, and the
    drift categories and severities a rule can name."""
    llm = config.load_yaml("llm.yaml")["roles"]
    models = sorted({m for v in llm.values() for m in [v["model"], *v.get("fallback", [])]})
    metrics = _default_thresholds()["metrics"]
    return {
        "llm": {role: v["model"] for role, v in llm.items()},
        "models": models,
        "metrics": [
            {"key": k, "green": v["green"], "amber": v["amber"]} for k, v in metrics.items() if "green" in v
        ],
        "drift_categories": list(get_args(DriftFinding.model_fields["category"].annotation)),
        "severities": [s.value for s in Severity],
    }


@app.get("/api/settings/form")
def get_settings_form() -> dict[str, Any]:
    """proofline.yaml as fields, for the Stages and Schedule settings."""
    r = _require_repo()
    try:
        settings = load_settings(r)
    except (yaml.YAMLError, ValidationError, ValueError) as err:
        raise HTTPException(422, f"{SETTINGS_FILE} is not valid: {err}") from err
    return {
        "settings": settings.model_dump(mode="json"),
        "options": _settings_options(),
        "hash": settings_hash(r),
    }


@app.put("/api/settings/form")
def put_settings_form(body: dict[str, Any]) -> dict[str, Any]:
    """Validate the fields, then write them as proofline.yaml (its comments are not kept)."""
    _shared_write()
    r = _require_repo()
    try:
        settings = RepoSettings.model_validate(body)
        apply_threshold_overrides(_default_thresholds(), settings)
    except (ValidationError, ValueError) as err:
        raise HTTPException(422, str(err)) from err
    header = "# Proofline settings. Hashed into the config that the independent validator approves at G1.\n"
    (r / SETTINGS_FILE).write_text(header + yaml.safe_dump(settings.model_dump(), sort_keys=False))
    config.env.cache_clear()
    return get_settings_form()


def _context_paths(r: Path) -> list[str]:
    paths = ["context/global.md"] + [f"context/{s}.md" for s in STAGES]
    paths += [d.relative_to(r).as_posix() + "/context.md" for d in list_models().values()]
    return paths


@app.get("/api/context")
def get_context() -> list[dict[str, Any]]:
    r = _require_repo()
    out = []
    for p in _context_paths(r):
        f = r / p
        out.append({"path": p, "exists": f.is_file(), "text": f.read_text() if f.is_file() else ""})
    return out


@app.put("/api/context")
def put_context(body: dict[str, str]) -> dict[str, Any]:
    _shared_write()
    r = _require_repo()
    path, text = body.get("path", ""), body.get("text", "")
    if path not in _context_paths(r):  # an allow-list: no other file in the repo can be written
        raise HTTPException(422, f"{path} is not a context file")
    f = r / path
    if text.strip():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    elif f.exists():
        f.unlink()
    return {"path": path, "exists": f.is_file()}


def _model_context_path(key: str) -> str:
    r = _require_repo()
    folder = list_models().get(key)
    if folder is None:
        raise HTTPException(404, f"no model {key}")
    return folder.relative_to(r).as_posix() + "/context.md"


@app.get("/api/models/{key}/context")
def get_model_context(key: str) -> dict[str, Any]:
    """The model owner's notes for this model's agents; the validator never reads them."""
    f = config.model_repo() / _model_context_path(key)
    return {"text": f.read_text() if f.is_file() else ""}


@app.put("/api/models/{key}/context")
def put_model_context(key: str, body: TextBody) -> dict[str, Any]:
    return put_context({"path": _model_context_path(key), "text": body.text})


@app.get("/api/team")
def get_team() -> dict[str, Any]:
    return load_team().model_dump(mode="json")


@app.put("/api/team")
def put_team(body: dict[str, Any]) -> dict[str, Any]:
    """Replace the team. Checked whole: every owner and rule names a person on the team who holds the role."""
    try:
        team = Team.model_validate(body)
    except ValidationError as err:
        raise HTTPException(
            422, "; ".join(e["msg"].removeprefix("Value error, ") for e in err.errors())
        ) from err
    return save_team(team).model_dump(mode="json")


# ------------------------------------------------------------------------------------------------ frontend

if WEB_DIST.is_dir():
    app.frontend("/", directory=str(WEB_DIST), fallback="index.html")
