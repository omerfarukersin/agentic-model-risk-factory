"""Shared data contracts for Proofline (docs/BLUEPRINT.md §3, contracts C1–C17).

Every module imports its cross-module types from here. Changing anything in this file needs a
docs/DECISIONS.md entry, because code, prompts, tests and slides all depend on it.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# --------------------------------------------------------------------------------------------
# Enumerations (C2–C6, C9, C10)
# --------------------------------------------------------------------------------------------


class Severity(StrEnum):
    """C4: finding severity, most severe first."""

    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    OBSERVATION = "Observation"


SEVERITY_ORDER: list[Severity] = list(Severity)


class Opinion(StrEnum):
    """C5: validation opinion, most lenient first."""

    FIT_FOR_USE = "fit_for_use"
    FIT_WITH_CONDITIONS = "fit_with_conditions"
    FIT_FOR_RESTRICTED_USE = "fit_for_restricted_use"
    NOT_FIT = "not_fit"


OPINION_STRICTNESS: dict[Opinion, int] = {op: i for i, op in enumerate(Opinion)}


class CoverageLabel(StrEnum):
    """C6: SS1/23 coverage labels. Never write 'compliant'."""

    EVIDENCED = "Evidenced"
    PARTIAL = "Partial"
    GAP = "Gap"
    NOT_APPLICABLE = "N/A"
    OUT_OF_SCOPE = "Out of factory scope"


class EvidenceType(StrEnum):
    """C7: evidence types."""

    CODE = "CODE"
    DOC = "DOC"
    DATA = "DATA"
    MET = "MET"
    PLOT = "PLOT"
    PAR = "PAR"
    TEST = "TEST"
    APPROVAL = "APPROVAL"
    FC = "FC"


class Gate(StrEnum):
    G1 = "G1"
    G2 = "G2"
    G3 = "G3"
    G4 = "G4"
    G5 = "G5"


class Role(StrEnum):
    """C3: gate roles. In the hackathon these are role-played; separation is enforced in code."""

    MD = "model_developer"
    IV = "independent_validator"
    AP = "approver"


#: C2: which roles sign each gate. G1 needs both an MD sign-off (facts) and an IV sign-off (tier + thresholds hash).
GATE_ROLES: dict[Gate, tuple[Role, ...]] = {
    Gate.G1: (Role.MD, Role.IV),
    Gate.G2: (Role.MD,),
    Gate.G3: (Role.MD,),
    Gate.G4: (Role.IV,),
    Gate.G5: (Role.AP,),
}


class GateDecisionKind(StrEnum):
    APPROVE = "approve"
    EDIT = "edit"
    REJECT = "reject"


class Split(StrEnum):
    """C9: canonical split names. M1's OOT sample is a synthetic covariate shift, always labelled as such."""

    DEV = "dev"
    HOLDOUT = "holdout"
    OOT = "oot"


class RAG(StrEnum):
    GREEN = "Green"
    AMBER = "Amber"
    RED = "Red"
    NA = "N/A"


class ParityLevel(StrEnum):
    """C10: L0 per-row WoE, L1 coefficients, L2 probabilities, L3 points, L4 decisions."""

    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    L4 = "L4"


class ParityRun(StrEnum):
    """C10 / D-017: A = frozen legacy coefficients (production candidate); B = re-estimation (agent loop)."""

    A = "A"
    B = "B"


class Stage(StrEnum):
    DISCOVER = "discover"
    DOCUMENT = "document"
    REDEVELOP = "redevelop"
    VALIDATE = "validate"
    REPORT = "report"


# --------------------------------------------------------------------------------------------
# Evidence (C7, C8)
# --------------------------------------------------------------------------------------------

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:#\-]*$")
#: Placeholder for numbers in generated text: {{E:<TYPE>-<SLUG>}} (renderer inserts value + footnote).
PLACEHOLDER_RE = re.compile(r"\{\{E:([A-Z]+)-([A-Za-z0-9][A-Za-z0-9_.:#\-]*)\}\}")
#: Citation for non-numeric claims: [E:<TYPE>-<SLUG>].
CITATION_RE = re.compile(r"\[E:([A-Z]+)-([A-Za-z0-9][A-Za-z0-9_.:#\-]*)\]")


def evidence_id(run_id: str, etype: EvidenceType, slug: str) -> str:
    """Full evidence ID, e.g. E-0007-MET-GINI-HOLDOUT. In text the run ID is implicit."""
    if not SLUG_RE.match(slug):
        raise ValueError(f"invalid evidence slug: {slug!r}")
    return f"E-{run_id}-{etype.value}-{slug}"


def short_ref(etype: EvidenceType, slug: str) -> str:
    """The run-implicit reference used inside placeholders and citations: '<TYPE>-<SLUG>'."""
    return f"{etype.value}-{slug}"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    type: EvidenceType
    slug: str
    title: str
    value: Any = None
    display: str | None = None  # exact string the renderer inserts for a number, e.g. "0.488"
    unit: str | None = None
    source: str
    locator: str | None = None  # e.g. "code/m1_pd_scorecard.sas#L42-L57"
    sha256: str | None = None
    produced_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def ref(self) -> str:
        return short_ref(self.type, self.slug)


class Claim(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    section: str | None = None


# --------------------------------------------------------------------------------------------
# Results of deterministic checks
# --------------------------------------------------------------------------------------------


class MetricResult(BaseModel):
    metric_id: str  # spec 01 §5 ID, e.g. "DISC-01"
    name: str
    model_key: str
    split: Split | None = None
    group: str | None = None  # fairness group label, when relevant
    value: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    rag: RAG = RAG.NA
    threshold_ref: str | None = None  # key in config/thresholds.yaml
    evidence_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ParityResult(BaseModel):
    run: ParityRun
    level: ParityLevel
    metric: str
    n_compared: int
    n_mismatch: int
    max_abs_diff: float | None = None
    tolerance_abs: float | None = None
    tolerance_rel: float | None = None
    passed: bool
    evidence_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class DetectorMatch(BaseModel):
    """A deterministic gotcha-catalogue match (G1, G4, G5, G7, G9 implemented)."""

    gotcha_id: str
    confidence: float = Field(ge=0.0, le=1.0)
    signature: dict[str, Any] = Field(default_factory=dict)
    explanation: str  # plain English, from docs/parity_gotchas.md
    fix_hint: str


class DriftFinding(BaseModel):
    id: str
    model_key: str
    category: Literal[
        "variables",
        "performance",
        "owner",
        "adjustment",
        "override",
        "cutoff",
        "limitation",
        "use",
        "tier",
        "methodology",  # the model's method or algorithm differs from the documented one (D-042)
        "other",
    ]
    doc_says: str
    code_does: str
    doc_locator: str | None = None
    code_locator: str | None = None
    severity: Severity = Severity.MEDIUM
    evidence_ids: list[str] = Field(default_factory=list)
    found_by: Literal["rule", "agent", "both"] = (
        "agent"  # code comparing facts, the Document agent, or both (S11)
    )


class Finding(BaseModel):
    id: str
    model_key: str
    severity: Severity
    title: str
    description: str
    evidence_ids: list[str] = Field(default_factory=list)
    ss123_refs: list[str] = Field(default_factory=list)
    recommendation: str = ""
    status: Literal["draft", "confirmed", "edited", "rejected"] = "draft"
    source: Literal["rule", "validator_agent", "human", "drift"] = "rule"
    drift_id: str | None = None  # for a drift finding, the drift item it came from (D-058)
    edited_by: str | None = None  # the independent validator who edited the text at G4 (S10)


# --------------------------------------------------------------------------------------------
# Gates and approvals (C2, C3, C14)
# --------------------------------------------------------------------------------------------


class GateDecision(BaseModel):
    """Travels through LangGraph as a plain dict: Command(resume=decision.model_dump(mode="json")) (D-024)."""

    gate: Gate
    role: Role
    reviewer: str
    decision: GateDecisionKind
    comment: str = ""
    edits: dict[str, Any] = Field(default_factory=dict)
    seconds_spent: float | None = None
    #: replayed from an approvals file (tests and the recorded demo); never counted as human review (I-22)
    scripted: bool = False


class Approval(GateDecision):
    artifact_sha256: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


# --------------------------------------------------------------------------------------------
# Inventory, tiering and opinions (C5, C12)
# --------------------------------------------------------------------------------------------


def compute_tier(materiality: int, complexity: int) -> int:
    """Spec 01 §2.2: materiality x complexity (each 1–3); >=6 -> Tier 1, 3–4 -> Tier 2, <=2 -> Tier 3."""
    if materiality not in (1, 2, 3) or complexity not in (1, 2, 3):
        raise ValueError("materiality and complexity must be 1, 2 or 3")
    product = materiality * complexity
    if product >= 6:
        return 1
    if product >= 3:
        return 2
    return 3


class InventoryRecord(BaseModel):
    model_key: str
    inventory_id: str
    name: str
    purpose: str | None = None
    model_type: str | None = None
    language: Literal["sas", "r", "python"]
    target: str | None = None
    inputs: list[str] = Field(default_factory=list)
    owner: str | None = None
    developer: str | None = None
    intended_use: str | None = None
    downstream_uses: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    materiality: int | None = Field(default=None, ge=1, le=3)
    complexity: int | None = Field(default=None, ge=1, le=3)
    tier: int | None = Field(default=None, ge=1, le=3)
    tier_rationale: str | None = None
    claimed_tier: int | None = None  # from the old inventory (untrusted)
    last_validated: date | None = None
    status: str | None = None
    llm_drafted_fields: list[str] = Field(default_factory=list)
    owner_input_required: list[str] = Field(default_factory=list)


def compute_opinion_floor(findings: list[Finding]) -> Opinion:
    """C5: the most lenient opinion allowed, from findings the IV confirmed or edited."""
    active = [f for f in findings if f.status in ("confirmed", "edited")]
    if any(f.severity == Severity.CRITICAL for f in active):
        return Opinion.NOT_FIT
    if any(f.severity == Severity.HIGH for f in active):
        return Opinion.FIT_WITH_CONDITIONS
    return Opinion.FIT_FOR_USE


def opinion_allowed(opinion: Opinion, floor: Opinion) -> bool:
    """An opinion may be stricter than the floor, never more lenient."""
    return OPINION_STRICTNESS[opinion] >= OPINION_STRICTNESS[floor]


# --------------------------------------------------------------------------------------------
# LLM usage and agent self-governance (C12, P5)
# --------------------------------------------------------------------------------------------


class LLMCost(BaseModel):
    run_id: str
    agent: str
    provider: str
    model: str
    served_version: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    usd_list_price: float | None = None  # equivalent list price; free-tier runs cost $0
    latency_s: float | None = None
    cache_hit: bool = False


class AgentCard(BaseModel):
    agent_id: str
    name: str
    purpose: str
    tier: int = Field(ge=1, le=3)
    llm_role: str
    llm_model: str
    served_model_version: str | None = None
    prompt_version: str
    tools: list[str] = Field(default_factory=list)
    autonomy: str
    human_gate: str
    limitations: list[str] = Field(default_factory=list)
    monitoring_metrics: list[str] = Field(default_factory=list)
    owner: str = "Proofline team"


# --------------------------------------------------------------------------------------------
# Legacy model manifest: legacy_models/<id>/model.yaml (spec 02 §5, C16). No 'notes' field.
# --------------------------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ManifestProvenance(_Strict):
    origin: Literal["team_authored", "provided_sample", "outsider_planted", "third_party"]
    dataset: str | None = None
    licence: str | None = None
    source: str | None = None  # third_party: who wrote the code, e.g. "scorecard R package vignette"
    url: str | None = None


class ManifestRun(_Strict):
    engine: Literal["sas_oda", "rscript", "python"]
    mode: Literal["manual", "auto"] = "auto"


class ManifestData(_Strict):
    role: str
    path: str
    rows: int | None = None
    sha256: str | None = None


class ManifestTarget(_Strict):
    column: str
    event_value: Any = 1
    label: str | None = None


class ManifestBaseline(_Strict):
    dir: str = "baseline"
    digest: str | None = None
    files: dict[str, str] = Field(default_factory=dict)
    columns: dict[str, str] = Field(default_factory=dict)
    decision_positive: str | None = None


class ManifestIngest(_Strict):
    language: Literal["sas", "r", "python"]
    entrypoint: str
    code_files: list[str] = Field(default_factory=list)
    run: ManifestRun | None = None
    data: list[ManifestData] = Field(min_length=1)
    data_dictionary: str | None = None
    keys: dict[str, str] = Field(default_factory=dict)
    target: ManifestTarget
    docs: list[str] = Field(default_factory=list)
    baseline: ManifestBaseline | None = None


class ManifestFairness(_Strict):
    protected: dict[str, str] = Field(default_factory=dict)
    join_key: str | None = None
    min_cell: int = 20

    @field_validator("min_cell")
    @classmethod
    def _min_cell_at_least_20(cls, v: int) -> int:
        if v < 20:
            raise ValueError("min_cell must be >= 20 (contract C13)")
        return v


class ManifestClaimed(_Strict):
    """Copied from the old inventory: UNTRUSTED and possibly stale."""

    owner: str | None = None
    intended_use: str | None = None
    model_type: str | None = None
    tier: int | None = None
    status: str | None = None
    last_validated: date | None = None
    next_review: date | None = None


class LegacyModelManifest(_Strict):
    schema_version: int = 1
    id: str
    inventory_id: str | None = None
    name: str
    provenance: ManifestProvenance
    ingest: ManifestIngest
    fairness: ManifestFairness | None = None
    claimed: ManifestClaimed | None = None
