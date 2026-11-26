"""Record/replay cache for LLM responses (BLUEPRINT P7).

Record mode stores every response; replay mode reuses them so CI, the demo video and the finale run without
API keys and give identical outputs. Keys depend on the role, prompt, output schema and generation settings,
not on which model in the fallback chain answered.

Keys ignore the numeric values in the prompt (version 2): evidence values such as a 2.2e-16 parity difference
are floating-point noise that differs between macOS and Linux, and an answer never contains a typed number
anyway (every number is filled in from the current run's evidence, P1). A version-1 key (exact text) is still
looked up, so older recordings migrate on a local replay.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

#: a number as it appears in prompts: 18,000 · 0.488 · -2.0936 · 2.22e-16 · 540
_NUMBER = re.compile(r"(?<![A-Za-z_])-?\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?")


def without_numbers(text: str) -> str:
    return _NUMBER.sub("#", text)


class ReplayCache:
    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    @staticmethod
    def key(
        *, role: str, system: str, user: str, schema_json: dict[str, Any] | None, generation: dict[str, Any]
    ) -> str:
        """Version-2 key: the prompt with its numeric values masked (see the module docstring)."""
        payload = json.dumps(
            {
                "v": 2,
                "role": role,
                "system": without_numbers(system),
                "user": without_numbers(user),
                "schema": schema_json,
                "generation": generation,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    @staticmethod
    def legacy_key(
        *, role: str, system: str, user: str, schema_json: dict[str, Any] | None, generation: dict[str, Any]
    ) -> str:
        """Version-1 key (exact prompt text), for migrating recordings made before version 2."""
        payload = json.dumps(
            {"role": role, "system": system, "user": user, "schema": schema_json, "generation": generation},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        path = self._path(key)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def put(self, key: str, record: dict[str, Any]) -> Path:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
        return path
