"""Evidence references inside generated text (BLUEPRINT C7), shared by the renderer and the fact-checker.

Two strict forms exist, both run-implicit:

- ``{{E:<TYPE>-<SLUG>}}`` is a *placeholder*: the renderer replaces it with the evidence value plus a footnote.
- ``[E:<TYPE>-<SLUG>]`` is a *citation* for a non-numeric claim: it becomes a footnote only.

Anything that looks like a reference but does not match the strict grammar (``{{ev:M1.val.gini}}``,
``{{E:MET-GINI}``, ``{E:MET-GINI}``, ``(E:MET-GINI)``, ``[E: met gini]``) is reported as *malformed*, so an
unfilled placeholder can never reach a report (BLUEPRINT §9.4 rule 1).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from decimal import Decimal
from fnmatch import fnmatchcase
from typing import Any, Literal

from pydantic import BaseModel

from mrf.schemas import CITATION_RE, PLACEHOLDER_RE, Evidence, EvidenceType, short_ref

EVIDENCE_TYPES: frozenset[str] = frozenset(t.value for t in EvidenceType)

RefKind = Literal["placeholder", "citation", "malformed"]

#: Loose patterns: anything reference-like that the strict grammar did not claim is malformed.
_LOOSE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\{\{[^{}\n]{0,200}\}\}"),  # any double-brace token, e.g. {{ev:M1.val.gini}}
    re.compile(r"\{\{[^{}\n]{0,200}\}?"),  # an unclosed or half-closed double brace
    re.compile(r"(?<!\{)\{\s*E\s*:[^{}\n]{0,200}\}(?!\})"),  # single braces {E:...}
    re.compile(r"\[\s*E\s*:[^\]\n]{0,200}\]"),  # a citation that breaks the grammar
    re.compile(r"[(<]\s*E\s*:\s*[A-Za-z]+-[^)>\s]{0,200}[)>]"),  # (E:MET-GINI) or <E:MET-GINI>
)


class EvidenceValueError(ValueError):
    """An evidence item cannot be inserted as a value (no ``display`` and no formattable ``value``)."""


class RefMatch(BaseModel):
    """One evidence reference found in a text, with its character span (``text[start:end] == raw``)."""

    kind: RefKind
    raw: str
    start: int
    end: int
    type: str | None = None
    slug: str | None = None

    @property
    def ref(self) -> str | None:
        """The run-implicit reference '<TYPE>-<SLUG>', or None for a malformed match."""
        if self.type is None or self.slug is None:
            return None
        return f"{self.type}-{self.slug}"


class Violation(BaseModel):
    """A problem in generated text, located precisely so the writer can be asked to fix it."""

    kind: Literal[
        "free_digit",
        "unknown_ref",
        "malformed_ref",
        "not_allowed_ref",
        "no_value",
        "rating_word",
        "number_word",
        "uncited_claim",
    ]
    text: str
    start: int
    end: int
    line: int
    col: int
    message: str
    ref: str | None = None

    def location(self) -> str:
        return f"line {self.line}, col {self.col}"


class EvidenceReferenceError(ValueError):
    """Raised when a text contains references the renderer cannot resolve. ``problems`` lists every one."""

    def __init__(self, problems: list[Violation]):
        self.problems = problems
        lines = [f"{len(problems)} evidence reference problem(s):"]
        lines += [f"  - {p.location()}: {p.text!r}: {p.message}" for p in problems]
        super().__init__("\n".join(lines))


class UnknownEvidenceError(EvidenceReferenceError):
    """At least one placeholder or citation names evidence that does not exist for this run."""


def line_col(text: str, pos: int) -> tuple[int, int]:
    """1-based line and column of a character offset."""
    line = text.count("\n", 0, pos) + 1
    col = pos - (text.rfind("\n", 0, pos) + 1) + 1
    return line, col


def make_violation(
    text: str, kind: str, start: int, end: int, message: str, ref: str | None = None
) -> Violation:
    line, col = line_col(text, start)
    return Violation(
        kind=kind,  # type: ignore[arg-type]
        text=text[start:end],
        start=start,
        end=end,
        line=line,
        col=col,
        message=message,
        ref=ref,
    )


def parse_ref(ref: str) -> tuple[EvidenceType, str]:
    """Split a run-implicit reference: 'MET-GINI-HOLDOUT' -> (EvidenceType.MET, 'GINI-HOLDOUT')."""
    etype, sep, slug = ref.partition("-")
    if not sep or not slug or etype not in EVIDENCE_TYPES:
        raise ValueError(f"not an evidence reference: {ref!r} (expected '<TYPE>-<SLUG>')")
    return EvidenceType(etype), slug


def scan_references(text: str) -> list[RefMatch]:
    """Every placeholder, citation and malformed reference in ``text``, sorted by position, non-overlapping."""
    found: list[RefMatch] = []
    taken: list[tuple[int, int]] = []

    def free(start: int, end: int) -> bool:
        return all(end <= s or start >= e for s, e in taken)

    for kind, pattern in (("placeholder", PLACEHOLDER_RE), ("citation", CITATION_RE)):
        for m in pattern.finditer(text):
            if free(m.start(), m.end()):
                found.append(
                    RefMatch(
                        kind=kind,  # type: ignore[arg-type]
                        raw=m.group(0),
                        start=m.start(),
                        end=m.end(),
                        type=m.group(1),
                        slug=m.group(2),
                    )
                )
                taken.append((m.start(), m.end()))
    for pattern in _LOOSE_PATTERNS:
        for m in pattern.finditer(text):
            if m.end() > m.start() and free(m.start(), m.end()):
                found.append(RefMatch(kind="malformed", raw=m.group(0), start=m.start(), end=m.end()))
                taken.append((m.start(), m.end()))
    return sorted(found, key=lambda r: r.start)


def as_evidence_map(evidence: Mapping[str, Evidence] | Iterable[Evidence]) -> dict[str, Evidence]:
    """Normalise to {short ref: Evidence}. All items must belong to one run (C02: no cross-run citations)."""
    items = list(evidence.values()) if isinstance(evidence, Mapping) else list(evidence)
    runs = {ev.run_id for ev in items}
    if len(runs) > 1:
        raise ValueError(f"evidence from more than one run: {sorted(runs)}; a document cites one run only")
    mapping: dict[str, Evidence] = {}
    for ev in items:
        ref = short_ref(ev.type, ev.slug)
        if ref in mapping and mapping[ref] != ev:
            raise ValueError(f"two different evidence items share the reference {ref!r}")
        mapping[ref] = ev
    return mapping


def check_references(
    text: str,
    matches: Iterable[RefMatch],
    evidence: Mapping[str, Evidence] | None,
    allowed: Iterable[str] | None = None,
) -> list[Violation]:
    """Validate references: grammar, evidence type, existence, section allow-list and insertable values.

    ``evidence=None`` skips the existence and value checks (grammar and type are always checked).
    ``allowed`` holds glob patterns on short refs (e.g. ``MET-*-HOLDOUT``) that a section may cite.
    """
    patterns = list(allowed) if allowed is not None else None
    problems: list[Violation] = []
    for m in matches:
        if m.kind == "malformed":
            problems.append(
                make_violation(
                    text,
                    "malformed_ref",
                    m.start,
                    m.end,
                    "malformed evidence reference; write {{E:<TYPE>-<SLUG>}} for a value "
                    "or [E:<TYPE>-<SLUG>] for a citation, with TYPE one of "
                    + ", ".join(sorted(EVIDENCE_TYPES)),
                )
            )
            continue
        ref = m.ref or ""
        if m.type not in EVIDENCE_TYPES:
            problems.append(
                make_violation(
                    text, "unknown_ref", m.start, m.end, f"unknown evidence type {m.type!r}", ref=ref
                )
            )
            continue
        if patterns is not None and not any(fnmatchcase(ref, p) for p in patterns):
            problems.append(
                make_violation(
                    text,
                    "not_allowed_ref",
                    m.start,
                    m.end,
                    f"{ref} may not be cited in this section (allowed: {', '.join(patterns) or 'none'})",
                    ref=ref,
                )
            )
            continue
        if evidence is None:
            continue
        ev = evidence.get(ref)
        if ev is None:
            problems.append(
                make_violation(text, "unknown_ref", m.start, m.end, f"no evidence {ref} in this run", ref=ref)
            )
            continue
        if m.kind == "placeholder":
            try:
                display_text(ev)
            except EvidenceValueError as exc:
                problems.append(make_violation(text, "no_value", m.start, m.end, str(exc), ref=ref))
    return problems


def raise_for_problems(problems: list[Violation]) -> None:
    if not problems:
        return
    if any(p.kind == "unknown_ref" for p in problems):
        raise UnknownEvidenceError(problems)
    raise EvidenceReferenceError(problems)


# --------------------------------------------------------------------------------------------
# Deterministic value formatting
# --------------------------------------------------------------------------------------------


def format_value(value: Any, unit: str | None = None) -> str:
    """Format a scalar evidence value deterministically.

    - integers: thousands separators (30,000), except ``unit="year"`` (2019);
    - floats: |x| >= 1000 -> 1 dp with separators; >= 100 -> 1 dp; >= 1 -> 2 dp; >= 0.001 -> 3 dp;
      smaller -> 3 significant figures in scientific notation (3.20e-10); integral floats print as integers;
      NaN or infinity -> "n/a"; with ``unit="%"``: 1 dp (65.5%), or 2 dp below 1% (0.17%);
    - booleans: "yes" / "no"; strings: unchanged;
    - ``unit``: "%" is appended directly (the value is already in percent), any other unit after a space.

    Composite values (lists, dicts) need an explicit ``display`` string on the evidence item.
    """
    if value is None:
        raise EvidenceValueError("the evidence has no value")
    if not isinstance(value, (str, bytes)) and hasattr(value, "item") and callable(value.item):
        value = value.item()  # numpy scalar -> Python scalar
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, bool):
        text = "yes" if value else "no"
    elif isinstance(value, int):
        text = str(value) if unit == "year" else f"{value:,}"
    elif isinstance(value, float) and unit == "%" and math.isfinite(value) and not value.is_integer():
        text = f"{value:.1f}" if abs(value) >= 1 else f"{value:.2f}"  # 65.5%, 0.17%
    elif isinstance(value, float):
        text = _format_float(value)
    elif isinstance(value, str):
        text = value
    else:
        raise EvidenceValueError(
            f"cannot format a {type(value).__name__} value; give the evidence an explicit display string"
        )
    if unit and unit != "year":
        text = f"{text}%" if unit == "%" else f"{text} {unit}"
    return text


def _format_float(x: float) -> str:
    if math.isnan(x) or math.isinf(x):
        return "n/a"
    if x == 0:
        return "0"
    if x.is_integer() and abs(x) < 1e15:
        return f"{int(x):,}"
    a = abs(x)
    if a >= 1000:
        return f"{x:,.1f}"
    if a >= 100:
        return f"{x:.1f}"
    if a >= 1:
        return f"{x:.2f}"
    if a >= 0.001:
        return f"{x:.3f}"
    return f"{x:.2e}"


def display_text(ev: Evidence) -> str:
    """The exact text a placeholder inserts: ``display`` if set, else ``format_value(value, unit)``."""
    if ev.display is not None:
        if not ev.display.strip():
            raise EvidenceValueError(f"evidence {ev.id} has an empty display string")
        return ev.display
    if ev.value is None:
        raise EvidenceValueError(
            f"evidence {ev.id} has no value to insert; cite it as [E:{ev.ref}] instead of a placeholder"
        )
    try:
        return format_value(ev.value, ev.unit)
    except EvidenceValueError as exc:
        raise EvidenceValueError(f"evidence {ev.id}: {exc}") from exc
