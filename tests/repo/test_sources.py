"""Git side of the model sources: the commit a folder is at, and whether it changed since a registry build."""

from __future__ import annotations

import subprocess
from pathlib import Path

from mrf.repo import sources


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "bank"
    (repo / "models" / "m1").mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "models" / "m1" / "model.sas").write_text("a\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "m1")
    return repo


def test_folder_commit_and_change_since(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    m1 = repo / "models" / "m1"
    built = sources.folder_commit(m1)
    assert built == _git(repo, "rev-parse", "HEAD")
    assert sources.changed_since(m1, built) is False

    (m1 / "model.sas").write_text("b\n")  # an uncommitted edit counts: Proofline reviews what is on disk
    assert sources.changed_since(m1, built) is True


def test_unknown_commits_and_folders_outside_git(tmp_path: Path) -> None:
    m1 = _repo(tmp_path) / "models" / "m1"
    assert sources.changed_since(m1, None) is None
    assert sources.changed_since(m1, "f" * 40) is None  # not in this repo
    assert sources.changed_since(m1, "--output=x") is None  # never passed to git as an option
    assert sources.folder_commit(tmp_path) is None


def test_remote_drops_credentials(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _git(repo, "remote", "add", "origin", "https://user:token@github.com/bank/models.git")
    assert sources.remote(repo) == "https://github.com/bank/models.git"


def test_registry_kind() -> None:
    assert (
        sources.registry_kind("azureml://northeurope.api.azureml.ms/mlflow/v1.0/subscriptions/x")
        == "Azure ML"
    )
    assert sources.registry_kind("databricks") == "Databricks"
    assert sources.registry_kind("sqlite:///mlflow.db") == "MLflow"
    assert sources.registry_kind("https://mlflow.bank.internal") == "MLflow server"
