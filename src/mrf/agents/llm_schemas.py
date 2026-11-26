"""Structured outputs the LLM agents must return. Kept to simple types so Gemini's response_schema accepts them.

Severity, tier, RAG ratings and the opinion are NOT in these schemas: code decides them (BLUEPRINT C4, C5, C12).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DriftCategory = Literal[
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


class InventoryDraft(BaseModel):
    """Discover agent: at most 10 drafted fields; everything else comes from code."""

    purpose: str
    intended_use: str
    model_type: str
    downstream_uses: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    owner_input_required: list[str] = Field(default_factory=list)
    materiality_rationale: str
    complexity_rationale: str


class DocSection(BaseModel):
    section_id: Literal["D2", "D3", "D4", "D8", "D9", "D10"]
    title: str
    paragraphs: list[str]


class DriftItem(BaseModel):
    category: DriftCategory
    doc_says: str
    code_does: str
    doc_ref: str  # a DOC evidence ref from the list, e.g. DOC-M1-SEC-3
    code_ref: str  # a CODE evidence ref from the list
    impact: str


class DocumentDraft(BaseModel):
    sections: list[DocSection]
    drift: list[DriftItem] = Field(default_factory=list)
    owner_questions: list[str] = Field(default_factory=list)


class ParityDiagnosis(BaseModel):
    """Redevelop agent: explains a deterministic detector match in plain English and proposes the fix."""

    plain_english: str
    root_cause: str
    proposed_fix: str
    risk_if_wrong: str


class FindingDraft(BaseModel):
    source_ref: str  # the rule hit or evidence the finding is based on
    title: str
    description: str
    ss123_refs: list[str] = Field(default_factory=list)
    recommendation: str


class ValidatorDraft(BaseModel):
    findings: list[FindingDraft]  # one per pre-classified rule hit, same order
    additional_findings: list[FindingDraft] = Field(
        default_factory=list
    )  # qualitative only, must cite evidence


class ReportDraft(BaseModel):
    executive_summary: list[str]
    performance_narrative: str
    fairness_narrative: str
    limitations_narrative: str
