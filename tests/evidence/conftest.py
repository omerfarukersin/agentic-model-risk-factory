from __future__ import annotations

from pathlib import Path

import pytest

from mrf.evidence.store import EvidenceStore, make_evidence
from mrf.schemas import Evidence, EvidenceType

RUN = "0007"


def ev(
    etype: EvidenceType,
    slug: str,
    title: str,
    *,
    run: str = RUN,
    value=None,
    display=None,
    unit=None,
    locator=None,
) -> Evidence:
    return make_evidence(
        run,
        etype,
        slug,
        title=title,
        value=value,
        display=display,
        unit=unit,
        locator=locator,
        source="tests",
        produced_by="tests",
    )


@pytest.fixture
def m1_evidence() -> list[Evidence]:
    """A small, illustrative evidence set (values from spec 02's M1 run, used here only as test data)."""
    return [
        ev(
            EvidenceType.MET,
            "GINI-HOLDOUT",
            "Gini, holdout sample",
            value=0.48812,
            display="0.488",
            locator="metrics.json#DISC-01/holdout",
        ),
        ev(EvidenceType.MET, "KS-HOLDOUT", "KS, holdout sample", value=0.37104, display="0.371"),
        ev(EvidenceType.MET, "APPROVAL-RATE", "Final approval rate", value=65.5, unit="%"),
        ev(EvidenceType.MET, "OVERLAY-FLIPS", "Decisions flipped by the COVID overlay", value=897),
        ev(EvidenceType.PAR, "B-L2", "Parity L2, run B: max abs PD difference", value=3.2e-10),
        ev(
            EvidenceType.DOC,
            "M1-ADJ",
            "Legacy document: 'No adjustments are applied'",
            locator="docs/legacy_model_doc.md#implementation",
        ),
        ev(
            EvidenceType.CODE,
            "m1_pd_scorecard.sas#L42-L57",
            "PD overlay in the SAS code",
            locator="code/m1_pd_scorecard.sas#L42-L57",
        ),
    ]


@pytest.fixture
def make_ev():
    """Factory for evidence items: make_ev(EvidenceType.MET, "SLUG", "Title", value=..., display=...)."""
    return ev


@pytest.fixture
def store(tmp_path: Path) -> EvidenceStore:
    return EvidenceStore(tmp_path / "factory.db", runs_dir=tmp_path / "runs", root=tmp_path)
