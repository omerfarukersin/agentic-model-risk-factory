"""Paths, environment and configuration loading for Proofline."""

from __future__ import annotations

import hashlib
import os
from contextvars import ContextVar, Token
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
PREPARED_DIR = DATA_DIR / "prepared"
LEGACY_DIR = ROOT / "legacy_models"
RUNS_DIR = ROOT / "runs"
RESULTS_DIR = ROOT / "results"
FIXTURES_DIR = ROOT / "tests" / "fixtures"
DB_PATH = ROOT / "factory.db"
ENV_FILE = ROOT / ".env"

SEED = 42

#: The visitor's workspace (S5): every per-visitor file lives under it. Set per request by the API from a cookie
#: (MRF_WORKSPACES=1), or for a whole process by MRF_WORKSPACE=<dir> (seed scripts). None: the repository's own files.
_WORKSPACE: ContextVar[Path | None] = ContextVar("mrf_workspace", default=None)


def workspace() -> Path | None:
    ws = _WORKSPACE.get()
    if ws is not None:
        return ws
    value = os.environ.get("MRF_WORKSPACE", "").strip()
    return Path(value).resolve() if value else None


def use_workspace(path: Path | None) -> Token[Path | None]:
    return _WORKSPACE.set(path)


def reset_workspace(token: Token[Path | None]) -> None:
    _WORKSPACE.reset(token)


def _in_workspace(name: str) -> Path:
    ws = workspace()
    return ws / name if ws is not None else ROOT / name


def runs_dir() -> Path:
    ws = workspace()
    return ws / "runs" if ws is not None else RUNS_DIR  # read at call time, so tests can point it elsewhere


def db_path() -> Path:
    """factory.db: the evidence store and the audit log."""
    ws = workspace()
    return ws / "factory.db" if ws is not None else DB_PATH


def checkpoints_path() -> Path:
    return _in_workspace("checkpoints.db")


def team_db() -> Path:
    return _in_workspace("team.db")


def mlflow_db() -> Path:
    return _in_workspace("mlflow.db")


LLMMode = Literal["record", "replay", "live"]


def load_dotenv(path: Path | None = None) -> dict[str, str]:
    """Parse a .env file (KEY=VALUE lines). Never logs values."""
    path = path or ENV_FILE
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.split(" #", 1)[0].strip().strip('"').strip("'")
    return env


@lru_cache(maxsize=1)
def env() -> dict[str, str]:
    """Process environment overrides .env."""
    merged = load_dotenv()
    merged.update(
        {k: v for k, v in os.environ.items() if k.startswith(("MRF_", "GEMINI_", "GOOGLE_", "AZURE_"))}
    )
    return merged


def set_env(key: str, value: str | None) -> None:
    """Write one variable to .env and to this process (None removes it). Used by the Sources settings."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    kept = [ln for ln in lines if ln.split("=", 1)[0].strip() != key]
    if value is not None:
        kept.append(f"{key}={value}")
        os.environ[key] = value
    else:
        os.environ.pop(key, None)
    ENV_FILE.write_text("\n".join(kept) + "\n")
    env.cache_clear()


def llm_mode() -> LLMMode:
    mode = env().get("MRF_LLM_MODE", "replay").strip().lower()
    if mode not in ("record", "replay", "live"):
        raise ValueError(f"MRF_LLM_MODE must be record, replay or live, not {mode!r}")
    return mode  # type: ignore[return-value]


def model_repo() -> Path | None:
    """The bank's model repo (MRF_MODEL_REPO), or None to use this repository's legacy_models/."""
    value = env().get("MRF_MODEL_REPO", "").strip()
    return Path(value).expanduser().resolve() if value else None


def models_dir() -> Path:
    """Where the model folders live: <repo>/models, or legacy_models/."""
    repo = model_repo()
    return repo / "models" if repo else LEGACY_DIR


def data_root() -> Path:
    """The folder that the data paths in model.yaml are relative to."""
    return model_repo() or ROOT


def load_yaml(name: str) -> dict[str, Any]:
    """Load config/<name> (e.g. 'thresholds.yaml'), with the model repo's overrides applied."""
    with open(CONFIG_DIR / name) as fh:
        data = yaml.safe_load(fh) or {}
    if name == "thresholds.yaml" and (repo := model_repo()):
        from mrf.repo.settings import apply_threshold_overrides, load_settings

        data = apply_threshold_overrides(data, load_settings(repo))
    return data


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def config_hash(*names: str) -> str:
    """Hash of config files approved at Gate 1 (C17), e.g. config_hash('thresholds.yaml', 'parity.yaml')."""
    h = hashlib.sha256()
    for name in names:
        h.update(name.encode())
        h.update((CONFIG_DIR / name).read_bytes())
    if (repo := model_repo()) and (repo / "proofline.yaml").exists():  # overrides are approved with the file
        h.update((repo / "proofline.yaml").read_bytes())
    return h.hexdigest()
