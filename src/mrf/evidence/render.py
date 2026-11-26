"""Render LLM-written text that uses evidence placeholders (BLUEPRINT C7; spec 03 §0.2).

- ``{{E:<TYPE>-<SLUG>}}`` becomes the evidence ``display`` string (or a deterministic formatting of
  ``value``) followed by a numbered footnote.
- ``[E:<TYPE>-<SLUG>]`` becomes a footnote only.
- An unknown, malformed or (per section) disallowed reference raises ``EvidenceReferenceError`` listing every
  problem with its position. Nothing is rendered half-way.

Footnotes are numbered once per evidence item, in order of first appearance, across every segment rendered by
the same ``EvidenceRenderer``; use one renderer per document so numbering never collides. Markdown uses
``[^n]`` footnotes (Python-Markdown and pandoc both understand them). HTML uses clickable anchors whose tooltip
and footnote show the evidence title, locator and full ID. LLM text is converted with raw HTML and links
disabled, so a draft cannot inject markup into the Streamlit page.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

import markdown
from pydantic import BaseModel

from mrf.evidence.refs import (
    RefMatch,
    as_evidence_map,
    check_references,
    display_text,
    raise_for_problems,
    scan_references,
)
from mrf.schemas import Evidence, EvidenceType

if TYPE_CHECKING:  # pragma: no cover
    from mrf.evidence.store import EvidenceStore


class Footnote(BaseModel):
    number: int
    ref: str
    evidence_id: str
    title: str
    locator: str | None = None
    source: str


class InsertedValue(BaseModel):
    """A value inserted for a placeholder: ``source_start``/``source_end`` locate the placeholder in the draft."""

    ref: str
    text: str
    source_start: int
    source_end: int
    footnote: int


class RenderedSegment(BaseModel):
    source: str
    markdown: str
    html: str
    refs: list[str]
    inserted: list[InsertedValue]
    footnotes: list[int]


class RenderedDocument(BaseModel):
    markdown: str
    html: str
    footnotes: list[Footnote]
    segments: list[RenderedSegment]


_UNSAFE_INLINE = (
    "html",
    "link",
    "image_link",
    "reference",
    "image_reference",
    "short_reference",
    "short_image_ref",
    "autolink",
    "automail",
)


def _safe_markdown_to_html(text: str) -> str:
    """Markdown -> HTML with raw HTML and links disabled (raw tags come out escaped)."""
    md = markdown.Markdown(extensions=["tables", "sane_lists"], output_format="html")
    md.preprocessors.deregister("html_block")
    for name in _UNSAFE_INLINE:
        if name in md.inlinePatterns:
            md.inlinePatterns.deregister(name)
    return md.convert(text)


_MD_SPECIAL = re.compile(r"([\\`*_\[\]|])")


def _md_escape(text: str) -> str:
    """Escape characters that would change Markdown meaning inside an inserted value or title."""
    return _MD_SPECIAL.sub(r"\\\1", text).replace("<", "&lt;").replace(">", "&gt;")


def _md_code(text: str) -> str:
    return f"`` {text} ``" if "`" in text else f"`{text}`"


def footnote_title(title: str) -> str:
    """A metric title ends with " · <group>"; when the name before it already holds the group (FAIR-04's
    "AGE_BAND=<25"), the footnote drops the repeat (I-96). The evidence title itself, which prompts show, stays."""
    head, sep, group = title.rpartition(" · ")
    whole = re.search(rf"(?:^|[\s(:]){re.escape(group)}(?:$|[\s),.])", head) if sep and group else None
    return head if whole else title


class EvidenceRenderer:
    """Renders the segments of one document against the evidence of one run."""

    def __init__(self, evidence: Mapping[str, Evidence] | Iterable[Evidence], *, anchor_prefix: str = "ev"):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", anchor_prefix):
            raise ValueError(f"anchor_prefix must be a simple HTML id prefix, not {anchor_prefix!r}")
        self._evidence = as_evidence_map(evidence)
        self.anchor_prefix = anchor_prefix
        self._footnotes: dict[str, Footnote] = {}
        self._uses: dict[int, int] = {}

    @classmethod
    def from_store(cls, store: EvidenceStore, run_id: str, *, anchor_prefix: str = "ev") -> EvidenceRenderer:
        return cls(store.list_run(run_id), anchor_prefix=anchor_prefix)

    @property
    def evidence(self) -> dict[str, Evidence]:
        return dict(self._evidence)

    @property
    def footnotes(self) -> list[Footnote]:
        return sorted(self._footnotes.values(), key=lambda f: f.number)

    # ---------------------------------------------------------------- rendering

    def render(
        self, text: str, *, allowed: Iterable[str] | None = None, block: bool = True
    ) -> RenderedSegment:
        """Render one segment. Raises before changing any state if a reference is invalid.

        ``allowed``: glob patterns on short refs this section may cite (e.g. ``["MET-*-HOLDOUT", "DOC-*"]``).
        ``block=False`` returns inline HTML (no wrapping ``<p>``), e.g. for a table cell.
        """
        matches = scan_references(text)
        raise_for_problems(check_references(text, matches, self._evidence, allowed))

        token_base = self._token_base(text)
        md_parts: list[str] = []
        tok_parts: list[str] = []
        tokens: dict[str, str] = {}
        refs: list[str] = []
        inserted: list[InsertedValue] = []
        cited: list[int] = []
        pos = 0
        for i, m in enumerate(matches):
            md_parts.append(text[pos : m.start])
            tok_parts.append(text[pos : m.start])
            ref = m.ref or ""
            ev = self._evidence[ref]
            fn = self._footnote_for(ref, ev)
            use = self._next_use(fn.number)
            refs.append(ref)
            if fn.number not in cited:
                cited.append(fn.number)
            token = f"{token_base}{i:05d}Z"
            marker_html = self._marker_html(fn, use)
            if m.kind == "placeholder":
                value = display_text(ev)
                inserted.append(
                    InsertedValue(
                        ref=ref, text=value, source_start=m.start, source_end=m.end, footnote=fn.number
                    )
                )
                md_parts.append(f"{_md_escape(value)}[^{fn.number}]")
                tokens[token] = (
                    f'<span class="{self.anchor_prefix}-value" data-evidence-id="{html.escape(ev.id)}">'
                    f"{html.escape(value)}</span>{marker_html}"
                )
            else:
                md_parts.append(f"[^{fn.number}]")
                tokens[token] = marker_html
            tok_parts.append(token)
            pos = m.end
        md_parts.append(text[pos:])
        tok_parts.append(text[pos:])

        body_html = _safe_markdown_to_html("".join(tok_parts))
        for token, fragment in tokens.items():
            body_html = body_html.replace(token, fragment)
        if not block:
            body_html = _strip_paragraph(body_html)
        return RenderedSegment(
            source=text,
            markdown="".join(md_parts),
            html=body_html,
            refs=refs,
            inserted=inserted,
            footnotes=cited,
        )

    def footnotes_markdown(self, numbers: Iterable[int] | None = None) -> str:
        """Footnote definitions (``[^n]: ...``), one per line, for all or the given footnote numbers."""
        wanted = set(numbers) if numbers is not None else None
        lines = []
        for fn in self.footnotes:
            if wanted is not None and fn.number not in wanted:
                continue
            where = f"Locator: {_md_code(fn.locator)}" if fn.locator else f"Source: {_md_code(fn.source)}"
            lines.append(
                f"[^{fn.number}]: {_md_escape(fn.title)}. {where}. Evidence: {_md_code(fn.evidence_id)}."
            )
        return "\n".join(lines)

    def footnotes_html(self, numbers: Iterable[int] | None = None) -> str:
        """An ordered list of evidence footnotes with back-links; empty string when there are none."""
        wanted = set(numbers) if numbers is not None else None
        p = self.anchor_prefix
        items = []
        for fn in self.footnotes:
            if wanted is not None and fn.number not in wanted:
                continue
            where = (
                f'Locator: <code class="{p}-locator">{html.escape(fn.locator)}</code>'
                if fn.locator
                else f'Source: <code class="{p}-source">{html.escape(fn.source)}</code>'
            )
            items.append(
                f'<li id="{p}-fn-{fn.number}" value="{fn.number}" data-evidence-id="{html.escape(fn.evidence_id)}">'
                f'<span class="{p}-title">{html.escape(fn.title)}</span>. {where}. '
                f'Evidence: <code class="{p}-id">{html.escape(fn.evidence_id)}</code> '
                f'<a class="{p}-backref" href="#{p}-ref-{fn.number}-1" title="Back to the text">&#8617;</a></li>'
            )
        if not items:
            return ""
        return (
            f'<section class="{p}-footnotes" aria-label="Evidence">\n<ol>\n'
            + "\n".join(items)
            + "\n</ol>\n</section>"
        )

    def document(self, segments: Iterable[str], *, allowed: Iterable[str] | None = None) -> RenderedDocument:
        """Render several segments (paragraphs) into one document with a single footnote list."""
        rendered = [self.render(s, allowed=allowed) for s in segments]
        body_md = "\n\n".join(r.markdown for r in rendered)
        notes_md = self.footnotes_markdown()
        body_html = "\n".join(r.html for r in rendered)
        notes_html = self.footnotes_html()
        return RenderedDocument(
            markdown=body_md + (f"\n\n{notes_md}\n" if notes_md else "\n"),
            html=body_html + (f"\n{notes_html}" if notes_html else ""),
            footnotes=self.footnotes,
            segments=rendered,
        )

    # ---------------------------------------------------------------- internals

    def _footnote_for(self, ref: str, ev: Evidence) -> Footnote:
        fn = self._footnotes.get(ref)
        if fn is None:
            fn = Footnote(
                number=len(self._footnotes) + 1,
                ref=ref,
                evidence_id=ev.id,
                title=footnote_title(ev.title) if ev.type == EvidenceType.MET else ev.title,
                locator=ev.locator,
                source=ev.source,
            )
            self._footnotes[ref] = fn
        return fn

    def _next_use(self, number: int) -> int:
        self._uses[number] = self._uses.get(number, 0) + 1
        return self._uses[number]

    def _marker_html(self, fn: Footnote, use: int) -> str:
        p = self.anchor_prefix
        where = fn.locator or fn.source
        tip = html.escape(f"{fn.title} | {where} | {fn.evidence_id}")
        return (
            f'<sup class="{p}-ref"><a href="#{p}-fn-{fn.number}" id="{p}-ref-{fn.number}-{use}" '
            f'title="{tip}" data-evidence-id="{html.escape(fn.evidence_id)}">{fn.number}</a></sup>'
        )

    @staticmethod
    def _token_base(text: str) -> str:
        base = "PLXEV"
        while base in text:
            base += "Q"
        return base


def _strip_paragraph(fragment: str) -> str:
    m = re.fullmatch(r"\s*<p>(.*)</p>\s*", fragment, flags=re.DOTALL)
    return m.group(1) if m and "<p>" not in m.group(1) else fragment


def render_text(
    text: str,
    evidence: Mapping[str, Evidence] | Iterable[Evidence],
    *,
    allowed: Iterable[str] | None = None,
    anchor_prefix: str = "ev",
) -> RenderedDocument:
    """Render one self-contained text: body plus its footnotes, as Markdown and HTML."""
    return EvidenceRenderer(evidence, anchor_prefix=anchor_prefix).document([text], allowed=allowed)


def find_unrendered(text: str) -> list[RefMatch]:
    """Placeholders, citations or malformed references left in final output (must be empty, §9.4 rule 1)."""
    return scan_references(text)
