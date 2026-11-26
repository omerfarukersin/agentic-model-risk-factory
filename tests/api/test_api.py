"""The web API: read endpoints, and the guards on what it may write or serve."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mrf import config
from mrf.api import app as api_app
from mrf.api.app import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    repo = tmp_path / "repo"
    (repo / "models").mkdir(parents=True)
    shutil.copytree(config.LEGACY_DIR / "m2_german_r", repo / "models" / "m2_german_r")
    (repo / "proofline.yaml").write_text("name: Test repo\n")
    runs = tmp_path / "runs"
    run = runs / "R1-m2"
    run.mkdir(parents=True)
    (run / "run.json").write_text(
        json.dumps({"run_id": "R1-m2", "model_key": "m2", "mode": "replay", "model_repo": "repo"})
    )
    (run / "drift.json").write_text(json.dumps([{"severity": "High"}]))
    (run / "secret.txt").write_text("not shared")
    monkeypatch.setenv("MRF_MODEL_REPO", str(repo))
    monkeypatch.setattr(config, "RUNS_DIR", runs)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    config.env.cache_clear()
    yield TestClient(app)
    monkeypatch.delenv("MRF_MODEL_REPO", raising=False)
    config.env.cache_clear()


def test_repo_and_portfolio(client: TestClient) -> None:
    assert client.get("/api/repo").json()["name"] == "repo"
    [m2] = client.get("/api/portfolio").json()
    assert m2["model_key"] == "m2" and m2["latest_run"] == "R1-m2"
    assert {c["name"] for c in m2["components"]} >= {"Documentation", "Governance"}


def test_model_detail(client: TestClient) -> None:
    m = client.get("/api/models/m2").json()
    assert m["inventory_id"] == "CR-APP-0002" and m["drift"] == [{"severity": "High"}]
    assert client.get("/api/models/nope").status_code == 404


def test_only_listed_run_files_are_served(client: TestClient) -> None:
    assert client.get("/api/runs/R1-m2/files/secret.txt").status_code == 404
    assert client.get("/api/runs/R1-m2/data/secret").status_code == 404
    assert client.get("/api/runs/..%2F..%2Fetc/data/drift").status_code == 404
    assert client.get("/api/runs/R1-m2/data/drift").json() == [{"severity": "High"}]


def test_settings_are_validated_before_writing(client: TestClient) -> None:
    before = client.get("/api/settings").json()
    r = client.put("/api/settings", json={"text": "name: x\nllm: {planner: m}\n"})
    assert r.status_code == 422
    assert client.get("/api/settings").json() == before
    r = client.put("/api/settings", json={"text": "name: x\nrevalidation_months: {1: 12}\n"})
    assert r.status_code == 200 and r.json()["hash"] != before["hash"]


def test_settings_form_round_trips_and_checks_overrides(client: TestClient) -> None:
    form = client.get("/api/settings/form").json()
    assert form["settings"]["name"] == "Test repo" and "fast" in form["options"]["llm"]
    assert "variables" in form["options"]["drift_categories"]
    bad = {
        **form["settings"],
        "thresholds": [
            {"metric": "nope", "green": ">= 1", "amber": ">= 0", "decision": "D-101", "reason": "x"}
        ],
    }
    assert client.put("/api/settings/form", json=bad).status_code == 422
    good = {
        **form["settings"],
        "revalidation_months": {"1": 12},
        "rules": {"drift_severity": {"variables": "High"}},
    }
    saved = client.put("/api/settings/form", json=good).json()
    assert saved["settings"]["revalidation_months"] == {"1": 12} and saved["hash"] != form["hash"]


def test_sources_are_edited_through_env(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "sqlite:///none.db")
    monkeypatch.setattr(api_app, "read_registry", dict)  # no network: the URI below is never contacted
    assert client.put("/api/sources", json={"kind": "git", "value": str(tmp_path)}).status_code == 422
    r = client.put("/api/sources", json={"kind": "mlflow", "value": "https://user:pw@mlflow.bank"}).json()
    assert r["registry"]["uri"] == "https://mlflow.bank"
    assert "MLFLOW_TRACKING_URI=https://user:pw@mlflow.bank" in (tmp_path / ".env").read_text()
    r = client.put("/api/sources", json={"kind": "git", "value": None}).json()
    assert not r["git"]["connected"] and "MRF_MODEL_REPO" not in (tmp_path / ".env").read_text()


def test_model_notes(client: TestClient) -> None:
    assert client.get("/api/models/m2/context").json() == {"text": ""}
    assert client.put("/api/models/m2/context", json={"text": "Owner note"}).json()["exists"]
    assert client.get("/api/models/m2/context").json() == {"text": "Owner note"}
    assert client.get("/api/models/nope/context").status_code == 404


def test_only_context_files_can_be_written(client: TestClient) -> None:
    paths = [c["path"] for c in client.get("/api/context").json()]
    assert "context/global.md" in paths and "models/m2_german_r/context.md" in paths
    assert client.put("/api/context", json={"path": "proofline.yaml", "text": "x"}).status_code == 422
    assert client.put("/api/context", json={"path": "../evil.md", "text": "x"}).status_code == 422
    r = client.put("/api/context", json={"path": "context/global.md", "text": "We are a bank."})
    assert r.json()["exists"] is True
    r = client.put("/api/context", json={"path": "context/global.md", "text": "  "})
    assert r.json()["exists"] is False  # empty text removes the file


def test_start_run_checks_model_and_mode(client: TestClient) -> None:
    assert client.post("/api/runs", json={"model_key": "nope"}).status_code == 404
    assert client.post("/api/runs", json={"model_key": "m2", "mode": "fast"}).status_code == 422


def test_runs_list_says_where_an_unfinished_run_waits(client: TestClient) -> None:
    [r] = client.get("/api/runs").json()
    assert r["status"] == "in progress" and r["gate"] == "G1" and r["escalated"] is False
    assert r["roles"] == ["model_developer", "independent_validator"]


def test_team_is_validated_before_saving(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mrf.repo import team

    monkeypatch.setattr(team, "TEAM_DB", tmp_path / "team.db")
    body = {
        "people": [
            {"name": "Dev", "roles": ["model_developer"]},
            {"name": "Val", "roles": ["independent_validator"]},
        ],
        "owners": {"m2": "Dev"},
        "rules": [
            {"role": "model_developer", "person": "Dev"},
            {"role": "independent_validator", "person": "Val"},
        ],
    }
    assert (
        client.put("/api/team", json={**body, "rules": [{"role": "approver", "person": "Dev"}]}).status_code
        == 422
    )
    assert client.get("/api/team").json()["people"] == []
    assert client.put("/api/team", json=body).status_code == 200
    [r] = client.get("/api/runs").json()
    assert r["assigned"] == {"model_developer": "Dev", "independent_validator": "Val"} and r["owner"] == "Dev"


def test_owner_is_set_on_the_model(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mrf.repo import team

    monkeypatch.setattr(team, "TEAM_DB", tmp_path / "team.db")
    client.put("/api/team", json={"people": [{"name": "Ana", "roles": ["approver"]}]})
    assert client.put("/api/models/m2/owner", json={"owner": "Nobody"}).status_code == 422
    assert client.put("/api/models/m2/owner", json={"owner": "Ana"}).json() == {"owner": "Ana"}
    assert client.get("/api/models/m2").json()["owner"] == "Ana"
    assert client.put("/api/models/m2/owner", json={"owner": None}).json() == {"owner": None}
    assert client.put("/api/models/nope/owner", json={"owner": "Ana"}).status_code == 404


def test_each_role_signs_alone_and_the_gate_waits_for_all(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    import mrf.api.app as api

    at_g1 = SimpleNamespace(
        done=False,
        state={},
        gate_payload={"gate": "G1", "roles": ["model_developer", "independent_validator"]},
    )
    sent: list = []
    monkeypatch.setattr(api, "_graph", lambda *a: None)
    monkeypatch.setattr(api, "current", lambda g, r: at_g1)
    monkeypatch.setattr(api, "past_gates", lambda g, r: [])
    monkeypatch.setattr(api, "resume", lambda g, r, d: sent.append(d) or at_g1)

    def sign(role: str, who: str) -> Any:
        d = {"gate": "G1", "role": role, "reviewer": who, "decision": "approve", "comment": "", "edits": {}}
        return client.post("/api/runs/R1-m2/decisions", json={"decisions": [d]})

    r = sign("model_developer", "Priya Shah")
    assert r.status_code == 200 and not sent  # held, not sent to the pipeline
    assert [p["reviewer"] for p in r.json()["pending"]] == ["Priya Shah"]
    assert sign("independent_validator", "Priya Shah").status_code == 422  # one person, one role
    assert sign("model_developer", "Tom Walsh").status_code == 409  # already signed
    assert sign("independent_validator", "Niamh Kelly").status_code == 200
    assert [d["reviewer"] for d in sent[0]] == ["Priya Shah", "Niamh Kelly"]  # both sent together


def test_comments_join_the_gate_thread(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mrf import config

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "audit.db")
    body = {
        "gate": "G1",
        "author": "Niamh Kelly",
        "text": "Tier looks right.",
        "role": "independent_validator",
    }
    [c] = client.post("/api/runs/R1-m2/comments", json=body).json()
    assert (c["kind"], c["author"], c["text"]) == ("comment", "Niamh Kelly", "Tier looks right.")
    assert client.post("/api/runs/R1-m2/comments", json={**body, "text": " "}).status_code == 422
    assert client.post("/api/runs/R1-m2/comments", json={**body, "author": "agent"}).status_code == 422


def test_demo_runs_are_read_only_and_count_in_metrics(client: TestClient) -> None:
    run = config.RUNS_DIR / "D20250102-m2"
    run.mkdir()
    signoffs = [
        {
            "gate": "G1",
            "role": "model_developer",
            "reviewer": "A",
            "decision": "approve",
            "at": "2025-01-02T11:00:00+00:00",
        },
        {
            "gate": "G1",
            "role": "independent_validator",
            "reviewer": "B",
            "decision": "approve",
            "at": "2025-01-03T11:00:00+00:00",
        },
        {
            "gate": "G2",
            "role": "model_developer",
            "reviewer": "A",
            "decision": "reject",
            "at": "2025-01-04T11:00:00+00:00",
        },
    ]
    meta = {"run_id": run.name, "model_key": "m2", "mode": "demo", "model_repo": "repo",
            "started_at": "2025-01-02T09:00:00+00:00", "signoffs": signoffs}  # fmt: skip
    (run / "run.json").write_text(json.dumps(meta))
    r = client.get(f"/api/runs/{run.name}").json()
    assert r["status"] == "completed" and [e["kind"] for e in r["thread"]] == ["approve", "approve", "reject"]
    comment = {"gate": "G1", "author": "A", "text": "x"}
    assert client.post(f"/api/runs/{run.name}/comments", json=comment).status_code == 409
    m = client.get("/api/metrics").json()
    assert m["stage_hours"]["G1"] == 26.0 and m["approve_rate"] == 0.5 and m["includes_demo"]


def test_one_issue_per_review_and_merged_fixes_are_ticked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mrf.repo import remediation as rem

    findings = [
        {"id": "F-01", "severity": "High", "title": "a", "status": "confirmed"},
        {"id": "F-02", "severity": "Medium", "title": "b", "status": "confirmed"},
        {"id": "F-03", "severity": "Low", "title": "c", "status": "confirmed"},
        {"id": "F-04", "severity": "High", "title": "d", "status": "rejected"},
    ]
    assert rem.summary(tmp_path, findings)["total"] == 2  # Low and rejected findings are not conditions
    monkeypatch.setattr(rem, "repo_slug", lambda repo=None: "o/r")
    calls: list = []
    body = "- [ ] F-01 · High · a\n- [ ] F-02 · Medium · b"
    merged = {"number": 9, "url": "u9", "state": "MERGED", "mergedAt": "2026-01-03T00:00:00Z",
              "title": "Drop the override", "body": "Refs #5 · F-01"}  # fmt: skip
    opened = {
        "number": 10,
        "url": "u10",
        "state": "OPEN",
        "mergedAt": None,
        "title": "F-02 monthly",
        "body": "",
    }

    def fake_gh(*args: str) -> Any:
        calls.append(args)
        if args[1] == "graphql":
            nodes = [{"source": merged}, {"source": opened}, {}]
            issue = {"number": 5, "url": "i5", "state": "OPEN", "closedAt": None, "body": body,
                     "timelineItems": {"nodes": nodes}}  # fmt: skip
            return {"data": {"repository": {"i5": issue}}}
        return {"number": 5, "html_url": "i5", "created_at": "2026-01-01T00:00:00Z"}

    monkeypatch.setattr(rem, "_gh", fake_gh)
    d = rem.draft(tmp_path, "m2", "M2", findings)
    assert "- [ ] F-01 " in d["body"] and "- [ ] F-03 " not in d["body"] and rem.ISSUE_REF in d["body"]
    assert rem.open_issue(tmp_path, "m2", d["title"], d["body"], findings) == 5
    assert rem.open_issue(tmp_path, "m2", d["title"], d["body"], findings) == 5  # never a second issue
    assert sum(1 for c in calls if c[1] == "repos/o/r/issues") == 1
    edit = next(c for c in calls if "PATCH" in c)
    assert any("Refs #5 · F-01" in x for x in edit) and not any(rem.ISSUE_REF in x for x in edit)
    assert rem.summary(tmp_path, findings)["issue"] == 2
    assert rem.sync([tmp_path]) == 2
    s = rem.summary(tmp_path, findings)
    assert (s["merged"], s["proposed"], s["ready"]) == (1, 1, False)
    patch = next(c for c in calls if "PATCH" in c and any("- [x] F-01" in x for x in c))
    assert any("- [ ] F-02" in x for x in patch)  # only the merged finding is ticked


def test_the_issue_tracks_the_findings_left_in_its_checklist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mrf.repo import remediation as rem

    findings = [
        {"id": "F-01", "severity": "High", "title": "a", "status": "confirmed"},
        {"id": "F-02", "severity": "Medium", "title": "b", "status": "confirmed"},
        {"id": "F-03", "severity": "Low", "title": "c", "status": "confirmed"},
    ]
    monkeypatch.setattr(rem, "repo_slug", lambda repo=None: "o/r")
    calls: list = []

    def fake_gh(*args: str) -> Any:
        calls.append(args)
        return {"number": 7, "html_url": "i7", "created_at": "2026-01-01T00:00:00Z"}

    monkeypatch.setattr(rem, "_gh", fake_gh)
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir(), two.mkdir()
    # F-02 removed, the Low F-03 added, an unknown F-99 ignored
    rem.open_issue(one, "m2", "t", "- [ ] F-01 · a\n- [ ] F-03: c\n- [ ] F-99 · ?", findings)
    s = rem.summary(one, findings)
    assert (s["total"], s["issue"], s["issue_url"]) == (2, 2, "i7")
    assert "labels[]=low" in calls[0] and "labels[]=medium" not in calls[0]
    assert not any("PATCH" in c for c in calls)  # nothing to fill in
    rem.open_issue(two, "m2", "t", "No conditions; a note for the developer.", findings)
    s = rem.summary(two, findings)
    assert (s["total"], s["ready"], s["issue_url"]) == (0, True, "i7")  # an issue, nothing to fix


def test_github_repo_and_token_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    from mrf.repo import remediation as rem

    monkeypatch.setenv("MRF_GITHUB_REPO", "bank/models")
    monkeypatch.setenv("MRF_GITHUB_TOKEN", "test-placeholder")
    config.env.cache_clear()
    seen: dict = {}

    def fake_run(cmd: list[str], **kw: Any) -> Any:
        seen.update(kw)
        return type("R", (), {"returncode": 0, "stdout": "{}", "stderr": ""})()

    monkeypatch.setattr(rem.subprocess, "run", fake_run)
    try:
        assert rem.repo_slug() == "bank/models"
        rem._gh("api", "user")
        assert seen["env"]["GH_TOKEN"] == "test-placeholder"
    finally:
        monkeypatch.delenv("MRF_GITHUB_REPO")
        monkeypatch.delenv("MRF_GITHUB_TOKEN")
        config.env.cache_clear()


def test_finished_review_is_logged_to_the_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from fastapi import BackgroundTasks

    from mrf.api import app as api
    from mrf.repo import registry

    logged: list[Path] = []
    monkeypatch.setattr(registry, "sync_run", logged.append)
    tasks = BackgroundTasks()
    api._log_when_done(SimpleNamespace(done=False), "R1-m2", tasks)
    api._log_when_done(None, "R1-m2", tasks)
    api._log_when_done(SimpleNamespace(done=True), "R1-m2", tasks)
    for t in tasks.tasks:
        t.func(*t.args)
    assert logged == [config.RUNS_DIR / "R1-m2"]


def test_registry_failure_never_fails_the_sign_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mrf.api import app as api
    from mrf.repo import registry

    def down(_: Path) -> None:
        raise ConnectionError("registry unreachable")

    monkeypatch.setattr(registry, "sync_run", down)
    api._log_run(tmp_path)


def test_registry_flags_versions_in_use_without_a_passing_review(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def version(n: str, in_use: bool, run_id: str | None, opinion: str | None) -> dict[str, Any]:
        return {"version": n, "commit": None, "in_use": in_use, "run_id": run_id, "opinion": opinion}

    store = {
        "CR-APP-0002": {
            "title": "m2",
            "versions": [version("1", False, None, None), version("2", True, "R1", "not_fit")],
        },
        "XX-0001": {"title": "Registry only", "versions": [version("1", True, None, None)]},
    }
    monkeypatch.setattr("mrf.api.app.read_registry", lambda: store)
    linked, unlinked = client.get("/api/registry").json()
    assert linked["key"] == "m2" and [v["flags"] for v in linked["versions"]] == [[], ["unvalidated"]]
    assert unlinked["key"] is None and unlinked["versions"][0]["flags"] == ["unvalidated"]


def test_metrics_carry_the_review_target(client: TestClient) -> None:
    assert client.get("/api/metrics").json()["review_target_days"] is None
