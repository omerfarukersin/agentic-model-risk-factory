"""Run page: start or resume a run, sign the gates, and see the parity evidence.

A gate reads top to bottom (I-108): where the run stands, what needs a person's attention, what the agents
drafted and what code proved (each line tagged by the stage that produced it), the evidence, then the sign-off.
Results from earlier gates fold away below it. Text that comes from agents, legacy files or stages goes through
`safe_md`, so it cannot draw an image, a badge or an icon of its own.
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from mrf import config
from mrf.app_kit import (
    AGENTS,
    CODE,
    PEOPLE,
    badge,
    block,
    is_escalated,
    note_list,
    outcome_card,
    page_header,
    pipeline,
    run_step,
    show_lines,
    with_notes,
)
from mrf.evidence.store import EvidenceStore
from mrf.graph.runner import resume, retry, start
from mrf.ingest import list_models
from mrf.report.render import short_id
from mrf.ui import group_items, opinion_label, read_json, read_text, safe_md, stopped_gate, tolerance_rows

ROLE_LABEL = {
    "model_developer": "Model developer",
    "independent_validator": "Independent validator",
    "approver": "Approver",
}
DECISION_LABEL = {"approve": "Approve", "reject": "Reject"}
#: what each block holds at each gate: how the stage works (the lines themselves come from the stage)
BLOCK_NOTES = {
    "G1": {
        "agent": "Descriptive fields and questions for the owner, in words. The tier is never the agent's choice.",
        "code": "Read from the legacy code, and the tier computed by rule from those facts and the stated use.",
    },
    "G2": {
        "agent": "Where the old document and the code disagree, and questions for the owner. A code rule sets "
        "every severity, and every reference is checked against the evidence store.",
    },
    "G3": {
        "agent": "The agent explains the failure in plain English. Numbers come from code, and each note points "
        "to its evidence.",
        "code": "A literal port translates the legacy code line by line into Python. When it fails, a detector "
        "matches the failure against a catalogue of known SAS-to-Python differences, and the fix comes from that "
        "catalogue. All of it is deterministic.",
    },
    "G4": {
        "agent": "Code raises each finding, from a test outside its green zone, a data caveat or a drift item, and "
        "sets its severity. The validator agent writes the findings up and may add qualitative points (always Low); "
        "it never writes the opinion.",
        "code": "Tests in the red zone.",
    },
    "G5": {"code": "The final report's numbers, checked by code."},
}
#: one line under a gate's headline, where a term needs explaining
LEAD_NOTES = {
    "G4": "The opinion floor is the most lenient opinion code allows, given the findings you confirm. You can "
    "choose it or a stricter one; code refuses anything more lenient.",
}
LEVELS_NOTE = (
    "L0 weight of evidence per row · L1 coefficients · L2 probabilities · L3 score points · L4 decisions. "
    "Run B re-estimates the model in Python; Run A scores with the frozen SAS coefficients (the production candidate)."
)


def evidence_chips(run_id: str, refs: list[str]) -> None:
    refs = list(dict.fromkeys(r for r in refs if r))  # two drift items can cite the same code line
    if not refs:
        return
    store = EvidenceStore()
    st.caption("Evidence behind this gate. Open one to see its value and where it comes from.")
    with st.container(horizontal=True, gap="small"):
        for ref in refs:
            with st.popover(short_id(ref), icon=":material/link:"):
                try:
                    ev = store.get_ref(run_id, ref)
                except Exception:  # noqa: BLE001 - a chip for evidence that is not registered yet
                    st.caption("Not registered for this run.")
                    continue
                st.markdown(f"**{safe_md(str(ev.title))}**")
                value = ev.display if ev.display is not None else ev.value
                st.write(safe_md(value) if isinstance(value, str) else value)
                st.caption(f"`{ev.id}` · source: {ev.locator or ev.source} · produced by {ev.produced_by}")


def gate_form(run_id: str, payload: dict) -> list[dict] | None:
    gate = payload["gate"]
    seen_key = f"seen-{run_id}-{gate}"
    st.session_state.setdefault(seen_key, time.time())
    with st.form(f"gate-{run_id}-{gate}"):
        badge(PEOPLE)
        st.caption(
            "Approve to accept this stage and start the next one. Reject to send it back with your comment: the "
            "stage runs again (in replay mode, the earlier draft returns with a note)."
        )
        decisions = []
        for role in payload.get("roles", []):
            st.markdown(f"**{ROLE_LABEL.get(role, role)}**")
            c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
            name = c1.text_input(
                "Your name",
                key=f"{gate}-{role}-name",
                placeholder="Recorded with the decision in the audit log",
            )
            decision = c2.radio(
                "Decision",
                ["approve", "reject"],
                index=None,
                horizontal=True,
                format_func=DECISION_LABEL.get,
                key=f"{gate}-{role}-dec",
            )  # no default: a person chooses (I-13)
            comment = st.text_area("Comment", key=f"{gate}-{role}-comment", height=70)
            edits: dict = {}
            if gate == "G4" and role == "independent_validator":
                allowed = payload.get("opinions") or payload.get("allowed_opinions", [])  # all four (I-12)
                edits["opinion"] = st.selectbox(
                    "Validation opinion (never more lenient than the floor computed by code)",
                    allowed,
                    index=None,
                    format_func=opinion_label,
                    placeholder="Choose the opinion",
                    help=LEAD_NOTES["G4"],
                    key=f"{gate}-op",
                )
                edits["opinion_rationale"] = st.text_area("Rationale for the opinion", key=f"{gate}-why")
                labels = {
                    f["id"]: f"{f['id']} · {f['severity']} · {f['title']}"
                    for f in payload.get("findings", [])
                }
                rejected = st.multiselect(
                    "Findings you reject (say why in the comment; the rest are confirmed)",
                    list(labels),
                    format_func=lambda x, names=labels: names[x],
                    key=f"{gate}-reject",
                )
                if rejected:
                    edits["findings"] = {fid: "rejected" for fid in rejected}
            decisions.append(
                {
                    "gate": gate,
                    "role": role,
                    "reviewer": name.strip(),
                    "decision": decision,
                    "comment": comment,
                    "edits": edits,
                }
            )
        submitted = st.form_submit_button("Sign and continue", type="primary", icon=":material/draw:")
    if not submitted:
        return None
    if any(not d["reviewer"] for d in decisions):
        st.error("Every sign-off needs a name: the gate records who approved what.")
        return None
    if any(d["decision"] is None for d in decisions):
        st.error("Choose approve or reject for every sign-off.")
        return None
    for d in decisions:
        if d["decision"] == "reject":  # a rejection carries no opinion, so no rationale is asked for (I-77)
            d["edits"].pop("opinion", None)
            d["edits"].pop("opinion_rationale", None)
        elif not d["edits"].get("opinion"):
            d["edits"].pop(
                "opinion", None
            )  # the gate refuses a G4 approval without an opinion, with the reason
    spent = round(time.time() - st.session_state.pop(seen_key, time.time()), 1)
    for i, d in enumerate(
        decisions
    ):  # one form, one elapsed time: recorded once, so G1 is not counted twice (A3-12)
        d["seconds_spent"] = spent if i == 0 else 0.0
    return decisions


def parity_files(run_id: str) -> tuple[dict, dict]:
    return read_json(run_id, "parity_state.json") or {}, read_json(run_id, "parity.json") or {}


def reversal(p: dict) -> tuple[int, int]:
    """Decisions the failed port would reverse, out of how many compared."""
    compared = p.get("decisions_compared") or next(
        (r.get("n_compared", 0) for r in p.get("results_first_pass", []) if r.get("level") == "L4"), 0
    )
    return int(p.get("decisions_reversed", 0)), int(compared or 0)


def parity_numbers(p: dict, final: dict) -> None:
    reversed_n, compared = reversal(p)
    c1, c2, c3 = st.columns(3)
    c1.metric("First pass (literal port)", p.get("first_pass", "—"), border=True)
    c2.metric(
        "Decisions the failed port would reverse" + (f" (of {compared:,})" if compared else ""),
        f"{reversed_n:,}",
        border=True,
    )
    c3.metric("After the approved fix", final.get("status", {}).get("overall", "awaiting G3"), border=True)


def parity_table(p: dict, final: dict) -> None:
    rows = []
    for label, levels in (
        ("Run B · first pass", p.get("results_first_pass", [])),
        ("Run B · after fix", final.get("runs", {}).get("B", {}).get("levels", [])),
        ("Run A · frozen coefficients", p.get("results_run_a", [])),
    ):
        for r in levels:
            rows.append(
                {
                    "run": label,
                    "level": r.get("level"),
                    "comparison": r.get("metric"),
                    "mismatches": r.get("n_mismatch"),
                    "max abs diff": r.get("max_abs_diff"),
                    "tolerance": r.get("tolerance_abs"),
                    "result": "✓ PASS" if r.get("passed") else "✗ FAIL",
                }
            )
    if not rows:
        return
    table = (
        pd.DataFrame(rows)
        .style.map(
            lambda v: (
                "color: #0B6B63; font-weight: 600"
                if v == "✓ PASS"
                else "color: #CF222E; font-weight: 600"
                if v == "✗ FAIL"
                else ""
            ),
            subset=["result"],
        )
        .format(  # 2.2e-16 stays visible as 2.2e-16 instead of rounding to 0.000000
            {"max abs diff": "{:.3g}", "tolerance": "{:.3g}"}, na_rep="—"
        )
    )
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(LEVELS_NOTE)


def parity_at_g3(run_id: str) -> None:
    """The numbers G3 reviews; the detector, the diagnosis and the fix are in the gate's blocks above."""
    p, final = parity_files(run_id)
    if not p or p.get("status") == "not_applicable":
        return
    st.subheader("Rebuild and parity", icon=":material/compare_arrows:")
    parity_numbers(p, final)
    parity_table(p, final)


def parity_history(run_id: str) -> None:
    """After G3, the parity work folds into one line that still shows the result."""
    p, final = parity_files(run_id)
    if not p and not final:
        return
    if p.get("status") == "not_applicable":
        st.caption(
            f":material/compare_arrows: Rebuild and parity: {safe_md(str(p.get('reason', 'not applicable')))}"
        )
        return
    overall = final.get("status", {}).get("overall", "awaiting G3")
    label = f"Rebuild and parity · first pass {p.get('first_pass', '—')} · after the approved fix {overall}"
    with st.expander(label, icon=":material/compare_arrows:"):
        results, diagnosis, fix = st.tabs(["Results", "The agent's diagnosis", "The fix"])
        with results:
            parity_numbers(p, final)
            if p.get("gotcha"):
                label_, icon, color = CODE
                st.markdown(
                    f":{color}-badge[{icon} {label_}] **Detector** (catalogue entry {p['gotcha']}, deterministic, "
                    f"confidence {p.get('confidence', 0):.2f}): {safe_md(str(p.get('detector_explanation', '')))}"
                )
            parity_table(p, final)
        with diagnosis:
            if p.get("diagnosis_md") and not p.get("diagnosis_problems"):
                st.markdown(with_notes(safe_md(p["diagnosis_md"])))
                note_list(p.get("diagnosis_footnotes", []))
            else:
                st.caption(
                    "No diagnosis to show: it was withheld because it failed the evidence check, or none ran."
                )
        with fix:
            if p.get("port_diff"):
                st.code(p["port_diff"], language="diff")


def show_gate(run_id: str, payload: dict) -> None:
    gate = payload["gate"]
    st.subheader(f"Gate {gate} · {payload.get('title', '')}")
    st.markdown(
        ":gray[To be signed by]  "
        + "  ".join(
            f":yellow-badge[:material/person: {ROLE_LABEL.get(r, r)}]" for r in payload.get("roles", [])
        )
    )
    if payload.get("error"):
        st.error(f"Previous sign-off not accepted: {safe_md(str(payload['error']))}", icon=":material/block:")
    groups = group_items(payload)
    agent_summary = payload.get("summary_source") == "agent"
    parity = read_json(run_id, "parity_state.json") or {} if gate == "G3" else {}
    if gate == "G3" and parity.get("first_pass"):  # the headline in code's numbers, before any words
        reversed_n, compared = reversal(parity)
        st.markdown(
            f"**First pass: {parity['first_pass']}."
            + (f" {reversed_n:,} of {compared:,} decisions would reverse." if compared and reversed_n else "")
            + "**"
        )
    elif payload.get("summary") and not (groups is not None and agent_summary):
        st.markdown(f"**{safe_md(str(payload['summary']))}**")
    if LEAD_NOTES.get(gate):
        st.caption(LEAD_NOTES[gate])
    attention = list(payload.get("warnings", [])) + ((groups or {}).get("check", []))
    if attention:
        st.warning(
            "\n".join(f"- {safe_md(str(x))}" for x in attention),
            title="For you to check",
            icon=":material/visibility:",
        )
    if gate == "G1":
        with st.expander("What the thresholds and tolerances cover", icon=":material/rule:"):
            st.dataframe(pd.DataFrame(tolerance_rows()), hide_index=True, width="stretch")
            n_metrics = len(config.load_yaml("thresholds.yaml").get("metrics", {}))
            st.caption(
                f"The parity tolerances (config/parity.yaml) and {n_metrics} metric thresholds, the green, amber "
                "and red bands for each test (config/thresholds.yaml). The hash is taken before any result exists; "
                "changing a value changes the hash and needs a decision record."
            )
    if payload.get("notice"):
        st.info(safe_md(str(payload["notice"])), icon=":material/replay:")
    if groups is None:  # a run paused before the stages tagged their lines: the plain list, never a guess
        show_lines(payload.get("items", []))
    else:
        notes = BLOCK_NOTES.get(gate, {})
        agent_lines, code_lines = groups.get("agent", []), groups.get("code", [])
        lead = payload.get("summary") if agent_summary else None
        footnotes: list[dict] = []
        if gate == "G3" and agent_summary and parity.get("diagnosis_md"):
            # the full rendered diagnosis: numbers from code, notes to evidence (I-109)
            lead, footnotes = parity["diagnosis_md"], parity.get("diagnosis_footnotes", [])
        elif gate == "G3" and parity.get("diagnosis_problems"):
            lead = "_The agent's explanation is withheld: it failed the evidence check (see above)._"
        shown = [
            (AGENTS, notes.get("agent"), agent_lines, lead, footnotes) if agent_lines or lead else None,
            (CODE, notes.get("code"), code_lines, None, None) if code_lines else None,
        ]
        shown = [s for s in shown if s]
        if shown:
            for col, args in zip(st.columns(len(shown)), shown, strict=True):
                with col:
                    block(*args)
        for line in groups.get("file", []):
            label, _, path = line.partition(": ")
            st.caption(f":material/description: {safe_md(label)} · `{Path(path).name}`")
    evidence_chips(run_id, payload.get("evidence", []))


with st.expander(
    "Start a new run", expanded=not st.session_state.get("run_id"), icon=":material/add_circle:"
):
    models = list(list_models())
    c1, c2 = st.columns(2)
    model = c1.selectbox("Legacy model", models, index=models.index("m1") if "m1" in models else 0)
    has_key = bool(config.env().get("GEMINI_API_KEY"))
    mode = c2.radio(
        "LLM mode",
        ["replay", "record", "live"] if has_key else ["replay"],
        horizontal=True,
        help="replay reuses recorded answers (no key, deterministic); record calls Gemini and saves answers.",
    )

    def _start_run(model_key: str, llm_mode: str) -> None:
        # a callback runs before any widget is drawn, so it may also move the sidebar's run picker
        rid = f"R{datetime.now():%m%d%H%M%S}-{model_key}"
        graph, initial = pipeline(model_key, rid, llm_mode)
        start(graph, rid, initial)
        st.session_state["run_id"] = rid
        st.session_state["run_select"] = rid

    st.button(
        "Start run", type="primary", icon=":material/play_arrow:", on_click=_start_run, args=(model, mode)
    )

run_id = st.session_state.get("run_id")
if not run_id:
    st.stop()

meta, step = run_step(run_id)
if not meta:
    st.warning("This run has no run.json; it cannot be resumed here.")
    st.stop()
graph, _ = pipeline(meta["model_key"], run_id, meta.get("mode", "replay"))
page_header(run_id, meta, step)
approvals = (step.state.get("approvals") if step else None) or []
escalated = is_escalated(step)

at_gate = bool(step and not step.done and step.gate_payload is not None)
gate_now = step.gate_payload.get("gate") if at_gate else None
if step is None:
    st.info("No checkpoint for this run on this machine: showing the saved artefacts only.")
elif escalated:
    parity_state = step.state.get("parity") or {}
    if parity_state.get("status") == "escalated":
        reason = safe_md(str(parity_state.get("reason", "")))
        st.error(
            f"The run stopped before G3: the parity failure matched no catalogued fix ({reason}). A person must "
            "investigate; there is no report.",
            icon=":material/report:",
        )
    else:
        st.error(
            f"The run stopped at {stopped_gate(approvals)} after repeated rejections. A person must decide what "
            "happens next; there is no report.",
            icon=":material/report:",
        )
elif step.done:
    opinion = (step.state.get("opinion") or {}).get("label", "—")
    st.success(f"Run completed · validation opinion: **{opinion}**. See *Validation and report*.")
    outcome_card(run_id)
elif step.gate_payload is None:
    st.error("The run stopped inside a stage (for example an LLM quota or network error).")
    if st.button("Retry the stage"):
        with st.spinner("Retrying…"):
            retry(graph, run_id)
        st.rerun()
else:
    show_gate(run_id, step.gate_payload)

# the material this gate reviews comes before the sign-off
doc_md = read_text(run_id, "model_doc.md")
if doc_md and gate_now == "G2":
    with st.expander(
        "Regenerated model documentation (for your G2 review)", expanded=True, icon=":material/article:"
    ):
        with st.container(height=560, border=False):
            st.markdown(safe_md(doc_md))
if gate_now == "G3":
    parity_at_g3(run_id)
if gate_now == "G5":
    outcome_card(run_id)

if at_gate:
    decisions = gate_form(run_id, step.gate_payload)
    if decisions:
        try:
            with st.spinner("Recording the sign-off and running the next stage…"):
                resume(graph, run_id, decisions if len(decisions) > 1 else decisions[0])
        except (
            ValueError
        ) as err:  # separation of duties (C14), a role that may not sign, an opinion below the floor
            st.error(f"Sign-off not accepted: {err}")
        else:
            st.rerun()

# results from earlier gates fold away below the sign-off
show_doc = bool(doc_md and gate_now != "G2")
show_parity = gate_now not in ("G1", "G2", "G3") and bool(read_json(run_id, "parity_state.json"))
if approvals or show_doc or show_parity:
    st.subheader("From earlier gates", icon=":material/history:")
    if show_doc:
        with st.expander("Regenerated model documentation", icon=":material/article:"):
            st.markdown(safe_md(doc_md))
    if show_parity:
        parity_history(run_id)
    if approvals:
        st.markdown("**Sign-offs so far**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "gate": a["gate"],
                        "role": ROLE_LABEL.get(a["role"], a["role"]),
                        "name": a["reviewer"] + (" (scripted)" if a.get("scripted") else ""),
                        "decision": DECISION_LABEL.get(a["decision"], a["decision"]),
                        "comment": a.get("comment", ""),
                        "time": "—" if a.get("seconds_spent") is None else f"{a['seconds_spent']:.0f} s",
                    }
                    for a in approvals
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        if any(a.get("scripted") for a in approvals):
            st.caption("Scripted sign-offs come from a test fixture: this prototype has no login.")
