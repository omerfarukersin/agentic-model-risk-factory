"""Validation and report page: the outcome, the headline tests, the findings, the report, the SS1/23 coverage and
the evidence, in the app's three voices (I-108; reviewed by `mrm-validator`, review-I108-pages-mrm.md)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from mrf.app_kit import (
    PEOPLE,
    RAG_COLOR,
    SEVERITY_COLOR,
    badge,
    is_escalated,
    note_list,
    outcome_card,
    page_header,
    run_step,
    sentence,
    with_notes,
)
from mrf.evidence.render import EvidenceRenderer
from mrf.evidence.store import EvidenceStore
from mrf.report.render import short_id
from mrf.ui import (
    SEVERITY_ORDER,
    coverage_counts,
    coverage_sentence,
    read_json,
    read_text,
    safe_md,
    severity_counts,
    sign_off,
    stopped_gate,
    tiles,
)

#: coverage describes evidence, not test results (the caption says so): a Gap is red, partial evidence orange
COVERAGE_COLOR = {"Evidenced": "green", "Partial": "orange", "Gap": "red"}
#: where a finding comes from, in words (the raw values are "rule", "drift" and "validator_agent")
SOURCE_WORDS = {
    "rule": "a code test outside its green zone, or a data caveat",
    "drift": "a drift item the Document agent found, reviewed at G2",
    "validator_agent": "a qualitative point the validator agent added",
}

run_id = st.session_state.get("run_id")
if not run_id:
    st.title("Validation and report")
    st.info("Pick a run in the sidebar, or start one on the Run page.")
    st.stop()

meta, step = run_step(run_id)
if not meta:
    st.title("Validation and report")
    st.warning("This run has no run.json, so it cannot be shown here.")
    st.stop()
page_header(run_id, meta, step, page="Validation and report")

metrics = read_json(run_id, "metrics.json") or []
findings = read_json(run_id, "findings.json") or read_json(run_id, "findings_draft.json") or []
opinion = read_json(run_id, "opinion.json") or {}
escalated = is_escalated(step)
if not metrics:
    parity = (step.state.get("parity") or {}) if step else {}
    if escalated:
        st.error(
            f"This run was stopped at {stopped_gate(step.state.get('approvals') or [])}, so there is no validation "
            "and no report.",
            icon=":material/report:",
        )
    elif parity.get("status") == "not_applicable":
        st.info(
            f"Redevelopment does not apply to this model: {safe_md(str(parity.get('reason', '')))}. This page fills "
            "in only when the Validate stage runs.",
            icon=":material/info:",
        )
    else:
        st.info(
            "This page fills in after gate G3. Code then runs the validation tests, raises the findings and computes "
            "the opinion floor; the independent validator signs at G4, and the report follows at G5.",
            icon=":material/info:",
        )
    st.page_link("views/run.py", label="Back to the run", icon=":material/play_circle:")
    st.stop()

# the outcome first: once the validator has signed, the same card as on the Run page
if opinion.get("label"):
    outcome_card(run_id, link=False)
elif not escalated:
    with st.container(border=True):
        badge(PEOPLE)
        st.markdown("**Waiting for the independent validator at G4.**")
        st.caption(
            "Until then the findings are drafts: the validator confirms or rejects each one and writes the opinion."
        )

st.subheader("Headline tests", icon=":material/monitoring:")
st.caption("Rated by code against the thresholds approved at G1: green, amber or red.")
headline = tiles(metrics)
for start_at in range(0, len(headline), 3):
    for col, t in zip(st.columns(3), headline[start_at : start_at + 3], strict=False):
        with col.container(border=True):
            st.badge(t["rag"], color=RAG_COLOR.get(t["rag"], "gray"))
            value = t["value"]
            st.metric(t["label"], f"{value:.3f}" if isinstance(value, float) else value)
            st.caption(f"{t['area'].capitalize()} · {t['metric_id']}")

tab_f, tab_r, tab_c, tab_e = st.tabs(["Findings", "Report", "SS1/23 coverage", "Evidence"])

with tab_f:
    live = [f for f in findings if f.get("status") != "rejected"]
    rejected = [f for f in findings if f.get("status") == "rejected"]
    counts = {s: n for s, n in severity_counts(findings).items() if n or s in ("Critical", "High")}
    if live:
        st.markdown("  ".join(f":{SEVERITY_COLOR.get(s, 'gray')}-badge[{n} {s}]" for s, n in counts.items()))
    else:
        st.markdown("No confirmed findings" + (f" ({len(rejected)} rejected)." if rejected else "."))
    st.caption(
        "Each finding comes from a code test outside its green zone, a data caveat, or a drift item the Document agent "
        "found and a person reviewed at G2; code sets every severity. The validator agent writes the findings up and "
        "may add qualitative points (always Low); the independent validator confirms or rejects each one at G4."
    )
    renderer = EvidenceRenderer.from_store(EvidenceStore(), run_id)
    rank = {s: i for i, s in enumerate(SEVERITY_ORDER)}
    for f in sorted(live, key=lambda f: (rank.get(f["severity"], len(rank)), f["id"])):  # the worst first
        colour = SEVERITY_COLOR.get(f["severity"], "gray")
        with st.expander(
            f":{colour}-badge[{f['severity']}] **{f['id']}** {safe_md(sentence(str(f['title'])))}"
        ):
            try:
                segment = renderer.render(f["description"])
                body = segment.markdown
                notes = [n.model_dump() for n in renderer.footnotes if n.number in segment.footnotes]
            except Exception:  # noqa: BLE001 - show the raw text rather than fail the page
                body, notes = f["description"], []
            st.markdown(with_notes(safe_md(str(body))))
            note_list(notes)  # every number in the text traces to its evidence (review V06)
            if f.get("recommendation"):
                st.markdown(f"**Recommendation:** {safe_md(str(f['recommendation']))}")
            st.caption(
                f"Status: {f.get('status')} · from {SOURCE_WORDS.get(str(f.get('source')), f.get('source'))} · SS1/23: "
                f"{', '.join(f.get('ss123_refs', [])) or '—'} · evidence: "
                f"{', '.join(short_id(e) for e in f.get('evidence_ids', [])[:4]) or '—'}"
            )
    if rejected:
        with st.expander(
            f"{len(rejected)} finding(s) rejected by the independent validator", icon=":material/block:"
        ):
            st.markdown(
                "\n".join(
                    f"- **{f['id']}** {f['severity']} · {safe_md(sentence(str(f['title'])))}"
                    for f in rejected
                )
            )
            st.caption(
                "Rejected at G4; the reason is in the validator's comment (Run page, sign-offs). The opinion floor was "
                "computed from the confirmed findings only, and the report lists the confirmed findings."
            )

with tab_r:
    html = read_text(run_id, "report.html")
    md = read_text(run_id, "report.md")
    if html:
        released = bool(read_json(run_id, "run_summary.json")) and not escalated
        g5 = sign_off(run_id, "G5") or {}
        if released and g5.get("decision") == "approve":
            if g5.get("scripted"):
                who = f"a scripted sign-off (test fixture, name “{safe_md(str(g5.get('name')))}”)"
            else:
                who = safe_md(str(g5.get("name"))) + (f" on {g5['when']}" if g5.get("when") else "")
            st.caption(f":material/verified: Released at G5 by {who}.")
            suffix = ""
        else:
            st.warning("Draft: this report has not been released at G5.", icon=":material/edit_note:")
            suffix = "_DRAFT"
        c1, c2 = st.columns(2)
        c1.download_button(
            "Download report (HTML)",
            html,
            file_name=f"{run_id}_validation_report{suffix}.html",
            icon=":material/download:",
            width="stretch",
        )
        c2.download_button(
            "Download report (Markdown)",
            md or "",
            file_name=f"{run_id}_validation_report{suffix}.md",
            icon=":material/download:",
            width="stretch",
        )
        st.iframe(html, height=1100)  # HTML is sanitised in mrf.report.render.to_html
    else:
        st.info("The report is written by the Report stage, after G4.")

with tab_c:
    cov = read_json(run_id, "coverage.json")
    if cov:
        st.markdown(f"**{coverage_sentence(cov)}**")
        by_status = coverage_counts(cov)
        st.markdown(
            "  ".join(f":{COVERAGE_COLOR.get(k, 'gray')}-badge[{n} {k}]" for k, n in by_status.items())
        )
        st.caption(
            f"Denominator: {safe_md(str(cov['overall'].get('display', '')))}. Coverage supports SS1/23 evidence and is "
            "never a statement of compliance. Its colours describe evidence, not test results: a test rated Red can "
            "be fully evidenced."
        )
        df = pd.DataFrame(
            [
                {
                    "Item": r["id"],
                    "Clause": r["clause"],
                    "Requirement": r["requirement"],
                    "Coverage": r["label"],
                    "Evidence items": len(r.get("evidence_ids", [])),
                    "Note": r.get("note") or "",
                }
                for r in cov["rows"]
            ]
        )
        shown = st.pills(  # keyed by run, so a filter set on one run never hides rows of another (review V03)
            "Show", list(by_status), selection_mode="multi", default=list(by_status), key=f"cov-show-{run_id}"
        )
        st.dataframe(df[df["Coverage"].isin(shown or [])], hide_index=True, width="stretch")
    else:
        st.info("Coverage is computed by the Report stage, after G4.")

with tab_e:
    items = [e.model_dump(mode="json") for e in EvidenceStore().list_run(run_id)]
    q = st.text_input("Search evidence", placeholder="e.g. GINI, PAR-B, APPROVAL")
    rows = [
        {
            "Evidence ID": short_id(e["id"]),
            "Type": e["type"],
            "Title": e["title"],
            "Value": e.get("display") if e.get("display") is not None else e.get("value"),
            "Source": e.get("locator") or e.get("source"),
        }
        for e in items
    ]
    if q:
        rows = [r for r in rows if q.lower() in (r["Evidence ID"] + " " + str(r["Title"])).lower()]
    st.caption(
        f"{len(rows)} of {len(items)} evidence items. Every number in the AI's text comes from one of these."
    )
    st.dataframe(pd.DataFrame(rows).astype(str), hide_index=True, width="stretch")
