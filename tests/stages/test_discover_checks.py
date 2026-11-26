"""Every text field the Discover agent drafts goes through the evidence check (I-59)."""

from __future__ import annotations

import re

from mrf.agents.llm_schemas import InventoryDraft
from mrf.stages.discover import check_draft


def _typed_number(text: str) -> list[str]:  # stands in for ctx.text_problems: any digit is a typed number
    return ["typed number"] if re.search(r"\d", text) else []


def test_a_typed_number_in_any_drafted_field_is_withheld():
    draft = InventoryDraft(
        purpose="Rank existing accounts by risk",
        intended_use="Credit-line management",
        model_type="Logistic regression scorecard",
        downstream_uses=["Limit increases", "IFRS 9 staging uses a cut-off of 540"],
        limitations=["Valid only for scores above 520", "Behavioural data only"],
        dependencies=["Bureau feed refreshed every 30 days"],
        owner_input_required=["Confirm the 2019 approval", "Who owns the overlay?"],
        materiality_rationale="Drives credit decisions for 2 million customers",
        complexity_rationale="Standard logistic regression",
    )
    out = check_draft(draft, _typed_number)
    assert out["purpose"] == "Rank existing accounts by risk"
    assert out["downstream_uses"][0] == "Limit increases"
    assert out["downstream_uses"][1].startswith("OWNER INPUT REQUIRED")
    assert out["limitations"] == [
        "OWNER INPUT REQUIRED: limitations (the draft failed the evidence check)",
        "Behavioural data only",
    ]
    assert out["dependencies"][0].startswith("OWNER INPUT REQUIRED")
    assert out["owner_input_required"] == [  # a failing question leaves a trace (review A1-16)
        "(a question was withheld: it failed the evidence check)",
        "Who owns the overlay?",
    ]
    assert "2 million" not in out["llm_rationale"] and "withheld" in out["llm_rationale"]
    assert not any(re.search(r"\d", str(v)) for v in out.values())
