# %% [markdown]
# # Proofline business case · v1.1 (6 Nov 2026, D-018, I-30, review A3)
#
# Opens as a notebook in VS Code or Jupyter (percent format) and runs as a plain script:
#
#     uv run python notebooks/business_case.py
#
# Rules (BLUEPRINT §9.2, D-018):
# - every input is labelled: an **assumption** (with its basis) or **measured** (with its source);
# - the slide quotes the central case and the range printed here, never a figure from memory;
# - vendors' marketing figures are never inputs;
# - review time from scripted or unlabelled sign-offs is never used (I-22, D-053, A1-01).
#
# **What the figures mean.** The value is *capacity*: validator time freed, priced at a fully loaded day rate.
# It becomes cash only if contractor or headcount spend falls; otherwise it is extra validations with the same
# team. The costs are cash. "About 1.4 times the validations" and "£ net a year" are two readings of the same
# freed days: quote one or the other, never both as if they added up.

# %%
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
TIERS = (1, 2, 3)

# %% [markdown]
# ## 1. Inputs
# Effort is in **validator-days of work**, not elapsed weeks (D-018). The brief's "8–12 weeks per validation" is
# elapsed time, and no public benchmark for effort exists (fact-check row 90: unverifiable). The central case is
# the jury's illustrative tier weighting (50/25/10 days per validation event, averaging full and periodic
# reviews); the high case is 60/40/20; the low case halves the central one.

# %%


@dataclass(frozen=True)
class Inputs:
    """One scenario. Each field says where its value comes from. All are assumptions unless marked measured."""

    models: int = 250  # the brief: "about 250 models in SAS, R and Python"
    in_scope: float = 0.5  # assumption (0.3-0.7): the share that is binary-outcome scorecards or classifiers on tabular data
    tier_mix: tuple[float, float, float] = (0.2, 0.4, 0.4)  # assumption (spec 04 §2.3)
    cycle_years: tuple[float, float, float] = (
        1.0,
        2.0,
        3.0,
    )  # assumption; SS1/23 asks for frequency by tier but sets no numbers
    effort_days: tuple[float, float, float] = (
        50.0,
        25.0,
        10.0,
    )  # assumption, unverifiable: validator-days per validation event
    # Share of effort absorbed, by tier. Basis: our task breakdown (spec 04 §2.3): gathering, re-testing and
    # drafting are about 70% of effort and shrink by 50-80%, which is 35-56% overall; judgement and committee work
    # do not shrink, and Tier 1 has the most of it, so its share is set lower. Not a vendor's figure.
    share_absorbed: tuple[float, float, float] = (0.30, 0.40, 0.45)
    day_rate_gbp: float = (
        500.0  # D-018: fully loaded validator day, central case (range 400-700), values the capacity
    )
    days_per_fte: float = 220.0  # assumption
    # cash costs, priced at the central day rate in every scenario (a cheap scenario does not get cheap costs)
    cost_day_rate_gbp: float = 500.0  # assumption
    platform_fte: float = 1.0  # assumption: engineers who run and maintain the factory
    hosting_and_licences_gbp: float = (
        30_000.0  # assumption: a paid or bank-hosted LLM, hosting, tooling, per year
    )
    llm_gbp_per_validation: float = 4.0  # assumption: about $5 per model until a verified price replaces it
    one_off_days: float = 150.0  # assumption: integration 80, security and model-risk review 30, training 40
    # the anchor: the re-validation spike a SAS exit creates, spread over the migration (one-off)
    sas_models_in_exit: int = 100  # assumption: models re-platformed off SAS
    migration_days_per_model: float = (
        10.0  # assumption: evidence that a re-platformed model still behaves the same
    )
    migration_years: float = 2.0  # assumption: the length of the migration
    overlap_with_due: float = (
        0.3  # assumption: the share of those reviews that falls due anyway in the period
    )


def own_agents_by_tier(path: Path = ROOT / "config/agent_cards.yaml") -> dict[int, int]:
    """Measured: Proofline's own agents, by tier, from their agent cards. They are validated like models."""
    agents = yaml.safe_load(path.read_text())["agents"]
    return {t: sum(1 for a in agents if int(a["tier"]) == t) for t in TIERS}


# %% [markdown]
# ## 2. The model

# %%


def compute(inp: Inputs, agents: dict[int, int] | None = None) -> dict[str, Any]:
    agents = agents if agents is not None else own_agents_by_tier()
    per_tier = [
        inp.models * inp.in_scope * mix / cycle
        for mix, cycle in zip(inp.tier_mix, inp.cycle_years, strict=True)
    ]
    effort_by_tier = [n * days for n, days in zip(per_tier, inp.effort_days, strict=True)]
    freed_by_tier = [e * s for e, s in zip(effort_by_tier, inp.share_absorbed, strict=True)]
    freed = sum(freed_by_tier)
    value = freed * inp.day_rate_gbp
    agent_days = sum(
        agents.get(t, 0) * days / cycle
        for t, days, cycle in zip(TIERS, inp.effort_days, inp.cycle_years, strict=True)
    )
    run_costs = {
        "validating_our_own_agents": agent_days * inp.cost_day_rate_gbp,
        "running_the_platform": inp.platform_fte * inp.days_per_fte * inp.cost_day_rate_gbp,
        "hosting_and_licences": inp.hosting_and_licences_gbp,
        "llm_calls": sum(per_tier) * inp.llm_gbp_per_validation,
    }
    first_agent_validation = sum(agents.get(t, 0) * d for t, d in zip(TIERS, inp.effort_days, strict=True))
    one_off = (inp.one_off_days + first_agent_validation) * inp.cost_day_rate_gbp
    net = value - sum(run_costs.values())
    spike_days = inp.sas_models_in_exit * inp.migration_days_per_model * (1 - inp.overlap_with_due)
    spike_share = sum(inp.share_absorbed) / len(inp.share_absorbed)
    return {
        "validations_in_scope_per_year": sum(per_tier),
        "effort_days_in_scope_per_year": sum(effort_by_tier),
        "days_freed_per_year": freed,
        "fte_freed": freed / inp.days_per_fte,
        "freed_by_tier_share": [f / freed for f in freed_by_tier] if freed else [0.0, 0.0, 0.0],
        "throughput_same_team": sum(effort_by_tier) / (sum(effort_by_tier) - freed) if freed else 1.0,
        "capacity_value_gbp_per_year": value,
        "run_costs_gbp_per_year": run_costs,
        "net_gbp_per_year": net,
        "one_off_costs_gbp": one_off,
        "payback_months": 12 * one_off / net if net > 0 else None,
        "break_even_days_freed_per_year": sum(run_costs.values()) / inp.day_rate_gbp,
        # the decision rule (jury, overnight): Proofline pays for itself once it absorbs this share of in-scope effort
        "break_even_share_of_in_scope_effort": (
            sum(run_costs.values()) / inp.day_rate_gbp / sum(effort_by_tier) if sum(effort_by_tier) else None
        ),
        "assumed_share_of_in_scope_effort": freed / sum(effort_by_tier) if sum(effort_by_tier) else None,
        "fixed_costs_gbp_per_year": sum(v for k, v in run_costs.items() if k != "llm_calls"),
        "per_validation_costs_gbp_per_year": run_costs["llm_calls"],
        "sas_exit_spike": {
            "extra_revalidation_days": spike_days,
            "days_freed": spike_days * spike_share,
            "capacity_value_gbp_one_off": spike_days * spike_share * inp.day_rate_gbp,
            "over_years": inp.migration_years,
        },
    }


CENTRAL = Inputs()
LOW = replace(  # low benefit with high costs: the pessimistic case
    CENTRAL,
    in_scope=0.3,
    effort_days=(25.0, 12.5, 5.0),
    share_absorbed=(0.20, 0.30, 0.35),
    day_rate_gbp=400.0,
    platform_fte=1.5,
    hosting_and_licences_gbp=50_000.0,
    one_off_days=250.0,
)
HIGH = replace(
    CENTRAL,
    in_scope=0.7,
    effort_days=(60.0, 40.0, 20.0),
    share_absorbed=(0.40, 0.50, 0.56),
    day_rate_gbp=700.0,
)


def sensitivity(base: Inputs = CENTRAL) -> dict[str, tuple[float, float]]:
    """Net value per year when one input moves to its low or high end and the rest stay central."""
    moves = {
        "share of estate in scope 30-70%": ({"in_scope": 0.3}, {"in_scope": 0.7}),
        "effort halved / 60-40-20 days": (
            {"effort_days": (25.0, 12.5, 5.0)},
            {"effort_days": (60.0, 40.0, 20.0)},
        ),
        "blended 25 days at every tier (devil's advocate)": (
            {"effort_days": (25.0, 25.0, 25.0)},
            {"effort_days": (25.0, 25.0, 25.0)},
        ),
        "share absorbed low / high": (
            {"share_absorbed": (0.20, 0.30, 0.35)},
            {"share_absorbed": (0.40, 0.50, 0.56)},
        ),
        "day rate £400-700": ({"day_rate_gbp": 400.0}, {"day_rate_gbp": 700.0}),
        "tier mix 10/30/60 or 30/40/30": ({"tier_mix": (0.1, 0.3, 0.6)}, {"tier_mix": (0.3, 0.4, 0.3)}),
        "cycles 1/3/5 or 1/1.5/2 years": ({"cycle_years": (1.0, 3.0, 5.0)}, {"cycle_years": (1.0, 1.5, 2.0)}),
        "platform 2 FTE or 0.5 FTE": ({"platform_fte": 2.0}, {"platform_fte": 0.5}),
    }
    return {
        name: (
            compute(replace(base, **lo))["net_gbp_per_year"],
            compute(replace(base, **hi))["net_gbp_per_year"],
        )
        for name, (lo, hi) in moves.items()
    }


# %% [markdown]
# ## 3. The pilot (slide 10) and the measured inputs
# - **Pilot:** 90 days, in shadow mode, on one SAS-exit migration wave; validators review Proofline's drafts beside
#   their usual work. The pilot must include Tier 1 models, because Tier 1 carries the largest share of the value.
# - **Measured review time** comes only from runs labelled interactive in `results/kpis.json` (D-053, A1-01).
# - **The manual control** (I-51, D-049): one defined slice of M2, timed by hand and with Proofline. It is reported
#   for that slice only and never scaled into the bank-wide figures above.

# %%
PILOT = {
    "length_days": 90,
    "mode": "shadow: validators work as usual and review Proofline's drafts beside it",
    "scope": "one SAS-exit migration wave, including Tier 1 models",
    "go_if": [
        "validator hours per validation fall by 30% or more",
        "no finding that the manual validation raised is lost",
        "internal audit accepts the evidence trail",
    ],
}
MANUAL_CONTROL: dict[str, float] | None = None  # after I-51: {"manual_minutes": 90, "proofline_minutes": ...}


def measured_review_minutes(kpis_path: Path = ROOT / "results/kpis.json") -> dict[str, float | None]:
    """Median human review minutes per model from interactive runs only; None where nothing was measured.

    Only a KPI file written after review A1-01 is trusted: it carries `review_not_measured` per model, and
    `n_human_review` there counts runs labelled interactive. Older files are ignored entirely (A3-10).
    """
    if not kpis_path.exists():
        return {}
    models = json.loads(kpis_path.read_text())["kpis"]["time_per_stage"].get("details", {}).get("models", {})
    out: dict[str, float | None] = {}
    for mk, entry in models.items():
        trusted = "review_not_measured" in entry and int(entry.get("n_human_review") or 0) > 0
        out[mk] = (
            entry["median_human_review_s"] / 60 if trusted and "median_human_review_s" in entry else None
        )
    return out


def manual_control_slice(control: dict[str, float] | None) -> dict[str, Any] | None:
    """The time saved on the manual-control slice of M2 only, when both times are measured; never extrapolated."""
    if not control or not control.get("manual_minutes") or control.get("proofline_minutes") is None:
        return None
    saved = 1 - control["proofline_minutes"] / control["manual_minutes"]  # can be negative: Proofline slower
    return {
        "share_of_time_saved_on_the_slice": saved,
        "scope": "one defined slice of M2 (D-049); not scaled up",
    }


# %% [markdown]
# ## 3b. Measured first (S8, D-078)
# Five inputs replace guesses, each labelled:
# 1. **Benchmark (measured):** live runs of every model with code (`runs/R-BENCH-*`, scripted sign-offs): machine
#    minutes per stage, LLM cost per review at the dated list prices, and retries.
# 2. **Manual baseline (brief + assumption):** the brief's 8-12 weeks per validation (elapsed); validator-days by
#    tier (50/25/10, an assumption); the task split from spec 04 §2.3 (gathering 25%, re-testing 25%, drafting 20%,
#    judgement and committee 30%: an assumption).
# 3. **Share absorbed (derived):** for each task, the share of its output Proofline produced in the benchmark runs.
#    Judgement and committee work stay with people (0).
# 4. **Human review left (counted × assumption):** the items a reviewer checks at each gate, counted by code from the
#    runs, times a minutes-per-item range.
# 5. **Simulation:** Monte Carlo over every assumption's range; the headline is the probability Proofline breaks even.

# %%
# MRF_LLM_PROVIDER=deepseek: the test-only provider's runs (R-DSBENCH-*), aggregated apart and never the headline
PROVIDER = os.environ.get("MRF_LLM_PROVIDER", "").strip() or "gemini"
BENCH_PREFIX = "R-BENCH-" if PROVIDER == "gemini" else "R-DSBENCH-"
TASK_SPLIT = {
    "gathering": 0.25,
    "re-testing": 0.25,
    "drafting": 0.20,
    "judgement and committee": 0.30,
}  # assumption
MINUTES_PER_ITEM = (
    3.0,
    6.0,
    15.0,
)  # assumption: low, central, high minutes a reviewer spends per item checked
# assumption: the share of a produced task's effort actually saved; validators still redo or rework part of what an
# agent drafts, so producing a task's output never saves all of it (low, central, high)
REALISATION = (0.5, 0.7, 0.9)
HOURS_PER_DAY = 7.5  # assumption
USD_TO_GBP = 0.79  # assumption: exchange rate, 15 Nov 2026
QUEUE_DAYS_PER_GATE = (0.5, 1.0, 3.0)  # assumption: days a gate waits for its signer (low, central, high)
BRIEF_WEEKS = (8.0, 12.0)  # the brief: 8-12 weeks per validation, elapsed


def _bench_runs(runs_dir: Path = ROOT / "runs") -> list[Path]:
    return sorted(d for d in runs_dir.glob(f"{BENCH_PREFIX}*") if (d / "run.json").exists())


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _median(xs: list[float]) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    mid = len(xs) // 2
    return xs[mid] if len(xs) % 2 else (xs[mid - 1] + xs[mid]) / 2


def _gate_items(run: Path) -> dict[str, int]:
    """What a reviewer checks at each gate in this run, counted from its outputs."""
    inv = _json(run / "inventory.json") or {}
    doc = (run / "model_doc.md").read_text() if (run / "model_doc.md").exists() else ""
    report = (run / "report.md").read_text() if (run / "report.md").exists() else ""
    findings = _json(run / "findings.json") or _json(run / "findings_draft.json") or []
    return {
        "G1": len(inv),  # inventory fields confirmed
        "G2": doc.count("\n## ") + len(_json(run / "drift.json") or []),  # document sections and drift items
        "G3": 2 if (run / "parity.json").exists() else (1 if (run / "parity_state.json").exists() else 0),
        "G4": len(findings) + (1 if findings else 0),  # findings plus the opinion
        "G5": report.count("\n## "),  # report sections
    }


def _produced(run: Path) -> dict[str, float | None]:
    """Share of each manual task's output Proofline produced in this run (judgement and committee: 0)."""
    from mrf.stages.validate import EXPECTED_CHECKS

    inv = _json(run / "inventory.json") or {}
    filled = [k for k, v in inv.items() if v not in (None, "", [], {}) and "OWNER INPUT" not in str(v)]
    metrics = _json(run / "metrics.json")
    cov = (_json(run / "coverage.json") or {}).get("overall") or {}
    docs = (_json(run / "coverage.json") or {}).get("documentation") or {}
    val = (_json(run / "coverage.json") or {}).get("validation") or {}
    counts = {**(docs.get("counts") or {})}
    for k, v in (val.get("counts") or {}).items():
        counts[k] = counts.get(k, 0) + v
    denom = cov.get("denominator")
    return {
        "gathering": len(filled) / len(inv) if inv else None,
        "re-testing": (len({m["metric_id"] for m in metrics}) / len(EXPECTED_CHECKS)) if metrics else None,
        "drafting": ((counts.get("Evidenced", 0) + 0.5 * counts.get("Partial", 0)) / denom)
        if denom
        else None,
        "judgement and committee": 0.0,
    }


def _fallback_calls(run: Path, costs: list[dict[str, Any]]) -> int:
    """Calls answered by a fallback model, not the first choice for their role in config/llm.yaml."""
    cfg = yaml.safe_load((ROOT / "config/llm.yaml").read_text())
    roles = cfg["roles"] if PROVIDER == "gemini" else cfg[PROVIDER]["roles"]
    role_of = {}
    if (run / "outbound.jsonl").exists():
        for line in (run / "outbound.jsonl").read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                role_of[rec["agent"]] = rec.get("role")
    return sum(
        1
        for c in costs
        if role_of.get(c["agent"]) in roles and c.get("model") != roles[role_of[c["agent"]]]["model"]
    )


def benchmark(runs_dir: Path = ROOT / "runs") -> dict[str, Any]:
    """Measured from the live benchmark runs: machine minutes, LLM cost, retries, gate items and produced shares."""
    per_model: dict[str, list[dict[str, Any]]] = {}
    for run in _bench_runs(runs_dir):
        meta = _json(run / "run.json") or {}
        summary = _json(run / "run_summary.json") or {}
        timings = summary.get("timings") or {}
        costs = (
            [json.loads(x) for x in (run / "llm_costs.jsonl").read_text().splitlines() if x.strip()]
            if (run / "llm_costs.jsonl").exists()
            else []
        )
        stages = {k: v for k, v in timings.items() if not k.startswith("G")}
        agents = [c["agent"] for c in costs]
        per_model.setdefault(meta.get("model_key", "?"), []).append(
            {
                "run_id": run.name,
                "completed": bool(summary),
                "machine_minutes": sum(stages.values()) / 60 if stages else None,
                "stage_minutes": {k: v / 60 for k, v in stages.items()},
                "llm_usd": sum(c.get("usd_list_price") or 0 for c in costs),
                "llm_calls": len(costs),
                "llm_calls_unpriced": sum(c.get("usd_list_price") is None for c in costs),
                "retries": len(agents) - len(set(agents)),
                "fallback_calls": _fallback_calls(run, costs),
                "served": sorted({str(c.get("served_version") or c.get("model")) for c in costs}),
                "gate_items": _gate_items(run),
                "produced": _produced(run),
            }
        )
    models = {}
    for mk, all_runs in sorted(per_model.items()):
        rs = [r for r in all_runs if r["fallback_calls"] == 0] or all_runs  # configured models first
        done = [r for r in rs if r["completed"]] or rs
        models[mk] = {
            "runs": len(rs),
            "runs_on_configured_models": sum(r["fallback_calls"] == 0 for r in all_runs),
            "runs_with_fallback": [
                {k: r[k] for k in ("run_id", "machine_minutes", "llm_usd", "fallback_calls", "served")}
                for r in all_runs
                if r["fallback_calls"]
            ],
            "median_machine_minutes": _median([r["machine_minutes"] for r in done]),
            "median_llm_usd": _median([r["llm_usd"] for r in rs]),
            "median_retries": _median([r["retries"] for r in rs]),
            "median_gate_items": {
                g: _median([r["gate_items"][g] for r in done]) for g in ("G1", "G2", "G3", "G4", "G5")
            },
            "median_produced": {t: _median([r["produced"][t] for r in done]) for t in TASK_SPLIT},
            "detail": all_runs,
        }
    return {"label": "measured", "provider": PROVIDER, "source": f"runs/{BENCH_PREFIX}*", "models": models}


def derived_share(
    bench: dict[str, Any], minutes_per_item: float, effort_days: float, realisation: float = REALISATION[1]
) -> dict[str, Any]:
    """Share of one validation's effort absorbed: task weight × produced share × realisation, minus review time."""
    full = [m for m in bench["models"].values() if m["median_produced"]["re-testing"] is not None]
    if not full:
        return {"label": "derived", "share": None, "reason": "no completed benchmark run"}
    produced = {t: _median([m["median_produced"][t] for m in full]) for t in TASK_SPLIT}
    gross = sum(TASK_SPLIT[t] * (produced[t] or 0) for t in TASK_SPLIT) * realisation
    items = _median([sum(v for v in m["median_gate_items"].values() if v) for m in full]) or 0
    review_days = items * minutes_per_item / 60 / HOURS_PER_DAY
    net = max(gross - review_days / effort_days, 0.0) if effort_days else 0.0
    return {"label": "derived", "produced_by_task": produced, "realisation": realisation, "gross_share": gross,
            "review_items": items, "review_days": review_days, "share": net}  # fmt: skip


def simulate(bench: dict[str, Any], n: int = 10_000, seed: int = 42) -> dict[str, Any]:
    """Monte Carlo over every assumption's range (uniform); measured inputs held at their medians."""
    import numpy as np

    rng = np.random.default_rng(seed)
    llm_usd = _median([m["median_llm_usd"] for m in bench["models"].values()]) or 5.0
    nets = np.empty(n)
    for i in range(n):
        scale = rng.uniform(0.5, 1.2)
        effort = tuple(d * scale for d in CENTRAL.effort_days)
        minutes = rng.uniform(MINUTES_PER_ITEM[0], MINUTES_PER_ITEM[2])
        realisation = rng.uniform(REALISATION[0], REALISATION[2])
        shares = []
        for d in effort:
            s = derived_share(bench, minutes, d, realisation)["share"]
            shares.append(s if s is not None else 0.0)
        inp = replace(
            CENTRAL,
            in_scope=rng.uniform(0.3, 0.7),
            effort_days=effort,
            share_absorbed=tuple(shares),
            day_rate_gbp=rng.uniform(400, 700),
            platform_fte=rng.uniform(0.5, 2.0),
            hosting_and_licences_gbp=rng.uniform(20_000, 50_000),
            llm_gbp_per_validation=llm_usd * USD_TO_GBP,
        )
        nets[i] = compute(inp)["net_gbp_per_year"]
    counts, edges = np.histogram(nets, bins=30)
    return {
        "label": "simulation over the assumption ranges",
        "draws": n,
        "seed": seed,
        "probability_break_even": float((nets > 0).mean()),
        "net_gbp_percentiles": {f"p{q}": float(np.percentile(nets, q)) for q in (5, 25, 50, 75, 95)},
        "histogram": {"counts": counts.tolist(), "edges": edges.tolist()},
        "ranges": {
            "in_scope": [0.3, 0.7],
            "effort_scale": [0.5, 1.2],
            "day_rate_gbp": [400, 700],
            "minutes_per_item": [MINUTES_PER_ITEM[0], MINUTES_PER_ITEM[2]],
            "realisation": [REALISATION[0], REALISATION[2]],
            "platform_fte": [0.5, 2.0],
            "hosting_gbp": [20_000, 50_000],
        },  # fmt: skip
    }


def elapsed(bench: dict[str, Any]) -> dict[str, Any]:
    """The brief's 8-12 weeks against measured machine time plus a gate-review scenario (working days)."""
    full = [m for m in bench["models"].values() if m["median_machine_minutes"] is not None]
    machine = _median([m["median_machine_minutes"] for m in full])
    items = _median([sum(v for v in m["median_gate_items"].values() if v) for m in full]) or 0
    out = {"label": "measured machine time + assumed review scenario", "brief_working_days": [w * 5 for w in BRIEF_WEEKS],
           "machine_minutes": machine}  # fmt: skip
    for name, k in (("low", 0), ("central", 1), ("high", 2)):
        review_h = items * MINUTES_PER_ITEM[k] / 60
        out[f"proofline_working_days_{name}"] = (review_h / HOURS_PER_DAY + 5 * QUEUE_DAYS_PER_GATE[k]
                                                 + (machine or 0) / 60 / HOURS_PER_DAY)  # fmt: skip
    return out


# %% [markdown]
# ## 4. Results

# %%

LABELS = {
    "validations_in_scope_per_year": "estimate from assumptions",
    "days_freed_per_year": "estimate from assumptions: validator capacity, not cash",
    "capacity_value_gbp_per_year": "estimate: freed capacity priced at the day rate; cash only if spend falls",
    "net_gbp_per_year": "estimate: capacity value minus cash run costs",
    "one_off_costs_gbp": "estimate: integration, reviews, training, first validation of our own agents",
}


def gbp(x: float) -> str:
    if abs(x) >= 1e6:
        return f"£{x / 1e6:.2f}m"
    return f"£{x / 1e3:.0f}k" if abs(x) >= 1e4 else f"£{x:,.0f}"


def _round(obj: Any) -> Any:
    if isinstance(obj, float):
        return round(obj, 3)
    if isinstance(obj, dict):
        return {k: _round(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_round(v) for v in obj]
    return obj


BENCHMARK_JSON = ROOT / (
    "results/benchmark.json" if PROVIDER == "gemini" else f"results/benchmark_{PROVIDER}.json"
)


def published_benchmark() -> dict[str, Any]:
    """The benchmark aggregates as committed (results/benchmark.json), so a fresh clone reproduces the case."""
    if BENCHMARK_JSON.exists():
        return json.loads(BENCHMARK_JSON.read_text())
    return {"label": "measured", "source": f"runs/{BENCH_PREFIX}*", "models": {}}


def _measured_first() -> dict[str, Any]:
    bench = published_benchmark()
    return {
        "benchmark": bench,
        "task_split": {"label": "assumption (spec 04 §2.3)", "shares": TASK_SPLIT},
        "derived_share_by_tier": {
            str(t): derived_share(bench, MINUTES_PER_ITEM[1], d)
            for t, d in zip(TIERS, CENTRAL.effort_days, strict=True)
        },
        "simulation": simulate(bench),
        "elapsed": elapsed(bench),
    }


def report() -> dict[str, Any]:
    scenarios = {name: compute(inp) for name, inp in (("low", LOW), ("central", CENTRAL), ("high", HIGH))}
    return _round(
        {
            "version": "v2.0, 15 Nov 2026 (S8, D-078)",
            "status": (
                "every figure is labelled: measured (benchmark runs, KPIs), brief, derived, or assumption; the "
                "low/central/high scenarios are kept from v1.1 for comparison, and the simulation is the headline"
            ),
            "labels": LABELS,
            "scenarios": scenarios,
            "inputs": {
                name: asdict(inp) for name, inp in (("low", LOW), ("central", CENTRAL), ("high", HIGH))
            },
            "own_agents_by_tier_from_config": own_agents_by_tier(),
            "sensitivity_net_gbp": sensitivity(),
            "pilot": PILOT,
            **_measured_first(),
            "measured": {
                "review_minutes_per_model": measured_review_minutes(),
                "manual_control_slice": manual_control_slice(MANUAL_CONTROL),
            },
        }
    )


if __name__ == "__main__":
    if _bench_runs():  # refresh the committed aggregates from the benchmark runs on this machine
        bench = benchmark()
        for m in bench["models"].values():
            m.pop("detail", None)  # aggregates only; per-run detail stays in runs/
        BENCHMARK_JSON.write_text(json.dumps(_round(bench), indent=2) + "\n")
        print(f"Wrote {BENCHMARK_JSON.relative_to(ROOT)} from {len(_bench_runs())} benchmark runs")
    if PROVIDER != "gemini":  # a test provider never writes the business case
        raise SystemExit(0)
    out = report()
    s = out["scenarios"]
    print(out["status"] + "\n")
    print("| Per year (estimates) | Low (pessimistic) | Central | High |\n|---|---|---|---|")
    rows = (
        ("Validator capacity freed (days)", lambda c: f"{c['days_freed_per_year']:,.0f}"),
        ("Value of that capacity", lambda c: gbp(c["capacity_value_gbp_per_year"])),
        ("Cash run costs", lambda c: gbp(sum(c["run_costs_gbp_per_year"].values()))),
        ("Net", lambda c: gbp(c["net_gbp_per_year"])),
        ("One-off costs", lambda c: gbp(c["one_off_costs_gbp"])),
        ("Payback", lambda c: f"{c['payback_months']:.0f} months" if c["payback_months"] else "none"),
    )
    for label, fn in rows:
        print(f"| {label} | " + " | ".join(fn(s[k]) for k in ("low", "central", "high")) + " |")
    c = s["central"]
    spike = c["sas_exit_spike"]
    print(
        f"\nCentral: {c['validations_in_scope_per_year']:.0f} validations a year in scope; "
        f"{c['throughput_same_team']:.2f}x throughput with the same team (another reading of the same days); "
        f"Tier 1/2/3 share of the value: {', '.join(f'{x:.0%}' for x in c['freed_by_tier_share'])}."
    )
    print(
        f"SAS exit (one-off, over {spike['over_years']:.0f} years, not annual): about "
        f"{gbp(spike['capacity_value_gbp_one_off'])} of capacity."
    )
    print(
        f"Decision rule: Proofline pays for itself once it absorbs {c['break_even_share_of_in_scope_effort']:.0%} of "
        f"in-scope validator effort ({c['break_even_days_freed_per_year']:,.0f} days a year); the central assumption "
        f"is {c['assumed_share_of_in_scope_effort']:.0%}, and the pilot's go threshold is a 30% fall in hours. "
        f"Almost all costs are fixed (per-validation costs: {gbp(c['per_validation_costs_gbp_per_year'])} a year)."
    )
    print(f"Measured inputs: {out['measured']}")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/business_case.json").write_text(json.dumps(out, indent=2) + "\n")
    print("Wrote results/business_case.json")
