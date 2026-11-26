"""Load and list legacy model manifests (legacy_models/<dir>/model.yaml, schema LegacyModelManifest)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from mrf import config
from mrf.schemas import LegacyModelManifest


@lru_cache(maxsize=512)
def _parse(path: Path, mtime_ns: int) -> Any:
    return yaml.safe_load(path.read_text())


def _yaml(path: Path) -> Any:
    """A parsed model.yaml, re-read only when the file changes. Callers must not change the result."""
    return _parse(path, path.stat().st_mtime_ns)


def list_models(root: Path | None = None) -> dict[str, Path]:
    """Map manifest id -> model directory, for every legacy_models/*/model.yaml."""
    root = root or config.models_dir()
    found: dict[str, Path] = {}
    for path in sorted(root.glob("*/model.yaml")):
        data = _yaml(path) or {}
        if "id" in data:
            found[str(data["id"])] = path.parent
    return found


def model_dir(model_key: str, root: Path | None = None) -> Path:
    models = list_models(root)
    if model_key not in models:
        raise KeyError(f"no legacy model with id '{model_key}' (found: {sorted(models)})")
    return models[model_key]


def load_manifest(model_key_or_dir: str | Path, root: Path | None = None) -> tuple[LegacyModelManifest, Path]:
    """Return the validated manifest and its model directory."""
    directory = Path(model_key_or_dir)
    if not (directory / "model.yaml").exists():
        directory = model_dir(str(model_key_or_dir), root)
    data = _yaml(directory / "model.yaml")
    return LegacyModelManifest.model_validate(data), directory
