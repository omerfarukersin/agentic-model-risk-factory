"""Streamlit pieces shared by the app's pages (I-108): the three voices, badges, safe text, the progress bar, the page
header and the outcome card. Layout only: the data comes from mrf.ui and the run files. Text that comes from agents,
legacy files or stages goes through `safe_md`, so it cannot draw an image, a badge or an icon of its own.
"""

from __future__ import annotations

import re
from typing import Any

import streamlit as st

from mrf.graph.runner import Step, current
from mrf.ingest import load_manifest
from mrf.stages import build_pipeline
from mrf.ui import coverage_sentence, gate_progress, read_json, safe_md, sign_off, stopped_gate

SEVERITY_COLOR = {"Critical": "red", "High": "red", "Medium": "orange", "Low": "blue", "Observation": "gray"}
SEVERITY_LINE = re.compile(r"^(\S+) \[(Critical|High|Medium|Low|Observation)\] (.*)$", re.DOTALL)
#: the three voices of the tagline, used for the blocks, the progress bar and the sign-off
AGENTS = ("Agents draft", ":material/smart_toy:", "violet")
CODE = ("Code proves", ":material/data_object:", "green")
PEOPLE = ("People sign", ":material/draw:", "yellow")
#: test ratings against the thresholds approved at G1 (green, amber, red): amber shares Medium's orange
RAG_COLOR = {"Green": "green", "Amber": "orange", "Red": "red"}


@st.cache_resource(show_spinner=False)
def pipeline(model_key: str, run_id: str, mode: str):
    return build_pipeline(model_key=model_key, run_id=run_id, mode=mode)


@st.cache_data(show_spinner=False)
def model_facts(model_key: str) -> tuple[str, str]:
    try:
        manifest, _ = load_manifest(model_key)
        return manifest.name, manifest.ingest.language.upper()
    except Exception:  # noqa: BLE001 - a run of a model that is no longer on disk
        return model_key, ""


def badge(voice: tuple[str, str, str]) -> None:
    label, icon, color = voice
    st.badge(label, icon=icon, color=color)


def sentence(text: str) -> str:
    """'documentation drift: cutoff' → 'Documentation drift: cutoff' (some titles come from code templates)."""
    return text[:1].upper() + text[1:]


def styled(line: str) -> str:
    """'F-01 [High] Title' → a coloured severity badge, the bold ID, then the (made safe) text."""
    m = SEVERITY_LINE.match(line)
    if not m:
        return safe_md(line)
    ident, severity, rest = m.groups()
    return f":{SEVERITY_COLOR[severity]}-badge[{severity}] **{safe_md(ident)}** {safe_md(sentence(rest))}"


SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
NOTE_MARKS = re.compile(r"(?:\s*\[\^\d+\])+")


def note_mark(number: int | str) -> str:
    return f"⁽{str(number).translate(SUPERSCRIPT)}⁾"  # bracketed, so "19,831⁽⁴⁾" never reads as a power


def with_notes(md: str) -> str:
    """'failure [^1] [^2].' → 'failure⁽¹⁾⁽²⁾.': the renderer's note markers, readable outside the PDF report."""
    return NOTE_MARKS.sub(lambda m: "".join(note_mark(n) for n in re.findall(r"\d+", m.group(0))), md)


def note_list(footnotes: list[dict]) -> None:
    if footnotes:
        st.caption(
            "  ·  ".join(
                f"{note_mark(f['number'])} `{f['ref']}` {safe_md(str(f['title']))}" for f in footnotes
            )
        )


def show_lines(lines: list[str]) -> None:
    """One bullet list; a line that carries a diff becomes a heading and a code block."""
    bullets: list[str] = []
    for line in lines:
        if "\n" in line:
            head, _, body = line.partition("\n")
            bullets.append(f"- {safe_md(head)}")
            st.markdown("\n".join(bullets))
            bullets = []
            st.code(body, language="diff" if "diff" in head.lower() else None)
        else:
            bullets.append(f"- {styled(line)}")
    if bullets:
        st.markdown("\n".join(bullets))


def block(
    voice: tuple[str, str, str],
    note: str | None,
    lines: list[str],
    lead: str | None = None,
    footnotes: list[dict] | None = None,
) -> None:
    with st.container(border=True, height="stretch"):
        badge(voice)
        if note:
            st.caption(note)
        if lead:
            st.markdown(with_notes(safe_md(lead)))
        show_lines(lines)
        note_list(footnotes or [])


def progress_bar(steps: list[dict[str, str]]) -> None:
    """Five dots joined by a line, as on the video cards: done (teal tick), current (amber), stopped (red), next."""
    teal, amber, red, grey, rule = "#0B6B63", "#9A6700", "#CF222E", "#8C959F", "#D0D7DE"
    dot = (
        "width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;"
        "font-size:.8rem;font-weight:700;"
    )
    tick = (
        '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7" fill="none" '
        'stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    looks = {
        "current": (
            f"background:#FFF8E1;color:{amber};box-shadow:inset 0 0 0 2.5px {amber}",
            "waiting for sign-off",
        ),
        "stopped": (f"background:#FFEBE9;color:{red};box-shadow:inset 0 0 0 2.5px {red}", "stopped here"),
        "next": (f"background:#fff;color:{grey};box-shadow:inset 0 0 0 1.5px {rule}", ""),
    }
    parts = []
    for i, s in enumerate(steps):
        if i:
            joined = teal if steps[i - 1]["state"] == "done" else rule
            parts.append(f'<div style="flex:1;height:2px;margin:16px 4px 0;background:{joined}"></div>')
        if s["state"] == "done":
            circle, under = f'<div style="{dot}background:{teal}">{tick}</div>', ""
        else:
            style, under = looks[s["state"]]
            circle = f'<div style="{dot}{style}">{s["gate"]}</div>'
        ink = grey if s["state"] == "next" else "#1F2328"
        under_ink = red if s["state"] == "stopped" else amber
        parts.append(
            f'<div style="display:flex;flex-direction:column;align-items:center;min-width:96px">{circle}'
            f'<div style="margin-top:6px;font-size:.8rem;font-weight:600;color:{ink};white-space:nowrap">'
            f"{s['gate']} · {s['label']}</div>"
            + (
                f'<div style="font-size:.72rem;color:{under_ink};font-weight:600">{under}</div>'
                if under
                else ""
            )
            + "</div>"
        )
    said = ", ".join(f"{s['gate']} {s['label']} {s['state']}" for s in steps)
    st.html(  # fixed text only: gate IDs, labels and states from mrf.ui, never payload text
        f'<div role="img" aria-label="Progress: {said}" style="display:flex;align-items:flex-start;'
        f'margin:.4rem 0 1rem;max-width:860px">{"".join(parts)}</div>'
    )


def run_step(run_id: str) -> tuple[dict[str, Any], Step | None]:
    """The run's metadata and where it stands, from its checkpoint (None when this laptop has no checkpoint)."""
    meta = read_json(run_id, "run.json") or {}
    if not meta:
        return meta, None
    graph, _ = pipeline(meta["model_key"], run_id, meta.get("mode", "replay"))
    return meta, current(graph, run_id)


def is_escalated(step: Step | None) -> bool:
    """A run stopped by escalation (three rejections, or no catalogued fix) is finished but not completed (R01)."""
    return bool(step and step.done and step.state.get("status") == "escalated")


def page_header(run_id: str, meta: dict[str, Any], step: Step | None, page: str | None = None) -> None:
    """The model's name, the run line and the five-gate progress bar, the same on every page."""
    name, language = model_facts(meta["model_key"])
    st.title(safe_md(name))  # model.yaml is untrusted test data (rule 9)
    st.caption(
        (f"{page} · " if page else "")
        + f"{meta['model_key'].upper()}"
        + (f" · {language}" if language else "")
        + f" · {meta.get('mode')} mode · run `{run_id}`"
        + (
            " · scripted sign-offs (test fixture)"
            if str(meta.get("approvals", "")).startswith("scripted")
            else ""
        )
    )
    approvals = (step.state.get("approvals") if step else None) or []
    if is_escalated(step):
        steps = gate_progress(stopped_gate(approvals), done=False, stopped=True)
    else:
        steps = gate_progress(
            (step.gate_payload or {}).get("gate") if step else None, done=bool(step and step.done)
        )
    if steps:
        progress_bar(steps)


def outcome_card(run_id: str, link: bool = True) -> None:
    """The result a person signs or reads first: the opinion, why, the open Critical and High findings and the coverage.

    A scripted sign-off (a test fixture, review V01) is never presented as a person's signature.
    """
    opinion = read_json(run_id, "opinion.json") or {}
    if not opinion.get("label"):
        return
    findings = read_json(run_id, "findings.json") or []
    cov = read_json(run_id, "coverage.json") or {}
    signed = sign_off(run_id, "G4") or {}
    floor = (
        f"The findings confirmed allow nothing more lenient than {opinion.get('floor_label', '—')}: the floor computed "
        "by code."
    )
    with st.container(border=True):
        if signed.get("scripted"):
            st.badge("Scripted sign-off", icon=":material/description:", color="gray")
        else:
            badge(PEOPLE)
        st.markdown(f"#### Validation opinion: {safe_md(str(opinion['label']))}")
        reviewer = safe_md(str(opinion.get("reviewer", "—")))
        if signed.get("scripted"):
            st.caption(
                f"Scripted sign-off replayed from a test fixture (name \u201c{reviewer}\u201d), not typed by a person. {floor}"
            )
        else:
            when = f", on {signed['when']}" if signed.get("when") else ""
            st.caption(f"Signed by {reviewer}, the independent validator{when}. {floor}")
        if opinion.get("rationale"):
            st.markdown(f"> {safe_md(str(opinion['rationale']))}")
        open_ = [
            f for f in findings if f.get("status") != "rejected" and f.get("severity") in ("Critical", "High")
        ]
        if open_:
            critical = any(f.get("severity") == "Critical" for f in open_)
            st.markdown(
                f"**Open {'Critical and High' if critical else 'High'} findings**\n"
                + "\n".join(f"- {styled(f'{f["id"]} [{f["severity"]}] {f["title"]}')}" for f in open_)
            )
        if cov.get("overall"):
            st.markdown(f"**SS1/23 coverage.** {coverage_sentence(cov)}")
            for label, heading in (("Gap", "with no evidence (gaps)"), ("Partial", "only partly evidenced")):
                rows = [r for r in cov.get("rows", []) if r.get("label") == label]
                if rows:
                    with st.expander(f"{len(rows)} items {heading}", icon=":material/rule:"):
                        st.markdown(
                            "\n".join(f"- **{r['id']}** {safe_md(str(r['requirement']))}" for r in rows)
                        )
        if link:
            st.page_link("views/report.py", label="Open the validation report", icon=":material/fact_check:")
