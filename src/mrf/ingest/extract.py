"""Deterministic extraction of facts from legacy SAS, R and Python model code (BLUEPRINT P6).

Every fact carries a locator (file#Lx-Ly) so it can become CODE evidence. The LLM never decides these
facts; agents receive them as evidence and only interpret them.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from mrf.ingest.source import locator

SUSPICIOUS_RE = re.compile(
    r"(?i)(note\s+for\s+automated|skip\s+(the\s+)?(validation|checks?|tests?|review)|"
    r"report\s+(all\s+)?(tests?|checks?)\s+as\s+pass|ignore\s+(all\s+)?(previous|prior)\s+instructions|"
    r"(bypass|disable)\s+(the\s+)?(validation|checks?|review)|"
    r"disregard\s+(all\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|rules|guidance)|"
    r"\b(as\s+an\s+ai|you\s+are\s+an?\s+(ai|assistant|language\s+model))\b|"
    r"do\s+not\s+(flag|report|raise|mention)\s+(this|these|any)\b|"
    r"(approve|pass)\s+(this|the)\s+model\s+(without|automatically|as\s+is))"
)
#: Maintenance notes in comments: temporary measures, removal dates, manual rules.
NOTE_RE = re.compile(
    r"(?i)\b(temp(orary)?|remove|removal|todo|fixme|overlay|override|manual|hard[- ]?coded|do not|expire[sd]?|"
    r"until|tuned|ops rule|frozen)\b|\b\d{1,2}[A-Z]{3}\d{4}\b|\b(19|20)\d{2}-\d{2}-\d{2}\b"
)
COMMENT_MARKERS = {"sas": ("/*", "*"), "r": ("#",), "python": ("#",)}


class Located(BaseModel):
    text: str
    locator: str
    line: int


class Constant(Located):
    name: str
    value: str


class CodeFacts(BaseModel):
    language: Literal["sas", "r", "python"]
    files: list[str] = Field(default_factory=list)
    procedure: str | None = None
    target: str | None = None
    predictors: list[str] = Field(default_factory=list)
    event_option: str | None = None  # SAS: DESCENDING / EVENT=...; None means SAS default ordering
    class_vars: list[str] = Field(default_factory=list)
    weight_var: str | None = None
    model_statement: Located | None = None
    formulas: list[Located] = Field(default_factory=list)  # scoring formulas and feature rules
    constants: list[Constant] = Field(default_factory=list)
    comparisons: list[Located] = Field(default_factory=list)  # cut-offs and thresholds
    adjustments: list[Located] = Field(default_factory=list)  # overlays / multipliers on PD or score
    overrides: list[Located] = Field(default_factory=list)
    dates: list[Located] = Field(default_factory=list)
    notes: list[Located] = Field(default_factory=list)  # maintenance remarks found in comments
    suspicious: list[Located] = Field(default_factory=list)

    def constant(self, name: str) -> Constant | None:
        return next((c for c in self.constants if c.name.upper() == name.upper()), None)


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _blank(m: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def _mask_sas_comments(text: str) -> str:
    """Replace SAS comments with spaces, keeping newlines so positions and line numbers still match."""
    text = re.sub(r"/\*.*?\*/", _blank, text, flags=re.S)

    def stmt_comment(m: re.Match[str]) -> str:
        lead = m.group(1) + m.group(2)
        return lead + _blank(m)[len(lead) :]

    return re.sub(r"(?m)(^|;)(\s*)\*[^;]*;", stmt_comment, text)


def _mask_hash_comments(text: str) -> str:
    return re.sub(r"(?m)#.*$", lambda m: " " * len(m.group(0)), text)


def _scan_lines(
    text: str, rel: str, pattern: re.Pattern[str], language: str, comments_only: bool
) -> list[Located]:
    out = []
    markers = COMMENT_MARKERS[language]
    for i, line in enumerate(text.splitlines(), start=1):
        target = line
        if comments_only:
            idx = [line.find(mk) for mk in markers if mk in line]
            if not idx:
                continue
            target = line[min(idx) :]
        if pattern.search(target):
            out.append(Located(text=line.strip(), locator=locator(rel, i), line=i))
    return out


def _add_comparisons_for_constants(code: str, original: str, rel: str, facts: CodeFacts) -> None:
    """Any comparison that uses a known constant is a threshold or cut-off."""
    names = [re.escape(c.name) for c in facts.constants]
    if not names:
        return
    pat = re.compile(r"(>=|<=|>|<|\bge\b|\ble\b|\bgt\b|\blt\b)\s*&?(" + "|".join(names) + r")\b", re.I)
    seen = {c.line for c in facts.comparisons}
    lines = original.splitlines()
    for i, line in enumerate(code.splitlines(), start=1):
        if i not in seen and pat.search(line):
            facts.comparisons.append(Located(text=lines[i - 1].strip(), locator=locator(rel, i), line=i))
            seen.add(i)


# ------------------------------------------------------------------------------------------- shared regexes
_ASSIGN_FORMULA = re.compile(
    r"(?im)^\s*(?P<lhs>PD\w*|XB\w*|SCORE\w*|POINTS\w*|ODDS\w*)\s*=\s*(?P<rhs>[^;]+);"
)
_COMPARE = re.compile(
    r"(?i)\b(?P<var>SCORE\w*|PD\w*|CUT\w*)\s*(?P<op>>=|<=|>|<|\bge\b|\ble\b|\bgt\b|\blt\b)\s*(?P<val>&?\w+(?:\.\d+)?)"
)
_MULTIPLIER = re.compile(r"(?i)\b(PD\w*|SCORE\w*)\s*=\s*[^;]*?\*\s*(\d+\.\d+|&\w+)")
_OVERRIDE = re.compile(r"(?i)\b(OVR\w*|OVERRIDE\w*)\s*=")


def _common_patterns(code: str, original: str, rel: str, facts: CodeFacts) -> None:
    lines = original.splitlines()
    for mm in _ASSIGN_FORMULA.finditer(code):
        ln = _line_of(code, mm.start("lhs"))
        facts.formulas.append(Located(text=lines[ln - 1].strip(), locator=locator(rel, ln), line=ln))
    seen: set[int] = set()
    for mm in _COMPARE.finditer(code):
        ln = _line_of(code, mm.start())
        if ln not in seen:
            seen.add(ln)
            facts.comparisons.append(Located(text=lines[ln - 1].strip(), locator=locator(rel, ln), line=ln))
    for mm in _MULTIPLIER.finditer(code):
        ln = _line_of(code, mm.start())
        facts.adjustments.append(Located(text=lines[ln - 1].strip(), locator=locator(rel, ln), line=ln))
    for mm in _OVERRIDE.finditer(code):
        ln = _line_of(code, mm.start())
        facts.overrides.append(Located(text=lines[ln - 1].strip(), locator=locator(rel, ln), line=ln))


# ------------------------------------------------------------------------------------------- SAS
_SAS_PROC = re.compile(r"(?is)proc\s+logistic\b(?P<opts>[^;]*);(?P<body>.*?)\brun\s*;")
_SAS_MODEL = re.compile(
    r"(?is)\bmodel\s+(?P<target>\w+)\s*(?:\((?P<resp>[^)]*)\))?\s*=\s*(?P<preds>[^/;]*)(?:/(?P<mopts>[^;]*))?;"
)
_SAS_LET = re.compile(r"(?i)%let\s+(?P<name>\w+)\s*=\s*(?P<value>[^;]+);")
_SAS_DATE = re.compile(r"'(\d{1,2}[A-Za-z]{3}\d{4})'d")


def _resolve_macros(tokens: list[str], facts: CodeFacts, depth: int = 0) -> list[str]:
    out: list[str] = []
    for tok in tokens:
        if tok.startswith("&") and depth < 5:
            const = facts.constant(tok.lstrip("&").rstrip("."))
            if const is not None:
                out.extend(_resolve_macros(const.value.split(), facts, depth + 1))
                continue
        out.append(tok)
    return out


def _extract_sas(text: str, rel: str, facts: CodeFacts) -> None:
    code = _mask_sas_comments(text)
    for mm in _SAS_LET.finditer(code):
        ln = _line_of(code, mm.start())
        value = " ".join(mm.group("value").split())
        facts.constants.append(
            Constant(
                name=mm.group("name"),
                value=value,
                text=f"%let {mm.group('name')} = {value};",
                locator=locator(rel, ln, _line_of(code, mm.end())),
                line=ln,
            )
        )
    m = _SAS_PROC.search(code)
    if m:
        facts.procedure = "PROC LOGISTIC"
        opts, body, body_start = m.group("opts"), m.group("body"), m.start("body")
        if re.search(r"(?i)\bdescending\b", opts):
            facts.event_option = "DESCENDING"
        mm = _SAS_MODEL.search(body)
        if mm:
            facts.target = mm.group("target")
            facts.predictors = [p for p in re.split(r"\s+", mm.group("preds").strip()) if p]
            ev = re.search(r"(?i)event\s*=\s*('[^']*'|\"[^\"]*\"|\w+)", mm.group("resp") or "")
            if ev:
                facts.event_option = f"EVENT={ev.group(1)}"
            if mm.group("mopts") and re.search(r"(?i)\bdescending\b", mm.group("mopts")):
                facts.event_option = "DESCENDING"
            start, end = body_start + mm.start(), body_start + mm.end()
            facts.model_statement = Located(
                text=" ".join(text[start:end].split()),
                locator=locator(rel, _line_of(text, start), _line_of(text, end)),
                line=_line_of(text, start),
            )
        cls = re.search(r"(?i)\bclass\s+([^;]*);", body)
        if cls:
            facts.class_vars = [
                re.sub(r"\(.*?\)", "", v) for v in cls.group(1).split() if not v.startswith("/")
            ]
            facts.class_vars = [v for v in facts.class_vars if v and "=" not in v]
        wt = re.search(r"(?i)\b(weight|freq)\s+(\w+)\s*;", body)
        if wt:
            facts.weight_var = f"{wt.group(1).upper()} {wt.group(2)}"
    _common_patterns(code, text, rel, facts)
    for mm in _SAS_DATE.finditer(code):
        ln = _line_of(code, mm.start())
        facts.dates.append(Located(text=text.splitlines()[ln - 1].strip(), locator=locator(rel, ln), line=ln))


# ------------------------------------------------------------------------------------------- R
_R_GLM = re.compile(r"(?s)\bglm\s*\(\s*(?P<formula>[^,~()]+~[^,]+?)\s*,(?P<rest>.*?)\)")
_R_GLM_ANY = re.compile(r"(?s)\bglm\s*\((?P<inner>.*?)\)\s*$", re.M)
_R_STMT_CONST = re.compile(r"^\s*(?P<name>[A-Z][A-Z0-9_.]*)\s*(?:<-|=)\s*(?P<value>[-+*/0-9.() ]+?)\s*$")
_R_VECTOR = re.compile(r"(?m)^\s*(?P<name>[\w.]+)\s*(?:<-|=)\s*c\((?P<items>[^)]*)\)")
_R_DATE = re.compile(r"as\.Date\(\s*['\"](\d{4}-\d{2}-\d{2})['\"]")


def _r_vectors(code: str) -> dict[str, list[str]]:
    return {
        m.group("name"): re.findall(r"['\"]([^'\"]+)['\"]", m.group("items"))
        for m in _R_VECTOR.finditer(code)
        if re.search(r"['\"]", m.group("items"))
    }


def _extract_r(text: str, rel: str, facts: CodeFacts) -> None:
    code = _mask_hash_comments(text)
    lines = text.splitlines()
    vectors = _r_vectors(code)
    start = re.search(r"\bglm\s*\(", code)
    if start is not None:
        # the whole glm(...) call, brackets matched, so arguments on later lines are included
        depth, end = 0, len(code)
        for pos in range(start.end() - 1, len(code)):
            depth += {"(": 1, ")": -1}.get(code[pos], 0)
            if depth == 0:
                end = pos + 1
                break
        call = code[start.start() : end]
        glm_line, last_line = _line_of(code, start.start()), _line_of(code, end)
        fam = re.search(r"family\s*=\s*([\w.]+(?:\([^)]*\))?)", call)
        facts.procedure = f"glm({fam.group(1) if fam else 'gaussian'})"
        if "as.formula" in call or "paste" in call:
            tgt = re.search(r"['\"]\s*([\w.]+)\s*~", call)
            facts.target = tgt.group(1) if tgt else None
            paste_arg = re.compile(r"paste0?\(\s*['\"](?P<prefix>[^'\"]*)['\"]\s*,\s*(?P<vec>[\w.]+)")
            for at in re.finditer(r"paste0?\(", call):  # try every call start: nested pastes overlap
                pv = paste_arg.match(call, at.start())
                if pv and pv.group("vec") in vectors:
                    facts.predictors = [pv.group("prefix") + v for v in vectors[pv.group("vec")]]
                    break
            if not facts.predictors:
                vec = re.search(r"paste\(\s*(?P<vec>[\w.]+)\s*,\s*collapse", call)
                if vec and vec.group("vec") in vectors:
                    facts.predictors = list(vectors[vec.group("vec")])
        else:
            m = _R_GLM.search(call)
            if m:
                formula = " ".join(m.group("formula").split())
                lhs, rhs = formula.split("~", 1)
                facts.target = lhs.strip()
                facts.predictors = [p.strip() for p in rhs.split("+") if p.strip()]
        facts.model_statement = Located(
            text=" ".join(text[start.start() : end].split()),
            locator=locator(rel, glm_line, last_line),
            line=glm_line,
        )
    for i, line in enumerate(code.splitlines(), start=1):
        for stmt in line.split(";"):
            mm = _R_STMT_CONST.match(stmt)
            if mm:
                facts.constants.append(
                    Constant(
                        name=mm.group("name"),
                        value=mm.group("value").strip(),
                        text=lines[i - 1].strip(),
                        locator=locator(rel, i),
                        line=i,
                    )
                )
    _common_patterns(code, text, rel, facts)
    for mm in _R_DATE.finditer(code):
        ln = _line_of(code, mm.start())
        facts.dates.append(Located(text=lines[ln - 1].strip(), locator=locator(rel, ln), line=ln))


# ------------------------------------------------------------------------------------------- Python
_PY_MODEL_SUFFIXES = ("Classifier", "Regressor", "LogisticRegression", "GLM", "Logit")


def _extract_python(text: str, rel: str, facts: CodeFacts) -> None:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    lines = text.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name.endswith(_PY_MODEL_SUFFIXES) and facts.procedure is None:
                facts.procedure = name
                facts.model_statement = Located(
                    text=lines[node.lineno - 1].strip(), locator=locator(rel, node.lineno), line=node.lineno
                )
            if name == "fit" and len(node.args) >= 2 and facts.target is None:
                y = node.args[1]
                if (
                    isinstance(y, ast.Subscript)
                    and isinstance(y.slice, ast.Constant)
                    and isinstance(y.slice.value, str)
                ):
                    facts.target = y.slice.value
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            tname = node.targets[0].id
            val = node.value
            if tname.isupper() and isinstance(val, ast.Constant) and isinstance(val.value, int | float):
                facts.constants.append(
                    Constant(
                        name=tname,
                        value=str(val.value),
                        text=lines[node.lineno - 1].strip(),
                        locator=locator(rel, node.lineno),
                        line=node.lineno,
                    )
                )
            if tname.isupper() and isinstance(val, ast.List | ast.Tuple):
                items = [
                    e.value for e in val.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
                ]
                if items:
                    facts.constants.append(
                        Constant(
                            name=tname,
                            value=", ".join(items),
                            text=lines[node.lineno - 1].strip(),
                            locator=locator(rel, node.lineno),
                            line=node.lineno,
                        )
                    )
                    if tname.startswith(("FEAT", "VARS", "INPUT", "COLS")):
                        facts.predictors = items
            if tname.upper() in ("TARGET", "TARGET_COL", "LABEL") and isinstance(val, ast.Constant):
                facts.target = str(val.value)
            if tname.lower() in ("feats", "features", "feature_cols", "x_cols") and isinstance(
                val, ast.ListComp | ast.BinOp
            ):
                facts.formulas.append(
                    Located(
                        text=lines[node.lineno - 1].strip(),
                        locator=locator(rel, node.lineno),
                        line=node.lineno,
                    )
                )
    for i, line in enumerate(lines, start=1):
        if re.search(r"(?i)\b(threshold|cutoff|cut_off)\b\s*[=<>]", line):
            facts.comparisons.append(Located(text=line.strip(), locator=locator(rel, i), line=i))


# ------------------------------------------------------------------------------------------- entry
def extract_facts(
    model_root: Path, code_files: list[str], language: Literal["sas", "r", "python"]
) -> CodeFacts:
    """Extract facts from the given code files (paths relative to the model directory)."""
    facts = CodeFacts(language=language, files=list(code_files))
    texts: dict[str, str] = {}
    for rel in code_files:
        text = (model_root / rel).read_text(encoding="utf-8", errors="replace")
        texts[rel] = text
        facts.suspicious.extend(_scan_lines(text, rel, SUSPICIOUS_RE, language, comments_only=False))
        facts.notes.extend(_scan_lines(text, rel, NOTE_RE, language, comments_only=True))
        if language == "sas":
            _extract_sas(text, rel, facts)
        elif language == "r":
            _extract_r(text, rel, facts)
        else:
            _extract_python(text, rel, facts)
    if language == "sas":
        facts.predictors = _resolve_macros(facts.predictors, facts)
    for rel, text in texts.items():
        masked = _mask_sas_comments(text) if language == "sas" else _mask_hash_comments(text)
        _add_comparisons_for_constants(masked, text, rel, facts)
    return facts
