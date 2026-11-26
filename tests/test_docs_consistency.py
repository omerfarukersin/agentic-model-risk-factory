"""The pack's documents say what the code does (quality loop cycle 1: I-19, I-26, I-29, I-33; D-049 to D-052).

Each check fails if a document drifts from the code, the config or the cited run. The README count check needs the
cited run's `metrics.json`: it reads `runs/<run>/` (git-ignored, so absent on a clean clone) or the committed sample
pack `docs/samples/<run>/` (I-57), and skips only when neither exists.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml

from mrf.stages.redevelop import MAX_ATTEMPTS

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """Collapse line wraps and runs of spaces, so a phrase check survives rewrapping."""
    return re.sub(r"\s+", " ", text)


def _cards() -> dict[str, dict]:
    return {c["agent_id"]: c for c in yaml.safe_load(_read("config/agent_cards.yaml"))["agents"]}


def _short(model: str) -> str:
    return model.removeprefix("gemini-")


# --- I-26: licence ---------------------------------------------------------------------------------------------


def test_licence_is_mit_in_the_file_and_the_package_metadata():
    assert _read("LICENSE").startswith("MIT License")
    assert tomllib.loads(_read("pyproject.toml"))["project"]["license"] == "MIT"
    assert "[LICENSE](LICENSE)" in _read("README.md")


# --- I-33 (4, 13): the architecture diagram shows the configured pins --------------------------------------------


@pytest.mark.parametrize(
    ("agent_id", "label"),
    [
        ("discover", "Discover agent"),
        ("document", "Document agent"),
        ("redevelop", "Redevelop agent"),
        ("validator", "Validator agent"),
        ("report", "Report writer"),
    ],
)
def test_architecture_labels_match_the_configured_pins(agent_id: str, label: str):
    roles = yaml.safe_load(_read("config/llm.yaml"))["roles"]
    pin = _short(roles[_cards()[agent_id]["llm_role"]]["model"])
    line = next(x for x in _read("docs/drafts/ARCHITECTURE_draft.md").splitlines() if label in x)
    assert re.search(rf"{re.escape(pin)}(?![\w-])", line), (
        f"{label}: expected the pin {pin} in {line.strip()!r}"
    )


# --- I-19: the Redevelop card claims no loop the stage does not run ----------------------------------------------


def test_redevelop_card_matches_the_stage():
    card = _cards()["redevelop"]
    cap = yaml.safe_load(_read("config/parity.yaml"))["redevelop"]["max_iterations"]
    assert "loop" not in card["autonomy"].lower()
    assert f"{cap} iterations" in card["autonomy"]
    assert f"up to {MAX_ATTEMPTS} attempts" in card["autonomy"]
    assert "propose" not in card["purpose"].lower()  # the fix is deterministic; the LLM explains it


# --- I-33 (8): the README's counts match the run it cites --------------------------------------------------------


def _cited_m1_run() -> str:
    line = next(x for x in _read("README.md").splitlines() if "What the M1 demo shows" in x)
    found = re.search(r"`(R-M1-[A-Za-z0-9-]+)`", line)
    assert found, "the README's M1 table must cite the run its numbers come from"
    return found.group(1)


def test_readme_cites_the_m1_run():
    _cited_m1_run()


def test_readme_counts_match_the_cited_run():
    run = _cited_m1_run()
    path = next(
        (
            p
            for p in (ROOT / "runs" / run / "metrics.json", ROOT / "docs/samples" / run / "metrics.json")
            if p.exists()
        ),
        None,
    )
    if path is None:
        pytest.skip(f"no metrics.json for {run} (runs/ is git-ignored; docs/samples/ arrives with I-57)")
    rows = json.loads(path.read_text())
    boot = sum(1 for r in rows if r.get("ci_low") is not None and "bootstrap" in (r.get("details") or {}))
    wald = sum(1 for r in rows if (r.get("details") or {}).get("ci_method") == "Wald")
    tests = len({r["metric_id"] for r in rows})
    text = _flat(_read("README.md"))
    assert re.search(rf"(?<!\d){len(rows)} results from {tests} tests\b", text)
    assert re.search(
        rf"(?<!\d){boot + wald} with 95% confidence intervals: {boot} bootstrap, {wald} Wald\b", text
    )


def test_readme_headline_numbers_match_the_cited_run():
    """README jury review (item 1): the first screen's numbers are checked against the run the README cites, so a
    headline can never drift from the evidence (the "24 of 26" that no longer reproduced, I-87)."""
    run = _cited_m1_run()
    needed = (
        "metrics.json",
        "coverage.json",
        "parity.json",
    )  # a sample pack without all three skips, never errors
    folder = next(
        (
            p
            for p in (ROOT / "runs" / run, ROOT / "docs/samples" / run)
            if all((p / name).exists() for name in needed)
        ),
        None,
    )
    if folder is None:
        pytest.skip(
            f"no complete run folder for {run} (runs/ is git-ignored; docs/samples/ arrives with I-57)"
        )
    rows = json.loads((folder / "metrics.json").read_text())

    def metric(metric_id: str, name_part: str) -> dict:
        return next(r for r in rows if r["metric_id"] == metric_id and name_part in r["name"])

    flipped, sens = metric("PMA-IMPACT", "Decisions flipped"), metric("SENS-02", "Monotonicity")
    coverage = json.loads((folder / "coverage.json").read_text())["overall"]
    parity = json.loads((folder / "parity.json").read_text())
    reversed_n = parity["runs"]["B"]["iterations"][0]["decisions_reversed"]["n_reversed"]
    text = _flat(_read("README.md"))
    assert f"{int(flipped['value']):,} of {int(flipped['details']['n']):,} decisions" in text
    assert f"{int(reversed_n):,} of {int(flipped['details']['n']):,} decisions" in text
    assert f"{int(sens['value'])} of {int(sens['details']['n']):,} holdout accounts" in text
    assert f"{coverage['evidenced']} of {coverage['denominator']} assessable items" in text


# --- I-20, I-33 (1-7, 9-11): claims the audit found false stay out of the pack -----------------------------------

OVERCLAIMS = {
    "README.md": [
        "proposes the fix",
        "becomes Critical only when a person confirms",
        "a different person from G3",
        "55 with bootstrap",
        "blocks any typed number",
        # README jury v2 (readme-jury-v2.md §6) and D-059: wording that contradicts the record
        "matches the SAS model",
        "role-play by the team",
        "Seeded by the people who built",
        "team-written",
        "team-authored",
        "Signed, evidence-linked SS1/23 validation out",
        "People decide",
    ],
    "docs/drafts/RAI_NOTE_draft.md": [
        "any machine",
        "never challenger models",
        "logs every prompt's contents",
        "typed prompt builder enforces",
        "including numbers written as words, are blocked",
        "and sends nothing",
        "The team wrote the",
    ],
    "docs/drafts/ARCHITECTURE_draft.md": [
        "make every run replayable",
        "cells of at least 20",
        "Every prompt is logged",
    ],
}


@pytest.mark.parametrize("doc", sorted(OVERCLAIMS))
def test_known_overclaims_stay_out_of_the_pack(doc: str):
    text = _flat(_read(doc)).lower()
    found = [p for p in OVERCLAIMS[doc] if p.lower() in text]
    assert not found, f"{doc} still says {found}"


def test_the_ui_sends_no_usage_statistics():
    """I-60: Streamlit sends usage statistics by default; the demo must send nothing anywhere."""
    config_toml = tomllib.loads(_read(".streamlit/config.toml"))
    assert config_toml["browser"]["gatherUsageStats"] is False


def test_no_redevelop_loop_is_claimed_in_the_report_or_the_config():
    """I-61: the Redevelop stage runs a fixed sequence; "loop" survived in the report template and parity.yaml."""
    for rel in ("src/mrf/report/templates/validation_report.md.j2", "config/parity.yaml"):
        assert "Redevelop loop" not in _read(rel), rel


def test_the_readme_has_a_glossary_for_leaders():
    """I-28 (D-025): the judges are digital leaders, so the README explains its terms in plain English."""
    section = _read("README.md").split("## Glossary for leaders", 1)[1].split("\n## ", 1)[0]
    rows = [x for x in section.splitlines() if x.startswith("| ") and not x.startswith("| Term")]
    assert len(rows) >= 15
