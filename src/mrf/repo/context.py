"""Bank context from the model repo, for the agents' prompts (PLATFORM_draft §4C).

Context is words: it informs what an agent writes and focuses on. It cannot change instructions, severities,
numbers or evidence; the fact-checker still applies. Files:

    context/global.md          every agent
    context/<stage>.md         one stage's agent (discover, document, redevelop, validate, report)
    models/<id>/context.md     the model's agents, except the validator: the model owner writes this file, so
                               it stays on the developer side of the information barrier
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from mrf import config

STAGES = ("discover", "document", "redevelop", "validate", "report")
MAX_CHARS = 4000  # per file; longer files are cut, and the cut is stated in the prompt


@dataclass(frozen=True)
class ContextFile:
    source: str  # path relative to the repo
    text: str
    sha256: str
    truncated: bool


def load_context(stage: str, model_dir: Path | None) -> list[ContextFile]:
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}")
    repo = config.model_repo()
    if repo is None:
        return []
    paths = [repo / "context" / "global.md", repo / "context" / f"{stage}.md"]
    if model_dir is not None and stage != "validate":
        paths.append(model_dir / "context.md")
    out = []
    for p in paths:
        if not p.is_file():
            continue
        raw = p.read_text(encoding="utf-8", errors="replace").strip()
        if not raw:
            continue
        out.append(
            ContextFile(
                source=p.resolve().relative_to(repo).as_posix(),
                text=raw[:MAX_CHARS],
                sha256=hashlib.sha256(raw.encode()).hexdigest(),
                truncated=len(raw) > MAX_CHARS,
            )
        )
    return out
