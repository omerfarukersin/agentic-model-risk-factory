from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import numpy as np
import pytest

from mrf.audit import Action, AuditLog
from mrf.evidence.store import (
    DuplicateEvidenceError,
    EvidenceNotFoundError,
    EvidenceStore,
    content_hash,
    make_evidence,
)
from mrf.schemas import Evidence, EvidenceType

RUN = "0007"


def test_add_get_round_trip_keeps_every_field(store, m1_evidence):
    store.add_many(m1_evidence)
    got = store.get("E-0007-MET-GINI-HOLDOUT")
    assert got == m1_evidence[0]
    assert got.value == 0.48812 and got.display == "0.488"
    assert got.locator == "metrics.json#DISC-01/holdout"
    assert got.created_at.tzinfo is not None


def test_structured_and_numpy_values_are_stored_as_json(store, make_ev):
    store.add(make_ev(EvidenceType.MET, "CI-HOLDOUT", "Gini CI", value={"low": 0.47, "high": 0.51}))
    store.add(make_ev(EvidenceType.MET, "N-ROWS", "Rows", value=np.int64(30000)))
    store.add(make_ev(EvidenceType.MET, "AUC", "AUC", value=np.float64(0.744)))
    assert store.get_ref(RUN, "MET-CI-HOLDOUT").value == {"low": 0.47, "high": 0.51}
    assert store.get_ref(RUN, "MET-N-ROWS").value == 30000
    assert store.get_ref(RUN, "MET-AUC").value == pytest.approx(0.744)


def test_id_must_match_run_type_and_slug(store):
    bad = Evidence(
        id="E-0007-MET-SOMETHING-ELSE",
        run_id=RUN,
        type=EvidenceType.MET,
        slug="GINI-HOLDOUT",
        title="t",
        source="s",
        produced_by="p",
    )
    with pytest.raises(ValueError, match="does not match"):
        store.add(bad)


def test_evidence_is_immutable(store, m1_evidence, make_ev):
    store.add_many(m1_evidence)
    store.add(m1_evidence[0])  # identical: a no-op
    assert len(store.list_run(RUN)) == len(m1_evidence)
    changed = make_ev(EvidenceType.MET, "GINI-HOLDOUT", "Gini, holdout sample", value=0.61, display="0.610")
    with pytest.raises(DuplicateEvidenceError):
        store.add(changed)
    assert store.get("E-0007-MET-GINI-HOLDOUT").display == "0.488"


def test_add_many_is_all_or_nothing(store, make_ev):
    good = make_ev(EvidenceType.MET, "A", "a", value=1)
    store.add(make_ev(EvidenceType.MET, "B", "b", value=2))
    clash = make_ev(EvidenceType.MET, "B", "b", value=3)
    with pytest.raises(DuplicateEvidenceError):
        store.add_many([good, clash])
    with pytest.raises(EvidenceNotFoundError):
        store.get(good.id)


def test_list_by_run_and_type_and_reference_lookup(store, m1_evidence, make_ev):
    store.add_many(m1_evidence)
    store.add(make_ev(EvidenceType.MET, "GINI-HOLDOUT", "other run", run="0008", value=0.5))
    assert [e.ref for e in store.list_run(RUN, EvidenceType.PAR)] == ["PAR-B-L2"]
    assert len(store.list_run(RUN, "MET")) == 4
    assert store.run_ids() == ["0007", "0008"]
    refs = store.evidence_map(RUN)
    assert "CODE-m1_pd_scorecard.sas#L42-L57" in refs and refs["MET-KS-HOLDOUT"].display == "0.371"
    assert store.get_ref("0008", "MET-GINI-HOLDOUT").value == 0.5
    for missing in ("MET-GINI-DEV", "NOPE-X", "MET"):
        with pytest.raises(EvidenceNotFoundError):
            store.get_ref(RUN, missing)


def test_catalogue_lists_what_a_writer_may_cite(store, m1_evidence):
    store.add_many(m1_evidence)
    cat = store.catalogue(RUN, types=[EvidenceType.MET])
    assert {c["ref"] for c in cat} == {
        "MET-GINI-HOLDOUT",
        "MET-KS-HOLDOUT",
        "MET-APPROVAL-RATE",
        "MET-OVERLAY-FLIPS",
    }
    assert all(c["has_value"] for c in cat)
    doc = store.catalogue(RUN, types=["DOC"])
    assert doc == [
        {
            "ref": "DOC-M1-ADJ",
            "type": "DOC",
            "title": "Legacy document: 'No adjustments are applied'",
            "display": None,
            "unit": None,
            "has_value": False,
        }
    ]


def test_add_artifact_hashes_copies_and_verifies(store, tmp_path):
    plot = tmp_path / "outputs" / "roc holdout.png"
    plot.parent.mkdir()
    plot.write_bytes(b"\x89PNG fake image bytes")
    ev = store.add_artifact(
        RUN, EvidenceType.PLOT, "ROC-HOLDOUT", plot, title="ROC curve, holdout", produced_by="t"
    )
    assert ev.sha256 == hashlib.sha256(b"\x89PNG fake image bytes").hexdigest()
    assert ev.source == "outputs/roc holdout.png"  # relative to the repo root, so it works on a fresh clone
    assert store.verify_artifact(ev.id)

    copied = store.add_artifact(
        RUN, EvidenceType.PLOT, "ROC-HOLDOUT-COPY", plot, title="ROC copy", produced_by="t", copy=True
    )
    assert copied.source == "runs/0007/evidence/PLOT-ROC-HOLDOUT-COPY.png"
    assert (tmp_path / copied.source).read_bytes() == plot.read_bytes()

    plot.write_bytes(b"tampered")
    assert not store.verify_artifact(ev.id)
    assert store.verify_artifact(copied.id)
    with pytest.raises(FileNotFoundError):
        store.add_artifact(
            RUN, EvidenceType.PLOT, "MISSING", tmp_path / "nope.png", title="x", produced_by="t"
        )


def test_export_index_is_sorted_and_complete(store, m1_evidence):
    store.add_many(reversed(m1_evidence))
    path = store.export_index(RUN)
    assert path == store.runs_dir / RUN / "evidence" / "index.json"
    data = json.loads(path.read_text())
    assert data["run_id"] == RUN and data["count"] == len(m1_evidence)
    ids = [e["id"] for e in data["evidence"]]
    assert ids == sorted(ids)
    assert {"id", "title", "value", "display", "locator", "sha256", "created_at"} <= set(data["evidence"][0])


def test_store_writes_hashes_to_the_audit_log(tmp_path, m1_evidence):
    audit = AuditLog(tmp_path / "factory.db", runs_dir=tmp_path / "runs")
    store = EvidenceStore(tmp_path / "factory.db", runs_dir=tmp_path / "runs", root=tmp_path, audit=audit)
    store.add_many(m1_evidence)
    store.add_many(m1_evidence)  # re-adding identical items writes nothing new
    events = audit.records(RUN, action=Action.EVIDENCE_ADDED)
    assert len(events) == len(m1_evidence)
    first = events[0].event
    assert first.artefact_id == m1_evidence[0].id
    assert first.data["content_sha256"] == content_hash(m1_evidence[0])
    assert audit.verify_chain().ok


def test_content_hash_ignores_creation_time():
    kwargs = dict(title="t", value=(1, 2), source="s", produced_by="p")
    a = make_evidence(RUN, EvidenceType.MET, "X", **kwargs)
    b = make_evidence(RUN, EvidenceType.MET, "X", **kwargs).model_copy(
        update={"created_at": datetime(2020, 1, 1, tzinfo=UTC)}
    )
    assert content_hash(a) == content_hash(b)
    assert content_hash(a) != content_hash(
        make_evidence(RUN, EvidenceType.MET, "X", **{**kwargs, "value": [1, 3]})
    )


def test_default_paths_come_from_config(monkeypatch, tmp_path):

    from mrf import config

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "default.db")
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    s = EvidenceStore()
    assert s.db_path == tmp_path / "default.db" and (tmp_path / "default.db").exists()
