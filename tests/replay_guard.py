"""Guard rails for the replay tests (I-53): a replay that silently lost a recorded answer must fail.

Validate and Report catch a cache miss and fall back to deterministic text (`validate.py`, `report.py`), and no
cost line is written for the missed call. So "every logged call hit the cache" can pass while the report carries
fallback text instead of the recorded narrative. These helpers check three things instead:

- the replay made exactly the calls the recording made (`MANIFEST.yaml`), agent by agent;
- no fallback text appears in the outputs;
- the outputs match golden snapshots (`tests/golden/`), normalised for run IDs, times, hashes and paths.

Update the snapshots after an intended change with `MRF_UPDATE_GOLDEN=1 uv run pytest tests/test_e2e_m1.py
tests/test_e2e_m2.py` and commit the diff: it shows exactly what the change did to the outputs.
"""

from __future__ import annotations

import difflib
import os
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from mrf import config
from mrf.config import FIXTURES_DIR
from mrf.graph.runner import resume, scripted_decisions, start
from mrf.stages import build_pipeline

CACHE = FIXTURES_DIR / "llm_cache"
GOLDEN = Path(__file__).parent / "golden"

#: text that only appears when a stage fell back instead of using a recorded answer
FALLBACK_TEXTS = (
    "Executive summary unavailable",
    "no recorded narrative",
    "no recorded validator answer",
    "paragraph withheld",
)

_TIMES = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"  # ISO 8601
    r"|\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?(?: UTC)?"  # "generated 2026-11-05 08:45 UTC"
)
_HASHES = re.compile(
    r"(`[^`\n]*TEST-(?:FACTORY-COMMIT|LOCKFILE-SHA256)`[^\n]*?\| )[0-9a-f]{7,64}(?: \(uncommitted changes\))?( \|)"
)


def recording(model_key: str) -> dict[str, Any]:
    manifest = yaml.safe_load((CACHE / "MANIFEST.yaml").read_text())
    return next(r for r in manifest["recordings"] if r["model_key"] == model_key)


Tamper = Callable[[str, list[dict[str, Any]], int], list[dict[str, Any]]]


def replay(
    model_key: str,
    run_id: str,
    workdir: Path,
    cache_dir: Path | None = None,
    tamper: Tamper | None = None,
    approvals: str | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run the pipeline in replay mode with the model's scripted demo approvals, or the `approvals` file named.

    `tamper(gate, decisions, visit)` may replace the scripted decisions, for example to reject a gate on its first
    visit (visit counts from 1). The run stops at the first gate the script has no decisions for, as M3's
    document-only recording does at G3. `env` sets variables for the run, for example `MRF_SAMPLE_DATA`.
    """
    approvals = approvals or f"{model_key}_demo.yaml"
    script = yaml.safe_load((FIXTURES_DIR / "approvals" / approvals).read_text())
    with pytest.MonkeyPatch.context() as mp:
        if cache_dir is None:
            mp.delenv("MRF_LLM_CACHE_DIR", raising=False)  # always the committed recordings
        else:
            mp.setenv("MRF_LLM_CACHE_DIR", str(cache_dir))
        for key, value in (env or {}).items():
            mp.setenv(key, value)
        config.env.cache_clear()  # config.env() is cached per process
        try:
            graph, initial = build_pipeline(
                model_key,
                run_id,
                mode="replay",
                workdir=workdir,
                approvals_source=f"tests/fixtures/approvals/{approvals}",
            )
            gates: list[str] = []
            notices: list[str] = []
            payloads: list[dict[str, Any]] = []
            step = start(graph, run_id, initial)
            while not step.done:
                gate = step.gate_payload["gate"]
                gates.append(gate)
                payloads.append(step.gate_payload)
                if step.gate_payload.get("error"):
                    break  # the gate refused the last decision: the caller inspects the payload
                if step.gate_payload.get("notice"):
                    notices.append(step.gate_payload["notice"])
                if gate not in script["gates"]:
                    break  # the script ends here: the run waits at this gate, as a document-only recording does
                decisions = scripted_decisions(script, step.gate_payload)
                if tamper is not None:
                    decisions = tamper(gate, decisions, gates.count(gate))
                step = resume(graph, run_id, decisions if len(decisions) > 1 else decisions[0])
        finally:
            config.env.cache_clear()
    return {
        "state": step.state,
        "gates": gates,
        "workdir": workdir,
        "run_dir": workdir / "runs" / run_id,
        "payload": step.gate_payload,
        "payloads": payloads,
        "notices": notices,
    }


def degradation(
    finished: dict[str, Any], model_key: str, outputs: tuple[str, ...] = ("report.md", "model_doc.md")
) -> list[str]:
    """Every sign that the replay fell back instead of using a recorded answer. Empty means healthy.

    `outputs` are the files the run must have written; a document-only run (M3) has no report.
    """
    rec = recording(model_key)
    costs = finished["state"].get("costs", [])
    problems = []
    if len(costs) != rec["llm_calls_in_run"]:
        problems.append(
            f"{len(costs)} LLM calls replayed; the recording {rec['recorded_run']} made {rec['llm_calls_in_run']}"
        )
    recorded_agents = {s.split(":")[0] for s in rec["served_models"]}
    replayed = Counter(c["agent"] for c in costs)
    if set(replayed) != recorded_agents:
        problems.append(f"agents replayed {sorted(replayed)}; the recording has {sorted(recorded_agents)}")
    if not all(c.get("cache_hit") for c in costs):
        problems.append("a call missed the replay cache")
    texts = [(finished["run_dir"] / n).read_text() for n in outputs]
    texts += (finished["state"].get("opinion") or {}).get("validator_problems") or []
    for phrase in FALLBACK_TEXTS:
        if any(phrase.lower() in t.lower() for t in texts):
            problems.append(f"fallback text in the outputs: {phrase!r}")
    return problems


def normalise(text: str, run_id: str, workdir: Path) -> str:
    """Neutralise what legitimately differs between two replays: run ID, times, commit and lock hashes, paths."""
    for root in {str(workdir.resolve()), str(workdir)}:
        text = text.replace(root, "<WORKDIR>")
    esc = re.escape(run_id)
    text = re.sub(rf"\bE-{esc}-", "E-<RUN>-", text)
    text = re.sub(rf"(?<![A-Za-z0-9]){esc}(?![A-Za-z0-9])", "<RUN>", text)
    text = _HASHES.sub(r"\1<HASH>\2", text)
    return _TIMES.sub("<TS>", text)


def check_golden(finished: dict[str, Any], model_key: str, run_id: str, name: str) -> None:
    got = normalise((finished["run_dir"] / name).read_text(), run_id, finished["workdir"])
    path = GOLDEN / model_key / name
    if os.environ.get("MRF_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(got)
        return
    assert path.exists(), f"no golden snapshot {path}; create it with MRF_UPDATE_GOLDEN=1"
    want = path.read_text()
    if got != want:
        diff = "".join(
            difflib.unified_diff(want.splitlines(True), got.splitlines(True), "golden", "replay", n=1)
        )
        pytest.fail(
            f"{name} differs from {path.relative_to(GOLDEN.parent.parent)}:\n{diff[:6000]}\n"
            "If the change is intended, rerun with MRF_UPDATE_GOLDEN=1 and commit the snapshot diff."
        )
