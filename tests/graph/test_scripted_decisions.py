"""Scripted sign-offs are labelled and never count as human review time (I-22)."""

from __future__ import annotations

from mrf.graph.runner import scripted_decisions


def test_scripted_decisions_are_labelled_and_carry_no_review_time():
    script = {
        "reviewers": {"model_developer": "Demo Developer"},
        "gates": {"G1": [{"role": "model_developer", "comment": "ok", "seconds_spent": 200}]},
    }
    [d] = scripted_decisions(script, {"gate": "G1"})
    assert d["scripted"] is True
    assert d["seconds_spent"] is None  # a number typed into a fixture is not a measured review time
    assert d["reviewer"] == "Demo Developer" and d["decision"] == "approve"
