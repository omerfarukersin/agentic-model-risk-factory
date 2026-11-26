"""Inventory page: the legacy models, Proofline's own AI agents (registered and tiered like models) and the KPIs,
in the same look as the Run page (I-108)."""

from __future__ import annotations

import json

import streamlit as st

from mrf import config
from mrf.ingest import list_models, load_manifest
from mrf.ui import agent_stats, list_runs, read_json, safe_md, sign_off

st.title("Inventory")
st.caption(
    "Every model in scope, and Proofline's own AI agents, registered and tiered. This supports SS1/23 evidence for "
    "the model inventory; it is not a statement of compliance."
)
tab_m, tab_a, tab_k = st.tabs(["Models", "AI agents", "KPIs"])

with tab_m:
    latest, validated = {}, {}
    for r in list_runs():  # newest first
        latest.setdefault(r.model_key, r)
        if r.status == "completed":
            validated.setdefault(r.model_key, r)
    cards, conflicts = [], []
    for key in list_models():
        manifest, _ = load_manifest(key)
        run = latest.get(key)
        inv = read_json(run.run_id, "inventory.json") if run else None
        computed, claimed = (inv or {}).get("tier"), (inv or {}).get("claimed_tier")
        if computed and claimed and computed != claimed:
            conflicts.append(
                f"{key.upper()} {manifest.name}: the old inventory says Tier {claimed}; code computes Tier {computed}."
            )
        cards.append((key, manifest, run, inv or {}, computed, claimed, validated.get(key)))
    if conflicts:
        st.warning(
            "\n".join(f"- {safe_md(c)}" for c in conflicts),
            title="Tier differences",
            icon=":material/difference:",
        )
    for key, manifest, run, inv, computed, claimed, done in cards:
        with st.container(border=True):
            left, right = st.columns([3, 2], vertical_alignment="center")
            name = safe_md(manifest.name)  # model.yaml is untrusted test data (rule 9)
            left.markdown(f"**{key.upper()} · {name}**  :gray-badge[{manifest.ingest.language.upper()}]")
            left.caption(
                f"Owner (old inventory, untrusted): {safe_md(str(inv.get('owner') or '—'))} · last validated "
                f"(old inventory): {inv.get('last_validated') or '—'}"
            )
            tiers = (
                [f":green-badge[Tier {computed} · computed by code]"]
                if computed
                else [":gray-badge[Not tiered yet]"]
            )
            if claimed and claimed != computed:
                tiers.append(f":orange-badge[Tier {claimed} · old inventory]")
            right.markdown("  ".join(tiers))
            g1 = sign_off(run.run_id, "G1") if run else None
            if g1 and g1.get("decision") == "approve":
                approved = (
                    "approved at G1 by a scripted sign-off"
                    if g1.get("scripted")
                    else f"approved at G1 on {g1.get('when')}"
                )
            else:
                approved = "awaiting approval at G1"
            lines = [f"Tier {approved}." if computed else ""]
            lines.append(f"Latest run `{run.run_id}` · {run.status}" if run else "No run on this laptop yet")
            if done:
                lines.append(f"Latest validation `{done.run_id}` · opinion: {done.opinion or '—'}")
            right.caption("  \n".join(x for x in lines if x))
    st.caption(
        "The old inventory's fields stay untrusted until a person confirms them at G1. The tier is always the one "
        "code computes."
    )

with tab_a:
    st.caption(
        "Proofline's own agents are models too (SS1/23 1.1(a)): each is registered, tiered and behind a human gate."
    )
    cards = config.load_yaml("agent_cards.yaml")["agents"]
    roles = config.load_yaml("llm.yaml")["roles"]
    stats = agent_stats()
    for c in cards:
        s = stats.get(c["agent_id"], {})
        with st.container(border=True):
            h1, h2, h3, h4 = st.columns([3, 1, 1, 1])
            h1.markdown(
                f"**{c['name']}**  :violet-badge[:material/smart_toy: AI agent] :gray-badge[Tier {c['tier']}]"
            )
            h1.caption(c["purpose"])
            h2.metric("Calls", s.get("calls", 0))
            h3.metric("Replayed", s.get("replayed", 0))
            h4.metric("Mean latency (s)", s.get("mean_latency_s") or "—")
            st.caption(
                f"Model: {', '.join(s.get('models', [])) or roles[c['llm_role']]['model']} · prompt {c['prompt_version']}"
                f" · autonomy: {c['autonomy']} · gate: {c['human_gate']}"
            )
            st.caption("Limitations: " + "; ".join(c.get("limitations", [])))

with tab_k:
    path = config.RESULTS_DIR / "kpis.json"
    if st.button("Recompute KPIs from the runs on disk", icon=":material/refresh:"):
        from mrf.kpis import build_kpis, write_kpis

        write_kpis(build_kpis())
        st.rerun()
    if path.is_file():
        data = json.loads(path.read_text())
        kpis = list(data.get("kpis", {}).values())
        for i in range(0, len(kpis), 3):
            for col, k in zip(st.columns(3), kpis[i : i + 3], strict=False):
                col.metric(k["label"], k["display"], border=True)
                col.caption(k.get("reason") or k.get("method", ""))
        st.caption(f"Source: results/kpis.json · generated {data.get('generated_at', '')}")
    else:
        st.info("No results/kpis.json yet. Recompute it from the runs on disk.")
