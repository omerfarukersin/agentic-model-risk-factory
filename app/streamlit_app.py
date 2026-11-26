"""Proofline UI: three pages (BLUEPRINT §2.3).

Run with:  uv run streamlit run app/streamlit_app.py
Works offline in replay mode; no API key is needed to browse runs or replay the M1 demo.
The look (colours, fonts, the hidden developer menu) lives in .streamlit/config.toml, not in CSS (I-108).
A link can open one run directly: http://localhost:8501/?run=<run id>
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from mrf.ingest import load_manifest
from mrf.ui import list_runs, run_label, safe_md

ASSETS = Path(__file__).parent / "assets"

st.set_page_config(page_title="Proofline", page_icon=str(ASSETS / "mark.png"), layout="wide")
st.logo(str(ASSETS / "logo.png"), size="large", icon_image=str(ASSETS / "mark.png"))


@st.cache_data(show_spinner=False)
def model_name(model_key: str) -> str:
    try:
        return load_manifest(model_key)[0].name
    except Exception:  # noqa: BLE001 - a run of a model that is no longer on disk
        return model_key


with st.sidebar:
    st.markdown(":violet[**Agents draft.**]  \n:green[**Code proves.**]  \n:yellow[**People sign.**]")
    runs = list_runs()
    if runs:
        by_id = {r.run_id: r for r in runs}
        ids = list(by_id)
        wanted = st.query_params.get("run")
        if wanted and wanted not in by_id:  # a link to a run that is not on this machine (review R09)
            st.warning(f"Run `{wanted}` is not on this machine; showing another run.")
        if wanted in by_id and not st.session_state.get("run_from_link"):  # once, so the picker still works
            st.session_state["run_id"] = wanted
            st.session_state["run_select"] = wanted
            st.session_state["run_from_link"] = True
        if st.session_state.get("run_id") not in ids:  # "run_id" is app state, not a widget key
            st.session_state["run_id"] = ids[0]
        if st.session_state.get("run_select") != st.session_state["run_id"]:
            st.session_state["run_select"] = st.session_state["run_id"]  # the picker follows the app state
        st.selectbox(
            "Run",
            ids,
            format_func=lambda x: run_label(by_id[x]),
            key="run_select",
            on_change=lambda: st.session_state.update(run_id=st.session_state["run_select"]),
        )
        picked = by_id[st.session_state["run_id"]]
        st.caption(
            f"{safe_md(model_name(picked.model_key))} · {picked.mode} mode · `{picked.run_id}`"
            + ("  \nScripted sign-offs (test fixture)" if picked.scripted else "")
            + (f"  \nOpinion: **{picked.opinion}**" if picked.opinion else "")
        )
    else:
        st.info("No runs yet. Start one on the Run page.")
    st.space("small")
    st.caption(
        "Every number shown comes from code and the evidence store. The LLM writes words only; "
        "named people approve each stage."
    )

pages = [
    st.Page("views/portfolio.py", title="Portfolio", icon=":material/dashboard:"),
    st.Page("views/run.py", title="Run", icon=":material/play_circle:", default=True),
    st.Page("views/report.py", title="Validation and report", icon=":material/fact_check:"),
    st.Page("views/inventory.py", title="Inventory", icon=":material/inventory_2:"),
]
st.navigation(pages).run()
