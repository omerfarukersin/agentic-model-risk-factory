"""Free-digit checker (BLUEPRINT C8; spec 03 control C01; spec 00 §6 as amended).

The rule: after rendering, every digit in LLM-written text must have come from a ``{{E:...}}`` placeholder.
We check the *pre-render* draft with the placeholder and citation spans masked, so values the renderer inserts
can never be flagged, and any other digit is a violation unless an allow-list rule covers it:

==================  ====================================================================================
rule                examples
==================  ====================================================================================
evidence_id         E-0007-MET-GINI-HOLDOUT
statement           SS1/23, SS1/23 3.6, PS6/23, CP6/22, SR 11-7, SI 2026/82
checklist_id        SS-1.3, SS-1.2c1, SS-AI.1
clause              3.5(a), 1.2(c)(iv), 3.5(b)(i)–(iv), Annex III 5(b)
reference           section 4.2, §6, §§3–5, Principle 4, para 20A, Sch. 3, Arts 22A–22D, fn 7, Intro 2.14,
                    Table 3, Part 3
legal               s.28(1)(b), s.19, 29 CFR 1607.4(D)
standard            IFRS 9, BCBS 239, ISO 42001
date                2019-03-14, 2004-07, 14 March 2019, Dec 2021, March 14, 2019, 31DEC2021, 14/03/2019,
                    02/2021
year                2019, 2016–2017, 1973–75, the 2020s (not when followed by a count noun or %)
tier                Tier 1, Tiers 2 and 3, Tier-1
identifier          L1–L4, G1–G5, M1, m1, F2, C01, PAY_0, BILL_AMT1, V13, LLM01 (digits glued to letters;
                    never after a currency code)
hyphen_id           D-012, DISC-01, F-M1-004, CR-PD-0001, M1-S4, DRIFT-01, COVID-19
version             v0.3.0, 3.0.0-py
list_marker         "1. " or "2) " at the start of a line; "## 4. Data" headings
==================  ====================================================================================

When in doubt the checker flags: a false positive costs one rewrite, a false negative puts an invented number
in a regulated report. Spelled-out numbers from "three" upwards ("twelve inputs", "fifty-four") are
*violations* like digits (D-039: agents were seen writing numbers in words to get past the digit rule);
"zero", "two" and "per cent" stay *warnings* for the human gate, and named terms such as the "four-fifths
rule" and the "three lines of defence" are allowed. With ``rags`` given, rating words must agree with the RAG rating of the
evidence cited in the same clause ("stable" needs Green evidence), as spec 03 C01 requires.

``FactCheckLog`` records every attempt per section and writes ``runs/<run_id>/factcheck.json``; its totals
feed the KPI "0 free-typed numbers reached the report, k attempts blocked" (D-021).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from mrf import config
from mrf.evidence.refs import (
    RefMatch,
    Violation,
    as_evidence_map,
    check_references,
    make_violation,
    scan_references,
)
from mrf.schemas import RAG, Evidence, EvidenceType, evidence_id

# --------------------------------------------------------------------------------------------
# Allow-list (C8)
# --------------------------------------------------------------------------------------------

_TYPES = "|".join(t.value for t in EvidenceType)
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b\.?"
)
_SAS_MONTH = r"(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_YEAR = r"(?:19|20)\d{2}"
_DASH = r"\s*(?:[–—-]|to)\s*"
#: Not followed by another digit, a percent sign, or a decimal/thousands continuation.
_END = r"(?![\d%]|[.,]\d)"
#: Not preceded by a digit, a decimal/thousands separator after a digit, or a currency symbol.
_START = r"(?<!\d)(?<!\d[.,])(?<![£$€])"
_COUNT_NOUNS = (
    r"(?:%|per\s*cent|percent|pp|bps?|accounts?|customers?|rows?|records?|loans?|cases?|applications?"
    r"|applicants?|decisions?|defaults?|observations?|points?|transactions?|models?|days?|hours?|minutes?"
    r"|seconds?|units?|people|items?|borrowers?|findings?|overrides?)\b"
)
_REF_WORDS = (
    r"(?:§§?|\b(?:[Ss]ections?|[Cc]lauses?|[Pp]rinciples?|[Pp]aragraphs?|[Pp]aras?\.?|Sch(?:edule)?\.?"
    r"|Arts?\.|Arts?|Articles?|[Ff]ootnotes?|fn|Intro|[Tt]ables?|[Ff]igures?|Fig\.|[Aa]ppendix|[Aa]nnex"
    r"|[Cc]hapters?|Parts?|[Ss]teps?|[Ss]lides?|[Pp]ages?|pp?\.)\s*)"
)
_REF_NUM = r"\d+[A-Z]?(?:\.\d+)*(?:\([a-z0-9]{1,4}\))*"

ALLOW_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("evidence_id", re.compile(rf"\bE-[A-Za-z0-9]+-(?:{_TYPES})-[A-Za-z0-9][A-Za-z0-9_.:#\-]*")),
    (
        "statement",
        re.compile(
            r"\b(?:SS|PS|CP|LIAF)\s?\d{1,2}/\d{2}\b(?:\s+(?:para(?:graph)?\s+)?\d+(?:\.\d+)*(?:\([a-z]{1,4}\))*"
            + _END
            + r")?"
        ),
    ),
    ("statement", re.compile(r"\bSR\s?\d{1,2}-\d{1,2}\b")),
    ("statement", re.compile(r"\bSI\s+\d{4}/\d+\b")),
    ("checklist_id", re.compile(r"\bSS-(?:AI\.)?\d+(?:\.\d+)*(?:[a-z]\d?)?\b")),
    ("clause", re.compile(r"(?<![\d.])[1-9]\d?(?:\.\d{1,2}){0,2}(?:\([a-z]{1,4}\))+")),
    ("reference", re.compile(_REF_WORDS + _REF_NUM + rf"(?:{_DASH}{_REF_NUM})*" + _END)),
    ("legal", re.compile(r"\bs\.\s?\d+[A-Z]?(?:\(\d+[A-Z]?\))*(?:\([a-z]{1,4}\))*" + _END)),
    ("legal", re.compile(r"\b\d{1,3}\s+(?:CFR|U\.S\.C\.)\s+\d+(?:\.\d+)*(?:\([A-Za-z0-9]{1,4}\))*")),
    ("standard", re.compile(r"\b(?:IFRS|IAS|BCBS|ISO(?:/IEC)?)\s?\d{1,5}(?:[-:]\d+)*\b")),
    (
        "date",
        re.compile(
            rf"{_START}{_YEAR}-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?"
            r"(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?" + _END
        ),
    ),
    ("date", re.compile(rf"\b{_DAY}(?:st|nd|rd|th)?\s+{_MONTH}(?:,?\s+{_YEAR})?{_END}")),
    ("date", re.compile(rf"\b{_MONTH}\s+{_DAY}(?:st|nd|rd|th)?(?:,\s*{_YEAR})?{_END}")),
    ("date", re.compile(rf"\b{_MONTH}\s+{_YEAR}{_END}")),
    ("date", re.compile(rf"\b{_DAY}{_SAS_MONTH}(?:{_YEAR}|\d{{2}})\b")),
    ("date", re.compile(rf"(?<![\d/.]){_DAY}/(?:0?[1-9]|1[0-2])/(?:{_YEAR}|\d{{2}})(?![\d/])")),
    ("date", re.compile(rf"(?<![\d/.])(?:0?[1-9]|1[0-2])/{_YEAR}(?![\d/])")),
    ("year", re.compile(rf"{_START}{_YEAR}{_DASH}(?:{_YEAR}|\d{{2}}){_END}(?!\s*{_COUNT_NOUNS})")),
    ("year", re.compile(rf"{_START}{_YEAR}s?{_END}(?!\s*{_COUNT_NOUNS})")),
    ("tier", re.compile(r"\bTiers?(?:\s+|-)[1-3](?:\s*(?:[–—-]|to|and|or|,)\s*[1-3])*\b" + _END)),
    (
        "identifier",
        re.compile(r"(?<![A-Za-z0-9_])(?!(?:USD|GBP|EUR|US)\d)[A-Za-z_][A-Za-z_]*\d+(?:[A-Za-z_]+\d*)*\b"),
    ),
    ("hyphen_id", re.compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+[A-Za-z0-9]*\b" + _END)),
    ("version", re.compile(r"\bv\d+(?:\.\d+){1,3}\b" + _END)),
    ("version", re.compile(r"(?<![\d.])\d+\.\d+\.\d+(?:-[A-Za-z][A-Za-z0-9.]*)?\b" + _END)),
    ("list_marker", re.compile(r"(?m)^[ \t]{0,3}\d{1,2}[.)](?=[ \t])")),
    ("list_marker", re.compile(r"(?m)^#{1,6}[ \t]+\d+(?:\.\d+)*\.?(?=[ \t])")),
)

_NUMBER_TOKEN = re.compile(r"\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?%?")
_MASK_CHAR = "\ue000"  # private-use character: not a word character, not a digit

_NUMBER_WORDS = re.compile(
    r"\b(?:zero|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen"
    r"|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
    r"|hundred|thousand|million|billion|percent|per\s+cent)\b",
    re.IGNORECASE,
)

# --------------------------------------------------------------------------------------------
# Rating words (C01): "stable" needs Green evidence
# --------------------------------------------------------------------------------------------

_POSITIVE = re.compile(
    r"\b(?:stable|strong|robust|well[- ]calibrated|adequate|acceptable|satisfactory|excellent|sound|reliable)\b",
    re.IGNORECASE,
)
_NEGATIVE = re.compile(
    r"\b(?:unstable|weak|poor(?:ly calibrated)?|deteriorat\w*|inadequate|unacceptable|unreliable|unsound"
    r"|breach(?:es|ed)?|fail(?:s|ed)?|concerning)\b",
    re.IGNORECASE,
)
_NEGATION = re.compile(
    r"\b(?:not|no|never|neither|nor|hardly|insufficiently|without|isn't|aren't|wasn't)\b|n't\b", re.I
)
_CLAUSE_SPLIT = re.compile(
    r"(?<=[.!?;])\s+|\s*;\s*|,?\s+\b(?:but|while|whereas|although|though|however)\b\s*", re.IGNORECASE
)


class AllowedSpan(BaseModel):
    rule: str
    text: str
    start: int
    end: int


class FactCheckResult(BaseModel):
    text: str
    violations: list[Violation] = Field(default_factory=list)
    warnings: list[Violation] = Field(default_factory=list)
    placeholders: int = 0
    citations: int = 0
    allowed_numbers: list[AllowedSpan] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations

    @property
    def free_digits(self) -> list[Violation]:
        """Typed numbers: digits, and number words from "three" upwards (D-039)."""
        return [v for v in self.violations if v.kind in ("free_digit", "number_word")]

    def summary(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "violations": len(self.violations),
            "free_digits": len(self.free_digits),
            "reference_errors": sum(v.kind in _REF_KINDS for v in self.violations),
            "rating_words": sum(v.kind == "rating_word" for v in self.violations),
            "uncited_claims": sum(v.kind == "uncited_claim" for v in self.violations),
            "warnings": len(self.warnings),
            "numbers_from_placeholders": self.placeholders,
            "citations": self.citations,
            "allowlisted": len(self.allowed_numbers),
        }

    def feedback(self, max_items: int = 25) -> str:
        """A compact error list to send back to the writer agent (spec 00 §6 step 3)."""
        if self.ok:
            return "No problems found."
        lines = [
            f"The draft has {len(self.violations)} problem(s). Never type a number: insert values only with "
            "{{E:<TYPE>-<SLUG>}} placeholders from the evidence list, and cite claims with [E:<TYPE>-<SLUG>].",
        ]
        for i, v in enumerate(self.violations[:max_items], start=1):
            lines.append(f'{i}. {v.location()}: "{v.text}" ({_context(self.text, v)}): {v.message}')
        if len(self.violations) > max_items:
            lines.append(f"... and {len(self.violations) - max_items} more.")
        return "\n".join(lines)


_REF_KINDS = {"unknown_ref", "malformed_ref", "not_allowed_ref", "no_value"}


def _context(text: str, v: Violation, width: int = 30) -> str:
    start, end = max(0, v.start - width), min(len(text), v.end + width)
    snippet = " ".join(text[start:end].split())
    return ("…" if start > 0 else "") + snippet + ("…" if end < len(text) else "")


def _mask(text: str, matches: Iterable[RefMatch]) -> str:
    chars = list(text)
    for m in matches:
        chars[m.start : m.end] = _MASK_CHAR * (m.end - m.start)
    return "".join(chars)


def check_text(
    text: str,
    *,
    evidence: Mapping[str, Evidence] | Iterable[Evidence] | None = None,
    allowed: Iterable[str] | None = None,
    rags: Mapping[str, RAG | str] | None = None,
    extra_allow: Iterable[re.Pattern[str] | str] = (),
    require_citations: bool = False,
) -> FactCheckResult:
    """Check one LLM-written draft before rendering.

    - free digits (C8): every digit outside a placeholder/citation and outside the allow-list;
    - references: malformed or unknown-type references always; unknown evidence and placeholders without an
      insertable value when ``evidence`` is given; references outside ``allowed`` glob patterns;
    - rating words versus RAG when ``rags`` ({short ref: RAG}) is given;
    - uncited sentences when ``require_citations`` is set (mandatory sections, spec 00 §6);
    - warnings: spelled-out numbers.
    """
    matches = scan_references(text)
    ev_map = as_evidence_map(evidence) if evidence is not None else None
    violations = check_references(text, matches, ev_map, allowed)

    masked = _mask(text, matches)
    covered = bytearray(len(text))
    for m in matches:
        covered[m.start : m.end] = b"\x01" * (m.end - m.start)

    rules = list(ALLOW_RULES) + [
        ("caller", p if isinstance(p, re.Pattern) else re.compile(p)) for p in extra_allow
    ]
    allowed_spans: list[AllowedSpan] = []
    for name, pattern in rules:
        for m in pattern.finditer(masked):
            s, e = m.span()
            if e > s and any(c.isdigit() for c in masked[s:e]):
                covered[s:e] = b"\x01" * (e - s)
                allowed_spans.append(AllowedSpan(rule=name, text=text[s:e], start=s, end=e))

    for m in _NUMBER_TOKEN.finditer(masked):
        s, e = m.span()
        if any(masked[i].isdigit() and not covered[i] for i in range(s, e)):
            violations.append(
                make_violation(
                    text,
                    "free_digit",
                    s,
                    e,
                    "typed number; replace it with the placeholder of the evidence that holds this value, "
                    "or rewrite without the number",
                )
            )

    if rags:
        violations.extend(_rating_violations(text, matches, rags))
    if require_citations:
        violations.extend(uncited_sentences(text))

    number_words = _number_word_warnings(text, masked)
    warnings = [w for w in number_words if _soft_number_word(w.text)]
    violations.extend(w for w in number_words if not _soft_number_word(w.text))
    violations.sort(key=lambda v: (v.start, v.end, v.kind))
    return FactCheckResult(
        text=text,
        violations=violations,
        warnings=warnings,
        placeholders=sum(m.kind == "placeholder" for m in matches),
        citations=sum(m.kind == "citation" for m in matches),
        allowed_numbers=_dedupe(allowed_spans),
    )


def _dedupe(spans: list[AllowedSpan]) -> list[AllowedSpan]:
    """Drop spans contained in a wider one (several rules can match the same text)."""
    out: list[AllowedSpan] = []
    for sp in sorted(spans, key=lambda a: (a.start, -a.end)):
        if out and sp.start >= out[-1].start and sp.end <= out[-1].end:
            continue
        out.append(sp)
    return out


#: number words that stay warnings: ordinary prose needs them, and "per cent" usually follows a placeholder
_SOFT_NUMBER_WORDS = {"zero", "two", "percent", "percent."}
#: named terms that contain a number word but state no measured value
_NUMBER_WORD_TERMS = re.compile(r"(?i)\bfour-fifths\b|\bthree lines of defen[cs]e\b")


def _soft_number_word(word: str) -> bool:
    return re.sub(r"\s+", "", word.lower()) in _SOFT_NUMBER_WORDS


def _number_word_warnings(text: str, masked: str) -> list[Violation]:
    out = []
    terms = [m.span() for m in _NUMBER_WORD_TERMS.finditer(masked)]
    for m in _NUMBER_WORDS.finditer(masked):
        if any(a <= m.start() < b for a, b in terms):
            continue
        word = re.sub(r"\s+", "", m.group(0).lower())
        if word == "percent" and masked[: m.start()].rstrip().endswith(_MASK_CHAR):
            continue  # "{{E:MET-APPROVAL-RATE}} per cent" is fine
        out.append(
            make_violation(
                text,
                "number_word",
                m.start(),
                m.end(),
                "spelled-out number: replace it with the placeholder of the evidence that holds this value "
                "(DOC-NUM-*, CODE-*, MET-*), or rewrite the sentence without the number",
            )
        )
    return out


_SENTENCE_BREAK = re.compile(r"(?<=[.!?])[\"')\]]*\s+|\n\s*\n|\n(?=\s*(?:[-*+]\s|\d{1,2}[.)]\s|#{1,6}\s|\|))")
_ABBREVIATION_END = re.compile(
    r"(?:\b(?:[Ee]\.g|[Ii]\.e|etc|vs|cf|approx|incl|s|Sch|[Pp]aras?|Arts?|Fig|pp?)|\b[A-Z])\.$"
)
_SKIP_SENTENCE = re.compile(r"^\s*(?:#{1,6}\s|\|)|OWNER INPUT REQUIRED", re.IGNORECASE)
_MIN_CLAIM_WORDS = 4


def _sentence_spans(masked: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    for m in _SENTENCE_BREAK.finditer(masked):
        if "\n" not in m.group(0) and _ABBREVIATION_END.search(masked[start : m.start()]):
            continue  # "e.g. the" or "Sch. 3" does not end a sentence
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(masked)))
    return [(s, e) for s, e in spans if masked[s:e].strip()]


def uncited_sentences(text: str) -> list[Violation]:
    """Spec 00 §6 unsupported-claim detector: sentences with no placeholder or citation.

    Headings, table rows, fragments under four words and ``OWNER INPUT REQUIRED`` lines are skipped; a
    citation standing alone after a full stop counts for the sentence before it. These are flags for the
    reviewer; ``check_text(..., require_citations=True)`` turns them into violations (G2: no uncited claim).
    """
    matches = [m for m in scan_references(text) if m.kind != "malformed"]
    masked = _mask(text, matches)
    spans = _sentence_spans(masked)
    cited = [any(s <= m.start < e for m in matches) for s, e in spans]
    for i, (s, e) in enumerate(spans):
        if i > 0 and cited[i] and not re.search(r"[A-Za-z]{2,}", masked[s:e]):
            cited[i - 1] = True
    out = []
    for i, (s, e) in enumerate(spans):
        sentence = text[s:e]
        if cited[i] or len(re.findall(r"[A-Za-z]{2,}", masked[s:e])) < _MIN_CLAIM_WORDS:
            continue
        if _SKIP_SENTENCE.search(sentence):
            continue
        lead = len(sentence) - len(sentence.lstrip())
        out.append(
            make_violation(
                text,
                "uncited_claim",
                s + lead,
                e,
                "sentence cites no evidence; add [E:<TYPE>-<SLUG>] or write OWNER INPUT REQUIRED: <question>",
            )
        )
    return out


def _to_rag(value: RAG | str) -> RAG | None:
    if isinstance(value, RAG):
        return value
    key = str(value).strip().lower()
    return {
        "green": RAG.GREEN,
        "g": RAG.GREEN,
        "amber": RAG.AMBER,
        "a": RAG.AMBER,
        "red": RAG.RED,
        "r": RAG.RED,
    }.get(key)


def _rating_violations(text: str, matches: list[RefMatch], rags: Mapping[str, RAG | str]) -> list[Violation]:
    known = {ref: rag for ref, v in rags.items() if (rag := _to_rag(v)) is not None}
    masked = _mask(text, matches)
    out: list[Violation] = []
    bounds = [0]
    for m in _CLAUSE_SPLIT.finditer(masked):
        bounds += [m.start(), m.end()]
    bounds.append(len(text))
    for cs, ce in zip(bounds[0::2], bounds[1::2], strict=False):
        cited = [(m.ref, known[m.ref]) for m in matches if cs <= m.start < ce and m.ref in known]
        if not cited:
            continue
        for pattern, positive in ((_POSITIVE, True), (_NEGATIVE, False)):
            for w in pattern.finditer(masked, cs, ce):
                preceding = masked[max(cs, w.start() - 30) : w.start()]
                negated = bool(_NEGATION.search(" ".join(preceding.split()[-3:])))
                says_good = positive != negated
                if says_good:
                    bad = [(r, g) for r, g in cited if g in (RAG.AMBER, RAG.RED)]
                    if bad:
                        ref, rag = bad[0]
                        out.append(
                            make_violation(
                                text,
                                "rating_word",
                                w.start(),
                                w.end(),
                                f"'{w.group(0)}' contradicts {ref}, rated {rag.value}; "
                                "positive wording needs Green evidence",
                                ref=ref,
                            )
                        )
                elif all(g == RAG.GREEN for _, g in cited):
                    out.append(
                        make_violation(
                            text,
                            "rating_word",
                            w.start(),
                            w.end(),
                            f"'{w.group(0)}' contradicts {cited[0][0]}, rated Green",
                            ref=cited[0][0],
                        )
                    )
    return out


# --------------------------------------------------------------------------------------------
# Attempt log (KPI: attempts blocked; free numbers that reached the report)
# --------------------------------------------------------------------------------------------


class FactCheckEntry(BaseModel):
    stage: str = ""  # document | report; each stage owns its entries in the shared log (I-16)
    section: str
    attempt: int
    ok: bool
    free_digits: int
    reference_errors: int
    rating_words: int
    warnings: int
    numbers_from_placeholders: int
    violations: list[Violation] = Field(default_factory=list)


class FactCheckLog:
    """Every fact-check attempt for one run, per section. The last attempt of a section is what was used."""

    def __init__(self, run_id: str, entries: Iterable[FactCheckEntry] = (), stage: str = ""):
        self.run_id = run_id
        self.stage = stage
        self.entries: list[FactCheckEntry] = list(entries)

    def record(self, result: FactCheckResult, *, section: str, attempt: int | None = None) -> FactCheckEntry:
        if attempt is None:
            attempt = 1 + sum(e.section == section for e in self.entries)
        s = result.summary()
        entry = FactCheckEntry(
            stage=self.stage,
            section=section,
            attempt=attempt,
            ok=result.ok,
            free_digits=s["free_digits"],
            reference_errors=s["reference_errors"],
            rating_words=s["rating_words"],
            warnings=s["warnings"],
            numbers_from_placeholders=s["numbers_from_placeholders"],
            violations=result.violations,
        )
        self.entries.append(entry)
        return entry

    def final_entries(self) -> dict[str, FactCheckEntry]:
        final: dict[str, FactCheckEntry] = {}
        for e in self.entries:
            key = f"{e.stage}:{e.section}" if e.stage else e.section
            if key not in final or e.attempt >= final[key].attempt:
                final[key] = e
        return final

    def totals(self) -> dict[str, int]:
        blocked = [e for e in self.entries if not e.ok]
        final = self.final_entries().values()
        return {
            "drafts_checked": len(self.entries),
            "drafts_blocked": len(blocked),
            "free_numbers_blocked": sum(e.free_digits for e in blocked),
            "reference_errors_blocked": sum(e.reference_errors for e in blocked),
            "rating_words_blocked": sum(e.rating_words for e in blocked),
            "sections": len(self.final_entries()),
            "sections_blocked_final": sum(not e.ok for e in final),
            "free_numbers_in_final": sum(e.free_digits for e in final),
            "numbers_from_placeholders": sum(e.numbers_from_placeholders for e in final),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "totals": self.totals(),
            "entries": [e.model_dump(mode="json") for e in self.entries],
        }

    def write(self, runs_dir: Path | str | None = None) -> Path:
        """Write ``runs/<run_id>/factcheck.json``. A stage's log replaces only that stage's earlier entries, so the
        Document and Report checks both survive (I-16); the totals cover every stage."""
        out = Path(runs_dir if runs_dir is not None else config.runs_dir()) / self.run_id / "factcheck.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        entries = self.entries
        if self.stage and out.exists():
            entries = [e for e in FactCheckLog.load(out).entries if e.stage != self.stage] + self.entries
        merged = FactCheckLog(self.run_id, entries)
        out.write_text(json.dumps(merged.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        return out

    @classmethod
    def load(cls, path: Path | str) -> FactCheckLog:
        data = json.loads(Path(path).read_text())
        return cls(data["run_id"], [FactCheckEntry.model_validate(e) for e in data.get("entries", [])])

    def to_evidence(self, slug: str = "SUMMARY", produced_by: str = "mrf.evidence.factcheck") -> Evidence:
        """An ``FC`` evidence item ([E:FC-SUMMARY]) holding the totals, for the report and the audit log."""
        totals = self.totals()
        return Evidence(
            id=evidence_id(self.run_id, EvidenceType.FC, slug),
            run_id=self.run_id,
            type=EvidenceType.FC,
            slug=slug,
            title="Numeric fact-check: free-typed numbers blocked before the report",
            value=totals,
            display=None,
            source="runs/<run_id>/factcheck.json".replace("<run_id>", self.run_id),
            locator="factcheck.json#totals",
            produced_by=produced_by,
        )
