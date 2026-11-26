"""Portfolio page: every model in the connected repo, its health by component, and who each pending gate waits on.

Health is the worst of its components; there is no weighted score (PLATFORM_draft §4D). Model names come from
model.yaml, which is untrusted, so they go through safe_md.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from mrf import config
from mrf.ingest import load_manifest
from mrf.repo.health import AMBER, GREEN, NA, RED, portfolio
from mrf.repo.settings import load_settings, settings_hash
from mrf.ui import safe_md

BADGE = {RED: "red", AMBER: "orange", GREEN: "green", NA: "gray"}

st.title("Portfolio")
repo = config.model_repo()
if repo:
    settings = load_settings(repo)
    digest = settings_hash(repo)
    st.caption(
        f"Model repo **{safe_md(settings.name)}** · `{repo.name}` · settings "
        + (f"`{digest[:12]}`" if digest else "not set (Proofline defaults)")
    )
else:
    st.caption("No model repo connected (set MRF_MODEL_REPO). Showing Proofline's own test models.")

health = portfolio()
rows = []
for h in health:
    try:
        name = load_manifest(h.model_key)[0].name
    except (KeyError, OSError, ValueError):
        name = h.model_key
    rows.append((h, safe_md(name)))

c1, c2, c3, c4 = st.columns(4)
c1.metric("Models", len(health))
c2.metric("Red", sum(h.overall == RED for h in health))
c3.metric("Amber", sum(h.overall == AMBER for h in health))
c4.metric("Waiting at a gate", sum(h.pending_gate is not None for h in health))

if not health:
    st.info("No models found in the repo.")

for h, name in rows:
    with st.container(border=True):
        left, right = st.columns([3, 2], vertical_alignment="center")
        left.markdown(
            f"**{h.model_key.upper()} · {name}**  "
            + (f":gray-badge[Tier {h.tier}]  " if h.tier else ":gray-badge[Not tiered]  ")
            + f":{BADGE[h.overall]}-badge[Overall: {h.overall}]"
        )
        lines = [f"Latest run `{h.latest_run}`" if h.latest_run else "No run yet"]
        if h.pending_gate:
            lines.append(f"Waiting at **{h.pending_gate}** for the {' and '.join(h.waiting_on)}")
        if h.coverage:
            lines.append(f"SS1/23: {h.coverage} (evidence for review, not a compliance verdict)")
        left.caption("  \n".join(lines))
        right.markdown("  ".join(f":{BADGE[c.rag]}-badge[{c.name}]" for c in h.components))
        with st.expander("Details"):
            st.dataframe(
                pd.DataFrame([{"Component": c.name, "Rating": c.rag, "Detail": c.detail} for c in h.components]),
                hide_index=True,
                width="stretch",
            )

st.divider()
st.subheader("MLflow registry")
st.caption(
    "Each completed run becomes a model version. The alias `validated` moves only when G5 released the report and "
    "the opinion is not 'not fit'. No names are sent to MLflow."
)
if st.button("Sync runs to MLflow", icon=":material/sync:"):
    from mrf.repo.registry import sync_all, tracking_uri

    with st.spinner("Logging runs"):
        result = sync_all()
    st.caption(f"Tracking URI: `{tracking_uri()}`")
    st.dataframe(pd.DataFrame(result), hide_index=True, width="stretch")
