"""Optional MLflow tracing (BLUEPRINT D-005, D-024).

Off by default so tests stay fast. Set MRF_TRACING=1 to record spans. LangGraph runs are traced with
mlflow.langchain.autolog(); the LLM gateway adds its own LLM span (covering replayed calls too).
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from typing import Any

_initialised = False


def enabled() -> bool:
    return os.environ.get("MRF_TRACING", "0") == "1"


def init(experiment: str = "proofline") -> None:
    """Point MLflow at a local SQLite store (git-ignored) and enable LangGraph autologging."""
    global _initialised
    if _initialised or not enabled():
        return
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(experiment)
    mlflow.langchain.autolog()
    _initialised = True


@contextlib.contextmanager
def span(name: str, span_type: str = "UNKNOWN", inputs: dict[str, Any] | None = None) -> Iterator[Any]:
    """A manual MLflow span, or a no-op when tracing is off."""
    if not enabled():
        yield None
        return
    init()
    import mlflow

    with mlflow.start_span(name=name, span_type=span_type) as s:
        if inputs:
            s.set_inputs(inputs)
        yield s


def flush() -> None:
    if enabled():
        import mlflow

        mlflow.flush_trace_async_logging()
