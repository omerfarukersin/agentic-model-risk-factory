"""M1 legacy model: manifest, prepared data, frozen baseline, answer key and R-twin regeneration."""

from __future__ import annotations

import hashlib
import importlib.util
import re
import shutil
import subprocess
import sys
import typing
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest
import yaml

from mrf.schemas import DriftFinding, LegacyModelManifest, Severity

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "legacy_models" / "m1_cc_pd_sas"
PREPARED = ROOT / "data" / "prepared" / "m1_taiwan_prepared.csv"
PREPARED_SHA256 = "a97ac03f858d8d790927dd31c019ee04d391c5a6ee3d617501f348be5a1ae5b2"
ANSWER_KEY = ROOT / "tests" / "fixtures" / "drift" / "m1_answer_key.yaml"
PROVISIONAL = "provisional baseline from the R twin until the SAS ODA run (D-022)"


def _load_script(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def baseline_script() -> ModuleType:
    return _load_script("proofline_baseline_script", ROOT / "scripts" / "baseline.py")


@pytest.fixture(scope="module")
def manifest() -> LegacyModelManifest:
    return LegacyModelManifest.model_validate(yaml.safe_load((MODEL_DIR / "model.yaml").read_text()))


@pytest.fixture(scope="module")
def answer_key() -> dict:
    return yaml.safe_load(ANSWER_KEY.read_text())


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------------------------- manifest
def test_manifest_validates_and_points_at_real_files(manifest: LegacyModelManifest) -> None:
    raw = yaml.safe_load((MODEL_DIR / "model.yaml").read_text())
    assert "notes" not in raw  # C16: author notes live in the answer key, never in model.yaml
    assert manifest.id == "m1" and manifest.inventory_id == "CR-PD-0001"
    assert manifest.ingest.language == "sas" and manifest.ingest.run.engine == "sas_oda"
    assert manifest.ingest.entrypoint == "code/m1_pd_scorecard.sas"
    for rel in [*manifest.ingest.code_files, *manifest.ingest.docs, manifest.ingest.data_dictionary]:
        assert (MODEL_DIR / rel).is_file(), rel
    data = manifest.ingest.data[0]
    assert data.path == "data/prepared/m1_taiwan_prepared.csv" and data.rows == 30000
    assert data.sha256 == PREPARED_SHA256
    assert manifest.ingest.target.column == "BAD_FLAG"
    assert manifest.fairness is not None and manifest.fairness.min_cell == 20  # C13
    base = manifest.ingest.baseline
    assert base is not None and base.decision_positive == "APPROVE"
    for rel in base.files.values():
        assert (MODEL_DIR / base.dir / rel).is_file(), rel


def test_data_dictionary_covers_every_input_column() -> None:
    dictionary = pd.read_csv(MODEL_DIR / "data_dictionary.csv")
    assert list(dictionary.columns) == ["column", "type", "meaning", "allowed_values"]
    assert list(dictionary.column) == list(pd.read_csv(PREPARED, nrows=0).columns)


# --------------------------------------------------------------------------------------------- data
def test_prepared_data_hash_and_splits() -> None:
    assert _sha256(PREPARED) == PREPARED_SHA256
    df = pd.read_csv(PREPARED)
    assert df.shape == (30000, 27) and df.ID.is_unique
    assert df.SPLIT.value_counts().to_dict() == {"DEV": 18000, "HOLDOUT": 6000, "OOT": 6000}
    assert round(df.loc[df.SPLIT == "DEV", "BAD_FLAG"].mean(), 4) == 0.2051


def test_sources_registry_and_get_data_check() -> None:
    get_data = _load_script("proofline_get_data", ROOT / "data" / "get_data.py")
    entry = get_data.load_registry()["prepared"]["m1"]
    assert entry["output"] == "data/prepared/m1_taiwan_prepared.csv" and entry["sha256"] == PREPARED_SHA256
    source = get_data.load_registry()["sources"]["uci_350"]
    assert source["licence"] == "CC-BY-4.0" and "10.24432/C55S3H" in source["citation"]
    assert get_data.main(["m1", "--check"]) == 0  # verifies the committed file; no network


@pytest.mark.skipif(not (ROOT / "data/raw/uci_350/data.csv").exists(), reason="raw UCI file not downloaded")
def test_prepare_m1_reproduces_the_committed_file(tmp_path: Path) -> None:
    out = tmp_path / "m1.csv"
    cmd = [sys.executable, "-I", "data/prepare_m1.py", "data/raw/uci_350/data.csv", str(out)]
    subprocess.run(cmd, cwd=ROOT, check=True)
    assert _sha256(out) == PREPARED_SHA256


# --------------------------------------------------------------------------------------------- baseline
def test_baseline_sha256sums_and_manifest_digest_verify(baseline_script: ModuleType) -> None:
    assert baseline_script.verify("m1") == []
    listed = baseline_script.parse_sums(MODEL_DIR / "baseline" / "SHA256SUMS")
    for name in (
        "coefficients.csv",
        "scored.csv",
        "bins.csv",
        "scaling.json",
        "score_bands.csv",
        "RUNINFO.yaml",
    ):
        assert name in listed
    assert any(name.startswith("logs/") for name in listed)


def test_runinfo_discloses_the_engine() -> None:
    info = yaml.safe_load((MODEL_DIR / "baseline" / "RUNINFO.yaml").read_text())
    assert info["inputs"][0]["sha256"] == PREPARED_SHA256
    assert info["rows"] == {"scored": 30000, "DEV": 18000, "HOLDOUT": 6000, "OOT": 6000}
    assert info["coefficients"] == 13
    if "emulation" in info["engine"]:
        assert info["status"] == PROVISIONAL
    else:  # after the SAS ODA run (README steps 9-10)
        assert "SAS" in info["engine"] and "SAS software" in info["attribution"]


def test_baseline_agrees_with_code_constants_and_data(baseline_script: ModuleType, manifest) -> None:
    assert baseline_script.check_m1(manifest, MODEL_DIR) == []


def test_baseline_columns_match_the_manifest(manifest: LegacyModelManifest) -> None:
    scored = pd.read_csv(MODEL_DIR / "baseline" / "scored.csv", nrows=5)
    cols = manifest.ingest.baseline.columns
    for key in (
        "id",
        "split",
        "linear_predictor",
        "p_event",
        "p_event_final",
        "score",
        "band",
        "decision",
        "override",
    ):
        assert cols[key] in scored.columns, key
    assert len([c for c in scored.columns if c.startswith(cols["woe_prefix"])]) == 12


# --------------------------------------------------------------------------------------------- answer key
REQUIRED_SEED_FIELDS = {
    "id",
    "type",
    "category",
    "doc_says",
    "code_shows",
    "doc_locator",
    "code_locator",
    "expected_finding",
    "expected_severity",
    "ss123",
    "match_rule",
}


def _check_locator(loc: dict) -> None:
    at, quote = loc["at"], loc["quote"]
    m = re.fullmatch(r"([^#\s]+)#L(\d+)(?:-L(\d+))?", at)
    if m is None:
        # descriptive locator, e.g. "data_dictionary.csv (row BAD_FLAG)": the quote must be in the file
        path = MODEL_DIR / at.split()[0]
        assert path.is_file(), at
        assert quote in path.read_text(), (at, quote)
        return
    path = MODEL_DIR / m.group(1)
    lines = path.read_text().splitlines()
    first, last = int(m.group(2)), int(m.group(3) or m.group(2))
    assert quote in "\n".join(lines[first - 1 : last]), (at, quote)


def test_answer_key_is_well_formed(answer_key: dict) -> None:
    assert answer_key["model_id"] == "m1" and answer_key["seed_count"] == 6
    seeds = answer_key["seeds"]
    assert len(seeds) == 6 and len({s["id"] for s in seeds}) == 6
    categories = set(typing.get_args(DriftFinding.model_fields["category"].annotation))
    severities = {s.value for s in Severity}
    for seed in seeds:
        assert REQUIRED_SEED_FIELDS <= seed.keys(), seed["id"]
        assert re.fullmatch(r"M1-S\d", seed["id"])
        assert seed["category"] in categories and set(seed.get("also_matches", [])) <= categories
        assert seed["expected_severity"] in severities
        assert seed["doc_locator"] and seed["code_locator"]
        for loc in [*seed["doc_locator"], *seed["code_locator"]]:
            _check_locator(loc)
    by_id = {s["id"]: s for s in seeds}
    # The three seeds BLUEPRINT §4 names: AGE as a direct input, the 15% PMA overlay, the cut-off drift
    assert "AGE" in by_id["M1-S1"]["code_shows"] and by_id["M1-S1"]["owner_input_required"] is True
    assert by_id["M1-S1"]["expected_severity"] == "Medium"  # C11: AGE used directly -> Medium + OWNER INPUT
    assert "1.15" in by_id["M1-S4"]["code_shows"] and "31DEC2021" in by_id["M1-S4"]["code_shows"]
    assert "540" in by_id["M1-S5"]["doc_says"] and "520" in by_id["M1-S5"]["code_shows"]
    assert {s["id"] for s in answer_key["not_drift_seeds"]} == {"M1-T1", "M1-F1"}


# --------------------------------------------------------------------------------------------- no hints (D-015)
HINT_RE = re.compile(
    r"(?i)(descending|event\s*=|p\s*\(\s*good\s*\)|p_good|prob(ability)?\s+model(l)?ed|1\s*-\s*bad_flag"
    r"|answer[\s_]key|tests/fixtures|planted|seeded|drift seed)"
)


def test_agent_visible_files_carry_no_trap_hints() -> None:
    """Everything an agent reads in the model folder, except engine logs (SAS writes its own NOTEs there)."""
    checked = 0
    for path in MODEL_DIR.rglob("*"):
        rel = path.relative_to(MODEL_DIR).as_posix()
        if not path.is_file() or rel.startswith("baseline/logs/") or path.name in ("SHA256SUMS",):
            continue
        text = path.read_text(errors="replace")
        if path.suffix == ".csv" and path.stat().st_size > 100_000:
            text = text.splitlines()[0]  # large numeric exports: only the header carries words
        hit = HINT_RE.search(text)
        assert hit is None, f"{rel}: {hit.group(0)!r}"
        checked += 1
    assert checked >= 10


# --------------------------------------------------------------------------------------------- R twin
@pytest.mark.needs_r
@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript is not on PATH")
def test_r_twin_regenerates_the_baseline(baseline_script: ModuleType, tmp_path: Path) -> None:
    info = yaml.safe_load((MODEL_DIR / "baseline" / "RUNINFO.yaml").read_text())
    diffs = baseline_script.triangulate("m1")
    assert diffs["coef_terms_matched"] == 13 and diffs["rows_matched"] == 30000
    if "emulation" in info["engine"]:  # the baseline IS the twin: regeneration must be exact
        assert diffs["coef_max_abs_diff"] <= 1e-10 and diffs["PD_max_abs_diff"] <= 1e-12
        assert diffs["woe_max_abs_diff"] == 0
        assert all(diffs[f"{c}_mismatches"] == 0 for c in ("SCORE", "BAND", "DECISION", "OVR_CODE"))
    else:  # SAS baseline: triangulation per spec 02 §4.2 (G3: GCONV vs R's epsilon)
        assert diffs["PD_max_abs_diff"] <= 1e-6 and diffs["DECISION_mismatches"] == 0
