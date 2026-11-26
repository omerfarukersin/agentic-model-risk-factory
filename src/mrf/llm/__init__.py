"""LLM access for Proofline agents: typed prompt building, record/replay cache and a provider gateway."""

from mrf.llm.builder import (
    Aggregates,
    BuiltPrompt,
    CodeSnippet,
    DocExcerpt,
    EvidenceLine,
    OutboundBlocked,
    PromptBuilder,
    SchemaInfo,
)
from mrf.llm.gateway import CacheMiss, LLMGateway, LLMOutputError, LLMResult, LLMUnavailable

__all__ = [
    "Aggregates",
    "BuiltPrompt",
    "CacheMiss",
    "CodeSnippet",
    "DocExcerpt",
    "EvidenceLine",
    "LLMGateway",
    "LLMOutputError",
    "LLMResult",
    "LLMUnavailable",
    "OutboundBlocked",
    "PromptBuilder",
    "SchemaInfo",
]
