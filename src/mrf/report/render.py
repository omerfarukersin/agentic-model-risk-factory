"""Render validation reports and model documentation to Markdown and self-contained HTML.

Tables are built here from code-computed data (deterministic formatting). Narrative text arrives already
rendered by the evidence renderer (placeholders replaced, footnotes collected), so no LLM-typed number can
reach a report.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import markdown as md_lib
from jinja2 import Environment, FileSystemLoader

TEMPLATE_DIR = Path(__file__).parent / "templates"
_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)), trim_blocks=False, lstrip_blocks=False, autoescape=False
)

RAG_CLASS = {"Green": "rag-green", "Amber": "rag-amber", "Red": "rag-red", "N/A": "rag-na"}


def text_cell(value: Any) -> str:
    """Untrusted plain text (LLM drafts, reviewer comments, legacy fields) for Markdown and HTML output:
    HTML-escaped and safe inside a table cell."""
    return (
        html.escape("" if value is None else str(value), quote=False).replace("|", "\\|").replace("\n", " ")
    )


_env.filters["t"] = text_cell
_env.filters["cell"] = lambda v: ("" if v is None else str(v)).replace("|", "\\|").replace("\n", " ")
_RUN_PREFIX = re.compile(r"^E-.+?-(?=(?:CODE|DOC|DATA|MET|PLOT|PAR|TEST|APPROVAL|FC)-)")


def short_id(eid: str | None) -> str:
    """'E-R0001-m1-MET-DISC-01-GINI-HOLDOUT' -> 'MET-DISC-01-GINI-HOLDOUT' (the run ID is implicit, C7)."""
    return _RUN_PREFIX.sub("", eid or "")


#: a drift item's or finding's evidence IDs as short refs, so every row shows what it rests on (jury N-J7)
_env.filters["refs"] = lambda ids: ", ".join(f"`{short_id(e)}`" for e in (ids or []) if e) or "—"


def fmt_num(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if value != value:  # NaN
            return "—"
        if abs(value) >= 1000:
            return f"{value:,.0f}"
        if abs(value) < 1e-3 and value != 0:
            return f"{value:.2e}"
        return f"{value:.{digits}f}"
    return str(value)


def rag_badge(rag: str | None) -> str:
    rag = rag or "N/A"
    return f'<span class="rag {RAG_CLASS.get(rag, "rag-na")}">{rag}</span>'


PASS_BADGE = '<span class="rag rag-green">PASS</span>'
FAIL_BADGE = '<span class="rag rag-red">FAIL</span>'
#: our own badges, the only HTML a table cell may carry (exact strings, I-02)
OWN_BADGES = frozenset({rag_badge(r) for r in RAG_CLASS} | {PASS_BADGE, FAIL_BADGE})


def md_table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    def cell(v: Any) -> str:
        text = str(v)
        if text not in OWN_BADGES:  # our own badges are the only HTML allowed (exact)
            text = html.escape(text, quote=False)  # cells can carry legacy (untrusted) text: no raw HTML
        return text.replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines) if len(lines) > 2 else "_No results._"


def metrics_table(metrics: list[dict[str, Any]], prefixes: Sequence[str]) -> str:
    rows = []
    for m in metrics:
        if not any(str(m.get("metric_id", "")).startswith(p) for p in prefixes):
            continue
        ci = (
            f"[{fmt_num(m.get('ci_low'))}, {fmt_num(m.get('ci_high'))}]"
            if m.get("ci_low") is not None
            else "—"
        )
        scope = " · ".join(str(x) for x in (m.get("split"), m.get("group")) if x)
        rows.append(
            [
                m.get("metric_id"),
                m.get("name"),
                scope or "—",
                fmt_num(m.get("value")),
                ci,
                rag_badge(m.get("rag")),
                f"`{short_id(m.get('evidence_id'))}`" if m.get("evidence_id") else "—",
            ]
        )
    return md_table(["Test", "Metric", "Split / group", "Value", "95% CI", "RAG", "Evidence"], rows)


def parity_table(results: list[dict[str, Any]]) -> str:
    rows = [
        [
            r.get("label") or f"Run {r.get('run')}",
            r.get("level"),
            r.get("metric"),
            fmt_num(r.get("n_compared")),
            fmt_num(r.get("n_mismatch")),
            fmt_num(r.get("max_abs_diff")),
            fmt_num(r.get("tolerance_abs")),
            PASS_BADGE if r.get("passed") else FAIL_BADGE,
        ]
        for r in results
    ]
    return md_table(
        ["Run", "Level", "Comparison", "Rows", "Mismatches", "Max abs diff", "Tolerance", "Result"], rows
    )


def edge_case_table(cases: list[dict[str, Any]]) -> str:
    """S2 edge cases, one row per transformation: cases run, cases matching, and what did not match (and why)."""
    by: dict[str, list[dict[str, Any]]] = {}
    for c in cases:
        by.setdefault(c["transformation"], []).append(c)
    rows = []
    for name, cs in by.items():
        bad = [c["case"] for c in cs if c.get("verified", True) and not c.get("match")]
        unverified = [c["case"] for c in cs if not c.get("verified", True)]
        n = len(cs) - len(unverified)
        rows.append(
            [
                f"`{name}`",
                n,
                sum(1 for c in cs if c.get("match")),
                "; ".join(bad) or "—",
                "; ".join(unverified) or "—",
            ]
        )
    return md_table(["Transformation", "Cases", "Match", "Not matching", "Not verified against SAS"], rows)


def coverage_table(rows: list[dict[str, Any]]) -> str:
    return md_table(
        ["ID", "Clause", "Requirement", "Coverage", "Note", "Evidence"],
        [
            [
                r.get("id"),
                r.get("clause"),
                r.get("requirement"),
                r.get("label"),
                r.get("note") or "",  # why an item is Partial or a Gap (spec 01 §4, review A1-06)
                ", ".join(f"`{short_id(e)}`" for e in (r.get("evidence_ids", []) or [])[:6])
                + (" …" if len(r.get("evidence_ids", []) or []) > 6 else ""),
            ]
            for r in rows
        ],
    )


def evidence_table(evidence: list[dict[str, Any]]) -> str:
    return md_table(
        ["Evidence ID", "Type", "Title", "Value", "Source"],
        [
            [
                f"`{short_id(e.get('id'))}`",
                e.get("type"),
                e.get("title"),
                e.get("display")
                if e.get("display") is not None
                else fmt_num(e.get("value"))
                if not isinstance(e.get("value"), dict | list)
                else "…",
                e.get("locator") or e.get("source"),
            ]
            for e in evidence
        ],
    )


def evidence_items_table(items: list[dict[str, Any]]) -> str:
    """A plain Item / Value / Evidence table for evidence such as the data profile."""
    return md_table(
        ["Item", "Value", "Evidence"],
        [
            [e.get("title"), e.get("display") or fmt_num(e.get("value")), f"`{short_id(e.get('id'))}`"]
            for e in items
        ],
    )


def render_markdown(template: str, context: dict[str, Any]) -> str:
    return _env.get_template(template).render(**context)


CSS = """
:root{--ink:#18212d;--muted:#5a6472;--rule:#d5dae1;--accent:#0b6b63;--soft:#eef5f4}
body{font:15px/1.55 -apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color:var(--ink);max-width:1080px;margin:32px auto;padding:0 20px}
h1{font-size:26px;border-bottom:2px solid var(--accent);padding-bottom:6px}h2{font-size:19px;margin-top:30px;color:var(--accent)}
table{border-collapse:collapse;width:100%;margin:10px 0;font-size:13.5px}th,td{border-bottom:1px solid var(--rule);padding:6px 8px;text-align:left;vertical-align:top}
th{background:var(--soft)}blockquote{border-left:3px solid var(--accent);margin:12px 0;padding:4px 14px;color:var(--muted);background:var(--soft)}
code{font-size:12px;color:var(--muted)}.rag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}
.rag-green{background:#dff3e4;color:#1d6b33}.rag-amber{background:#fff1d6;color:#8a5a00}.rag-red{background:#fde0e0;color:#a32121}.rag-na{background:#eceff3;color:#5a6472}
.footnote{font-size:12.5px;color:var(--muted)}
"""


_DANGEROUS_BLOCK = re.compile(
    r"(?is)<(script|style|iframe|object|embed|form|textarea|select|svg|math)\b.*?</\1\s*>"
)
_DANGEROUS_TAG = re.compile(
    r"(?is)</?(script|style|iframe|object|embed|form|base|meta|link|textarea|select|input|button|svg|math)\b[^>]*>"
)
_EVENT_ATTR = re.compile(r"""(?i)[\s/]+on[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""")
_URL_ATTR = re.compile(r"""(?i)\b(href|src|action|xlink:href|formaction)\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""")
_SAFE_URL = re.compile(r"(?i)^(#[\w:.-]*|https?://\S+|mailto:\S+|[\w./-]+)$")
#: Content-Security-Policy for every report: no scripts at all, even if one slipped past the sanitiser
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"


def sanitize_html(body: str) -> str:
    """Defence in depth for HTML built from LLM text and legacy (untrusted) documents: no scripts, frames,
    forms, SVG, event handlers or non-allow-listed URLs survive. Our own markup (tables, badges, footnotes)
    is plain HTML. The CSP meta tag in to_html() blocks scripts even if this misses one."""
    body = _DANGEROUS_BLOCK.sub("", body)
    body = _DANGEROUS_TAG.sub("", body)
    body = _EVENT_ATTR.sub("", body)

    def url(m: re.Match[str]) -> str:  # allow-list: anchors, http(s), mailto and plain relative paths
        value = html.unescape(m.group(2).strip("\"'")).strip()
        return f'{m.group(1)}="{html.escape(value)}"' if _SAFE_URL.match(value) else f'{m.group(1)}="#"'

    return _URL_ATTR.sub(url, body)


def to_html(markdown_text: str, title: str) -> str:
    body = sanitize_html(
        md_lib.markdown(markdown_text, extensions=["tables", "footnotes", "attr_list", "md_in_html"])
    )
    title = html.escape(title)
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
        f"<meta name=viewport content='width=device-width,initial-scale=1'><style>{CSS}</style></head>"
        f"<body>{body}</body></html>"
    )
