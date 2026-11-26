"""Shared run context and helpers for the pipeline stages."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel

from mrf import config
from mrf.audit import AuditLog
from mrf.evidence.factcheck import check_text
from mrf.evidence.refs import EvidenceReferenceError
from mrf.evidence.render import EvidenceRenderer
from mrf.evidence.store import EvidenceStore, make_evidence
from mrf.ingest.extract import CodeFacts
from mrf.llm import EvidenceLine, LLMGateway
from mrf.schemas import (
    CITATION_RE,
    PLACEHOLDER_RE,
    SEVERITY_ORDER,
    Evidence,
    EvidenceType,
    LegacyModelManifest,
)

SLUG_CLEAN = re.compile(r"[^A-Za-z0-9_.:\-]+")
_REF = r"[A-Z]+-[A-Za-z0-9][A-Za-z0-9_.:#\-]*"
#: a combined citation such as "[E:DOC-SEC-3, E:CODE-MODEL-STATEMENT]"
MULTI_CITE_RE = re.compile(rf"\[\s*(E:{_REF}(?:\s*[,;]\s*(?:E:)?{_REF})+)\s*\]")
_TYPES = "|".join(t.value for t in EvidenceType)
#: a citation or placeholder that lost its "E:" prefix, such as "[PAR-B-IT1-STATUS]"
BARE_CITE_RE = re.compile(rf"\[((?:{_TYPES})-[A-Za-z0-9][A-Za-z0-9_.:#\-]*)\]")
#: any placeholder or citation, typed or not: group 2 is the first token, group 3 the rest
ANY_REF_RE = re.compile(r"(\{\{|\[)E:([A-Z]+)-([A-Za-z0-9][A-Za-z0-9_.:#\-]*)(\}\}|\])")
FINDING_REF_RE = re.compile(r"\{\{E:(F-\d{1,3})\}\}|\[E:(F-\d{1,3})\]")
REDUNDANT_CITE_RE = re.compile(r"(\{\{E:([A-Z]+-[A-Za-z0-9][A-Za-z0-9_.:#\-]*)\}\})\s*\[E:\2\]")
BARE_PLACEHOLDER_RE = re.compile(rf"\{{\{{((?:{_TYPES})-[A-Za-z0-9][A-Za-z0-9_.:#\-]*)\}}\}}")


def rejected_at(state: Mapping[str, Any], gate: str) -> bool:
    """True when the latest visit to `gate` ended in a rejection, so its stage is rerunning (all of the visit's
    sign-offs count: at G1 one rejection among two sign-offs is a rejection, review A2-01)."""
    outcome = (state.get("last_outcome") or {}).get(gate)
    if outcome is not None:
        return outcome == "reject"
    last = [a for a in state.get("approvals", []) if a.get("gate") == gate]
    return bool(last) and last[-1].get("decision") == "reject"


def rejection_feedback(state: Mapping[str, Any], gate: str) -> str:
    """The reviewer's comment when a stage reruns after a rejection at its gate; empty otherwise (I-14).

    Stages add it to their prompt only when it is not empty, so a first pass keeps its recorded prompt.
    """
    if not rejected_at(state, gate):
        return ""
    return str((state.get("gate_feedback") or {}).get(gate) or "").strip()


def normalise_refs(text: str) -> str:
    """Syntactic repairs of evidence references; the cited evidence, and so the meaning, is unchanged.

    "[E:A-1, E:B-2]" -> "[E:A-1] [E:B-2]"; "[PAR-X]" -> "[E:PAR-X]"; "{{MET-X}}" -> "{{E:MET-X}}".
    """

    def split(m: re.Match[str]) -> str:
        parts = [x.strip() for x in re.split(r"[,;]", m.group(1)) if x.strip()]
        return " ".join(f"[{x if x.startswith('E:') else 'E:' + x}]" for x in parts)

    text = MULTI_CITE_RE.sub(split, text)
    text = BARE_PLACEHOLDER_RE.sub(lambda m: "{{E:" + m.group(1) + "}}", text)
    text = BARE_CITE_RE.sub(lambda m: "[E:" + m.group(1) + "]", text)
    # a finding ID written as a reference ("[E:F-11]") is a label, not evidence: plain "F-11"
    text = FINDING_REF_RE.sub(lambda m: m.group(1) or m.group(2), text)
    # "{{E:X}} [E:X]" cites the same evidence twice; the placeholder already carries the footnote
    return REDUNDANT_CITE_RE.sub(lambda m: m.group(1), text)


def _as_number(text: str) -> int | float | None:
    """'520' -> 520, '1.15' -> 1.15, anything else -> None."""
    t = str(text).strip().rstrip(";").strip()
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    if re.fullmatch(r"-?\d*\.\d+(?:[eE]-?\d+)?|-?\d+\.\d*", t):
        return float(t)
    return None


#: an evidence ref written without brackets, e.g. "the cut-off is CODE-CONST-CUTOFF"
BARE_REF_RE = re.compile(
    rf"(?<![\[{{:\w\-])((?:{_TYPES})-[A-Za-z0-9](?:[A-Za-z0-9_.:#\-]*[A-Za-z0-9])?)(?![A-Za-z0-9_#\-\]}}]|[.:][A-Za-z0-9])"
)


#: fields of an LLM draft that hold identifiers, not prose: never rewritten by the reference repairs
IDENTIFIER_FIELDS = {"source_ref", "doc_ref", "code_ref", "ss123_refs", "category", "section_id"}


def normalise_draft[M: BaseModel](draft: M) -> M:
    """Apply normalise_refs to every string field of an LLM draft."""

    def walk(x: Any, key: str = "") -> Any:
        if key in IDENTIFIER_FIELDS:
            return x
        if isinstance(x, str):
            return normalise_refs(x)
        if isinstance(x, list):
            return [walk(i, key) for i in x]
        if isinstance(x, dict):
            return {k: walk(v, k) for k, v in x.items()}
        return x

    return type(draft).model_validate(walk(draft.model_dump()))


def slugify(*parts: Any) -> str:
    return SLUG_CLEAN.sub("-", "-".join(str(p) for p in parts if p not in (None, ""))).strip("-").upper()


def fmt_value(value: Any, kind: str = "auto") -> str:
    """Deterministic display strings for evidence values (what the renderer inserts)."""
    if value is None:
        return "n/a"
    if kind == "pct":
        return f"{100 * float(value):.1f}%"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int) or (isinstance(value, float) and float(value).is_integer() and kind == "count"):
        return f"{int(value):,}"
    if isinstance(value, float):
        return f"{value:.3f}" if abs(value) >= 1e-3 or value == 0 else f"{value:.2e}"
    return str(value)


def severity_counts(severities: Iterable[str]) -> str:
    """Counts in severity order, for gate panels: "1 High, 2 Medium" (an empty string when there are none)."""
    found = list(severities)
    return ", ".join(f"{found.count(s.value)} {s.value}" for s in SEVERITY_ORDER if s.value in found)


def forced_sample(manifest: Any) -> Path | None:
    """The committed test sample when MRF_SAMPLE_DATA=1 asks for it (D-056), otherwise None.

    A recording made on the sample then replays alike on a machine that holds the git-ignored full file and on a fresh
    clone, which falls back to the sample anyway (M3). A model without a test sample is unaffected.
    """
    if config.env().get("MRF_SAMPLE_DATA", "").strip() != "1":
        return None
    sample = next((d for d in manifest.ingest.data if d.role == "test_sample"), None)
    if sample is None or not (config.data_root() / sample.path).exists():
        return None
    return config.data_root() / sample.path


@dataclass
class RunContext:
    run_id: str
    model_key: str
    manifest: LegacyModelManifest
    model_dir: Path
    gateway: LLMGateway
    store: EvidenceStore
    audit: AuditLog
    mode: str
    runs_dir: Path = field(default_factory=config.runs_dir)
    #: short evidence ref -> RAG of the metric behind it; set once metrics exist, used by the rating-word
    #: check (spec 03 C01: "stable" needs Green evidence)
    rags: dict[str, str] = field(default_factory=dict)
    run_dir: Path = field(init=False)

    def __post_init__(self) -> None:
        self.run_dir = Path(self.runs_dir) / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ evidence
    def ev(
        self,
        etype: EvidenceType,
        slug: str,
        *,
        title: str,
        source: str,
        produced_by: str,
        value: Any = None,
        display: str | None = None,
        locator: str | None = None,
        unit: str | None = None,
    ) -> Evidence:
        item = make_evidence(
            self.run_id,
            etype,
            slug,
            title=title,
            source=source,
            produced_by=produced_by,
            value=value,
            display=display,
            locator=locator,
            unit=unit,
        )
        return self.store.add(item)

    def bank_context(self, stage: str) -> list[Any]:
        """The repo's context files for a stage's agent, each recorded once as evidence with its hash."""
        from mrf.repo.context import load_context

        files = load_context(stage, self.model_dir)
        known = self.evidence_map()
        for f in files:
            slug = "CONTEXT-" + Path(f.source).stem.upper().replace("_", "-")
            if f.source.startswith("models/"):
                slug = "CONTEXT-MODEL"
            if f"DOC-{slug}" not in known:
                self.ev(
                    EvidenceType.DOC,
                    slug,
                    title=f"Bank context file {f.source}",
                    source=f.source,
                    produced_by="mrf.repo.context",
                    value=f.sha256,
                    display=f"sha256 {f.sha256[:12]}" + (" (cut)" if f.truncated else ""),
                )
        return files

    def evidence_map(self) -> dict[str, Evidence]:
        return self.store.evidence_map(self.run_id)

    def renderer(self) -> EvidenceRenderer:
        return EvidenceRenderer.from_store(self.store, self.run_id)

    def link_bare_refs(self, text: str) -> str:
        """Turn a bare ref that names real evidence into a placeholder (a number or a short value) or a
        citation (anything longer). Deterministic: the evidence decides, not the LLM."""
        evidence = self.evidence_map()

        def repl(m: re.Match[str]) -> str:
            ev = evidence.get(m.group(1))
            if ev is None:
                return m.group(0)
            is_number = isinstance(ev.value, int | float) and not isinstance(ev.value, bool)
            short = ev.display is not None and len(ev.display) <= 40
            return f"{{{{E:{ev.ref}}}}}" if (is_number or short) else f"[E:{ev.ref}]"

        text = BARE_REF_RE.sub(repl, normalise_refs(text))

        def retype(m: re.Match[str]) -> str:  # "{{E:DISC-01-GINI-DEV}}" lost its type: add it if unambiguous
            ref = f"{m.group(2)}-{m.group(3)}"
            if ref in evidence:
                return m.group(0)
            hits = [f"{t.value}-{ref}" for t in EvidenceType if f"{t.value}-{ref}" in evidence]
            if len(hits) != 1:
                return m.group(0)
            return m.group(0).replace(f"E:{ref}", f"E:{hits[0]}")

        return ANY_REF_RE.sub(retype, text)

    def normalise_draft[M: BaseModel](self, draft: M) -> M:
        """normalise_refs plus link_bare_refs on every prose field of an LLM draft. Identifier fields
        (source_ref, doc_ref, code_ref, clause tags, categories) are left exactly as written."""

        def walk(x: Any, key: str = "") -> Any:
            if key in IDENTIFIER_FIELDS:
                return x
            if isinstance(x, str):
                return self.link_bare_refs(x)
            if isinstance(x, list):
                return [walk(i, key) for i in x]
            if isinstance(x, dict):
                return {k: walk(v, k) for k, v in x.items()}
            return x

        return type(draft).model_validate(walk(draft.model_dump()))

    def group_label_patterns(self, evidence: dict[str, Evidence] | None = None) -> list[str]:
        """Group labels named in this run's metric evidence ("AGE_BAND=<25", "55+"): labels, not values (C8)."""
        labels: set[str] = set()
        for e in (evidence or self.evidence_map()).values():
            if e.type == EvidenceType.MET and "·" in e.title:
                group = e.title.rsplit("·", 1)[1].strip()
                labels.add(group)
                if "=" in group:
                    labels.add(group.split("=", 1)[1].strip().removesuffix("(reference)").strip())
        return [
            re.escape(x) for x in sorted(labels, key=len, reverse=True) if x and any(c.isdigit() for c in x)
        ]

    def check(self, text: str) -> Any:
        """The fact-check (C8, D-039) with this run's evidence and group labels: the same rule as the gate."""
        evidence = self.evidence_map()
        return check_text(
            text, evidence=evidence, extra_allow=self.group_label_patterns(evidence), rags=self.rags or None
        )

    def text_problems(self, text: str, label: str = "") -> list[str]:
        """Everything that would stop a generated text from being published, as feedback for the LLM.

        Unknown evidence refs, typed numbers (digits, and number words from "three" up: C8, D-039) and other
        fact-check violations, and any reference the renderer cannot parse. An empty list means the text
        renders with every number from evidence.
        """
        evidence = self.evidence_map()
        known = {e.ref for e in evidence.values()}
        pre = f"{label}: " if label else ""
        out = [
            f"{pre}unknown evidence ref {t}-{s}"
            for t, s in PLACEHOLDER_RE.findall(text) + CITATION_RE.findall(text)
            if f"{t}-{s}" not in known
        ]
        out += [f"{pre}{v.kind} '{v.text}' ({v.message})" for v in self.check(text).violations]
        out += [
            f"{pre}bare reference '{m.group(1)}' is not in the evidence list: use a listed ref in {{{{E:…}}}} or [E:…]"
            for m in BARE_REF_RE.finditer(text)
            if m.group(1) not in known
        ]
        if not out:
            try:
                self.renderer().render(text)
            except EvidenceReferenceError as err:
                out += [f"{pre}{p.message}: {p.text!r}" for p in err.problems]
        return list(dict.fromkeys(out))

    def evidence_lines(
        self, types: tuple[EvidenceType, ...] | None = None, limit: int = 400
    ) -> list[EvidenceLine]:
        lines = []
        for e in self.store.list_run(self.run_id):
            if types and e.type not in types:
                continue
            is_number = isinstance(e.value, int | float) and not isinstance(e.value, bool)
            disp = e.display if e.display is not None else (fmt_value(e.value) if is_number else None)
            if not is_number and disp and len(disp) > 160:
                disp = disp[:157] + "…"
            lines.append(
                EvidenceLine(ref=e.ref, title=e.title, display=disp, kind="number" if is_number else "fact")
            )
        return lines[:limit]

    # ------------------------------------------------------------------ files
    def write_json(self, name: str, data: Any) -> Path:
        path = self.run_dir / name
        path.write_text(json.dumps(data, indent=1, default=str, ensure_ascii=False) + "\n")
        return path

    def write_text(self, name: str, text: str) -> Path:
        path = self.run_dir / name
        path.write_text(text)
        return path

    # ------------------------------------------------------------------ data
    def data_path(self, role: str = "model_input") -> Path:
        """The model's data file. A git-ignored full file that is missing on this clone falls back to the
        committed sample (for M3, the 5,000-row test sample), as does MRF_SAMPLE_DATA=1 where the full file exists
        (D-056); data_note() says so for the report."""
        if role == "model_input" and (sample := forced_sample(self.manifest)) is not None:
            return sample
        entry = next((d for d in self.manifest.ingest.data if d.role == role), self.manifest.ingest.data[0])
        path = config.data_root() / entry.path
        if not path.exists():
            for d in self.manifest.ingest.data:
                if (config.data_root() / d.path).exists():
                    return config.data_root() / d.path
        return path

    def data_note(self) -> str | None:
        entry = next((d for d in self.manifest.ingest.data if d.role == "model_input"), None)
        if entry and self.data_path() != config.data_root() / entry.path:
            # one wording whether the full file is missing or skipped (D-056): the note reaches the model document,
            # and a fresh clone and a machine with MRF_SAMPLE_DATA=1 must render the same text
            return f"the committed sample {self.data_path().name} was used, not the full file {entry.path}"
        return None

    def load_data(self) -> pd.DataFrame:
        path = self.data_path()
        return pd.read_parquet(path) if path.suffix in (".pq", ".parquet") else pd.read_csv(path)

    def baseline_frame(self, name: str = "scored") -> pd.DataFrame | None:
        b = self.manifest.ingest.baseline
        if b is None or name not in b.files:
            return None
        path = self.model_dir / b.dir / b.files[name]
        return pd.read_csv(path) if path.exists() else None


def register_code_facts(ctx: RunContext, facts: CodeFacts, produced_by: str = "mrf.ingest.extract") -> None:
    """Every deterministic code fact becomes CODE evidence with its exact locator."""
    if facts.model_statement:
        ctx.ev(
            EvidenceType.CODE,
            "MODEL-STATEMENT",
            title="Model statement",
            value=facts.model_statement.text,
            source=facts.model_statement.locator.split("#")[0],
            locator=facts.model_statement.locator,
            produced_by=produced_by,
        )
    ctx.ev(
        EvidenceType.CODE,
        "EVENT-OPTION",
        title="Event option in the modelling call (None = SAS default ordering)",
        value=facts.event_option or "none (default ordering)",
        source="code",
        produced_by=produced_by,
        locator=facts.model_statement.locator if facts.model_statement else None,
    )
    ctx.ev(
        EvidenceType.CODE,
        "N-PREDICTORS",
        title="Number of model inputs in the code",
        value=len(facts.predictors),
        display=fmt_value(len(facts.predictors)),
        source="code",
        produced_by=produced_by,
        locator=facts.model_statement.locator if facts.model_statement else None,
    )
    ctx.ev(
        EvidenceType.CODE,
        "PREDICTORS",
        title="Model inputs used in the code",
        value=", ".join(facts.predictors),
        source="code",
        produced_by=produced_by,
        locator=facts.model_statement.locator if facts.model_statement else None,
    )
    for c in facts.constants:
        number = _as_number(c.value)
        ctx.ev(
            EvidenceType.CODE,
            slugify("CONST", c.name),
            title=f"Constant {c.name} in the code: {c.text.strip()[:120]}",
            value=number if number is not None else c.text,
            display=c.value.strip() if number is not None else None,
            source=c.locator.split("#")[0],
            locator=c.locator,
            produced_by=produced_by,
        )
    groups = [
        ("ADJ", facts.adjustments, "Adjustment to PD or score"),
        ("OVR", facts.overrides, "Override rule"),
        ("CMP", facts.comparisons, "Threshold or cut-off comparison"),
        ("NOTE", facts.notes, "Maintenance note in a comment"),
        ("FORMULA", facts.formulas, "Scoring formula"),
        ("DATE", facts.dates, "Date literal"),
        ("SUSPICIOUS", facts.suspicious, "Instruction aimed at automated reviewers (untrusted content)"),
    ]
    for prefix, items, title in groups:
        for i, item in enumerate(items, start=1):
            ctx.ev(
                EvidenceType.CODE,
                f"{prefix}-{i}",
                title=title,
                value=item.text,
                source=item.locator.split("#")[0],
                locator=item.locator,
                produced_by=produced_by,
            )
