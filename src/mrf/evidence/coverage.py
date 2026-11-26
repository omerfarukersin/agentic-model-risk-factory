"""SS1/23 coverage matrix (BLUEPRINT C6; spec 01 §1 and §4).

The static 45-item mapping lives in ``config/coverage_ss123.yaml``: 16 documentation items (the completeness
score), about 10 validation items, and the rest "Out of factory scope" with a stated reason. Labels are
computed deterministically from the evidence linked to each item:

1. ``out_of_scope`` in the mapping -> **Out of factory scope** (only the versioned YAML can change this);
2. listed in ``not_applicable`` with a reason -> **N/A**;
3. no linked evidence of a satisfying type -> **Gap**;
4. a ``requires_all`` type missing, or an open OWNER INPUT for the item -> **Partial**;
5. otherwise **Evidenced**, lowered to the item's ``cap`` (Partial) where the MVP artefact is incomplete.

A reviewer may override a label with a note: downgrades and N/A (with a reason) are always allowed, while
Partial or Evidenced need satisfying evidence and never exceed the cap.

Coverage % = Evidenced ÷ (all − N/A − Out of factory scope). The denominator is always returned and always
printed. Coverage and RAG are separate: a Red test can be fully evidenced. The wording is "supports SS1/23
evidence"; this module never claims compliance.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from enum import StrEnum
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from mrf.config import CONFIG_DIR
from mrf.schemas import CoverageLabel, Evidence, EvidenceType

MAPPING_PATH = CONFIG_DIR / "coverage_ss123.yaml"
N_ITEMS = 45

#: Spec 01 §3: the 16 documentation items of the completeness score (before/after KPI, D-021).
DOCUMENTATION_ITEMS: tuple[str, ...] = (
    "SS-1.2c1",
    "SS-1.2c2",
    "SS-1.2c4",
    "SS-1.3a",
    "SS-2.4",
    "SS-3.1",
    "SS-3.1c",
    "SS-3.2a",
    "SS-3.2b",
    "SS-3.2d",
    "SS-3.3a",
    "SS-3.4",
    "SS-3.5a",
    "SS-3.5b",
    "SS-3.6",
    "SS-5.1",
)


class Assessable(StrEnum):
    DOCUMENTATION = "documentation"
    VALIDATION = "validation"
    OUT_OF_SCOPE = "out_of_scope"


class CoverageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    clause: str
    requirement: str
    artefact: str | None = None
    stage: str | None = None
    mode: str | None = None
    assessable: Assessable
    evidence_types: list[EvidenceType] = Field(min_length=1)
    requires_all: list[EvidenceType] = Field(default_factory=list)
    cap: CoverageLabel | None = None
    cap_reason: str | None = None
    patterns: list[str] = Field(default_factory=list)
    doc_sections: list[str] = Field(default_factory=list)
    report_section: str | None = None
    reason: str | None = None

    @field_validator("cap")
    @classmethod
    def _cap_is_partial(cls, v: CoverageLabel | None) -> CoverageLabel | None:
        if v not in (None, CoverageLabel.PARTIAL):
            raise ValueError("cap may only be 'Partial'")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> CoverageItem:
        if self.assessable == Assessable.OUT_OF_SCOPE and not (self.reason or "").strip():
            raise ValueError(f"{self.id}: an out-of-scope item needs a reason (the supporting artefact)")
        if not set(self.requires_all) <= set(self.evidence_types):
            raise ValueError(f"{self.id}: requires_all must be a subset of evidence_types")
        if self.cap is not None and not (self.cap_reason or "").strip():
            raise ValueError(f"{self.id}: a cap needs a cap_reason")
        return self


class CoverageMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    source: str
    wording: str
    items: list[CoverageItem]

    @model_validator(mode="after")
    def _check_items(self) -> CoverageMapping:
        ids = [i.id for i in self.items]
        if len(ids) != len(set(ids)):
            dupes = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(f"duplicate checklist IDs: {dupes}")
        if len(ids) != N_ITEMS:
            raise ValueError(f"the SS1/23 mapping must have {N_ITEMS} items (C6), found {len(ids)}")
        docs = tuple(i.id for i in self.items if i.assessable == Assessable.DOCUMENTATION)
        if set(docs) != set(DOCUMENTATION_ITEMS):
            raise ValueError(f"documentation items must be the 16 of spec 01 §3, found {sorted(docs)}")
        texts = [self.wording] + [
            f"{i.requirement} {i.reason or ''} {i.cap_reason or ''}" for i in self.items
        ]
        if any("complian" in t.lower() for t in texts):
            raise ValueError("coverage text must never use 'compliant' (C6, C17 wording guard)")
        return self

    def item(self, item_id: str) -> CoverageItem:
        for it in self.items:
            if it.id == item_id:
                return it
        raise KeyError(item_id)

    @property
    def ids(self) -> list[str]:
        return [i.id for i in self.items]


@lru_cache(maxsize=4)
def _load_cached(path: str, mtime: float) -> CoverageMapping:  # mtime is only a cache key: edits reload
    with open(path) as fh:
        return CoverageMapping.model_validate(yaml.safe_load(fh))


def load_mapping(path: Path | str | None = None) -> CoverageMapping:
    """Load and validate the static mapping (45 items, the 16 documentation items, reasons for exclusions)."""
    p = Path(path) if path is not None else MAPPING_PATH
    return _load_cached(str(p), p.stat().st_mtime)


class CoverageOverride(BaseModel):
    """A reviewer's label decision for one item, always with a note (shown in the matrix)."""

    label: CoverageLabel
    note: str = Field(min_length=1)


class CoverageRow(BaseModel):
    id: str
    clause: str
    requirement: str
    assessable: Assessable
    label: CoverageLabel
    evidence_ids: list[str] = Field(default_factory=list)
    refs: list[str] = Field(default_factory=list)
    invalid_links: list[str] = Field(default_factory=list)
    report_section: str | None = None
    doc_sections: list[str] = Field(default_factory=list)
    note: str = ""


class CoverageSummary(BaseModel):
    """Counts for a set of items. ``denominator`` excludes N/A and Out of factory scope."""

    total: int
    counts: dict[str, int]
    numerator: int
    denominator: int
    percent: float | None

    @property
    def display(self) -> str:
        pct = "n/a" if self.percent is None else f"{self.percent:.0%}"
        na = self.counts.get(CoverageLabel.NOT_APPLICABLE.value, 0)
        oos = self.counts.get(CoverageLabel.OUT_OF_SCOPE.value, 0)
        return (
            f"{self.numerator} of {self.denominator} assessed items Evidenced ({pct}); "
            f"denominator {self.denominator} = {self.total} items − {na} N/A − {oos} Out of factory scope"
        )


def summarise(labels: Iterable[CoverageLabel]) -> CoverageSummary:
    """The C6 formula: Evidenced ÷ (all − N/A − Out of factory scope), with the denominator."""
    labels = [CoverageLabel(lb) for lb in labels]
    counts = {lb.value: sum(x == lb for x in labels) for lb in CoverageLabel}
    numerator = counts[CoverageLabel.EVIDENCED.value]
    denominator = (
        len(labels) - counts[CoverageLabel.NOT_APPLICABLE.value] - counts[CoverageLabel.OUT_OF_SCOPE.value]
    )
    return CoverageSummary(
        total=len(labels),
        counts=counts,
        numerator=numerator,
        denominator=denominator,
        percent=(numerator / denominator) if denominator else None,
    )


class CoverageReport(BaseModel):
    run_id: str | None = None
    wording: str
    rows: list[CoverageRow]
    overall: CoverageSummary
    documentation: CoverageSummary
    validation: CoverageSummary

    @property
    def numerator(self) -> int:
        return self.overall.numerator

    @property
    def denominator(self) -> int:
        return self.overall.denominator

    @property
    def percent(self) -> float | None:
        return self.overall.percent

    @property
    def display(self) -> str:
        return self.overall.display

    def row(self, item_id: str) -> CoverageRow:
        for r in self.rows:
            if r.id == item_id:
                return r
        raise KeyError(item_id)

    def to_json(self, path: Path | str) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        data = self.model_dump(mode="json")
        data["display"] = self.display
        out.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        return out

    def to_csv(self, path: Path | str) -> Path:
        """``runs/<run_id>/coverage.csv`` (spec 00 §10)."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "id",
                    "clause",
                    "requirement",
                    "assessable",
                    "coverage",
                    "evidence_ids",
                    "report_section",
                    "note",
                ]
            )
            for r in self.rows:
                writer.writerow(
                    [
                        r.id,
                        r.clause,
                        r.requirement,
                        r.assessable.value,
                        r.label.value,
                        "; ".join(r.evidence_ids),
                        r.report_section or "",
                        r.note,
                    ]
                )
        return out

    def to_markdown(self, *, include_out_of_scope: bool = True) -> str:
        """The coverage appendix: the denominator line first, then one row per item."""

        def cell(text: str) -> str:
            return text.replace("|", "\\|").replace("\n", " ")

        lines = [
            f"Coverage {self.wording}: {self.display}.",
            "",
            f"Documentation items: {self.documentation.display}. Validation items: {self.validation.display}.",
            "",
            "| ID | Clause | Requirement | Coverage | Evidence | Report § | Note |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in self.rows:
            if not include_out_of_scope and r.label == CoverageLabel.OUT_OF_SCOPE:
                continue
            ev = ", ".join(f"`{e}`" for e in r.evidence_ids) or "—"
            lines.append(
                f"| {r.id} | {cell(r.clause)} | {cell(r.requirement)} | {r.label.value} | {ev} | "
                f"{r.report_section or '—'} | {cell(r.note) or '—'} |"
            )
        return "\n".join(lines) + "\n"


#: inventory fields whose placeholder leaves documentation items open (I-35; review A1-04: purpose maps to the
#: inventory clause only, and the list fields from I-59 count when an item is a placeholder)
OWNER_INPUT_FIELDS: dict[str, tuple[str, ...]] = {
    "purpose": ("SS-1.2c1",),
    "intended_use": ("SS-1.2c1",),
    "model_type": ("SS-3.1",),
    "owner": ("SS-2.4",),
    "downstream_uses": ("SS-1.2c1",),
    "dependencies": ("SS-1.2c1",),
    "limitations": ("SS-1.2c2",),
}
#: items that rest on the sign-offs; with scripted sign-offs (placeholder names) they are Partial (review A1-05)
SIGN_OFF_ITEMS = ("SS-1.2c4", "SS-2.2", "SS-2.4", "SS-4.1")
#: metrics whose code-raised owner question leaves an item open (FAIR-07: a protected attribute used as an input)
OWNER_INPUT_METRICS: dict[str, tuple[str, ...]] = {"FAIR-07": ("SS-3.2b",)}


def _placeholder(value: Any) -> bool:
    if isinstance(value, list):  # a list field is open when one of its items is a placeholder (I-59)
        return any(isinstance(v, str) and v.strip().upper().startswith("OWNER INPUT REQUIRED") for v in value)
    if value is None:
        return True
    return isinstance(value, str) and (
        not value.strip() or value.strip().upper().startswith("OWNER INPUT REQUIRED")
    )


def open_owner_items(
    inventory: Mapping[str, Any] | None, metrics: Iterable[Mapping[str, Any]] = ()
) -> set[str]:
    """Checklist items with an open OWNER INPUT question, from deterministic sources only (I-35).

    A placeholder inventory field (missing, or starting with "OWNER INPUT REQUIRED") and a metric result that code
    marked for the owner (FAIR-07) count. Questions an agent wrote do not: an LLM must never move a KPI.
    """
    items: set[str] = set()
    for field, ids in OWNER_INPUT_FIELDS.items():
        value = (inventory or {}).get(field)
        if field in ("downstream_uses", "dependencies", "limitations"):
            value = value or []  # an empty list means nothing was drafted, not an open question
        if _placeholder(value):
            items.update(ids)
    for m in metrics:
        details = m.get("details") or {}
        if m.get("metric_id") in OWNER_INPUT_METRICS and (
            details.get("owner_input_required") or details.get("owner_input")
        ):
            items.update(OWNER_INPUT_METRICS[str(m["metric_id"])])
    return items


#: Drift categories that hold checklist items at Partial while the drift is open (I-94, D-057; review R-03,
#: D-058). Expert-judgement adjustments (SS-3.4) and PMA governance (SS-5.1) cannot be Evidenced while an
#: adjustment or the override rules are undocumented, whatever the metrics show. A cut-off is part of the decision
#: rule, not an expert-judgement adjustment: its drift stays with the documentation items and its High finding.
DRIFT_CAPS: dict[str, tuple[str, ...]] = {"adjustment": ("SS-3.4", "SS-5.1"), "override": ("SS-3.4",)}


def drift_caps(
    drift: Iterable[Mapping[str, Any]], findings: Iterable[Mapping[str, Any]] = ()
) -> dict[str, str]:
    """Item ID -> reason, for each open drift item whose category caps an item. A drift item stays open unless
    the independent validator rejected the finding raised from it, matched on its drift ID (review R-04): a
    rejected duplicate with the same evidence never lifts the cap of a confirmed item."""
    rejected = {
        f.get("drift_id")
        for f in findings
        if f.get("source") == "drift" and f.get("status") == "rejected" and f.get("drift_id")
    }
    open_by_item: dict[str, list[str]] = {}
    for d in drift:
        if d.get("id") in rejected:
            continue
        for item in DRIFT_CAPS.get(str(d.get("category")), ()):
            open_by_item.setdefault(item, []).append(f"{d.get('id')} ({d.get('category')})")
    return {
        item: f"open documentation drift, {', '.join(ids)}: the document and the code disagree until the owner "
        "resolves it"
        for item, ids in open_by_item.items()
    }


def compute_coverage(
    evidence: Mapping[str, Evidence] | Iterable[Evidence],
    links: Mapping[str, Iterable[str]] | None = None,
    *,
    owner_input_open: Iterable[str] = (),
    not_applicable: Mapping[str, str] | None = None,
    overrides: Mapping[str, CoverageOverride] | None = None,
    auto_link: bool = True,
    mapping: CoverageMapping | None = None,
    run_id: str | None = None,
    caps: Mapping[str, str] | None = None,
) -> CoverageReport:
    """Label all 45 items for one run and compute coverage % with its denominator.

    ``evidence``: the run's evidence (e.g. ``store.list_run(run_id)``).
    ``links``: item ID -> evidence refs (``MET-GINI-HOLDOUT``) or full IDs, from the pipeline (documentation
    citations per section, validator clause tags, report sections). ``auto_link`` adds evidence whose ref
    matches the item's YAML ``patterns``.
    ``owner_input_open``: item IDs with an open OWNER INPUT REQUIRED question.
    ``not_applicable``: item ID -> reason. ``overrides``: item ID -> reviewer label and note.
    ``caps``: item ID -> reason; an Evidenced item is capped at Partial (e.g. scripted sign-offs, review A1-05).
    """
    mapping = mapping or load_mapping()
    items = list(evidence.values()) if isinstance(evidence, Mapping) else list(evidence)
    runs = {ev.run_id for ev in items}
    if len(runs) > 1:
        raise ValueError(f"coverage is per run, got evidence from {sorted(runs)}")
    run_id = run_id or (next(iter(runs)) if runs else None)
    by_ref = {ev.ref: ev for ev in items}
    by_id = {ev.id: ev for ev in items}
    links = {k: list(v) for k, v in (links or {}).items()}
    not_applicable = dict(not_applicable or {})
    overrides = dict(overrides or {})
    open_items = set(owner_input_open)
    unknown_items = (set(links) | set(not_applicable) | set(overrides) | open_items) - set(mapping.ids)
    if unknown_items:
        raise KeyError(f"unknown checklist IDs: {sorted(unknown_items)}")

    rows: list[CoverageRow] = []
    for it in mapping.items:
        row = _label_item(it, by_ref, by_id, links, open_items, not_applicable, overrides, auto_link)
        if row.label == CoverageLabel.EVIDENCED and it.id in (caps or {}):
            note = "; ".join(x for x in ((caps or {})[it.id], row.note) if x)
            row = row.model_copy(update={"label": CoverageLabel.PARTIAL, "note": note})
        rows.append(row)

    def subset(kind: Assessable) -> CoverageSummary:
        return summarise(r.label for r in rows if r.assessable == kind)

    return CoverageReport(
        run_id=run_id,
        wording=mapping.wording,
        rows=rows,
        overall=summarise(r.label for r in rows),
        documentation=subset(Assessable.DOCUMENTATION),
        validation=subset(Assessable.VALIDATION),
    )


def _label_item(
    it: CoverageItem,
    by_ref: dict[str, Evidence],
    by_id: dict[str, Evidence],
    links: dict[str, list[str]],
    open_items: set[str],
    not_applicable: dict[str, str],
    overrides: dict[str, CoverageOverride],
    auto_link: bool,
) -> CoverageRow:
    base: dict[str, Any] = {
        "id": it.id,
        "clause": it.clause,
        "requirement": it.requirement,
        "assessable": it.assessable,
        "report_section": it.report_section,
        "doc_sections": it.doc_sections,
    }
    if it.assessable == Assessable.OUT_OF_SCOPE:
        if it.id in not_applicable or it.id in overrides:
            raise ValueError(
                f"{it.id} is out of factory scope in the static mapping; change the versioned YAML"
            )
        return CoverageRow(**base, label=CoverageLabel.OUT_OF_SCOPE, note=it.reason or "")
    if it.id in not_applicable:
        reason = not_applicable[it.id].strip()
        if not reason:
            raise ValueError(f"{it.id}: N/A needs a written reason")
        return CoverageRow(**base, label=CoverageLabel.NOT_APPLICABLE, note=f"N/A: {reason}")

    linked: dict[str, Evidence] = {}
    invalid: list[str] = []
    for ref_or_id in links.get(it.id, []):
        ev = by_ref.get(ref_or_id) or by_id.get(ref_or_id)
        if ev is None:
            invalid.append(ref_or_id)
        else:
            linked[ev.id] = ev
    if auto_link:
        for ref, ev in by_ref.items():
            if any(fnmatchcase(ref, p) for p in it.patterns):
                linked[ev.id] = ev
    allowed_types = set(it.evidence_types)
    satisfying = [ev for ev in linked.values() if ev.type in allowed_types]
    other = [ev for ev in linked.values() if ev.type not in allowed_types]
    types_present = {ev.type for ev in satisfying}
    notes: list[str] = []
    if invalid:
        notes.append(f"links not found in this run: {', '.join(invalid)}")

    if not satisfying:
        label = CoverageLabel.GAP
        notes.insert(0, "no evidence of type " + " or ".join(t.value for t in it.evidence_types))
        if other:
            notes.append("linked evidence of other types: " + ", ".join(sorted(ev.ref for ev in other)))
    else:
        label = CoverageLabel.EVIDENCED
        missing = [t.value for t in it.requires_all if t not in types_present]
        if missing:
            label = CoverageLabel.PARTIAL
            notes.insert(0, "missing required evidence: " + ", ".join(missing))
        if it.id in open_items:
            label = CoverageLabel.PARTIAL
            notes.insert(0, "open OWNER INPUT")
        if label == CoverageLabel.EVIDENCED and it.cap == CoverageLabel.PARTIAL:
            label = CoverageLabel.PARTIAL
            notes.insert(0, it.cap_reason or "capped at Partial")

    if it.id in overrides:
        ov = overrides[it.id]
        if ov.label == CoverageLabel.OUT_OF_SCOPE:
            raise ValueError(f"{it.id}: 'Out of factory scope' comes only from the versioned mapping")
        if ov.label in (CoverageLabel.EVIDENCED, CoverageLabel.PARTIAL) and not satisfying:
            raise ValueError(f"{it.id}: cannot label {ov.label.value} without evidence of a satisfying type")
        if ov.label == CoverageLabel.EVIDENCED and it.cap == CoverageLabel.PARTIAL:
            raise ValueError(f"{it.id}: capped at Partial ({it.cap_reason})")
        label = ov.label
        notes.insert(0, f"reviewer: {ov.note.strip()}")

    ordered = sorted(satisfying, key=lambda e: e.id) + sorted(other, key=lambda e: e.id)
    return CoverageRow(
        **base,
        label=label,
        evidence_ids=[ev.id for ev in ordered],
        refs=[ev.ref for ev in ordered],
        invalid_links=invalid,
        note="; ".join(notes),
    )


def documentation_completeness(report: CoverageReport) -> CoverageSummary:
    """The 16-item completeness score for the generated documentation (spec 01 §3)."""
    return report.documentation
