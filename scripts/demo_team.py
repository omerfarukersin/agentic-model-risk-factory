"""Load the demo team into team.db (D-062): the four team members, one per role, the last as every model's owner.
Replaces the current team.

    uv run python scripts/demo_team.py
"""

from __future__ import annotations

from mrf.repo.team import Person, Rule, Team, save_team
from mrf.schemas import Role

MD, IV, AP = Role.MD, Role.IV, Role.AP

DEMO_TEAM = Team(
    people=[
        Person(name="Jose Anaya", roles=[MD]),
        Person(name="Omer Ersin", roles=[IV]),
        Person(name="Ganavi Karthikeyan", roles=[AP]),
        Person(name="Mehmet Gezgic"),  # model owner: kept in the loop, signs nothing
    ],
    owners={key: "Mehmet Gezgic" for key in ("m1", "m2", "m3", "m9")},
    rules=[
        Rule(role=MD, person="Jose Anaya"),
        Rule(role=IV, person="Omer Ersin"),
        Rule(role=AP, person="Ganavi Karthikeyan"),
    ],
)

if __name__ == "__main__":
    save_team(DEMO_TEAM)
    print(
        f"Saved {len(DEMO_TEAM.people)} people, {len(DEMO_TEAM.owners)} owners, {len(DEMO_TEAM.rules)} rules"
    )
