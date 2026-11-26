import pytest
from pydantic import ValidationError

from mrf.schemas import (
    EvidenceType,
    Finding,
    LegacyModelManifest,
    Opinion,
    Severity,
    compute_opinion_floor,
    compute_tier,
    evidence_id,
    opinion_allowed,
)


def test_evidence_id_format():
    assert evidence_id("0007", EvidenceType.MET, "GINI-HOLDOUT") == "E-0007-MET-GINI-HOLDOUT"
    with pytest.raises(ValueError):
        evidence_id("0007", EvidenceType.MET, "bad slug with spaces")


@pytest.mark.parametrize(
    "materiality,complexity,tier",
    [(3, 2, 1), (3, 3, 1), (2, 3, 1), (2, 2, 2), (3, 1, 2), (1, 3, 2), (1, 2, 3), (1, 1, 3)],
)
def test_compute_tier(materiality, complexity, tier):
    assert compute_tier(materiality, complexity) == tier


def _finding(sev: Severity, status: str = "confirmed") -> Finding:
    return Finding(id="F1", model_key="m1", severity=sev, title="t", description="d", status=status)


def test_opinion_floor_and_allowed():
    assert compute_opinion_floor([]) == Opinion.FIT_FOR_USE
    assert compute_opinion_floor([_finding(Severity.HIGH)]) == Opinion.FIT_WITH_CONDITIONS
    assert compute_opinion_floor([_finding(Severity.CRITICAL)]) == Opinion.NOT_FIT
    # draft findings do not set the floor until the IV confirms them
    assert compute_opinion_floor([_finding(Severity.CRITICAL, status="draft")]) == Opinion.FIT_FOR_USE
    assert not opinion_allowed(Opinion.FIT_FOR_USE, Opinion.FIT_WITH_CONDITIONS)
    assert opinion_allowed(Opinion.NOT_FIT, Opinion.FIT_WITH_CONDITIONS)


def test_manifest_rejects_notes_field_and_small_cells():
    base = {
        "id": "m1",
        "name": "Test model",
        "provenance": {"origin": "team_authored"},
        "ingest": {
            "language": "sas",
            "entrypoint": "code/m.sas",
            "data": [{"role": "model_input", "path": "data/prepared/x.csv"}],
            "target": {"column": "BAD_FLAG"},
        },
    }
    LegacyModelManifest.model_validate(base)
    with pytest.raises(ValidationError):
        LegacyModelManifest.model_validate({**base, "notes": "trap: no DESCENDING"})
    with pytest.raises(ValidationError):
        LegacyModelManifest.model_validate({**base, "fairness": {"min_cell": 10}})
