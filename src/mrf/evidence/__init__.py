"""The evidence layer: numbers come from code, words come from the LLM (BLUEPRINT C6–C8).

- ``store``: SQLite evidence store, artifact hashing, ``runs/<run_id>/evidence/index.json`` export.
- ``render``: ``{{E:<TYPE>-<SLUG>}}`` -> value + footnote; ``[E:<TYPE>-<SLUG>]`` -> footnote (Markdown, HTML).
- ``factcheck``: the free-digit checker with its allow-list, writer feedback and the attempt log (KPI).
- ``coverage``: the static 45-item SS1/23 mapping, labels and coverage % with its denominator.
"""

from mrf.evidence.coverage import CoverageOverride, CoverageReport, compute_coverage, load_mapping
from mrf.evidence.factcheck import FactCheckLog, FactCheckResult, check_text
from mrf.evidence.refs import (
    EvidenceReferenceError,
    EvidenceValueError,
    UnknownEvidenceError,
    Violation,
    display_text,
    format_value,
)
from mrf.evidence.render import EvidenceRenderer, RenderedDocument, find_unrendered, render_text
from mrf.evidence.store import EvidenceStore, content_hash, make_evidence

__all__ = [
    "CoverageOverride",
    "CoverageReport",
    "EvidenceReferenceError",
    "EvidenceRenderer",
    "EvidenceStore",
    "EvidenceValueError",
    "FactCheckLog",
    "FactCheckResult",
    "RenderedDocument",
    "UnknownEvidenceError",
    "Violation",
    "check_text",
    "compute_coverage",
    "content_hash",
    "display_text",
    "find_unrendered",
    "format_value",
    "load_mapping",
    "make_evidence",
    "render_text",
]
