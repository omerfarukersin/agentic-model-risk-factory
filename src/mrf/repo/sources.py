"""Where a model lives: the Git model repo (MRF_MODEL_REPO) and the MLflow / Azure ML registry (MLFLOW_TRACKING_URI).

Git holds the code and documents; the registry holds the trained versions. MLflow records the commit that built each
version (tag mlflow.source.git.commit), which joins the two. Read-only: nothing here writes to either source.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

COMMIT_TAG = "mlflow.source.git.commit"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None


def folder_commit(directory: Path) -> str | None:
    """The last commit that touched a model folder, or None outside Git."""
    out = _git(directory, "log", "-1", "--format=%H", "--", ".")
    if out is None or out.returncode != 0:
        return None
    return out.stdout.strip() or None


def changed_since(directory: Path, commit: str | None) -> bool | None:
    """True if the model folder on disk differs from `commit`; None if Git cannot tell."""
    if not commit or not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        return None
    out = _git(directory, "diff", "--quiet", commit, "--", ".")
    return {0: False, 1: True}.get(out.returncode) if out else None


def remote(repo: Path) -> str | None:
    """The origin URL without any credentials in it."""
    out = _git(repo, "remote", "get-url", "origin")
    url = out.stdout.strip() if out and out.returncode == 0 else ""
    return re.sub(r"//[^@/]+@", "//", url) or None


def registry_kind(uri: str) -> str:
    if uri.startswith("azureml:"):
        return "Azure ML"
    if uri.startswith("databricks"):
        return "Databricks"
    if uri.startswith(("sqlite:", "file:")) or "://" not in uri:
        return "MLflow"
    return "MLflow server"
