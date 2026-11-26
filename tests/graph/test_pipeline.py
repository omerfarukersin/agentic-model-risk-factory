"""Gate mechanics of the pipeline, with stub stages (no LLM, no data)."""

from langgraph.checkpoint.memory import InMemorySaver

from mrf.graph.pipeline import SEQUENCE, Deps, StageSpec, build_graph
from mrf.graph.runner import resume, start


def _stub_stage(name):
    def run(state, deps):
        deps["calls"].append((name, state.get("gate_feedback", {}).copy()))
        return {name.replace("redevelop", "parity").replace("discover", "inventory"): {"by": name}}

    return run


def _graph(record=None, check=None):
    calls: list = []
    stages = {
        name: StageSpec(run=_stub_stage(name), payload=lambda s, n=name: {"summary": f"{n} done"})
        for name, _ in SEQUENCE
    }
    deps = Deps(
        {
            "calls": calls,
            **({"record_approval": record} if record else {}),
            **({"check_approval": check} if check else {}),
        }
    )
    return build_graph(stages, deps, checkpointer=InMemorySaver()), calls


def _ok(gate, role, reviewer="Alex"):
    d = {"gate": gate, "role": role, "reviewer": reviewer, "decision": "approve", "seconds_spent": 30}
    if gate == "G4":  # a G4 approval always states an opinion and its rationale (I-13)
        d["edits"] = {"opinion": "fit_for_use", "opinion_rationale": "No material findings."}
    return d


def _reject(gate, role, comment):
    return {"gate": gate, "role": role, "reviewer": "Alex", "decision": "reject", "comment": comment}


def test_happy_path_pauses_at_every_gate_and_completes():
    graph, calls = _graph()
    step = start(graph, "R1", {"model_key": "m1"})
    assert step.gate_payload["gate"] == "G1" and step.gate_payload["summary"] == "discover done"
    step = resume(graph, "R1", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    for gate, role in [("G2", "model_developer"), ("G3", "model_developer"), ("G4", "independent_validator")]:
        assert step.gate_payload["gate"] == gate
        step = resume(graph, "R1", _ok(gate, role, "Sam" if role == "independent_validator" else "Alex"))
    assert step.gate_payload["gate"] == "G5"
    step = resume(graph, "R1", _ok("G5", "approver", "Jo"))
    assert step.done and step.state["status"] == "completed"
    assert [c[0] for c in calls] == ["discover", "document", "redevelop", "validate", "report"]
    assert step.state["timings"]["G2"] == 30


def test_rejection_returns_to_stage_with_feedback():
    graph, calls = _graph()
    start(graph, "R2", {"model_key": "m1"})
    step = resume(graph, "R2", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    step = resume(graph, "R2", _reject("G2", "model_developer", "Section D4 cites no evidence"))
    assert step.gate_payload["gate"] == "G2"  # back at G2 after re-running Document
    assert calls[-1] == ("document", {"G2": "Section D4 cites no evidence"})


def test_three_rejections_escalate():
    graph, _ = _graph()
    start(graph, "R3", {"model_key": "m1"})
    step = None
    for _ in range(3):
        step = resume(graph, "R3", [_reject("G1", "model_developer", "wrong tier")])
    assert step.done and step.state["status"] == "escalated"


def test_wrong_role_is_refused():
    graph, _ = _graph()
    start(graph, "R4", {"model_key": "m1"})
    resume(graph, "R4", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    step = resume(graph, "R4", _ok("G2", "approver"))
    assert step.gate_payload["gate"] == "G2"  # the gate asks again, with the reason
    assert "cannot sign gate G2" in step.gate_payload["error"]
    step = resume(graph, "R4", _ok("G2", "model_developer"))
    assert step.gate_payload["gate"] == "G3" and "error" not in step.gate_payload


def test_g1_needs_both_sign_offs():
    graph, _ = _graph()
    start(graph, "R5", {"model_key": "m1"})
    step = resume(graph, "R5", [_ok("G1", "model_developer")])
    assert step.gate_payload["gate"] == "G1" and "also needs" in step.gate_payload["error"]


def test_approvals_are_passed_to_the_recorder():
    seen = []
    graph, _ = _graph(record=lambda state, entry: seen.append(entry["gate"] + ":" + entry["role"]))
    start(graph, "R6", {"model_key": "m1"})
    resume(graph, "R6", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    assert seen == ["G1:model_developer", "G1:independent_validator"]


def test_a_refused_sign_off_asks_again_and_records_nothing():
    recorded = []
    graph, _ = _graph(lambda state, entry: recorded.append((entry["gate"], entry["reviewer"])))
    start(graph, "R9", {"model_key": "m1"})
    step = resume(graph, "R9", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    step = resume(graph, "R9", _ok("G2", "model_developer"))
    step = resume(graph, "R9", _ok("G3", "model_developer"))  # Alex signs G3
    step = resume(
        graph, "R9", _ok("G4", "independent_validator", "alex ")
    )  # the same person, differently typed
    assert step.gate_payload["gate"] == "G4" and "separation of duties" in step.gate_payload["error"]
    assert ("G4", "alex ") not in recorded
    step = resume(graph, "R9", _ok("G4", "independent_validator", "Sam"))
    assert step.gate_payload["gate"] == "G5" and ("G4", "Sam") in recorded


def test_an_opinion_below_the_floor_is_refused_at_the_gate():
    stages = {
        name: StageSpec(
            run=_stub_stage(name),
            payload=(lambda s: {"allowed_opinions": ["not_fit"]}) if name == "validate" else (lambda s: {}),
        )
        for name, _ in SEQUENCE
    }
    graph = build_graph(stages, Deps({"calls": []}), checkpointer=InMemorySaver())
    start(graph, "R10", {"model_key": "m1"})
    resume(graph, "R10", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    resume(graph, "R10", _ok("G2", "model_developer"))
    resume(graph, "R10", _ok("G3", "model_developer"))
    iv = _ok("G4", "independent_validator", "Sam")
    step = resume(graph, "R10", {**iv, "edits": {"opinion": "not_fit"}})
    assert (
        step.gate_payload["gate"] == "G4" and "rationale" in step.gate_payload["error"]
    )  # a reason is required
    step = resume(
        graph, "R10", {**iv, "edits": {"opinion": "fit_for_use", "opinion_rationale": "Looks fine."}}
    )
    assert step.gate_payload["gate"] == "G4" and "more lenient than the floor" in step.gate_payload["error"]
    step = resume(
        graph, "R10", {**iv, "edits": {"opinion": "not_fit", "opinion_rationale": "Critical finding."}}
    )
    assert step.gate_payload["gate"] == "G5"


def test_rejecting_a_finding_needs_a_reason():
    graph, _ = _graph()
    start(graph, "R11", {"model_key": "m1"})
    resume(graph, "R11", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    resume(graph, "R11", _ok("G2", "model_developer"))
    resume(graph, "R11", _ok("G3", "model_developer"))
    base = _ok("G4", "independent_validator", "Sam")
    iv = {**base, "edits": {**base["edits"], "findings": {"F-02": "rejected"}}}
    step = resume(graph, "R11", iv)
    assert step.gate_payload["gate"] == "G4" and "say why you reject F-02" in step.gate_payload["error"]
    step = resume(graph, "R11", {**iv, "comment": "F-02 duplicates F-01."})
    assert step.gate_payload["gate"] == "G5"


def test_a_name_the_audit_log_refuses_is_refused_at_the_gate():
    """I-36: "AI" or "System" passed the gate's own check, then the audit log refused it and the gate stuck."""
    recorded = []
    graph, _ = _graph(lambda state, entry: recorded.append((entry["gate"], entry["reviewer"])))
    start(graph, "R10", {"model_key": "m1"})
    step = resume(
        graph, "R10", [_ok("G1", "model_developer", "AI"), _ok("G1", "independent_validator", "Sam")]
    )
    assert step.gate_payload["gate"] == "G1" and "not a person" in step.gate_payload["error"]
    assert not recorded  # nothing was written for the refused sign-off
    step = resume(graph, "R10", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    assert step.gate_payload["gate"] == "G2" and "error" not in step.gate_payload


def test_a_g4_approval_without_an_opinion_is_refused():
    """I-13: no default opinion; the independent validator must choose one and say why."""
    graph, _ = _graph()
    start(graph, "R12", {"model_key": "m1"})
    resume(graph, "R12", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    resume(graph, "R12", _ok("G2", "model_developer"))
    resume(graph, "R12", _ok("G3", "model_developer"))
    bare = {"gate": "G4", "role": "independent_validator", "reviewer": "Sam", "decision": "approve"}
    step = resume(graph, "R12", bare)
    assert step.gate_payload["gate"] == "G4" and "opinion" in step.gate_payload["error"]
    step = resume(graph, "R12", _ok("G4", "independent_validator", "Sam"))
    assert step.gate_payload["gate"] == "G5"


def test_g1_with_one_rejection_goes_back_to_discover():
    """Review A2-01: [MD rejects, IV approves] at G1 went forward because the router read only the last entry."""
    graph, calls = _graph()
    start(graph, "R13", {"model_key": "m1"})
    step = resume(
        graph,
        "R13",
        [_reject("G1", "model_developer", "Facts are wrong."), _ok("G1", "independent_validator", "Sam")],
    )
    assert step.gate_payload["gate"] == "G1"
    assert [c[0] for c in calls] == ["discover", "discover"] and calls[-1][1]["G1"] == "Facts are wrong."
    step = resume(graph, "R13", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    assert step.gate_payload["gate"] == "G2"


def test_a_rejection_comment_that_names_a_signer_is_refused_at_the_gate():
    """Review A2-02: the comment is sent to the agent; a name in it was blocked inside the stage and the run stuck."""
    graph, _ = _graph()
    start(graph, "R14", {"model_key": "m1"})
    resume(graph, "R14", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    step = resume(graph, "R14", _reject("G2", "model_developer", "Ask Sam to recheck D8."))
    assert step.gate_payload["gate"] == "G2" and "Do not name people" in step.gate_payload["error"]
    step = resume(graph, "R14", _reject("G2", "model_developer", "Recheck D8 against the code."))
    assert step.gate_payload["gate"] == "G2" and "error" not in step.gate_payload  # rerun, back at G2


def test_the_gate_applies_the_audit_logs_separation_of_duties_rule(tmp_path):
    """Review A2-06: the person who rejected G3 passed the gate's check at G4, the audit log refused, G4 stuck."""
    from mrf.audit import AuditLog

    log = AuditLog(tmp_path / "f.db", runs_dir=tmp_path / "runs")
    graph, _ = _graph(
        record=lambda state, entry: log.record_approval("R15", entry),
        check=lambda state, entry: log.check_approval("R15", entry),
    )
    start(graph, "R15", {"model_key": "m1"})
    resume(graph, "R15", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    resume(graph, "R15", _ok("G2", "model_developer"))
    kim = {**_reject("G3", "model_developer", "The port is wrong."), "reviewer": "Kim Lee"}  # Kim rejects G3
    resume(graph, "R15", kim)
    resume(graph, "R15", _ok("G3", "model_developer"))  # Alex approves the rerun
    step = resume(
        graph, "R15", _ok("G4", "independent_validator", "kim  lee")
    )  # the G3 rejecter, typed differently
    assert step.gate_payload["gate"] == "G4" and "must differ" in step.gate_payload["error"]
    step = resume(graph, "R15", _ok("G4", "independent_validator", "Jo Valid"))
    assert step.gate_payload["gate"] == "G5"


def test_a_run_refuses_to_continue_on_thresholds_edited_after_g1(tmp_path, monkeypatch):
    """I-18: G1 approves a hash of thresholds.yaml and parity.yaml (C17); nothing checked it again, so a resumed run
    would have used edited thresholds."""
    import pytest

    from mrf import config
    from mrf.stages import ConfigChanged, check_config_hash

    approved = config.config_hash("thresholds.yaml", "parity.yaml")
    check_config_hash({"approved_config_hash": approved})  # unchanged: fine
    check_config_hash({})  # before G1 there is nothing to compare
    with pytest.raises(ConfigChanged, match="changed since G1"):
        check_config_hash({"approved_config_hash": "0" * 64})


def test_g1_refuses_the_same_person_in_both_roles():
    """I-104: G1's two sign-offs are a separation of duties too."""
    graph, _ = _graph()
    start(graph, "R20", {"model_key": "m1"})
    step = resume(graph, "R20", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", " alex")])
    assert step.gate_payload["gate"] == "G1" and "same person" in step.gate_payload["error"]
    step = resume(graph, "R20", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    assert step.gate_payload["gate"] == "G2"


def test_g4_refuses_anyone_who_signed_as_model_developer():
    """I-104: G4 is compared with every model-developer sign-off of the run, not only G3's."""
    graph, _ = _graph()
    start(graph, "R21", {"model_key": "m1"})
    resume(graph, "R21", [_ok("G1", "model_developer", "Kim"), _ok("G1", "independent_validator", "Sam")])
    resume(graph, "R21", _ok("G2", "model_developer"))
    resume(graph, "R21", _ok("G3", "model_developer"))
    step = resume(graph, "R21", _ok("G4", "independent_validator", "kim"))
    assert "signed G1 as model developer" in step.gate_payload["error"]
    assert resume(graph, "R21", _ok("G4", "independent_validator", "Sam")).gate_payload["gate"] == "G5"


def test_a_stage_can_refuse_a_sign_offs_edits_and_the_gate_asks_again():
    stages = {
        name: StageSpec(
            run=_stub_stage(name),
            payload=lambda s: {},
            check_edits=(lambda s, e, d: ["F-01 description: typed number"] if e.get("finding_text") else [])
            if name == "validate"
            else None,
        )
        for name, _ in SEQUENCE
    }
    graph = build_graph(stages, Deps({"calls": []}), checkpointer=InMemorySaver())
    start(graph, "R22", {"model_key": "m1"})
    resume(graph, "R22", [_ok("G1", "model_developer"), _ok("G1", "independent_validator", "Sam")])
    resume(graph, "R22", _ok("G2", "model_developer"))
    resume(graph, "R22", _ok("G3", "model_developer"))
    iv = _ok("G4", "independent_validator", "Sam")
    step = resume(
        graph, "R22", {**iv, "edits": {**iv["edits"], "finding_text": {"F-01": {"description": "9"}}}}
    )
    assert step.gate_payload["gate"] == "G4" and "typed number" in step.gate_payload["error"]
    assert resume(graph, "R22", iv).gate_payload["gate"] == "G5"
