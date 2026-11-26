"""Seed a review history: ten backdated reviews, so the Value page has review times to show.

The reviewed models are fictional and have no folder in the model repo, so they appear on no page: the runs are
marked mode "demo", count only in the portfolio metrics, and are left out of the Reviews page and the registry.
They hold sign-off times, an opinion and findings. No metrics, so no invented test results.
Sign-offs follow the demo team's rules (scripts/demo_team.py) and stay out of the audit log.
Needs a connected model repo (MRF_MODEL_REPO); replaces earlier demo runs.

    MRF_MODEL_REPO=../proofline-demo-bank uv run python scripts/demo_portfolio.py
"""

from __future__ import annotations

import json
import random
import shutil
from datetime import datetime, time, timedelta
from pathlib import Path

from mrf import config

OPINIONS = {
    "fit_for_use": "Fit for use",
    "fit_with_conditions": "Fit with conditions",
    "fit_for_restricted_use": "Fit for restricted use",
}

# Who signed each role, by the demo team's rules (scripts/demo_team.py)
SIGNERS = {
    "model_developer": "Jose Anaya",
    "independent_validator": "Omer Ersin",
    "approver": "Ganavi Karthikeyan",
}

# Findings by opinion: an opinion never sits above its findings (no High under "Fit for use")
FINDINGS = {
    "fit_for_use": [("Low", "Monitoring report lacks an owner sign-off date")],
    "fit_with_conditions": [
        ("High", "Manual override rule in code is not in the model document"),
        ("Medium", "Stability monitoring runs quarterly, policy asks for monthly"),
    ],
    "fit_for_restricted_use": [
        ("High", "Performance on the most recent cohort is below the amber threshold"),
        ("High", "Segment for new-to-bank customers is outside the development sample"),
    ],
}

MODELS = [
    {
        "id": "m4",
        "inventory_id": "CR-LGD-0004",
        "name": "Residential mortgage LGD model",
        "language": "sas",
        "model_type": "Two-stage regression (cure and severity)",
        "materiality": 3,
        "complexity": 2,
        "intended_use": "Loss given default for the residential mortgage book",
        "reviews": [
            ("2024-05-21", "fit_with_conditions"),
            ("2025-05-13", "fit_with_conditions"),
            ("2026-05-14", "fit_for_use"),
        ],
    },
    {
        "id": "m5",
        "inventory_id": "CR-PD-0005",
        "name": "SME probability of default",
        "language": "r",
        "model_type": "Logistic regression scorecard (WoE)",
        "materiality": 2,
        "complexity": 2,
        "intended_use": "Origination and annual review of small business lending",
        "reviews": [("2023-02-14", "fit_with_conditions"), ("2025-03-10", "fit_for_use")],
    },
    {
        "id": "m6",
        "inventory_id": "BS-ATT-0006",
        "name": "Retail deposit attrition model",
        "language": "python",
        "model_type": "Survival model (Cox)",
        "materiality": 1,
        "complexity": 2,
        "intended_use": "Behavioural life of non-maturity deposits for liquidity planning",
        "reviews": [("2022-06-01", "fit_for_use")],
    },
    {
        "id": "m7",
        "inventory_id": "CR-COL-0007",
        "name": "Credit card collections roll rate",
        "language": "sas",
        "model_type": "Markov transition matrix",
        "materiality": 2,
        "complexity": 2,
        "intended_use": "Collections strategy and staffing for credit cards",
        "reviews": [("2023-01-17", "fit_for_restricted_use"), ("2025-01-22", "fit_with_conditions")],
    },
    {
        "id": "m8",
        "inventory_id": "FR-APP-0008",
        "name": "Card application fraud score",
        "language": "python",
        "model_type": "Gradient boosting classifier",
        "materiality": 3,
        "complexity": 3,
        "intended_use": "Fraud screening of new credit card applications",
        "reviews": [("2024-12-04", "fit_with_conditions"), ("2025-12-02", "fit_for_use")],
    },
]


def tier(materiality: int, complexity: int) -> int:
    product = materiality * complexity
    return 1 if product >= 6 else 2 if product >= 3 else 3


# Business days each stage takes once Proofline is in use (about three weeks end to end), and how much longer each
# took in the manual process before it: documentation and validation were the slow stages. Reviews released during
# the adoption window blend the two, so review time falls from about seven weeks to three.
STAGE_DAYS = {"G1": 1, "G2": 2, "G3": 4, "G4": 4, "G5": 3}
MANUAL = {"G1": 2.0, "G2": 6.0, "G3": 1.5, "G4": 2.5, "G5": 1.5}
ADOPTION = (datetime(2024, 9, 1).astimezone(), datetime(2025, 9, 1).astimezone())
HOURS = {"G1": 11, "G2": 15, "G3": 12, "G4": 14, "G5": 16}


def schedule(released: datetime) -> tuple[dict[str, tuple[int, int]], int]:
    """(business days before the release, hour) for each gate's sign-off, and the review's length in business days."""
    a, b = ADOPTION
    done = min(max((released - a) / (b - a), 0.0), 1.0)
    days = {g: max(1, round(n * (MANUAL[g] * (1 - done) + done))) for g, n in STAGE_DAYS.items()}
    # Validator availability varies from review to review; seeded by the date, so a re-run gives the same history
    days["G4"] = max(2, days["G4"] + random.Random(released.date().isoformat()).randint(-2, 3))
    out, before = {}, 0
    for g in reversed(STAGE_DAYS):
        out[g] = (before, HOURS[g])
        before += days[g]
    return {g: out[g] for g in STAGE_DAYS}, before


def workdays_before(d: datetime, n: int) -> datetime:
    while n:
        d -= timedelta(days=1)
        n -= d.weekday() < 5
    return d


SENT_BACK = {
    "G2": "Section 5 still lists the old characteristics; regenerate it from the code.",
    "G4": "The override finding needs the code reference before I can confirm it.",
}


def write_run(runs: Path, m: dict, t: int, day: str, opinion: str, first: bool) -> None:
    who = SIGNERS
    released = datetime.combine(datetime.fromisoformat(day).date(), time(16, 10)).astimezone()
    stages, length = schedule(released)
    start = workdays_before(released, length).replace(hour=9, minute=30)
    run_id = f"D{day.replace('-', '')}-{m['id']}"
    d = runs / run_id
    d.mkdir(parents=True)

    def at(before: int, hour: int) -> str:
        return workdays_before(released, before).replace(hour=hour, minute=0).isoformat()

    def entry(g: str, r: str, decision: str, when: str, comment: str | None = None) -> dict:
        return {
            "gate": g,
            "role": r,
            "reviewer": who[r],
            "decision": decision,
            "comment": comment,
            "at": when,
        }

    roles = {
        "G1": ["model_developer", "independent_validator"],
        "G2": ["model_developer"],
        "G3": ["model_developer"],
        "G4": ["independent_validator"],
        "G5": ["approver"],
    }
    signoffs = []
    for g, (days, hour) in stages.items():
        # The first review of a model sends the document back once; a review with conditions sends G4 back once
        if (g == "G2" and first) or (g == "G4" and opinion != "fit_for_use"):
            signoffs.append(entry(g, roles[g][0], "reject", at(days + 2, hour), SENT_BACK[g]))
        for k, r in enumerate(roles[g]):
            signoffs.append(entry(g, r, "approve", at(days, hour + 3 * k)))
    signoffs[-1]["at"] = released.isoformat()
    files = {
        "run.json": {
            "run_id": run_id,
            "model_key": m["id"],
            "mode": "demo",
            "started_at": start.isoformat(),
            "approvals": "demo seed (scripts/demo_portfolio.py)",
            "model_repo": config.model_repo().name,
            "signoffs": signoffs,
        },
        "inventory.json": {
            "model_key": m["id"],
            "inventory_id": m["inventory_id"],
            "name": m["name"],
            "model_type": m["model_type"],
            "language": m["language"],
            "intended_use": m["intended_use"],
            "materiality": m["materiality"],
            "complexity": m["complexity"],
            "tier": t,
        },
        "opinion.json": {
            "chosen": opinion,
            "label": OPINIONS[opinion],
            "reviewer": who["independent_validator"],
            "role_label": "independent validator",
        },
        "findings.json": [
            {
                "id": f"F-{i:02d}",
                "model_key": m["id"],
                "severity": sev,
                "title": title,
                "description": title + ".",
                "evidence_ids": [],
                "ss123_refs": [],
                "recommendation": "",
                "status": "accepted",
            }
            for i, (sev, title) in enumerate(FINDINGS[opinion], 1)
        ],
        "drift.json": [],
    }
    files["run_summary.json"] = {
        "run_id": run_id,
        "model": m["id"],
        "mode": "demo",
        "opinion": files["opinion.json"],
        "report": {"released_by": who["approver"], "released_at": released.isoformat()},
    }
    for name, data in files.items():
        (d / name).write_text(json.dumps(data, indent=1))


def main() -> None:
    repo = config.model_repo()
    if repo is None:
        raise SystemExit("Connect a model repo first: MRF_MODEL_REPO=../proofline-demo-bank")
    runs = config.runs_dir()
    for d in runs.glob("D*-m*"):
        if json.loads((d / "run.json").read_text()).get("mode") == "demo":
            shutil.rmtree(d)
    for m in MODELS:
        t = tier(m["materiality"], m["complexity"])
        for i, (day, opinion) in enumerate(m["reviews"]):
            write_run(runs, m, t, day, opinion, first=i == 0)
    print(f"Seeded {sum(len(m['reviews']) for m in MODELS)} reviews")


if __name__ == "__main__":
    main()
