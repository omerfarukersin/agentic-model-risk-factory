"""The model repo's settings file, proofline.yaml (docs/drafts/PLATFORM_draft.md §4B).

Threshold overrides change what code rates Red, Amber or Green, so each one names the decision that approved it
(docs/RULES.md rule 5). The file is hashed into the config hash that the independent validator approves at G1.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

SETTINGS_FILE = "proofline.yaml"
LLM_ROLES = ("fast", "strong", "coder", "validator")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ThresholdOverride(_Strict):
    metric: str
    green: str
    amber: str
    decision: str = Field(pattern=r"^D-\d{3,}$")
    reason: str = Field(min_length=1)


class Rules(_Strict):
    """Bank rules that code applies. Each can only make a rating stricter."""

    #: drift category -> minimum severity (Critical, High, Medium, Low, Observation)
    drift_severity: dict[str, str] = Field(default_factory=dict)


class RepoSettings(_Strict):
    version: int = 1
    name: str
    llm: dict[str, str] = Field(default_factory=dict)  # role -> first-choice model
    thresholds: list[ThresholdOverride] = Field(default_factory=list)
    #: the bank's revalidation policy: tier -> months between validations. No default: it is the bank's to set.
    revalidation_months: dict[int, int] = Field(default_factory=dict)
    due_soon_days: int = Field(default=90, ge=0)
    #: target length of a review in days; a review is late to start once the due date is closer than this.
    #: Unset: the median of past reviews is used.
    review_target_days: int | None = Field(default=None, ge=1)
    rules: Rules = Field(default_factory=Rules)

    def model_post_init(self, _context: Any) -> None:
        unknown = set(self.llm) - set(LLM_ROLES)
        if unknown:
            raise ValueError(
                f"unknown LLM roles in {SETTINGS_FILE}: {sorted(unknown)}; use {list(LLM_ROLES)}"
            )


def load_settings(repo: Path) -> RepoSettings:
    path = Path(repo) / SETTINGS_FILE
    if not path.exists():
        return RepoSettings(name=Path(repo).name)
    return RepoSettings.model_validate(yaml.safe_load(path.read_text()) or {})


def settings_hash(repo: Path) -> str | None:
    path = Path(repo) / SETTINGS_FILE
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def apply_threshold_overrides(thresholds: dict[str, Any], settings: RepoSettings) -> dict[str, Any]:
    """thresholds.yaml with the repo's bands applied; each changed entry records its decision."""
    if not settings.thresholds:
        return thresholds
    data = copy.deepcopy(thresholds)
    metrics = data.get("metrics", {})
    for o in settings.thresholds:
        if o.metric not in metrics:
            raise ValueError(f"{SETTINGS_FILE}: '{o.metric}' is not a metric in config/thresholds.yaml")
        if "green" not in metrics[o.metric]:
            raise ValueError(f"{SETTINGS_FILE}: '{o.metric}' has no bands to override")
        metrics[o.metric] = {
            **metrics[o.metric],
            "green": o.green,
            "amber": o.amber,
            "label": "J",
            "source": f"{SETTINGS_FILE} override, {o.decision}: {o.reason}",
        }
    return data
