"""past_gates: the payload each gate showed last, read from the checkpoint history."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from mrf.graph.runner import past_gates


def _snap(*payloads: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(tasks=[SimpleNamespace(interrupts=[SimpleNamespace(value=p) for p in payloads])])


class _Graph:
    def __init__(self, history: list[SimpleNamespace]) -> None:
        self.history = history

    def get_state_history(self, cfg: dict[str, Any]) -> list[SimpleNamespace]:
        return self.history  # newest first, as LangGraph returns it


def test_latest_payload_per_gate_in_gate_order() -> None:
    graph = _Graph(
        [
            _snap({"gate": "G2", "title": "second try"}),
            SimpleNamespace(tasks=[]),
            _snap({"gate": "G2", "title": "first try, rejected"}),
            _snap({"gate": "G1", "title": "inventory"}),
        ]
    )
    assert [p["title"] for p in past_gates(graph, "R1")] == ["inventory", "second try"]


def test_no_history() -> None:
    assert past_gates(_Graph([]), "R1") == []
