"""Deterministic ingestion of legacy model repositories: manifests, numbered sources, code facts."""

from mrf.ingest.extract import CodeFacts, extract_facts
from mrf.ingest.manifest import list_models, load_manifest, model_dir
from mrf.ingest.source import numbered, read_lines, snippet

__all__ = [
    "CodeFacts",
    "extract_facts",
    "list_models",
    "load_manifest",
    "model_dir",
    "numbered",
    "read_lines",
    "snippet",
]
