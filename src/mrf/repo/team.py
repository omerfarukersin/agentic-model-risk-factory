"""The team: people who sign gates, model owners, and the rules that assign a gate to a person (D-062).

Kept in a local SQLite file (``team.db``, git-ignored) rather than in proofline.yaml: names stay off git and out of
every LLM prompt, and editing the team does not change the settings hash that the independent validator approves at
G1. Assignment only routes work. It never signs: the pipeline still checks every sign-off (roles, separation of
duties), and anyone holding the role can sign, with the form flagging that they are not the assignee.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from mrf import config
from mrf.schemas import GATE_ROLES, Gate, Role

TEAM_DB: Path | None = None  # tests may point this elsewhere; else the workspace's team.db


class Person(BaseModel):
    """One role at most; none for a model owner who signs nothing."""

    name: str = Field(min_length=1)
    roles: list[Role] = []

    @model_validator(mode="after")
    def _strip(self) -> Person:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("a person needs a name")
        if len(self.roles) > 1:  # separation of duties: a developer never validates their own work (D-069)
            raise ValueError(f"{self.name} holds more than one role; give each person one role")
        return self


class Rule(BaseModel):
    """First matching rule wins. Empty filters match anything."""

    role: Role
    person: str
    gate: Gate | None = None
    model_key: str | None = None
    tier: int | None = None
    language: str | None = None


class Team(BaseModel):
    people: list[Person] = []
    owners: dict[str, str] = {}  # model key -> person
    rules: list[Rule] = []

    @model_validator(mode="after")
    def _consistent(self) -> Team:
        names = [p.name for p in self.people]
        if len(set(n.lower() for n in names)) != len(names):
            raise ValueError("two people share a name")
        roles = {p.name: set(p.roles) for p in self.people}
        for model, owner in self.owners.items():
            if owner not in roles:
                raise ValueError(f"the owner of {model}, {owner}, is not on the team")
        for i, r in enumerate(self.rules, 1):
            if not r.person:
                raise ValueError(f"rule {i}: choose who it assigns")
            if r.person not in roles:
                raise ValueError(f"rule {i}: {r.person} is not on the team")
            if r.role not in roles[r.person]:
                raise ValueError(f"rule {i}: {r.person} does not hold the role {r.role.value}")
            if r.gate and r.role not in GATE_ROLES[r.gate]:
                raise ValueError(f"rule {i}: {r.role.value} does not sign {r.gate.value}")
        return self


def _connect(path: Path | None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or TEAM_DB or config.team_db())
    conn.execute(
        "CREATE TABLE IF NOT EXISTS team (id INTEGER PRIMARY KEY CHECK (id = 1), body TEXT NOT NULL)"
    )
    return conn


def load_team(path: Path | None = None) -> Team:
    with _connect(path) as conn:
        row = conn.execute("SELECT body FROM team WHERE id = 1").fetchone()
    return Team.model_validate_json(row[0]) if row else Team()


def save_team(team: Team, path: Path | None = None) -> Team:
    conn = _connect(path)
    with conn:
        conn.execute("INSERT OR REPLACE INTO team (id, body) VALUES (1, ?)", (team.model_dump_json(),))
    conn.close()
    return team


def assign(
    team: Team,
    gate: Gate | str,
    model_key: str,
    tier: int | None,
    language: str | None,
    approvals: list[dict[str, Any]] | None = None,
) -> dict[str, str]:
    """Who each role at `gate` is assigned to, by the first matching rule. A role with no match is left out.

    Separation of duties (C14) is applied here too: whoever signed G3 is never assigned G4.
    """
    gate = Gate(gate)
    excluded: set[str] = set()
    if gate == Gate.G4:
        excluded = {
            str(a.get("reviewer", "")).strip().lower()
            for a in approvals or []
            if a.get("gate") == Gate.G3.value and a.get("decision") != "reject"
        }
    lang = (language or "").lower()
    out: dict[str, str] = {}
    for role in GATE_ROLES[gate]:
        for r in team.rules:
            if (
                r.role == role
                and r.gate in (None, gate)
                and r.model_key in (None, model_key)
                and r.tier in (None, tier)
                and (r.language is None or r.language.lower() == lang)
                and r.person.lower() not in excluded
            ):
                out[role.value] = r.person
                break
    return out
