"""Proof for a finding: the document passages and code lines its evidence points at, read from the model folder at
the commit the review ran on, and the test results it rests on, grouped by test. Code finds every line; no LLM is involved.

A metric about one input (an information value, a protected attribute used directly) has no locator of its own, so
the input's name is searched for in the model's code files as a whole word.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from mrf.repo.validation_tests import TESTS, row
from mrf.schemas import Evidence

CONTEXT = 3  # lines shown around each passage
MAX_HITS = 5  # code lines shown for one input
LOCATOR = re.compile(r"^(?P<path>[^#]+)#L(?P<a>\d+)(?:-L(?P<b>\d+))?$")
SIDE = {"DOC": "doc", "CODE": "code"}
INPUT_KINDS = ("characteristic", "protected_attribute")


def _read(model_dir: Path, rel: str, commit: str | None) -> list[str] | None:
    """A file in the model folder as it was at `commit`, else as it is now; None outside the folder or if missing."""
    root = model_dir.resolve()
    if not (root / rel).resolve().is_relative_to(root):
        return None
    if commit:
        out = subprocess.run(
            ["git", "-C", str(root), "show", f"{commit}:./{rel}"], capture_output=True, text=True, timeout=10
        )
        if out.returncode == 0:
            return out.stdout.splitlines()
    try:
        return (root / rel).read_text(errors="replace").splitlines()
    except OSError:
        return None


def _windows(side: str, rel: str, lines: list[str], hits: list[tuple[int, int, str]]) -> list[dict[str, Any]]:
    """One passage per run of nearby hits in a file, each hit shown with CONTEXT lines around it."""
    out: list[dict[str, Any]] = []
    for a, b, label in sorted(hits):
        first, last = max(1, a - CONTEXT), min(len(lines), b + CONTEXT)
        w = out[-1] if out and first <= out[-1]["last"] + 1 else None
        if w is None:
            w = {"side": side, "path": rel, "first": first, "last": last, "hits": [], "labels": []}
            out.append(w)
        w["last"] = max(w["last"], last)
        if [a, b] not in w["hits"]:
            w["hits"].append([a, b])
        if label not in w["labels"]:
            w["labels"].append(label)
    for w in out:
        w["lines"] = lines[w["first"] - 1 : w.pop("last")]
    return out


def proof(
    finding: dict[str, Any],
    evidence: dict[str, Evidence],
    metrics: list[dict[str, Any]],
    model_dir: Path,
    code_files: list[str],
    commit: str | None,
) -> dict[str, Any]:
    files: dict[str, list[str] | None] = {}

    def lines_of(rel: str) -> list[str] | None:
        if rel not in files:
            files[rel] = _read(model_dir, rel, commit)
        return files[rel]

    hits: dict[tuple[str, str], list[tuple[int, int, str]]] = {}

    def add(side: str, rel: str, a: int, b: int, label: str) -> None:
        lines = lines_of(rel)
        if lines and a <= len(lines):
            hits.setdefault((side, rel), []).append((a, min(b, len(lines)), label))

    by_evidence = {m["evidence_id"]: m for m in metrics if m.get("evidence_id")}
    shown = {e.id: e.display for e in evidence.values()}
    values = []
    tests: dict[str, dict[str, Any]] = {}
    for eid in finding.get("evidence_ids", []):
        ev = evidence.get(eid)
        if ev is None:
            continue
        m = LOCATOR.match(ev.locator or "")
        if m and ev.type.value in SIDE:
            a = int(m["a"])
            add(SIDE[ev.type.value], m["path"], a, int(m["b"] or a), ev.title)
            continue
        metric = by_evidence.get(eid)
        if metric and metric.get("metric_id") in TESTS:
            tid = metric["metric_id"]
            title, about, why = TESTS[tid]
            test = tests.setdefault(tid, {"id": tid, "title": title, "about": about, "why": why, "rows": []})
            test["rows"].append(row(metric, shown))
        else:
            values.append(
                {
                    "ref": ev.ref,
                    "title": ev.title,
                    "display": ev.display if ev.display is not None else ev.value,
                }
            )
        details = (metric or {}).get("details") or {}
        if details.get("group_kind") in INPUT_KINDS:
            name = details.get("attribute") or metric["group"]  # type: ignore[index]
            word = re.compile(rf"(?<![\w.]){re.escape(name)}(?!\w)")
            found = 0
            for rel in code_files:
                for n, text in enumerate(lines_of(rel) or [], 1):
                    if found < MAX_HITS and word.search(text):
                        add("code", rel, n, n, f"{name} in the code")
                        found += 1

    return {
        "commit": commit,
        "tests": list(tests.values()),
        "values": values,
        "snippets": [
            w for (side, rel), h in sorted(hits.items()) for w in _windows(side, rel, lines_of(rel) or [], h)
        ],
    }
