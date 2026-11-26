"""MLflow logging and the registry alias rule: 'validated' only after G5 and an opinion other than not fit."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mrf.repo import registry


def _run(base: Path, run_id: str, *, opinion: str | None, released: bool, started: str) -> Path:
    d = base / run_id
    d.mkdir(parents=True)
    (d / "run.json").write_text(
        json.dumps({"run_id": run_id, "model_key": "m2", "mode": "replay", "started_at": started})
    )
    (d / "inventory.json").write_text(json.dumps({"tier": 1, "claimed_tier": 2}))
    (d / "findings.json").write_text(
        json.dumps([{"severity": "High", "status": "confirmed"}, {"severity": "High", "status": "rejected"}])
    )
    (d / "metrics.json").write_text(
        json.dumps([{"value": 0.5, "details": {"result_key": "DISC-01.gini.holdout"}}, {"value": None}])
    )
    if opinion is not None:
        report = {"released_by": "A Person"} if released else {}
        (d / "run_summary.json").write_text(json.dumps({"opinion": {"chosen": opinion}, "report": report}))
    return d


@pytest.fixture
def mlflow_uri(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    monkeypatch.chdir(tmp_path)  # local artefacts land under tmp_path
    return uri


def test_summary_counts_open_findings_and_skips_non_numbers(tmp_path: Path) -> None:
    s = registry.summarise(_run(tmp_path, "R1", opinion="fit_for_use", released=True, started="1"))
    assert s["metrics"]["findings.high"] == 1  # the rejected one is not counted
    assert s["metrics"]["DISC-01.gini.holdout"] == 0.5
    assert s["params"]["tier"] == 1
    assert "A Person" not in json.dumps(s)  # names never reach MLflow


def test_alias_follows_g5_and_opinion(tmp_path: Path, mlflow_uri: str) -> None:
    from mlflow import MlflowClient

    runs = tmp_path / "runs"
    _run(runs, "R1", opinion="fit_with_conditions", released=True, started="1")
    _run(runs, "R2", opinion="not_fit", released=True, started="2")
    _run(runs, "R3", opinion=None, released=False, started="3")  # waiting at a gate
    out = {r["run_id"]: r for r in registry.sync_all(runs)}

    assert out["R1"]["alias"] == registry.VALIDATED
    assert "alias" not in out["R2"] and out["R2"]["version"] == "2"
    assert "version" not in out["R3"]
    client = MlflowClient(mlflow_uri)
    assert str(client.get_model_version_by_alias("CR-APP-0002", registry.VALIDATED).version) == "1"

    again = {r["run_id"]: r["action"] for r in registry.sync_all(runs)}
    assert again["R1"] == again["R2"] == "already logged"


def test_review_lands_on_the_banks_build_of_the_same_commit(tmp_path: Path, mlflow_uri: str) -> None:
    """A version the bank registered from the reviewed commit gets the review and the alias; no duplicate version."""
    import mlflow
    from mlflow import MlflowClient

    from mrf.repo.sources import COMMIT_TAG

    commit = "a" * 40
    mlflow.set_tracking_uri(mlflow_uri)  # the fluent API keeps the previous test's store otherwise
    client = MlflowClient(mlflow_uri)
    client.create_registered_model("CR-APP-0002")
    mlflow.set_experiment("bank/CR-APP-0002")
    with mlflow.start_run() as run:
        mlflow.set_tag(COMMIT_TAG, commit)
    client.create_model_version("CR-APP-0002", source="x", run_id=run.info.run_id)
    client.set_registered_model_alias("CR-APP-0002", "production", "1")

    runs = tmp_path / "runs"
    d = _run(runs, "R1", opinion="fit_for_use", released=True, started="1")
    (d / "run.json").write_text(
        json.dumps({**json.loads((d / "run.json").read_text()), "model_commit": commit})
    )
    out = registry.sync_all(runs)[0]

    assert out["version"] == "1" and out["alias"] == registry.VALIDATED
    [v] = registry.read_registry()["CR-APP-0002"]["versions"]
    assert v["commit"] == commit and v["run_id"] == "R1"
    assert v["in_use"] and v["validated"]
    assert v["gini"] == 0.5 and v["psi"] is None


def test_read_registry_is_empty_without_a_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path / 'missing.db'}")
    assert registry.read_registry() == {}
