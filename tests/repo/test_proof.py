from pathlib import Path

from mrf.repo.proof import proof
from mrf.schemas import Evidence, EvidenceType


def ev(etype: EvidenceType, slug: str, locator: str | None = None, display: str | None = None) -> Evidence:
    return Evidence(
        id=f"E-r-{etype.value}-{slug}",
        run_id="r",
        type=etype,
        slug=slug,
        title=slug,
        display=display,
        source="test",
        locator=locator,
        produced_by="test",
    )


def test_proof_shows_document_and_code_lines_and_finds_inputs(tmp_path: Path) -> None:
    (tmp_path / "code").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "code" / "m.R").write_text(
        "x <- 1\nCUTOFF <- 450\napp$age_b <- cut(app$alter, 3)\nage <- 2\n"
    )
    (tmp_path / "docs" / "d.md").write_text("# Doc\nAccept if the score is 500 or higher.\n")
    items = [
        ev(EvidenceType.CODE, "CONST-CUTOFF", "code/m.R#L2"),
        ev(EvidenceType.DOC, "NUM-1", "docs/d.md#L2"),
        ev(EvidenceType.DOC, "ESCAPE", "../../etc/passwd#L1"),
        ev(EvidenceType.MET, "FAIR-07-ALTER", display="1"),
    ]
    metric = {
        "evidence_id": items[3].id,
        "metric_id": "FAIR-07",
        "model_key": "m2",
        "value": 1.0,
        "name": "Direct use as an input: alter",
        "group": "alter",
        "rag": "Red",
        "details": {"quantity": "direct_use", "group_kind": "protected_attribute", "attribute": "alter"},
    }
    finding = {"id": "F-01", "evidence_ids": [e.id for e in items]}
    p = proof(finding, {e.id: e for e in items}, [metric], tmp_path, ["code/m.R"], None)

    sides = [(s["side"], s["hits"]) for s in p["snippets"]]
    assert sides == [
        ("code", [[2, 2], [3, 3]]),
        ("doc", [[2, 2]]),
    ]  # one passage per file; the escape refused
    doc = p["snippets"][1]
    assert doc["lines"][2 - doc["first"]] == "Accept if the score is 500 or higher."
    assert "age <- 2" in p["snippets"][0]["lines"]  # context only: `age` is not `alter`
    assert p["values"] == []
    [test] = p["tests"]  # the result sits under its test, in plain words
    assert (test["id"], test["title"]) == ("FAIR-07", "Protected inputs")
    assert test["about"].endswith("?") and test["why"]
    [row] = test["rows"]
    assert (row["label"], row["value"], row["rag"], row["note"]) == ("alter", "1", "Red", "Used as an input")
