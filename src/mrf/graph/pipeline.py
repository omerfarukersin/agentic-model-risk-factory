"""LangGraph wiring: Discover → G1 → Document → G2 → Redevelop → G3 → Validate → G4 → Report → G5.

Each stage is a plain function (state, deps) -> partial state. Each gate calls interrupt() with a payload
for the reviewer, and resumes with a GateDecision dict (C2). Rejections go back to the stage before the
gate with the reviewer's comment, at most MAX_REJECTIONS times; after that the run is escalated.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from mrf.audit import NON_HUMAN_NAMES, normalise_name
from mrf.graph.state import FactoryState
from mrf.llm import CacheMiss, OutboundBlocked
from mrf.schemas import (
    GATE_ROLES,
    Finding,
    Gate,
    GateDecision,
    GateDecisionKind,
    Opinion,
    Role,
    Severity,
    compute_opinion_floor,
    opinion_allowed,
)

MAX_REJECTIONS = 2

StageFn = Callable[[FactoryState, "Deps"], dict[str, Any]]
PayloadFn = Callable[[FactoryState], dict[str, Any]]

#: (stage node, gate after it)
SEQUENCE: list[tuple[str, Gate]] = [
    ("discover", Gate.G1),
    ("document", Gate.G2),
    ("redevelop", Gate.G3),
    ("validate", Gate.G4),
    ("report", Gate.G5),
]


@dataclass
class Deps:
    """Everything a stage needs besides the state (gateway, evidence store, audit log...)."""

    services: dict[str, Any] = field(default_factory=dict)

    def __getitem__(self, key: str) -> Any:
        return self.services[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.services.get(key, default)


@dataclass
class StageSpec:
    run: StageFn
    payload: PayloadFn  # what the reviewer sees at the gate after this stage
    #: apply edits/decisions after an approval: (state, {"edits", "decisions"}, deps) -> partial state
    on_approve: Callable[[FactoryState, dict[str, Any], Deps], dict[str, Any]] | None = None
    #: why a sign-off's edits cannot be applied, checked at the gate so it asks again: (state, edits, deps)
    check_edits: Callable[[FactoryState, dict[str, Any], Deps], list[str]] | None = None


#: shown at a gate when replay cannot serve the rerun a rejection asked for (I-15)
REPLAY_MISS = (
    "Replay mode has no recorded answer for this rerun: what the agent is asked changed (for example by the "
    "reviewer's comment), and only the demo's own sign-offs were recorded. The earlier draft is shown again. Approve "
    "it, or run in record mode (with a Gemini key) to get a new draft."
)


#: shown at a gate when a rerun's prompt carried a reviewer's name and was not sent (review A2-02)
NAME_BLOCKED = (
    "The rerun's prompt contained a name typed at a gate, so it was not sent: names never leave this machine. "
    "The earlier draft is shown again. Reject again without naming anyone, or approve."
)


def _rejected(state: FactoryState, gate: Gate) -> bool:
    """True when the latest visit to `gate` ended in a rejection, whichever of its sign-offs rejected (A2-01)."""
    outcome = (state.get("last_outcome") or {}).get(gate.value)
    if outcome is not None:
        return outcome == GateDecisionKind.REJECT.value
    last = [a for a in state.get("approvals", []) if a.get("gate") == gate.value]
    return bool(last) and last[-1].get("decision") == GateDecisionKind.REJECT.value


def _timed(
    name: str, fn: StageFn, deps: Deps, gate: Gate | None = None
) -> Callable[[FactoryState], dict[str, Any]]:
    def node(state: FactoryState) -> dict[str, Any]:
        on_event = deps.get("stage_event")  # optional hook: (state, action, stage, seconds) -> None
        if on_event is not None:
            on_event(state, "stage.started", name, None)
        before = deps.get(
            "before_stage"
        )  # e.g. rebuild the gateway's name blocklist from the sign-offs (A2-05)
        if before is not None:
            before(state)
        start = time.time()
        try:
            update = fn(state, deps) or {}
        except OutboundBlocked:
            if gate is None or not _rejected(state, gate):
                raise
            if on_event is not None:
                on_event(state, "stage.skipped", name, round(time.time() - start, 3))  # nothing ran (A2-04)
            return {
                "status": "awaiting_gate",
                "replay_notes": {**state.get("replay_notes", {}), gate.value: NAME_BLOCKED},
            }
        except CacheMiss:
            # A first pass that misses the cache is a broken recording: fail loudly (the replay guards catch it).
            # A rerun after a rejection goes back to its gate with the earlier outputs and a notice instead.
            if gate is None or not _rejected(state, gate):
                raise
            if on_event is not None:
                on_event(state, "stage.skipped", name, round(time.time() - start, 3))  # nothing ran (A2-04)
            return {
                "status": "awaiting_gate",
                "replay_notes": {**state.get("replay_notes", {}), gate.value: REPLAY_MISS},
            }
        seconds = time.time() - start
        if on_event is not None:
            on_event(state, "stage.finished", name, round(seconds, 3))
        timings = dict(state.get("timings", {}))
        timings[name] = round(timings.get(name, 0.0) + seconds, 3)
        update["timings"] = {**timings, **update.get("timings", {})}
        update.setdefault("status", "running")
        return update

    return node


def _names_in(comment: str, names: set[str]) -> bool:
    """A full name typed at a gate, or its capitalised first word, in a comment (review A2-02)."""
    for name in names:
        if len(name) < 2:
            continue
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", comment, re.I):
            return True
        first = name.split()[0]
        if len(first) >= 3 and re.search(rf"(?<!\w){re.escape(first)}(?!\w)", comment):
            return True
    return False


def _check_decisions(
    gate: Gate, raw: Any, state: FactoryState, payload: dict[str, Any]
) -> list[GateDecision]:
    """Validate a gate's sign-offs before anything is recorded. Raises ValueError with a reviewer-facing message."""
    # G1 needs two sign-offs (MD facts + IV tier/thresholds), so a gate may resume with a list.
    raw_list = raw if isinstance(raw, list) else [raw]
    decisions = [GateDecision.model_validate(d) for d in raw_list]
    allowed = set(GATE_ROLES[gate])
    for d in decisions:
        if d.gate != gate:
            raise ValueError(f"decision for {d.gate.value} sent to gate {gate.value}")
        if d.role not in allowed:
            raise ValueError(f"role {d.role.value} cannot sign gate {gate.value}")
        if not d.reviewer.strip():
            raise ValueError("every sign-off needs the reviewer's name")
        if normalise_name(d.reviewer) in NON_HUMAN_NAMES:  # the audit log's own rule, checked first (I-36)
            raise ValueError(
                f"{d.reviewer!r} is not a person; agents never approve a gate (docs/RULES.md rule 4)"
            )
    missing = allowed - {d.role for d in decisions}
    if missing and all(d.decision != GateDecisionKind.REJECT for d in decisions):
        raise ValueError(f"gate {gate.value} also needs: {sorted(r.value for r in missing)}")
    if gate == Gate.G1 and len({normalise_name(d.reviewer) for d in decisions}) < len(decisions):
        raise ValueError(
            "G1 needs two people: the model developer and the independent validator cannot be the same person "
            "(separation of duties, C14)"
        )
    if gate == Gate.G4:  # separation of duties (C2, C14): the G4 signer never signed as model developer
        developers = {
            normalise_name(str(a.get("reviewer", ""))): a.get("gate")
            for a in state.get("approvals", [])
            if (a.get("gate") == Gate.G3.value or a.get("role") == Role.MD.value)
            and a.get("decision") != GateDecisionKind.REJECT.value
        }
        for d in decisions:
            if normalise_name(d.reviewer) in developers:
                raise ValueError(
                    f"{d.reviewer} signed {developers[normalise_name(d.reviewer)]} as model developer, so cannot "
                    "sign G4 as independent validator (separation of duties, C14)"
                )
    names = {str(a.get("reviewer", "")).strip() for a in state.get("approvals", [])} | {
        d.reviewer.strip() for d in decisions
    }
    for d in decisions:
        if d.decision == GateDecisionKind.REJECT and _names_in(d.comment, names):
            raise ValueError(
                "Do not name people in a rejection comment: it is sent to the agent, and names never leave this "
                "machine."
            )
    allowed_opinions = payload.get("allowed_opinions")
    for d in decisions:
        opinion = d.edits.get("opinion")
        rejected_findings = [k for k, v in (d.edits.get("findings") or {}).items() if v == "rejected"]
        if rejected_findings and not (d.comment or "").strip():
            raise ValueError(f"say why you reject {', '.join(rejected_findings)} in the comment")
        if (
            gate == Gate.G4
            and d.role.value == "independent_validator"
            and d.decision != GateDecisionKind.REJECT
            and opinion is None
        ):  # no default: the floor is never taken as the opinion without a person choosing it (I-13)
            raise ValueError("a G4 approval needs a validation opinion and a written rationale")
        if opinion is not None and not str(d.edits.get("opinion_rationale") or "").strip():
            raise ValueError(
                "the validation opinion needs a written rationale from the independent validator"
            )
        if opinion is not None and payload.get("findings") is not None:
            # the floor follows the findings this sign-off confirms, so rejecting one can widen the choice (I-12)
            confirmed = [
                Finding.model_construct(
                    id=f["id"],
                    severity=Severity(f["severity"]),
                    status="rejected" if f["id"] in rejected_findings else "confirmed",
                )
                for f in payload["findings"]
            ]
            floor = compute_opinion_floor(confirmed)
            allowed = [o.value for o in Opinion if opinion_allowed(o, floor)]
            if opinion not in allowed:
                raise ValueError(
                    f"opinion '{opinion}' is more lenient than the floor computed from the findings you confirmed "
                    f"('{floor.value}'); choose one of {allowed} (C5)"
                )
        elif allowed_opinions and opinion is not None and opinion not in allowed_opinions:
            raise ValueError(
                f"opinion '{opinion}' is more lenient than the floor computed from the findings; "
                f"choose one of {allowed_opinions} (C5)"
            )
    return decisions


def _gate_node(gate: Gate, spec: StageSpec, deps: Deps) -> Callable[[FactoryState], dict[str, Any]]:
    def node(state: FactoryState) -> dict[str, Any]:
        payload = {"gate": gate.value, "roles": [r.value for r in GATE_ROLES[gate]], **spec.payload(state)}
        notes = dict(state.get("replay_notes") or {})
        if notes.get(gate.value):  # both notices reach the reviewer (review A2-11, I-74)
            payload["notice"] = "\n\n".join(x for x in (notes[gate.value], payload.get("notice")) if x)
        # A refused sign-off asks again, with the reason, instead of raising: LangGraph replays earlier
        # resume values when a node re-runs, so raising would leave the gate stuck on the refused answer.
        error: str | None = None
        while True:
            raw = interrupt({**payload, "error": error} if error else payload)
            try:
                decisions = _check_decisions(gate, raw, state, payload)
                if spec.check_edits is not None:
                    edits = {
                        k: v
                        for d in decisions
                        if d.decision != GateDecisionKind.REJECT
                        for k, v in d.edits.items()
                    }
                    edits["_signers"] = [d.reviewer for d in decisions]
                    problems = spec.check_edits(state, edits, deps)
                    if problems:
                        raise ValueError("; ".join(problems))
                checker = deps.get(
                    "check_approval"
                )  # the audit log's own rules, before anything is written (A2-06)
                if checker is not None:
                    for d in decisions:
                        checker(state, d.model_dump(mode="json"))
                break
            except ValueError as err:
                error = str(err)

        recorder = deps.get("record_approval")
        approvals = list(state.get("approvals", []))
        if notes.get(gate.value):  # the previous rejection here could not be acted on (review A2-04, I-69)
            last = max(
                (
                    i
                    for i, a in enumerate(approvals)
                    if a.get("gate") == gate.value and a.get("decision") == "reject"
                ),
                default=None,
            )
            if last is not None:
                reason = (
                    "the comment named a person, so it was not sent; the earlier output was kept"
                    if notes[gate.value] == NAME_BLOCKED
                    else "replay mode had no answer for the changed prompt; the earlier output was kept"
                )
                approvals[last] = {**approvals[last], "not_acted_on": reason}
        human_seconds = 0.0
        for d in decisions:
            entry = d.model_dump(mode="json")
            entry["run_id"] = state.get("run_id")
            if recorder is not None:
                recorder(state, entry)  # audit log + separation-of-duties checks (C14)
            approvals.append(entry)
            human_seconds += d.seconds_spent or 0.0

        timings = dict(state.get("timings", {}))
        timings[gate.value] = round(timings.get(gate.value, 0.0) + human_seconds, 3)
        update: dict[str, Any] = {"approvals": approvals, "timings": timings}
        outcome = (
            GateDecisionKind.REJECT.value
            if any(d.decision == GateDecisionKind.REJECT for d in decisions)
            else GateDecisionKind.APPROVE.value
        )
        update["last_outcome"] = {**(state.get("last_outcome") or {}), gate.value: outcome}
        if notes.get(gate.value):  # the notice has been seen and answered
            update["replay_notes"] = {k: v for k, v in notes.items() if k != gate.value}

        rejected = [d for d in decisions if d.decision == GateDecisionKind.REJECT]
        if rejected:
            rejections = dict(state.get("rejections", {}))
            rejections[gate.value] = rejections.get(gate.value, 0) + 1
            feedback = dict(state.get("gate_feedback", {}))
            feedback[gate.value] = " | ".join(d.comment for d in rejected if d.comment)
            update.update({"rejections": rejections, "gate_feedback": feedback})
            if rejections[gate.value] > MAX_REJECTIONS:
                update["status"] = "escalated"
            return update

        if spec.on_approve is not None:
            merged_edits: dict[str, Any] = {}
            for d in decisions:
                merged_edits.update(d.edits)
            update.update(
                spec.on_approve(
                    cast(FactoryState, {**state, **update}),
                    {"edits": merged_edits, "decisions": [x.model_dump(mode="json") for x in decisions]},
                    deps,
                )
                or {}
            )
        return update

    return node


def _route_after_gate(gate: Gate, stage: str, next_node: str) -> Callable[[FactoryState], str]:
    def route(state: FactoryState) -> str:
        if state.get("status") == "escalated":
            return END
        return stage if _rejected(state, gate) else next_node  # every sign-off of the visit counts (A2-01)

    return route


def build_graph(stages: dict[str, StageSpec], deps: Deps, checkpointer: Any = None) -> Any:
    """Compile the five-stage graph. `stages` maps each stage name in SEQUENCE to its StageSpec."""
    builder = StateGraph(FactoryState)
    for name, gate in SEQUENCE:
        spec = stages[name]
        builder.add_node(name, _timed(name, spec.run, deps, gate))
        builder.add_node(f"gate_{gate.value.lower()}", _gate_node(gate, spec, deps))

    builder.add_edge(START, SEQUENCE[0][0])
    for i, (name, gate) in enumerate(SEQUENCE):
        gate_node = f"gate_{gate.value.lower()}"
        builder.add_edge(name, gate_node)
        next_node = SEQUENCE[i + 1][0] if i + 1 < len(SEQUENCE) else "finish"
        builder.add_conditional_edges(
            gate_node, _route_after_gate(gate, name, next_node), [name, next_node, END]
        )

    def finish(state: FactoryState) -> dict[str, Any]:
        return {"status": "completed"}

    builder.add_node("finish", finish)
    builder.add_edge("finish", END)
    return builder.compile(checkpointer=checkpointer)
