"""The team: who signs which gate, by ordered rules (D-062)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from mrf.repo.team import Person, Rule, Team, assign, load_team, save_team
from mrf.schemas import Role

MD, IV, AP = Role.MD, Role.IV, Role.AP


def _team() -> Team:
    return Team(
        people=[
            Person(name="Dev", roles=[MD]),
            Person(name="Ana", roles=[MD]),
            Person(name="Val", roles=[IV]),
            Person(name="Vic", roles=[IV]),
            Person(name="Owen"),
        ],
        owners={"m1": "Owen"},
        rules=[
            Rule(role=MD, person="Ana", language="SAS", gate="G3"),
            Rule(role=MD, person="Dev"),
            Rule(role=IV, person="Vic", tier=1),
            Rule(role=IV, person="Val"),
        ],
    )


def test_first_matching_rule_wins() -> None:
    t = _team()
    assert assign(t, "G1", "m1", 1, "sas") == {"model_developer": "Dev", "independent_validator": "Vic"}
    assert assign(t, "G3", "m1", 1, "sas") == {"model_developer": "Ana"}
    assert assign(t, "G3", "m2", 2, "r") == {"model_developer": "Dev"}
    assert assign(t, "G4", "m2", 2, "r") == {"independent_validator": "Val"}
    assert assign(t, "G5", "m1", 1, "sas") == {}  # no rule for the approver: left unassigned


def test_whoever_signed_g3_is_never_assigned_g4() -> None:
    signed = [{"gate": "G3", "decision": "approve", "reviewer": "vic"}]
    assert assign(_team(), "G4", "m1", 1, "sas", signed) == {"independent_validator": "Val"}


@pytest.mark.parametrize(
    "change, error",
    [
        ({"owners": {"m1": "Nobody"}}, "not on the team"),
        ({"rules": [Rule(role=IV, person="Dev")]}, "does not hold the role"),
        ({"rules": [Rule(role=AP, person="Ana", gate="G3")]}, "does not hold the role"),
        ({"owners": {}, "rules": [Rule(role=MD, person="Dev", gate="G4")]}, "does not sign G4"),
        ({"people": [Person(name="Dev"), Person(name="dev")]}, "share a name"),
        ({"rules": [Rule(role=MD, person="")]}, "choose who it assigns"),
    ],
)
def test_an_inconsistent_team_is_refused(change: dict, error: str) -> None:
    with pytest.raises(ValidationError, match=error):
        Team.model_validate({**_team().model_dump(), **change})


def test_a_person_holds_one_role() -> None:
    with pytest.raises(ValidationError, match="more than one role"):
        Person(name="Ana", roles=[MD, IV])


def test_saved_and_loaded(tmp_path: Path) -> None:
    db = tmp_path / "team.db"
    assert load_team(db) == Team()
    save_team(_team(), db)
    assert load_team(db) == _team()
