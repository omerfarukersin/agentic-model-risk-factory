"""Command-line interface: `uv run mrf ...`.

`mrf run --model m1` runs the five-stage pipeline and stops at every human gate. In the terminal you review
each gate and sign it with your name and role; `--approvals <file>` replays scripted decisions instead
(used by the replay test and the recorded demo, and always disclosed as scripted).
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import typer
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from mrf import __version__, config

app = typer.Typer(
    help="Proofline: agentic model risk factory. Agents draft. Code proves. People sign.",
    no_args_is_help=True,
)
console = Console()

ROLE_LABEL = {
    "model_developer": "Model developer",
    "independent_validator": "Independent validator",
    "approver": "Approver",
}


@app.command()
def version() -> None:
    """Show the Proofline version."""
    console.print(f"Proofline {__version__}")


@app.command()
def models() -> None:
    """List the legacy models available to the factory."""
    from mrf.ingest import list_models, load_manifest

    table = Table(title="Legacy models")
    for col in ("id", "name", "language", "folder"):
        table.add_column(col)
    for key, directory in list_models().items():
        manifest, _ = load_manifest(directory)
        table.add_row(
            key, manifest.name, manifest.ingest.language, str(directory.relative_to(config.data_root()))
        )
    console.print(table)


@app.command()
def cards() -> None:
    """Show the agent cards: our own agents, registered and tiered in the inventory."""
    data = config.load_yaml("agent_cards.yaml")["agents"]
    llm = config.load_yaml("llm.yaml")["roles"]
    table = Table(title="Proofline agents (self-governance, P5)")
    for col in ("agent", "tier", "model", "prompt", "gate"):
        table.add_column(col)
    for c in data:
        table.add_row(
            c["name"], str(c["tier"]), llm[c["llm_role"]]["model"], c["prompt_version"], c["human_gate"]
        )
    console.print(table)


#: evidence IDs are E-<run id>-<TYPE>-..., so a run ID must not contain these words between hyphens (I-62)
EVIDENCE_TYPE_WORDS = ("CODE", "DOC", "DATA", "MET", "PLOT", "PAR", "TEST", "APPROVAL", "FC")


def _new_run_id(model: str) -> str:
    return f"R{datetime.now():%m%d%H%M%S}-{model}"


def _show_payload(payload: dict[str, Any]) -> None:
    gate = payload.get("gate", "?")
    roles = ", ".join(ROLE_LABEL.get(r, r) for r in payload.get("roles", []))
    body = [f"[bold]{payload.get('title', '')}[/bold]", payload.get("summary", "")]
    for item in payload.get("items", []):
        body.append(f" • {item}")
    if payload.get("evidence"):
        body.append("[dim]Evidence: " + " · ".join(payload["evidence"][:12]) + "[/dim]")
    if payload.get("warnings"):
        body.extend(f"[yellow]⚠ {w}[/yellow]" for w in payload["warnings"])
    if payload.get("notice"):
        body.append(f"[yellow]{payload['notice']}[/yellow]")
    if payload.get("error"):
        body.append(f"[red]Previous sign-off not accepted: {payload['error']}[/red]")
    console.print(
        Panel("\n".join(b for b in body if b), title=f"Gate {gate} · signed by: {roles}", expand=False)
    )


def _ask_decisions(payload: dict[str, Any]) -> list[dict[str, Any]]:
    decisions = []
    for role in payload.get("roles", []):
        start = time.time()
        reviewer = Prompt.ask(f"{ROLE_LABEL.get(role, role)}: your name")
        decision = Prompt.ask("Decision", choices=["approve", "reject"])  # no default (I-13)
        comment = Prompt.ask("Comment (optional)", default="")
        edits: dict[str, Any] = {}
        if decision == "approve" and payload.get("gate") == "G4" and role == "independent_validator":
            allowed = payload.get("opinions") or payload.get("allowed_opinions", [])  # all four (I-12)
            edits["opinion"] = Prompt.ask("Validation opinion", choices=allowed)  # no default (I-13)
            edits["opinion_rationale"] = Prompt.ask("Rationale for the opinion")
            ids = {f["id"] for f in payload.get("findings", [])}
            reject = Prompt.ask("Findings to reject (IDs, comma-separated; blank for none)", default="")
            chosen = [x.strip().upper() for x in reject.split(",") if x.strip().upper() in ids]
            if chosen:
                edits["findings"] = {fid: "rejected" for fid in chosen}
                if not comment:
                    comment = Prompt.ask("Why are they rejected?")
        decisions.append(
            {
                "gate": payload["gate"],
                "role": role,
                "reviewer": reviewer,
                "decision": decision,
                "comment": comment,
                "edits": edits,
                "seconds_spent": round(time.time() - start, 1),
            }
        )
        if decision == "reject":
            break
    return decisions


@app.command()
def run(
    model: str = typer.Option(..., "--model", "-m", help="Legacy model id, e.g. m1"),
    mode: str = typer.Option(None, "--mode", help="LLM mode: record | replay | live (default: MRF_LLM_MODE)"),
    approvals: Path = typer.Option(None, "--approvals", help="YAML file with scripted gate decisions"),
    run_id: str = typer.Option(None, "--run-id", help="Reuse a run id (default: a new one)"),
    cold_reviewer: bool = typer.Option(
        False,
        "--cold-reviewer",
        help="The signer has not seen the product before (reported apart in the KPIs)",
    ),
    started_by: str = typer.Option(None, "--started-by", help="The person who opened the review"),
) -> None:
    """Run the five-stage pipeline on a legacy model, stopping at each human gate."""
    from mrf.graph.runner import current, record_starter, resume, retry, scripted_decisions, start
    from mrf.stages import build_pipeline

    rid = run_id or _new_run_id(model)
    if run_id and any(f"-{w}-" in f"-{run_id.upper()}-" for w in EVIDENCE_TYPE_WORDS):
        console.print(
            "[red]--run-id must not contain an evidence-type word between hyphens "
            f"({', '.join(EVIDENCE_TYPE_WORDS)}): it would break the report's evidence references.[/red]"
        )
        raise typer.Exit(code=2)
    if cold_reviewer and approvals:
        console.print(
            "[red]--cold-reviewer marks a run signed by a person; it cannot be scripted (--approvals).[/red]"
        )
        raise typer.Exit(code=2)
    source = None
    if approvals:
        try:
            source = str(approvals.resolve().relative_to(config.ROOT))
        except ValueError:
            source = str(approvals)
    graph, initial = build_pipeline(
        model_key=model, run_id=rid, mode=mode, approvals_source=source, cold_reviewer=cold_reviewer
    )
    script = yaml.safe_load(approvals.read_text()) if approvals else None
    if script:
        console.print(f"[dim]Scripted approvals from {approvals} (disclosed as scripted).[/dim]")
    console.print(f"[bold]Proofline run {rid}[/bold] · model {model} · LLM mode {mode or config.llm_mode()}")

    existing = current(graph, rid) if run_id else None
    if existing is None:
        if started_by:
            record_starter(rid, model, started_by)
        step = start(graph, rid, initial)
    elif existing.done:
        console.print(
            f"[yellow]Run {rid} is already complete: nothing to do. Use a new --run-id to run again.[/yellow]"
        )
        step = existing
    elif existing.gate_payload is not None:
        console.print(f"[dim]Resuming run {rid} from its checkpoint.[/dim]")
        step = existing
    else:  # stopped inside a stage (quota, network): re-run that stage from the last checkpoint
        console.print(f"[dim]Run {rid} stopped inside a stage; retrying it from the last checkpoint.[/dim]")
        step = retry(graph, rid)
    while not step.done:
        _show_payload(step.gate_payload)
        if script and step.gate_payload.get("error"):
            console.print("[red]The scripted sign-off was refused; fix the approvals file.[/red]")
            raise typer.Exit(code=1)
        if script and step.gate_payload["gate"] not in script.get("gates", {}):
            console.print(
                f"[yellow]No scripted decision for {step.gate_payload['gate']}: stopping here. The run is saved; "
                f"continue with --run-id {rid}.[/yellow]"
            )
            break
        decisions = (
            scripted_decisions(script, step.gate_payload) if script else _ask_decisions(step.gate_payload)
        )
        try:
            step = resume(graph, rid, decisions if len(decisions) > 1 else decisions[0])
        except (
            ValueError
        ) as err:  # separation of duties, a role that may not sign, an opinion below the floor
            console.print(f"[red]Sign-off not accepted:[/red] {err}")
            if script:
                raise typer.Exit(code=1) from err
            console.print("[dim]The run is still waiting at this gate; enter the sign-off again.[/dim]")

    state = step.state
    status = state.get("status")
    colour = "green" if status == "completed" else "yellow"
    console.print(
        Panel(
            f"Status: [{colour}]{status}[/{colour}]\nArtifacts: runs/{rid}/",
            title="Run finished",
            expand=False,
        )
    )
    summary = {
        "run_id": rid,
        "status": status,
        "timings": state.get("timings", {}),
        "report": state.get("report", {}),
    }
    console.print_json(json.dumps(summary, default=str))


@app.command()
def runs() -> None:
    """List the runs on disk, newest first: model, LLM mode, status and opinion."""
    from mrf.ui import list_runs

    table = Table(title="Proofline runs (runs/)")
    for col in ("run", "model", "mode", "started (UTC)", "status", "opinion"):
        table.add_column(col)
    for r in list_runs():
        table.add_row(
            r.run_id, r.model_key, r.mode, r.started_at[:16].replace("T", " "), r.status, r.opinion or "—"
        )
    console.print(table)


@app.command("workspace-template")
def workspace_template() -> None:
    """Build the demo template every visitor's workspace copies (S5): team, portfolio, registry, replayed reviews of
    M1, M2, M9 (and M3 to G3) with the scripted demo sign-offs, then monitoring. Replaces the old template."""
    import os
    import shutil
    import subprocess
    import sys

    from mrf import config, workspaces

    target = workspaces.template()
    shutil.rmtree(target, ignore_errors=True)
    (target / "runs").mkdir(parents=True)
    env = {**os.environ, "MRF_WORKSPACE": str(target)}
    root = config.ROOT
    steps = [
        ["scripts/demo_team.py"],
        ["scripts/demo_portfolio.py"],
        ["scripts/demo_mlflow.py"],
        *(
            [
                "-m",
                "mrf.cli",
                "run",
                "--model",
                key,
                "--mode",
                "replay",
                "--approvals",
                f"tests/fixtures/approvals/{fx}",
                "--started-by",
                "Mehmet Gezgic",  # the demo team's model owner asks for each review
            ]
            for key, fx in (
                ("m1", "m1_demo.yaml"),
                ("m2", "m2_demo.yaml"),
                ("m9", "m9_demo.yaml"),
                ("m3", "m3_document_only.yaml"),
            )
        ),
        ["-m", "mrf.cli", "mlflow-sync"],  # the replayed reviews are recorded on the registry versions
        ["-m", "mrf.cli", "monitor"],
    ]
    for step in steps:
        console.print(f"[dim]{' '.join(step)}[/dim]")
        done = subprocess.run([sys.executable, *step], cwd=root, env=env, capture_output=True, text=True)
        if done.returncode != 0:
            console.print(done.stdout[-1500:], done.stderr[-1500:])
            raise typer.Exit(1)
    console.print(f"Template ready: {target}")


@app.command()
def monitor(
    open_reviews: bool = typer.Option(
        True, "--open/--no-open", help="Open a re-validation review for a breach"
    ),
) -> None:
    """Measure each rebuilt model on six SIMULATED monthly batches (PSI, Gini, A/E); a Red month opens a review."""
    from mrf.monitoring import run_monitoring

    result = run_monitoring(open_reviews=open_reviews)
    table = Table(title="Performance monitoring (simulated, D-073)")
    for col in ("model", "PSI", "Gini", "A/E", "breach", "re-validation"):
        table.add_column(col)
    for m in result["models"]:
        last = {k: s[-1] for k, s in m["series"].items()}
        table.add_row(
            m["model_key"],
            *(f"{last[k]['value']:.3f} {last[k]['rag']}" for k in ("PSI", "Gini", "A/E")),
            (m["breach"] or {}).get("label", "—"),
            m["revalidation"] or "—",
        )
    console.print(table)


@app.command()
def kpis() -> None:
    """Compute results/kpis.json from the runs on disk (one source, separate denominators: C15, D-021)."""
    from mrf.kpis import build_kpis, write_kpis

    data = build_kpis()
    path = write_kpis(data)
    table = Table(title="Proofline KPIs (results/kpis.json)")
    for col in ("KPI", "value", "note"):
        table.add_column(col)
    for k in data["kpis"].values():
        note = k.get("reason") if k["status"] == "n/a" else k.get("method", "")
        table.add_row(k["label"], k["display"], (note or "")[:70])
    console.print(table)
    console.print(f"[dim]Wrote {path}[/dim]")


@app.command("mlflow-sync")
def mlflow_sync() -> None:
    """Log the runs on disk to MLflow and update the registry (alias 'validated' only after G5)."""
    from mrf.repo.registry import sync_all, tracking_uri

    table = Table(title=f"MLflow sync ({tracking_uri()})")
    for col in ("run", "action", "registered model", "version", "alias"):
        table.add_column(col)
    for r in sync_all():
        table.add_row(
            r["run_id"],
            r["action"],
            r.get("registered_model", ""),
            str(r.get("version", "")),
            r.get("alias", ""),
        )
    console.print(table)


@app.command()
def serve(port: int = 8000, host: str = "127.0.0.1") -> None:
    """Start the web app (API, and the built React app from web/dist if present); localhost unless --host is given."""
    import uvicorn

    uvicorn.run("mrf.api.app:app", host=host, port=port)


if __name__ == "__main__":
    app()
