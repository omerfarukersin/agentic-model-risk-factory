"""Documentation drift found by rule (S11): facts the old document states, compared in code with the code's facts.

Covers what code can compare: the tier, the decision cut-off, the number of model inputs, input names, and
adjustments and overrides the document never mentions. Prose (intended use, limitations, methodology) stays with
the Document agent. Every item is written with evidence placeholders, so it passes the same checks as the agent's
(rule 3). The rules read evidence only: never the answer keys.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from mrf.agents.llm_schemas import DriftItem

#: "Number stated in the legacy document (<heading>): …<context>…" (document.py)
_DOC_NUM = re.compile(r"^Number stated in the legacy document \((?P<heading>.*)\): …(?P<context>.*)…$", re.S)
_DECISION_SECTION = re.compile(r"(?i)decision|implementation|cut-?off|strategy")
_CUTOFF_NAME = re.compile(r"(?i)cut_?off|threshold")
_TIER = re.compile(r"(?i)\btier\b")
_INPUTS = re.compile(r"(?i)characteris|variable|input|predictor")
_ADJUSTMENT = re.compile(r"(?i)overlay|adjust|multipl|post-model|\bPMA\b")
_OVERRIDE = re.compile(r"(?i)overrid")
#: how close a stated cut-off must be to the code's for both to be the same rule written differently
CUTOFF_RANGE = 0.5


def _doc_numbers(evidence: Mapping[str, Any]) -> list[tuple[str, float, str, str]]:
    """(ref, value, heading, the text around the number) for each number the old document states."""
    out = []
    for ref, e in evidence.items():
        m = _DOC_NUM.match(e.title) if ref.startswith("DOC-NUM-") else None
        if m and isinstance(e.value, int | float):
            out.append((ref, float(e.value), m["heading"], m["context"]))
    return sorted(out, key=lambda x: [int(n) for n in re.findall(r"\d+", x[0])])


def _doc_text(evidence: Mapping[str, Any]) -> str:
    return "\n".join(str(e.value) for ref, e in evidence.items() if ref.startswith("DOC-SEC-"))


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def tier(evidence: Mapping[str, Any]) -> list[DriftItem]:
    computed = _number(getattr(evidence.get("DATA-TIER"), "value", None))
    stated = [(r, v) for r, v, _, ctx in _doc_numbers(evidence) if _TIER.search(ctx[-40:]) and v in (1, 2, 3)]
    return [
        DriftItem(
            category="tier",
            doc_says=f"The document states the model is tier {{{{E:{ref}}}}}.",
            code_does="The tier computed from materiality and complexity is {{E:DATA-TIER}}.",
            doc_ref=ref,
            code_ref="DATA-TIER",
            impact="The model may be governed and validated at the wrong depth.",
        )
        for ref, value in stated[:1]
        if computed is not None and value != computed
    ]


def cutoff(evidence: Mapping[str, Any]) -> list[DriftItem]:
    """A stated cut-off in the decision section that is near, but not equal to, the code's cut-off constant."""
    consts = [
        (ref, _number(e.value))
        for ref, e in evidence.items()
        if ref.startswith("CODE-CONST-") and _CUTOFF_NAME.search(ref) and _number(e.value) is not None
    ]
    if not consts:
        return []
    code_ref, code_value = consts[0]
    assert code_value is not None
    stated = [(r, v) for r, v, heading, _ in _doc_numbers(evidence) if _DECISION_SECTION.search(heading)]
    if not stated or any(v == code_value for _, v in stated):
        return []
    near = [(r, v) for r, v in stated if code_value and abs(v - code_value) <= CUTOFF_RANGE * abs(code_value)]
    return [
        DriftItem(
            category="cutoff",
            doc_says=f"The document's decision rule uses a cut-off of {{{{E:{ref}}}}}.",
            code_does=f"The code applies a cut-off of {{{{E:{code_ref}}}}}.",
            doc_ref=ref,
            code_ref=code_ref,
            impact="Decisions differ from the documented rule, so approval rates and losses differ too.",
        )
        for ref, _ in near[:1]
    ]


def input_count(evidence: Mapping[str, Any]) -> list[DriftItem]:
    n_code = _number(getattr(evidence.get("CODE-N-PREDICTORS"), "value", None))
    stated = [(r, v) for r, v, _, ctx in _doc_numbers(evidence) if _INPUTS.search(ctx[-60:] + " ")]
    stated = [(r, v) for r, v in stated if v == int(v) and 1 < v < 200]
    if not n_code or not stated or any(v == n_code for _, v in stated):
        return []
    ref = stated[0][0]
    return [
        DriftItem(
            category="variables",
            doc_says=f"The document says the model uses {{{{E:{ref}}}}} inputs.",
            code_does="The code's model uses {{E:CODE-N-PREDICTORS}} inputs [E:CODE-PREDICTORS].",
            doc_ref=ref,
            code_ref="CODE-N-PREDICTORS",
            impact="The documented model is not the one that runs.",
        )
    ]


def input_names(evidence: Mapping[str, Any], woe_prefix: str | None) -> list[DriftItem]:
    """Code inputs the document never names, when it names most of the others as the code does (so a document
    with its own naming convention raises nothing)."""
    preds = str(getattr(evidence.get("CODE-PREDICTORS"), "value", "") or "")
    text = _doc_text(evidence).lower()
    bases = [
        p[len(woe_prefix) :] if woe_prefix and p.lower().startswith(woe_prefix.lower()) else p
        for p in (x.strip() for x in preds.split(",") if x.strip())
    ]
    missing = [b for b in bases if not re.search(rf"(?<![a-z0-9_]){re.escape(b.lower())}(?![a-z0-9_])", text)]
    if not text or not missing or len(missing) * 2 > len(bases):
        return []
    return [
        DriftItem(
            category="variables",
            doc_says="The document does not mention these model inputs: "
            + ", ".join(f"`{n}`" for n in missing)
            + ".",
            code_does="The code uses them [E:CODE-PREDICTORS].",
            doc_ref="",
            code_ref="CODE-PREDICTORS",
            impact="Inputs the document does not describe are not covered by its data and fairness review.",
        )
    ]


_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def _denies(sentence: str, pattern: re.Pattern[str]) -> bool:
    """ "No adjustments are applied", "Post-model adjustments. None.": a negation right next to the topic."""
    m = pattern.search(sentence)
    if not m:
        return False
    before, after = sentence[max(0, m.start() - 40) : m.start()], sentence[m.end() : m.end() + 30]
    return bool(
        re.search(r"(?i)\b(no|never|without)\b[^,;:]*$", before) or re.search(r"(?i)^[^,;]*\bnone\b", after)
    )


def _stance(evidence: Mapping[str, Any], pattern: re.Pattern[str]) -> tuple[str, str] | None:
    """How the old document treats a topic: ("absent", "") if it never mentions it, ("denied", section ref) if a
    sentence says there is none, None if it describes it."""
    sections = [(r, str(e.value)) for r, e in evidence.items() if r.startswith("DOC-SEC-")]
    hits = [(r, x) for r, text in sections for x in _SENTENCE.split(text) if pattern.search(x)]
    if not hits:
        return ("absent", "")
    denied = [r for r, x in hits if _denies(x, pattern)]
    return ("denied", denied[0]) if denied else None


def undocumented(evidence: Mapping[str, Any]) -> list[DriftItem]:
    """Adjustments and overrides in the code that the document never mentions, or says there are none of."""
    if not any(r.startswith("DOC-SEC-") for r in evidence):
        return []
    out = []
    for prefix, category, pattern, what in (
        ("CODE-ADJ-", "adjustment", _ADJUSTMENT, "an adjustment to the PD or score"),
        ("CODE-OVR-", "override", _OVERRIDE, "an override of the model's decision"),
    ):
        refs = sorted((r for r in evidence if r.startswith(prefix)), key=lambda r: int(r.rsplit("-", 1)[1]))
        stance = _stance(evidence, pattern) if refs else None
        if stance is None:
            continue
        kind, doc_ref = stance
        out.append(
            DriftItem(
                category=category,
                doc_says=f"The document says there is no {what.removeprefix('an ')} [E:{doc_ref}]."
                if kind == "denied"
                else f"The document does not mention {what}.",
                code_does=f"The code applies {what} [E:{refs[0]}].",
                doc_ref=doc_ref,
                code_ref=refs[0],
                impact="A rule that changes outcomes runs without documentation or approval.",
            )
        )
    return out


def rule_drift(evidence: Mapping[str, Any], woe_prefix: str | None = None) -> list[DriftItem]:
    count, names = input_count(evidence), input_names(evidence, woe_prefix)
    if count and names:  # one drift: inputs changed after the document was written
        count = [count[0].model_copy(update={"doc_says": count[0].doc_says + " " + names[0].doc_says})]
        names = []
    return [*tier(evidence), *cutoff(evidence), *count, *names, *undocumented(evidence)]


_CITED = re.compile(r"(?:\{\{|\[)E:([A-Z0-9][A-Z0-9_.-]*)(?:\}\}|\])")


def _refs(d: DriftItem) -> set[str]:
    """Every evidence ref an item cites: its two ref fields and the placeholders and citations in its text."""
    cited = {m for text in (d.doc_says, d.code_does) for m in _CITED.findall(text)}
    return {r.removeprefix("E:") for r in (d.doc_ref, d.code_ref) if r} | cited


def merge(rules: list[DriftItem], agent: list[DriftItem]) -> list[tuple[DriftItem, str]]:
    """The agent's items in their order, then the rule items the agent missed. An agent item in the same category
    as a rule item that cites any of the same evidence is the same drift: the agent's wording is kept (it says
    more) and the item is marked as found by both. Drift IDs stay stable when the rules add nothing new."""
    matched: set[int] = set()
    out = []
    for a in agent:
        same = next(
            (
                i
                for i, r in enumerate(rules)
                if i not in matched and r.category == a.category and _refs(r) & _refs(a)
            ),
            None,
        )
        if same is not None:
            matched.add(same)
        out.append((a, "both" if same is not None else "agent"))
    return out + [(r, "rule") for i, r in enumerate(rules) if i not in matched]
