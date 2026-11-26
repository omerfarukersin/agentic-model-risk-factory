"""Spec 03 C15: a canary planted on the developer side never reaches the validator agent's input,
including through a drift locator the Document agent wrote as free text."""

from types import SimpleNamespace

from mrf.llm import EvidenceLine
from mrf.stages.validate import build_validator_input, draft_findings

CANARY = "CANARY-7f3a-DEVELOPER-SIDE"


def test_developer_side_text_never_reaches_the_validator():
    drift = [
        {
            "id": "DRIFT-01",
            "category": "cutoff",
            "severity": "High",
            "doc_says": f"The document says one thing {CANARY}",
            "code_does": f"The code does another {CANARY}",
            "doc_locator": "E:DOC-SEC-7",
            "code_locator": "E:CODE-CONST-CUTOFF",
            "evidence_ids": [],
        }
    ]
    lines = [
        EvidenceLine(ref="MET-DISC-01-GINI-HOLDOUT", title="Gini (holdout)", display="0.488", kind="number"),
        EvidenceLine(ref="DOC-GEN-D2-PURPOSE-USE", title=f"Regenerated documentation {CANARY}", kind="fact"),
        EvidenceLine(
            ref="DOC-GENERATED-MODEL-DOC-A1", title=f"Generated model documentation {CANARY}", kind="fact"
        ),
        EvidenceLine(
            ref="CODE-CONST-CUTOFF", title="Constant CUTOFF in the code", display="520", kind="number"
        ),
    ]
    drift.append(
        {**drift[0], "id": "DRIFT-02", "doc_locator": f"see section {CANARY}", "code_locator": CANARY}
    )
    known = {"DOC-SEC-7": None, "CODE-CONST-CUTOFF": None, "MET-DISC-01-GINI-HOLDOUT": None}
    ctx = SimpleNamespace(
        model_key="m1",
        evidence_lines=lambda types=None, limit=400: lines,
        evidence_map=lambda: known,
        bank_context=lambda stage: [],  # no model repo; the context barrier is tested in tests/repo/
    )
    drafts = draft_findings(ctx, [], drift)
    prompt = build_validator_input(ctx, drafts, ["SS-3.5b (3.5(b)): documentation"]).build()
    assert CANARY not in prompt.system and CANARY not in prompt.user
    assert "DOC-SEC-7" in prompt.user and "CODE-CONST-CUTOFF" in prompt.user  # the evidence refs do cross
