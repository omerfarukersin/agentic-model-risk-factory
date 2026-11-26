"""The model repo connection: settings file, threshold overrides, model listing and config hash."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from mrf import config
from mrf.ingest import list_models
from mrf.repo.settings import RepoSettings, ThresholdOverride, apply_threshold_overrides, load_settings

GINI = "DISC-01.gini.behavioural"  # a metric with bands in config/thresholds.yaml


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "models").mkdir()
    shutil.copytree(config.LEGACY_DIR / "m2_german_r", tmp_path / "models" / "m2_german_r")
    monkeypatch.setenv("MRF_MODEL_REPO", str(tmp_path))
    config.env.cache_clear()
    yield tmp_path
    monkeypatch.delenv("MRF_MODEL_REPO")
    config.env.cache_clear()


def test_no_repo_keeps_legacy_models() -> None:
    assert config.model_repo() is None
    assert set(list_models()) == {"m1", "m2", "m3", "m9"}


def test_repo_lists_its_own_models(repo: Path) -> None:
    assert list_models() == {"m2": repo / "models" / "m2_german_r"}
    assert config.data_root() == repo.resolve()


def test_missing_settings_file_gives_defaults(repo: Path) -> None:
    s = load_settings(repo)
    assert s.llm == {} and s.thresholds == []


def test_unknown_llm_role_is_refused() -> None:
    with pytest.raises(ValidationError, match="unknown LLM roles"):
        RepoSettings(name="x", llm={"planner": "some-model"})


def test_override_needs_a_decision() -> None:
    with pytest.raises(ValidationError):
        ThresholdOverride(metric=GINI, green=">= 0.5", amber=">= 0.4", decision="", reason="r")


def test_override_is_applied_and_sourced() -> None:
    base = config.load_yaml("thresholds.yaml")
    assert GINI in base["metrics"] and "green" in base["metrics"][GINI]
    o = ThresholdOverride(
        metric=GINI, green=">= 0.5", amber=">= 0.4", decision="D-101", reason="Committee bar"
    )
    out = apply_threshold_overrides(base, RepoSettings(name="x", thresholds=[o]))
    assert out["metrics"][GINI]["green"] == ">= 0.5"
    assert "D-101" in out["metrics"][GINI]["source"]
    assert base["metrics"][GINI]["green"] != ">= 0.5"  # the original is untouched


def test_override_of_unknown_metric_is_refused() -> None:
    o = ThresholdOverride(metric="NOPE-99", green=">= 0.5", amber=">= 0.4", decision="D-101", reason="r")
    with pytest.raises(ValueError, match="not a metric"):
        apply_threshold_overrides(config.load_yaml("thresholds.yaml"), RepoSettings(name="x", thresholds=[o]))


def test_settings_change_the_config_hash(repo: Path) -> None:
    before = config.config_hash("thresholds.yaml", "parity.yaml")
    (repo / "proofline.yaml").write_text("name: test\nllm: {strong: other-model}\n")
    assert config.config_hash("thresholds.yaml", "parity.yaml") != before


def test_review_target_is_optional_and_positive() -> None:
    assert RepoSettings(name="x").review_target_days is None
    assert RepoSettings(name="x", review_target_days=30).review_target_days == 30
    with pytest.raises(ValidationError):
        RepoSettings(name="x", review_target_days=0)
