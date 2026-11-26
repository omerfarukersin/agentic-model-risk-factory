"""S11: documentation drift found by rule, from evidence only."""

from types import SimpleNamespace as E

from mrf.agents.llm_schemas import DriftItem
from mrf.stages.drift_rules import merge, rule_drift


def _num(heading: str, context: str, value: float) -> E:
    return E(title=f"Number stated in the legacy document ({heading}): …{context}…", value=value)


def _evidence(**over) -> dict:
    ev = {
        "DATA-TIER": E(title="Computed tier", value=1),
        "CODE-CONST-CUTOFF": E(title="Constant CUTOFF", value=520.0),
        "CODE-N-PREDICTORS": E(title="Number of model inputs", value=3),
        "CODE-PREDICTORS": E(title="Model inputs", value="W_DLQ_CUR, W_UTIL_M1, W_BAL_GRW3"),
        "CODE-ADJ-1": E(title="Adjustment", value="PD_ADJ = PD * &PMA_F;"),
        "CODE-OVR-1": E(title="Override", value="if UTIL_M1 >= 1 then DECISION = 'DECLINE';"),
        "DOC-SEC-1": E(
            title="Legacy document: 3. Methodology", value="Inputs DLQ_CUR and UTIL_M1. Underwriters may override a decision."
        ),
        "DOC-NUM-1-1": _num("Header", "| Model tier | 2 |", 2),
        "DOC-NUM-5-1": _num("3. Methodology", "The scorecard uses 2 characteris", 2),
        "DOC-NUM-5-2": _num(
            "3. Methodology", "| C | 520 to 539 |", 520
        ),  # a band edge equal to the cut-off, outside the rule
        "DOC-NUM-7-1": _num(
            "5. Implementation and decision rule", "approved when its score is at least 540", 540
        ),
        "DOC-NUM-7-2": _num(
            "5. Implementation and decision rule", "At this cut-off the approval rate is 49%", 49
        ),
    }
    return {**ev, **over}


def test_each_rule_fires_on_its_fact_and_cites_evidence() -> None:
    items = {d.category: d for d in rule_drift(_evidence(), woe_prefix="W_")}
    assert set(items) == {"tier", "cutoff", "variables", "adjustment"}  # overrides are mentioned
    assert (items["tier"].doc_ref, items["tier"].code_ref) == ("DOC-NUM-1-1", "DATA-TIER")
    assert items["cutoff"].doc_ref == "DOC-NUM-7-1"  # the approval rate of 49 is not a cut-off
    assert "`BAL_GRW3`" in items["variables"].doc_says and "{{E:DOC-NUM-5-1}}" in items["variables"].doc_says
    assert items["adjustment"].code_ref == "CODE-ADJ-1"


def test_no_drift_when_the_document_agrees() -> None:
    ev = _evidence(
        **{
            "DOC-NUM-1-1": _num("Header", "| Model tier | 1 |", 1),
            "DOC-NUM-5-1": _num("3. Methodology", "The scorecard uses 3 characteris", 3),
            "DOC-NUM-7-1": _num("5. Implementation and decision rule", "at least 520", 520),
            "DOC-SEC-1": E(title="s", value="DLQ_CUR, UTIL_M1, BAL_GRW3; a post-model overlay; overrides."),
        }
    )
    assert rule_drift(ev, woe_prefix="W_") == []


def test_a_document_with_its_own_naming_raises_no_name_drift() -> None:
    ev = _evidence(**{"DOC-SEC-1": E(title="s", value="Status of account, duration; overlay; overrides.")})
    assert not [d for d in rule_drift(ev, woe_prefix="W_") if "mention these" in d.doc_says]


def test_an_agent_item_on_the_same_evidence_merges_into_the_rule_item() -> None:
    rules = rule_drift(_evidence(), woe_prefix="W_")
    same = DriftItem(
        category="cutoff",
        doc_says="x",
        code_does="y",
        doc_ref="E:DOC-NUM-7-1",
        code_ref="CODE-CMP-6",
        impact="z",
    )
    other = DriftItem(
        category="use", doc_says="x", code_does="y", doc_ref="DOC-SEC-3", code_ref="CODE-NOTE-1", impact="z"
    )
    merged = merge(rules, [same, other])
    assert merged[:2] == [(same, "both"), (other, "agent")]  # the agent's wording and order are kept
    assert [src for _, src in merged[2:]] == ["rule"] * (len(rules) - 1)


def test_evidence_cited_in_the_text_counts_for_the_merge() -> None:
    rules = rule_drift(_evidence(), woe_prefix="W_")
    agent = DriftItem(
        category="variables",
        doc_says="The scorecard uses {{E:DOC-NUM-5-1}} characteristics.",
        code_does="The code uses more [E:CODE-PREDICTORS].",
        doc_ref="DOC-SEC-1",
        code_ref="CODE-CONST-MODVARS",
        impact="z",
    )
    merged = merge(rules, [agent])
    assert [src for d, src in merged if d.category == "variables"] == ["both"]


def test_a_document_that_denies_an_overlay_the_code_applies_is_drift() -> None:
    ev = _evidence(
        **{
            "DOC-SEC-1": E(
                title="s",
                value="Inputs DLQ_CUR, UTIL_M1. No post-model overlay is applied. Overrides follow policy.",
            )
        }
    )
    adj = next(d for d in rule_drift(ev, woe_prefix="W_") if d.category == "adjustment")
    assert adj.doc_ref == "DOC-SEC-1" and "says there is no" in adj.doc_says
    assert not [
        d for d in rule_drift(ev, woe_prefix="W_") if d.category == "override"
    ]  # described, not denied
