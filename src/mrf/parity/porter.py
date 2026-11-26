"""Deterministic, syntax-level literal port of a legacy SAS WoE scorecard program (D-015).

What "literal" means here
-------------------------
The porter behaves like a conventional SAS-to-Python converter with a runtime library:

* DATA step statements are translated one by one into vectorised numpy code. Each SAS statement is
  copied as a ``# SAS:`` comment above its translation, so a reviewer can read them side by side.
* DATA step semantics that are visible in the syntax are kept through the runtime helpers in
  :mod:`mrf.parity.sas_runtime`: missing values, comparisons, MAX/MEAN/LOG, ROUND (halves away from
  zero) and IF/ELSE chains. The WoE macro ``%WOE`` is expanded from its own definition.
* ``PROC LOGISTIC`` is mapped to ``statsmodels`` ``Logit`` fitted on the response **as coded**.
  Like conventional converters, the literal variant does **not** apply SAS's default event
  ordering. That semantic gap is the planted parity test (D-015): the literal port fails parity
  reproducibly, and the deterministic G1 detector has to recognise why.
* The corrected variant differs only in the response coding of the fit, so the run after a human
  approves the G1 fix at Gate 3 is deterministic too.

Scope
-----
Supported: ``%let``, ``%include``, the WoE ``%macro``, DATA steps with INFILE/INPUT or SET, ARRAY,
iterative DO loops with constant bounds, IF/THEN/ELSE, DO blocks, assignments, sum statements,
LENGTH/DROP/KEEP, and PROC LOGISTIC with MODEL/OUTPUT/ODS OUTPUT. Anything else inside a DATA step
or PROC LOGISTIC raises :class:`PortError` (escalate to a human). Reporting steps (PROC SQL,
PROC PRINTTO, ODS, the export macro) are listed as "not ported" in the generated module's header.
"""

from __future__ import annotations

import bisect
import difflib
import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath, PureWindowsPath

from mrf.parity.sas_runtime import runtime_source

PORTER_VERSION = "1"
PORT_RESULT_SCHEMA = "proofline.port-result/v1"
#: Instrumentation column the port adds next to every ``X = round(expr, unit)`` assignment, so the
#: L3 tie classifier can see the unrounded value. It is not part of the SAS program.
UNROUNDED_SUFFIX = "__UNROUNDED"
INTERCEPT = "Intercept"


class PortError(ValueError):
    """The SAS program uses something the literal porter does not support. Escalate to a human."""


class PortVariant(StrEnum):
    LITERAL = "literal"
    CORRECTED = "corrected"


# ------------------------------------------------------------------------------------------------
# Parsed program model
# ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class BinSpec:
    """One WoE characteristic: ``IF variable <operator> edge_k THEN woe_column = woe_k`` (first true wins)."""

    variable: str
    woe_column: str
    edges: tuple[float, ...]
    woes: tuple[float, ...]
    operator: str = "<"
    source: str = ""
    line: int = 0

    def bin_index(self, value: float) -> int:
        """0-based bin a value falls into under this chain, with SAS missing-as-smallest semantics."""
        x = float("-inf") if value != value else float(value)  # NaN -> missing -> smallest
        for k, edge in enumerate(self.edges):
            if (
                (self.operator == "<" and x < edge)
                or (self.operator == "<=" and x <= edge)
                or (self.operator == ">" and x > edge)
                or (self.operator == ">=" and x >= edge)
            ):
                return k
        return len(self.edges)


@dataclass(frozen=True)
class LogisticSpec:
    data: str
    response: str
    covariates: tuple[str, ...]
    intercept: bool = True
    descending: bool = False
    event: str | None = None
    order: str = "FORMATTED"
    out: str | None = None
    xbeta: str | None = None
    phat: str | None = None
    params_ds: str | None = None
    line: int = 0
    source: str = ""
    statements: tuple[str, ...] = ()

    @property
    def terms(self) -> list[str]:
        return ([INTERCEPT] if self.intercept else []) + list(self.covariates)


@dataclass(frozen=True)
class InputVar:
    name: str
    kind: str  # "num" | "char"
    width: int | None = None


# Expressions -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Num:
    value: float
    text: str


@dataclass(frozen=True)
class Str:
    value: str


@dataclass(frozen=True)
class Missing:
    pass


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class ArrRef:
    name: str
    index: object


@dataclass(frozen=True)
class OfList:
    names: tuple[str, ...]


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[object, ...]


@dataclass(frozen=True)
class Unary:
    op: str
    operand: object


@dataclass(frozen=True)
class Binary:
    op: str
    left: object
    right: object


@dataclass(frozen=True)
class Compare:
    op: str
    left: object
    right: object


@dataclass(frozen=True)
class InList:
    operand: object
    values: tuple[object, ...]
    negate: bool = False


# Statements --------------------------------------------------------------------------------------


@dataclass(kw_only=True)
class Stmt:
    src: str
    line: int
    text: str


@dataclass(kw_only=True)
class AssignStmt(Stmt):
    target: str
    index: object | None
    expr: object


@dataclass(kw_only=True)
class SumStmt(Stmt):
    target: str
    expr: object


@dataclass(kw_only=True)
class IfStmt(Stmt):
    cond: object
    then: Stmt | None
    else_: Stmt | None
    else_text: str = "else"


@dataclass(kw_only=True)
class BlockStmt(Stmt):
    body: list[Stmt]


@dataclass(kw_only=True)
class DoLoopStmt(Stmt):
    var: str
    start: float
    stop: float
    by: float
    body: list[Stmt]


@dataclass(kw_only=True)
class WoeStmt(Stmt):
    spec: BinSpec


@dataclass(kw_only=True)
class ArrayStmt(Stmt):
    name: str
    elements: list[str]


@dataclass(kw_only=True)
class LengthStmt(Stmt):
    decls: list[tuple[str, str, int | None]]


@dataclass(kw_only=True)
class NoopStmt(Stmt):
    reason: str


@dataclass
class DataStep:
    out: str
    src: str
    line: int
    text: str
    set_ds: str | None = None
    input_vars: list[InputVar] | None = None
    firstobs: int = 1
    statements: list[Stmt] = field(default_factory=list)
    drop: list[str] = field(default_factory=list)
    keep: list[str] = field(default_factory=list)


@dataclass
class LogisticStep:
    spec: LogisticSpec


@dataclass
class SasProgram:
    """A parsed SAS scorecard program, plus everything the parity engine needs from it."""

    main_name: str
    source_sha256: dict[str, str]
    macro_vars: dict[str, str]
    steps: list[DataStep | LogisticStep]
    bins: list[BinSpec]
    exports: dict[str, tuple[str, list[str] | None]]
    notes: list[str]

    @property
    def logistic(self) -> LogisticSpec:
        specs = [s.spec for s in self.steps if isinstance(s, LogisticStep)]
        if len(specs) != 1:
            raise PortError(f"expected exactly one PROC LOGISTIC step, found {len(specs)}")
        return specs[0]

    def macro_number(self, name: str) -> float | None:
        value = self.macro_vars.get(name.upper())
        try:
            return float(value) if value is not None else None
        except ValueError:
            return None

    @property
    def cutoff(self) -> float | None:
        """The decision cut-off, from ``%let CUTOFF``, when the program defines one."""
        return self.macro_number("CUTOFF")

    @property
    def scored_export(self) -> tuple[str, list[str] | None]:
        for fname, (ds, keep) in self.exports.items():
            if fname.lower() == "scored.csv":
                return ds, keep
        data_steps = [s for s in self.steps if isinstance(s, DataStep)]
        if not data_steps:
            raise PortError("the program has no DATA step")
        return data_steps[-1].out, None


@dataclass(frozen=True)
class PortedModule:
    """Generated Python source for one variant, with what the parity harness needs to run it."""

    variant: PortVariant
    source: str
    sha256: str
    program: SasProgram
    model_terms: tuple[str, ...]
    output_columns: tuple[str, ...]


# ------------------------------------------------------------------------------------------------
# Tokenizer and pre-processing
# ------------------------------------------------------------------------------------------------

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<str>'(?:[^']|'')*'|"(?:[^"]|"")*")
  | (?P<amp>&[A-Za-z_]\w*\.?)
  | (?P<macro>%[A-Za-z_]\w*)
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)
  | (?P<name>[A-Za-z_]\w*)
  | (?P<op>\*\*|<=|>=|\^=|~=|¬=|\|\||[-+*/<>=(){}\[\],;:$.&|^~¬!#@?`\\])
    """,
    re.VERBOSE,
)
_MACRO_DEF_RE = re.compile(r"%macro\s+([A-Za-z_]\w*)\s*(?:\(([^)]*)\))?\s*;(.*?)%mend\b[^;]*;", re.I | re.S)
_LET_RE = re.compile(r"%let\s+([A-Za-z_]\w*)\s*=\s*([^;]*);", re.I)
_CMP_OPS = {
    "=": "EQ",
    "EQ": "EQ",
    "^=": "NE",
    "~=": "NE",
    "¬=": "NE",
    "NE": "NE",
    "<": "LT",
    "LT": "LT",
    "<=": "LE",
    "LE": "LE",
    ">": "GT",
    "GT": "GT",
    ">=": "GE",
    "GE": "GE",
}


@dataclass(frozen=True)
class _Tok:
    kind: str  # name | num | str | op | macro | amp | eof
    text: str
    src: str
    start: int
    end: int
    line: int

    @property
    def up(self) -> str:
        return self.text.upper()


@dataclass
class _MacroDef:
    name: str
    params: list[str]
    body: str
    src: str
    body_start: int


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _blank(chars: list[str], start: int, end: int) -> None:
    for k in range(start, end):
        if chars[k] != "\n":
            chars[k] = " "


def _strip_block_comments(text: str) -> str:
    """Replace /* ... */ comments with blanks, keeping newlines so line numbers survive."""
    chars = list(text)
    i, n, quote = 0, len(text), ""
    while i < n:
        c = text[i]
        if quote:
            if c == quote:
                quote = ""
            i += 1
            continue
        if c in "'\"":
            quote = c
            i += 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            _blank(chars, i, j)
            i = j
            continue
        i += 1
    return "".join(chars)


def _line_starts(text: str) -> list[int]:
    return [0] + [m.end() for m in re.finditer(r"\n", text)]


def _tokenize(text: str, src: str, *, at: _Tok | None = None) -> list[_Tok]:
    """Tokenise SAS text. With ``at``, every token takes that token's position (macro expansion)."""
    starts = _line_starts(text)
    toks: list[_Tok] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if m is None:  # an unexpected character: keep it as a one-character operator token
            kind, value, end = "op", text[pos], pos + 1
        else:
            kind, value, end = m.lastgroup or "op", m.group(), m.end()
        if kind != "ws":
            if at is not None:
                toks.append(_Tok(kind, value, at.src, at.start, at.end, at.line))
            else:
                line = bisect.bisect_right(starts, pos)
                toks.append(_Tok(kind, value, src, pos, end, line))
        pos = end
    return toks


def _unquote(text: str) -> str:
    q = text[0]
    return text[1:-1].replace(q * 2, q)


def _basename(path: str) -> str:
    return (PureWindowsPath(path).name if "\\" in path else PurePosixPath(path).name).lower()


def _expand_range(a: str, b: str) -> list[str]:
    ma, mb = re.fullmatch(r"(.*?)(\d+)", a), re.fullmatch(r"(.*?)(\d+)", b)
    if not ma or not mb or ma.group(1).upper() != mb.group(1).upper():
        raise PortError(f"unsupported variable list {a}-{b}")
    lo, hi = int(ma.group(2)), int(mb.group(2))
    if hi < lo:
        raise PortError(f"descending variable list {a}-{b}")
    return [f"{ma.group(1).upper()}{k}" for k in range(lo, hi + 1)]


def _split_args(toks: list[_Tok]) -> list[list[_Tok]]:
    """Split the tokens between a macro call's parentheses at top-level commas."""
    args: list[list[_Tok]] = [[]]
    depth = 0
    for t in toks:
        if t.kind == "op" and t.text == "(":
            depth += 1
        elif t.kind == "op" and t.text == ")":
            depth -= 1
        if t.kind == "op" and t.text == "," and depth == 0:
            args.append([])
        else:
            args[-1].append(t)
    return args


def _woe_macro_semantics(m: _MacroDef) -> tuple[str, str, str] | None:
    """(operator, prefix, suffix) when a macro body is the WoE IF/ELSE chain over EDGES and WOES lists."""
    if len(m.params) != 3:
        return None
    v, edges, woes = (re.escape(p.strip()) for p in m.params)
    body = " ".join(m.body.split())
    loop = re.search(r"%do\s+(\w+)\s*=\s*1\s+%to\s+&(\w+)\.?\s*;", body, re.I)
    if loop is None:
        return None
    i, n = (re.escape(g) for g in loop.groups())
    count = re.search(rf"%let\s+{n}\s*=\s*%sysfunc\(\s*countw\(\s*&{edges}\b", body, re.I)
    chain = re.search(rf"%if\s+&{i}\s*>\s*1\s+%then\s+else\s*;", body, re.I)
    cond = re.search(rf"if\s+&{v}\.?\s*(<=|<|>=|>|lt|le|gt|ge)\s*%scan\(\s*&{edges}\s*,\s*&{i}\b", body, re.I)
    then = re.search(rf"then\s+(\w*)&{v}\.?(\w*)\s*=\s*%scan\(\s*&{woes}\s*,\s*&{i}\b", body, re.I)
    last = re.search(
        rf"else\s+(\w*)&{v}\.?(\w*)\s*=\s*%scan\(\s*&{woes}\s*,\s*%eval\(\s*&{n}\s*\+\s*1\s*\)", body, re.I
    )
    if not all((count, chain, cond, then, last)) or then.groups() != last.groups():  # type: ignore[union-attr]
        return None
    op = cond.group(1).upper()  # type: ignore[union-attr]
    op = {"LT": "<", "LE": "<=", "GT": ">", "GE": ">="}.get(op, op)
    return op, then.group(1).upper(), then.group(2).upper()  # type: ignore[union-attr]


# ------------------------------------------------------------------------------------------------
# Parser
# ------------------------------------------------------------------------------------------------

_SKIP_GLOBAL = {"OPTIONS", "ODS", "TITLE", "FOOTNOTE", "LIBNAME", "FILENAME", "X", "OPTION", "DM"}
_NOOP_DATA = {"FORMAT", "LABEL", "INFORMAT", "ATTRIB"}
_UNSUPPORTED_DATA = {
    "RETAIN": "RETAIN (values carried across rows)",
    "OUTPUT": "explicit OUTPUT",
    "DELETE": "DELETE",
    "MERGE": "MERGE",
    "BY": "BY-group processing",
    "WHERE": "WHERE",
    "STOP": "STOP",
    "RETURN": "RETURN",
    "SELECT": "SELECT/WHEN",
    "CALL": "CALL routines",
    "LINK": "LINK",
    "GOTO": "GOTO",
    "PUT": "PUT",
    "FILE": "FILE",
    "UPDATE": "UPDATE",
    "MODIFY": "MODIFY",
}


class _Parser:
    def __init__(self, main_name: str, main_source: str, includes: Mapping[str, str]) -> None:
        self.sources: dict[str, str] = {}
        self.macros: dict[str, _MacroDef] = {}
        self.lets: dict[str, str] = {}
        self.notes: list[str] = []
        self.includes = {_basename(k): (k, v) for k, v in includes.items()}
        self.sha: dict[str, str] = {}
        raw = self._load(main_name, main_source, depth=0)
        self.toks = self._expand(raw, depth=0) + [_Tok("eof", "", main_name, 0, 0, 0)]
        self.i = 0
        self.arrays: dict[str, list[str]] = {}
        self.exports: dict[str, tuple[str, list[str] | None]] = {}
        self._woe_cache: dict[str, tuple[str, str, str] | None] = {}

    # -- loading --------------------------------------------------------------------------------

    def _load(self, label: str, text: str, depth: int) -> list[_Tok]:
        if depth > 5:
            raise PortError("%include nesting deeper than 5")
        self.sha[label] = _sha256(text)
        blanked = _strip_block_comments(text)
        chars = list(blanked)
        for m in _MACRO_DEF_RE.finditer(blanked):
            params = [p.strip().rstrip("=").upper() for p in (m.group(2) or "").split(",") if p.strip()]
            self.macros[m.group(1).upper()] = _MacroDef(
                m.group(1).upper(), params, m.group(3), label, m.start(3)
            )
            _blank(chars, m.start(), m.end())
        blanked = "".join(chars)
        chars = list(blanked)
        for m in _LET_RE.finditer(blanked):
            name, value = m.group(1).upper(), " ".join(m.group(2).split())
            if name in self.lets and self.lets[name] != value:
                raise PortError(f"%let {name} is defined twice with different values")
            self.lets[name] = value
            _blank(chars, m.start(), m.end())
        blanked = "".join(chars)
        self.sources[label] = text  # comments in the generated code quote the original text
        toks = _tokenize(blanked, label)
        out: list[_Tok] = []
        k = 0
        while k < len(toks):
            t = toks[k]
            if t.kind == "macro" and t.up == "%INCLUDE":
                if k + 2 >= len(toks) or toks[k + 1].kind != "str" or toks[k + 2].text != ";":
                    raise PortError(f"unsupported %include form at {label}:{t.line}")
                path = _unquote(toks[k + 1].text)
                key = _basename(path)
                if key not in self.includes:
                    raise PortError(f"%include {path!r}: the included file was not provided to the porter")
                inc_label, inc_text = self.includes[key]
                out.extend(self._load(_basename(inc_label), inc_text, depth + 1))
                k += 3
                continue
            out.append(t)
            k += 1
        return out

    def _expand(self, toks: list[_Tok], depth: int) -> list[_Tok]:
        if depth > 10:
            raise PortError("macro variables nested deeper than 10")
        out: list[_Tok] = []
        for t in toks:
            if t.kind == "amp":
                name = t.text[1:].rstrip(".").upper()
                if name in self.lets:
                    out.extend(self._expand(_tokenize(self.lets[name], t.src, at=t), depth + 1))
                    continue
            out.append(t)
        return out

    # -- token helpers --------------------------------------------------------------------------

    def peek(self, k: int = 0) -> _Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> _Tok:
        t = self.peek()
        self.i = min(self.i + 1, len(self.toks) - 1)
        return t

    @property
    def prev(self) -> _Tok:
        return self.toks[max(self.i - 1, 0)]

    def at_op(self, text: str, k: int = 0) -> bool:
        t = self.peek(k)
        return t.kind == "op" and t.text == text

    def at_kw(self, word: str, k: int = 0) -> bool:
        t = self.peek(k)
        return t.kind == "name" and t.up == word

    def expect_op(self, text: str) -> _Tok:
        t = self.next()
        if not (t.kind == "op" and t.text == text):
            raise PortError(f"expected {text!r} at {t.src}:{t.line}, found {t.text!r}")
        return t

    def expect_name(self) -> _Tok:
        t = self.next()
        if t.kind != "name":
            raise PortError(f"expected a name at {t.src}:{t.line}, found {t.text!r}")
        return t

    def text(self, a: _Tok, b: _Tok) -> str:
        if a.src == b.src and b.end >= a.start:
            return " ".join(self.sources[a.src][a.start : b.end].split())
        return f"{a.text} ... {b.text}"

    def skip_statement(self) -> None:
        while not self.at_op(";") and self.peek().kind != "eof":
            self.next()
        if self.at_op(";"):
            self.next()

    def at_step_boundary(self) -> bool:
        return self.at_kw("DATA") or self.at_kw("PROC") or self.peek().kind == "eof"

    def skip_step(self) -> None:
        """Skip to RUN; / QUIT; or to the next DATA/PROC statement (an implicit step boundary)."""
        while self.peek().kind != "eof":
            if (self.at_kw("RUN") or self.at_kw("QUIT")) and self.at_op(";", 1):
                self.next()
                self.next()
                return
            self.skip_statement()
            if self.at_step_boundary():
                return

    # -- program --------------------------------------------------------------------------------

    def parse_program(self) -> list[DataStep | LogisticStep]:
        steps: list[DataStep | LogisticStep] = []
        while self.peek().kind != "eof":
            t = self.peek()
            if t.kind == "op" and t.text == ";":
                self.next()
            elif t.kind == "op" and t.text == "*":
                self.skip_statement()  # statement comment
            elif t.kind == "macro":
                self._top_level_macro()
            elif t.kind == "name" and t.up == "DATA":
                steps.append(self._data_step())
            elif t.kind == "name" and t.up == "PROC":
                step = self._proc()
                if step is not None:
                    steps.append(step)
            elif t.kind == "name" and t.up in _SKIP_GLOBAL:
                self.skip_statement()
                self.notes.append(f"{t.up} statement ({t.src}:{t.line}): output settings only")
            elif t.kind == "name" and t.up in ("RUN", "QUIT"):
                self.skip_statement()
            else:
                raise PortError(f"unsupported top-level statement {t.text!r} at {t.src}:{t.line}")
        return steps

    def _macro_args(self) -> list[_Tok]:
        """Tokens between the parentheses of a macro call (empty when there are none)."""
        if not self.at_op("("):
            return []
        self.next()
        depth, toks = 1, []
        while self.peek().kind != "eof":
            t = self.next()
            if t.kind == "op" and t.text == "(":
                depth += 1
            elif t.kind == "op" and t.text == ")":
                depth -= 1
                if depth == 0:
                    return toks
            toks.append(t)
        raise PortError("unbalanced parentheses in a macro call")

    def _top_level_macro(self) -> None:
        t = self.next()
        name = t.up
        if name in ("%PUT", "%SYSEXEC"):
            self.skip_statement()
            return
        args = _split_args(self._macro_args())
        if self.at_op(";"):
            self.next()
        if len(args) == 2 and args[0] and args[1]:  # an export macro: %EXP(dataset(keep=...), file.csv)
            ds_toks, file_toks = args
            fname = "".join(x.text for x in file_toks).strip()
            if fname.lower().endswith(".csv") and ds_toks[0].kind == "name":
                keep: list[str] | None = None
                ups = [x.up for x in ds_toks]
                if "KEEP" in ups:
                    k = ups.index("KEEP") + 2  # skip KEEP and '='
                    names = [x for x in ds_toks[k:] if not (x.kind == "op" and x.text == ")")]
                    keep = self._var_list_from(names)
                self.exports[fname] = (ds_toks[0].up, keep)
                self.notes.append(f"{t.text}(...) ({t.src}:{t.line}): export of {ds_toks[0].up} to {fname}")
                return
        self.notes.append(f"macro call {t.text} ({t.src}:{t.line}) at top level: not ported")

    def _var_list_from(self, toks: list[_Tok]) -> list[str]:
        names: list[str] = []
        k = 0
        while k < len(toks):
            t = toks[k]
            if t.kind != "name":
                raise PortError(f"unexpected {t.text!r} in a variable list at {t.src}:{t.line}")
            if k + 2 < len(toks) and toks[k + 1].text == "-" and toks[k + 2].kind == "name":
                names.extend(_expand_range(t.text, toks[k + 2].text))
                k += 3
            elif k + 1 < len(toks) and toks[k + 1].text == ":":
                names.append(t.up + ":")
                k += 2
            else:
                names.append(t.up)
                k += 1
        return names

    def _var_list(self, stops: tuple[str, ...] = (";",)) -> list[str]:
        toks: list[_Tok] = []
        while not any(self.at_op(s) for s in stops):
            if self.peek().kind == "eof":
                raise PortError("unterminated variable list")
            toks.append(self.next())
        return self._var_list_from(toks)

    # -- DATA step ------------------------------------------------------------------------------

    def _data_step(self) -> DataStep:
        head = self.next()
        names: list[str] = []
        while not self.at_op(";"):
            t = self.next()
            if t.kind != "name":
                raise PortError(f"unsupported DATA statement option {t.text!r} at {t.src}:{t.line}")
            names.append(t.up)
        self.expect_op(";")
        if len(names) != 1 or names[0] == "_NULL_":
            raise PortError(f"DATA step at {head.src}:{head.line} must create exactly one dataset")
        step = DataStep(out=names[0], src=head.src, line=head.line, text=self.text(head, self.prev))
        self.arrays = {}
        while True:
            t = self.peek()
            if t.kind == "eof":
                raise PortError(f"DATA step at {head.src}:{head.line} has no RUN statement")
            if self.at_kw("RUN") and self.at_op(";", 1):
                self.next()
                self.next()
                break
            if self.at_kw("DATA") or self.at_kw("PROC"):
                break  # implicit step boundary
            stmt = self._statement(step)
            if stmt is not None:
                step.statements.append(stmt)
        return step

    def _statement(self, step: DataStep) -> Stmt | None:
        t = self.peek()
        if t.kind == "op" and t.text == ";":
            self.next()
            return None
        if t.kind == "op" and t.text == "*":
            self.skip_statement()
            return None
        if t.kind == "macro":
            return self._macro_statement()
        if t.kind != "name":
            raise PortError(f"unexpected {t.text!r} at {t.src}:{t.line}")
        nxt = self.peek(1)
        kw = t.up
        if nxt.kind == "op" and (nxt.text in ("=", "{", "[") or (nxt.text == "(" and kw in self.arrays)):
            return self._assignment()
        if kw == "IF":
            return self._if(step)
        if kw == "DO":
            return self._do(step)
        if kw == "ARRAY":
            return self._array()
        if kw == "SET":
            self.next()
            ds = self.expect_name()
            if not self.at_op(";"):
                raise PortError(f"SET with options or several datasets at {t.src}:{t.line}")
            self.next()
            step.set_ds = ds.up
            return None
        if kw == "INFILE":
            self._infile(step)
            return None
        if kw == "INPUT":
            self._input(step)
            return None
        if kw == "LENGTH":
            return self._length()
        if kw in ("DROP", "KEEP"):
            self.next()
            names = self._var_list()
            self.expect_op(";")
            (step.drop if kw == "DROP" else step.keep).extend(names)
            return None
        if kw in _NOOP_DATA:
            start = self.next()
            self.skip_statement()
            return NoopStmt(src=t.src, line=t.line, text=self.text(start, self.prev), reason="display only")
        if kw in _UNSUPPORTED_DATA:
            raise PortError(
                f"{_UNSUPPORTED_DATA[kw]} at {t.src}:{t.line} is not supported by the literal porter"
            )
        if nxt.kind == "op" and nxt.text == "+":
            return self._sum_statement()
        raise PortError(f"unsupported DATA step statement {t.text!r} at {t.src}:{t.line}")

    def _assignment(self) -> AssignStmt:
        start = self.next()
        index = None
        if self.at_op("{") or self.at_op("[") or self.at_op("("):
            close = {"{": "}", "[": "]", "(": ")"}[self.next().text]
            index = self._expr()
            self.expect_op(close)
        self.expect_op("=")
        expr = self._expr()
        end = self.expect_op(";")
        return AssignStmt(
            src=start.src,
            line=start.line,
            text=self.text(start, end),
            target=start.up,
            index=index,
            expr=expr,
        )

    def _sum_statement(self) -> SumStmt:
        start = self.next()
        self.expect_op("+")
        expr = self._expr()
        end = self.expect_op(";")
        return SumStmt(src=start.src, line=start.line, text=self.text(start, end), target=start.up, expr=expr)

    def _if(self, step: DataStep) -> IfStmt:
        start = self.next()
        cond = self._expr()
        if self.at_op(";"):
            raise PortError(f"subsetting IF at {start.src}:{start.line} is not supported")
        if not self.at_kw("THEN"):
            raise PortError(f"expected THEN at {start.src}:{start.line}")
        then_tok = self.next()
        head = self.text(start, then_tok)
        then = self._statement(step)
        else_ = None
        else_text = "else"
        if self.at_kw("ELSE"):
            self.next()
            else_ = self._statement(step)
        return IfStmt(
            src=start.src, line=start.line, text=head, cond=cond, then=then, else_=else_, else_text=else_text
        )

    def _block_body(self, step: DataStep, start: _Tok) -> list[Stmt]:
        body: list[Stmt] = []
        while True:
            if self.peek().kind == "eof":
                raise PortError(f"DO at {start.src}:{start.line} has no END")
            if self.at_kw("END") and self.at_op(";", 1):
                self.next()
                self.next()
                return body
            stmt = self._statement(step)
            if stmt is not None:
                body.append(stmt)

    def _const(self, e: object) -> float:
        if isinstance(e, Num):
            return e.value
        if isinstance(e, Unary) and e.op in ("-", "+"):
            v = self._const(e.operand)
            return -v if e.op == "-" else v
        raise PortError("DO loop bounds must be numeric constants")

    def _do(self, step: DataStep) -> Stmt:
        start = self.next()
        if self.at_op(";"):
            self.next()
            head = self.text(start, self.prev)
            return BlockStmt(src=start.src, line=start.line, text=head, body=self._block_body(step, start))
        if self.peek().kind == "name" and self.at_op("=", 1):
            var = self.next().up
            self.next()
            lo = self._const(self._expr())
            if not self.at_kw("TO"):
                raise PortError(f"only DO var = a TO b loops are supported ({start.src}:{start.line})")
            self.next()
            hi = self._const(self._expr())
            by = 1.0
            if self.at_kw("BY"):
                self.next()
                by = self._const(self._expr())
            semi = self.expect_op(";")
            if by == 0:
                raise PortError("DO loop with BY 0")
            head = self.text(start, semi)
            body = self._block_body(step, start)
            return DoLoopStmt(
                src=start.src, line=start.line, text=head, var=var, start=lo, stop=hi, by=by, body=body
            )
        raise PortError(f"unsupported DO form at {start.src}:{start.line} (DO WHILE/UNTIL are not supported)")

    def _array(self) -> ArrayStmt:
        start = self.next()
        name = self.expect_name().up
        size: int | None = None
        if self.at_op("{") or self.at_op("[") or self.at_op("("):
            close = {"{": "}", "[": "]", "(": ")"}[self.next().text]
            t = self.next()
            if t.kind == "num":
                size = int(float(t.text))
            elif not (t.kind == "op" and t.text == "*"):
                raise PortError(f"unsupported array dimension at {start.src}:{start.line}")
            self.expect_op(close)
        if self.at_op("$"):
            raise PortError(f"character arrays are not supported ({start.src}:{start.line})")
        elements = self._var_list()
        end = self.expect_op(";")
        if not elements and size:
            elements = [f"{name}{k}" for k in range(1, size + 1)]
        if size is not None and len(elements) != size:
            raise PortError(f"array {name} declares {size} elements but lists {len(elements)}")
        self.arrays[name] = elements
        return ArrayStmt(
            src=start.src, line=start.line, text=self.text(start, end), name=name, elements=elements
        )

    def _length(self) -> LengthStmt:
        start = self.next()
        decls: list[tuple[str, str, int | None]] = []
        pending: list[str] = []
        while not self.at_op(";"):
            t = self.next()
            if t.kind == "name":
                pending.append(t.up)
            elif t.kind == "op" and t.text == "$":
                width = None
                if self.peek().kind == "num":
                    width = int(float(self.next().text))
                decls.extend((p, "char", width or 8) for p in pending)
                pending = []
            elif t.kind == "num":
                decls.extend((p, "num", None) for p in pending)
                pending = []
            else:
                raise PortError(f"unsupported LENGTH syntax at {t.src}:{t.line}")
        end = self.expect_op(";")
        if pending:
            raise PortError(f"LENGTH without a length at {start.src}:{start.line}")
        return LengthStmt(src=start.src, line=start.line, text=self.text(start, end), decls=decls)

    def _infile(self, step: DataStep) -> None:
        start = self.next()
        dsd, dlm = False, None
        while not self.at_op(";"):
            t = self.next()
            if t.kind == "name" and t.up == "DSD":
                dsd = True
            elif t.kind == "name" and t.up == "FIRSTOBS" and self.at_op("="):
                self.next()
                step.firstobs = int(float(self.next().text))
            elif t.kind == "name" and t.up in ("DLM", "DELIMITER") and self.at_op("="):
                self.next()
                dlm = self.next().text
        self.expect_op(";")
        if not dsd or (dlm is not None and _unquote(dlm) != ","):
            raise PortError(
                f"only comma-separated INFILE ... DSD input is supported ({start.src}:{start.line})"
            )

    def _input(self, step: DataStep) -> None:
        start = self.next()
        spec: list[InputVar] = []
        while not self.at_op(";"):
            t = self.next()
            if t.kind != "name":
                raise PortError(f"unsupported INPUT item {t.text!r} at {t.src}:{t.line}")
            names = [t.up]
            if self.at_op("-") and self.peek(1).kind == "name":
                self.next()
                names = _expand_range(t.text, self.next().text)
            if self.at_op(":"):
                self.next()
            kind, width = "num", None
            if self.at_op("$"):
                self.next()
                kind, width = "char", 8
                if self.peek().kind == "num":
                    width = int(float(self.next().text.rstrip(".")))
            elif self.peek().kind == "name" and self.at_op(".", 1):
                raise PortError(f"numeric informats in INPUT are not supported ({start.src}:{start.line})")
            spec.extend(InputVar(n, kind, width) for n in names)
        self.expect_op(";")
        step.input_vars = spec

    def _macro_statement(self) -> Stmt | None:
        t = self.next()
        name = t.up[1:]
        if name == "PUT":
            self.skip_statement()
            return None
        args = _split_args(self._macro_args())
        if self.at_op(";"):
            self.next()
        macro = self.macros.get(name)
        if macro is None:
            raise PortError(f"macro {t.text} at {t.src}:{t.line} is not defined in the program")
        sem = self._woe_semantics(macro)
        if sem is not None:
            return self._woe_stmt(
                macro, sem, [" ".join(x.text for x in a) for a in args], t.src, t.line, t.text
            )
        # a wrapper macro whose body is only calls to the WoE macro, e.g. %APPLY_WOE
        stmts: list[Stmt] = []
        rest = macro.body
        src_text = self.sources[macro.src]
        starts = _line_starts(src_text)
        for m in re.finditer(r"%([A-Za-z_]\w*)\s*\(([^()]*)\)", macro.body):
            inner = self.macros.get(m.group(1).upper())
            inner_sem = self._woe_semantics(inner) if inner is not None else None
            if inner is None or inner_sem is None:
                raise PortError(f"macro {t.text} calls {m.group(1)}, which is not the WoE IF/ELSE pattern")
            offset = macro.body_start + m.start()
            line = bisect.bisect_right(starts, offset)
            args_text = [a.strip() for a in m.group(2).split(",")]
            stmts.append(
                self._woe_stmt(inner, inner_sem, args_text, macro.src, line, " ".join(m.group().split()))
            )
            rest = rest.replace(m.group(), " ", 1)
        if rest.strip(" \n\t;") or not stmts:
            raise PortError(f"macro {t.text} contains SAS code the literal porter does not expand")
        return BlockStmt(src=t.src, line=t.line, text=t.text, body=stmts)

    def _woe_semantics(self, macro: _MacroDef) -> tuple[str, str, str] | None:
        if macro.name not in self._woe_cache:
            self._woe_cache[macro.name] = _woe_macro_semantics(macro)
        return self._woe_cache[macro.name]

    def _woe_stmt(
        self, macro: _MacroDef, sem: tuple[str, str, str], args: list[str], src: str, line: int, text: str
    ) -> WoeStmt:
        if len(args) != 3:
            raise PortError(f"%{macro.name} at {src}:{line} needs 3 arguments")
        var = args[0].strip().upper()
        try:
            edges = tuple(float(x) for x in args[1].split())
            woes = tuple(float(x) for x in args[2].split())
        except ValueError as exc:
            raise PortError(f"non-numeric bin edge or WoE in %{macro.name} at {src}:{line}") from exc
        if len(woes) != len(edges) + 1:
            raise PortError(
                f"%{macro.name}({var}) at {src}:{line}: {len(edges)} edges need {len(edges) + 1} WoE values"
            )
        op, prefix, suffix = sem
        spec = BinSpec(var, f"{prefix}{var}{suffix}", edges, woes, op, src, line)
        return WoeStmt(src=src, line=line, text=text, spec=spec)

    # -- PROC -----------------------------------------------------------------------------------

    def _proc(self) -> LogisticStep | None:
        start = self.next()
        name = self.expect_name().up
        if name == "LOGISTIC":
            return LogisticStep(self._logistic(start))
        self.skip_step()
        self.notes.append(f"PROC {name} ({start.src}:{start.line}): reporting or export only")
        return None

    def _logistic(self, start: _Tok) -> LogisticSpec:
        stmts: list[str] = []
        data, descending, order = None, False, "FORMATTED"
        while not self.at_op(";"):
            t = self.next()
            if t.kind == "name" and t.up == "DATA" and self.at_op("="):
                self.next()
                data = self.expect_name().up
            elif t.kind == "name" and t.up in ("DESCENDING", "DESC"):
                descending = True
            elif t.kind == "name" and t.up == "ORDER" and self.at_op("="):
                self.next()
                order = self.expect_name().up
        self.expect_op(";")
        stmts.append(self.text(start, self.prev))
        if data is None:
            raise PortError(f"PROC LOGISTIC at {start.src}:{start.line} has no DATA= option")
        response = None
        covariates: list[str] = []
        intercept, event = True, None
        out = xbeta = phat = params = None
        while True:
            t = self.peek()
            if t.kind == "eof" or self.at_kw("DATA") or self.at_kw("PROC"):
                break
            if (self.at_kw("RUN") or self.at_kw("QUIT")) and self.at_op(";", 1):
                self.next()
                self.next()
                break
            kw = t.up
            if kw == "MODEL":
                self.next()
                response = self.expect_name().up
                if self.at_op("("):
                    opts = self._macro_args()
                    ups = [x.up for x in opts]
                    if "DESCENDING" in ups or "DESC" in ups:
                        descending = True
                    if "EVENT" in ups:
                        k = ups.index("EVENT") + 2
                        event = _unquote(opts[k].text) if opts[k].kind == "str" else opts[k].text
                    if "ORDER" in ups:
                        order = opts[ups.index("ORDER") + 2].up
                self.expect_op("=")
                covariates = self._var_list(stops=(";", "/"))
                if self.at_op("/"):
                    self.next()
                    while not self.at_op(";"):
                        o = self.next()
                        if o.kind == "name" and o.up == "NOINT":
                            intercept = False
                        elif o.kind == "name" and o.up == "SELECTION" and self.at_op("="):
                            self.next()
                            if self.expect_name().up != "NONE":
                                raise PortError(
                                    "SELECTION= needs the final variable list from the SAS output (G11)"
                                )
                        elif o.kind == "name" and o.up == "LINK" and self.at_op("="):
                            self.next()
                            if self.expect_name().up != "LOGIT":
                                raise PortError("only LINK=LOGIT is supported")
                end = self.expect_op(";")
                stmts.append(self.text(t, end))
            elif kw == "OUTPUT":
                self.next()
                while not self.at_op(";"):
                    k = self.expect_name().up
                    self.expect_op("=")
                    val = self.expect_name().up
                    if k == "OUT":
                        out = val
                    elif k == "XBETA":
                        xbeta = val
                    elif k in ("P", "PRED", "PREDICTED", "PROB", "PROBABILITY"):
                        phat = val
                    else:
                        raise PortError(f"OUTPUT keyword {k}= is not supported by the literal porter")
                end = self.expect_op(";")
                stmts.append(self.text(t, end))
            elif kw == "ODS":
                self.next()
                while not self.at_op(";"):
                    o = self.next()
                    if o.kind == "name" and o.up == "PARAMETERESTIMATES" and self.at_op("="):
                        self.next()
                        params = self.expect_name().up
                end = self.expect_op(";")
                stmts.append(self.text(t, end))
            elif kw == "CLASS":
                raise PortError(
                    "CLASS variables (G2: effect vs reference coding) are not supported by the literal porter"
                )
            elif kw in ("WEIGHT", "FREQ"):
                raise PortError(f"{kw} (G8) is not supported by the literal porter")
            elif kw in ("BY", "SCORE", "STRATA", "OFFSET"):
                raise PortError(f"PROC LOGISTIC {kw} statement is not supported by the literal porter")
            else:
                self.skip_statement()
                self.notes.append(f"PROC LOGISTIC {kw} statement ({t.src}:{t.line}): output only")
        if response is None:
            raise PortError(f"PROC LOGISTIC at {start.src}:{start.line} has no MODEL statement")
        return LogisticSpec(
            data=data,
            response=response,
            covariates=tuple(covariates),
            intercept=intercept,
            descending=descending,
            event=event,
            order=order,
            out=out,
            xbeta=xbeta,
            phat=phat,
            params_ds=params,
            line=start.line,
            source=start.src,
            statements=tuple(stmts),
        )

    # -- expressions ----------------------------------------------------------------------------

    def _expr(self) -> object:
        return self._or()

    def _or(self) -> object:
        left = self._and()
        while self.at_kw("OR") or self.at_op("|") or self.at_op("!"):
            self.next()
            left = Binary("OR", left, self._and())
        return left

    def _and(self) -> object:
        left = self._cmp()
        while self.at_kw("AND") or self.at_op("&"):
            self.next()
            left = Binary("AND", left, self._cmp())
        return left

    def _cmp_op(self) -> str | None:
        t = self.peek()
        if t.kind == "op" and t.text in _CMP_OPS:
            return _CMP_OPS[t.text]
        if t.kind == "name" and t.up in ("EQ", "NE", "LT", "LE", "GT", "GE"):
            return t.up
        return None

    def _cmp(self) -> object:
        left = self._concat()
        negate = False
        if self.at_kw("NOT") and self.at_kw("IN", 1):
            self.next()
            negate = True
        if self.at_kw("IN"):
            self.next()
            self.expect_op("(")
            values: list[object] = []
            while not self.at_op(")"):
                values.append(self._unary())
                if self.at_op(","):
                    self.next()
            self.expect_op(")")
            return InList(left, tuple(values), negate)
        op = self._cmp_op()
        if op is None:
            return left
        self.next()
        node = Compare(op, left, self._concat())
        if self._cmp_op() is not None:
            t = self.peek()
            raise PortError(f"chained comparison at {t.src}:{t.line} is not supported")
        return node

    def _concat(self) -> object:
        left = self._add()
        while self.at_op("||"):
            self.next()
            left = Binary("||", left, self._add())
        return left

    def _add(self) -> object:
        left = self._mul()
        while self.at_op("+") or self.at_op("-"):
            op = self.next().text
            left = Binary(op, left, self._mul())
        return left

    def _mul(self) -> object:
        left = self._unary()
        while self.at_op("*") or self.at_op("/"):
            op = self.next().text
            left = Binary(op, left, self._unary())
        return left

    def _unary(self) -> object:
        if self.at_op("-") or self.at_op("+"):
            op = self.next().text
            return Unary(op, self._unary())
        if self.at_kw("NOT") or self.at_op("^") or self.at_op("~") or self.at_op("¬"):
            self.next()
            return Unary("NOT", self._unary())
        return self._pow()

    def _pow(self) -> object:
        base = self._atom()
        if self.at_op("**"):
            self.next()
            return Binary("**", base, self._unary())
        return base

    def _atom(self) -> object:
        t = self.next()
        if t.kind == "num":
            return Num(float(t.text), t.text)
        if t.kind == "str":
            return Str(_unquote(t.text))
        if t.kind == "op" and t.text == ".":
            return Missing()
        if t.kind == "op" and t.text == "(":
            e = self._expr()
            self.expect_op(")")
            return e
        if t.kind == "name":
            name = t.up
            if self.at_op("{") or self.at_op("[") or (self.at_op("(") and name in self.arrays):
                close = {"{": "}", "[": "]", "(": ")"}[self.next().text]
                idx = self._expr()
                self.expect_op(close)
                return ArrRef(name, idx)
            if self.at_op("("):
                self.next()
                args: list[object] = []
                while not self.at_op(")"):
                    if self.at_kw("OF"):
                        self.next()
                        args.append(self._of_list())
                    else:
                        args.append(self._expr())
                    if self.at_op(","):
                        self.next()
                    elif not self.at_op(")"):
                        raise PortError(f"expected ',' or ')' in {name}() at {t.src}:{t.line}")
                self.expect_op(")")
                return Call(name, tuple(args))
            return Var(name)
        if t.kind == "amp":
            raise PortError(f"unresolved macro variable {t.text} at {t.src}:{t.line}")
        raise PortError(f"unexpected {t.text!r} at {t.src}:{t.line}")

    def _of_list(self) -> OfList:
        names: list[str] = []
        while not (self.at_op(",") or self.at_op(")")):
            t = self.expect_name()
            if self.at_op("{") or self.at_op("["):
                close = {"{": "}", "[": "]"}[self.next().text]
                self.expect_op("*")
                self.expect_op(close)
                if t.up not in self.arrays:
                    raise PortError(f"OF {t.text}{{*}}: {t.text} is not an array")
                names.extend(self.arrays[t.up])
            elif self.at_op("-") and self.peek(1).kind == "name":
                self.next()
                names.extend(_expand_range(t.text, self.next().text))
            else:
                names.append(t.up)
        return OfList(tuple(names))


def parse_sas_program(
    main_source: str, includes: Mapping[str, str] | None = None, *, main_name: str = "m1_pd_scorecard.sas"
) -> SasProgram:
    """Parse a WoE scorecard program (and its ``%include`` files, keyed by file name)."""
    p = _Parser(main_name, main_source, includes or {})
    steps = p.parse_program()
    bins: list[BinSpec] = []

    def collect(stmts: Sequence[Stmt]) -> None:
        for s in stmts:
            if isinstance(s, WoeStmt):
                bins.append(s.spec)
            elif isinstance(s, BlockStmt | DoLoopStmt):
                collect(s.body)
            elif isinstance(s, IfStmt):
                collect([x for x in (s.then, s.else_) if x is not None])

    for step in steps:
        if isinstance(step, DataStep):
            collect(step.statements)
    return SasProgram(
        main_name=main_name,
        source_sha256=p.sha,
        macro_vars=dict(p.lets),
        steps=steps,
        bins=bins,
        exports=p.exports,
        notes=p.notes,
    )


# ------------------------------------------------------------------------------------------------
# Code generation
# ------------------------------------------------------------------------------------------------

_NUM_FUNCS = {
    "MAX": ("sas_max", 1, None),
    "MIN": ("sas_min", 1, None),
    "SUM": ("sas_sum", 1, None),
    "MEAN": ("sas_mean", 1, None),
    "N": ("sas_n", 1, None),
    "NMISS": ("sas_nmiss", 1, None),
    "LOG": ("sas_log", 1, 1),
    "EXP": ("sas_exp", 1, 1),
    "SQRT": ("sas_sqrt", 1, 1),
    "ABS": ("sas_abs", 1, 1),
    "INT": ("sas_int", 1, 1),
    "FLOOR": ("sas_floor", 1, 1),
    "CEIL": ("sas_ceil", 1, 1),
    "ROUND": ("sas_round", 1, 2),
}
_NUM_CMP = {"EQ": "sas_eq", "NE": "sas_ne", "LT": "sas_lt", "LE": "sas_le", "GT": "sas_gt", "GE": "sas_ge"}
_CHAR_CMP = {
    "EQ": "sas_ceq",
    "NE": "sas_cne",
    "LT": "sas_clt",
    "LE": "sas_cle",
    "GT": "sas_cgt",
    "GE": "sas_cge",
}

_IO_HELPERS = '''
def _nrows(v):
    return len(next(iter(v.values()))) if v else 0


def _read_input(path, spec, firstobs):
    """INFILE ... DSD FIRSTOBS=k TRUNCOVER; INPUT ...: fields are read by position, as SAS does."""
    raw = pd.read_csv(path, header=None, skiprows=firstobs - 1, dtype=str, keep_default_na=False)
    n = len(raw)
    out = {}
    for j, (name, kind, width) in enumerate(spec):
        if j < raw.shape[1]:
            text = raw.iloc[:, j].fillna("").astype(str).str.strip()
        else:  # TRUNCOVER: a short record leaves the remaining variables missing
            text = pd.Series([""] * n, dtype=object)
        if kind == "num":  # blank, '.' and invalid data all read as missing
            out[name] = pd.to_numeric(text.where(text != "", None), errors="coerce").to_numpy(dtype=np.float64)
        else:
            out[name] = sas_char(text.to_numpy(dtype=object), n, width)
    return out


def _matches(name, patterns):
    return any(name == p or (p.endswith(":") and name.startswith(p[:-1])) for p in patterns)


def _finish_step(v, drop=(), keep=()):
    out = {k: a for k, a in v.items() if not keep or _matches(k, keep)}
    return {k: a for k, a in out.items() if not _matches(k, drop)}


def _load_frozen(workdir):
    """Run A hook: frozen_coefficients.json makes the module score with frozen coefficients."""
    path = Path(workdir) / "frozen_coefficients.json"
    if not path.exists():
        return None
    return {str(k).upper(): float(x) for k, x in json.loads(path.read_text(encoding="utf-8")).items()}


def _num_or_none(x):
    x = float(x)
    return x if np.isfinite(x) else None
'''


@dataclass
class _Scope:
    types: dict[str, tuple[str, int | None]]
    present: set[str]
    arrays: dict[str, list[str]] = field(default_factory=dict)
    consts: dict[str, float] = field(default_factory=dict)
    top_assigned: set[str] = field(default_factory=set)


class _Codegen:
    def __init__(self, program: SasProgram, variant: PortVariant) -> None:
        self.program = program
        self.variant = variant
        self.lines: list[str] = []
        self.tmp = 0
        self.ds_types: dict[str, dict[str, tuple[str, int | None]]] = {}
        self.instrumented: list[str] = []
        self.notes: list[str] = []

    # -- helpers --------------------------------------------------------------------------------

    def emit(self, line: str, indent: int = 1) -> None:
        self.lines.append(("    " * indent + line) if line else "")

    def sas_comment(self, text: str, indent: int, prefix: str = "SAS", depth: int = 0) -> None:
        width = 96 - 2 * depth
        pad = "  " * depth
        words, cur = text.split(" "), ""
        chunks: list[str] = []
        for w in words:
            if cur and len(cur) + 1 + len(w) > width:
                chunks.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}" if cur else w
        chunks.append(cur)
        for i, c in enumerate(chunks):
            self.emit(f"# {prefix}: {pad}{c}" if i == 0 else f"#      {pad}{c}", indent)

    def new_tmp(self) -> int:
        self.tmp += 1
        return self.tmp

    # -- expressions ----------------------------------------------------------------------------

    def expr(self, e: object, scope: _Scope) -> tuple[str, str]:
        if isinstance(e, Num):
            return repr(float(e.value)), "num"
        if isinstance(e, Str):
            return repr(e.value), "char"
        if isinstance(e, Missing):
            return "np.nan", "num"
        if isinstance(e, Var):
            return self.var(e.name, scope)
        if isinstance(e, ArrRef):
            if e.name not in scope.arrays:
                raise PortError(f"{e.name} is not an array")
            k = self.const_value(e.index, scope)
            elements = scope.arrays[e.name]
            if not (1 <= k <= len(elements)) or k != int(k):
                raise PortError(f"array subscript {k} out of range for {e.name}")
            return self.var(elements[int(k) - 1], scope)
        if isinstance(e, Call):
            return self.call(e, scope)
        if isinstance(e, Unary):
            code, typ = self.expr(e.operand, scope)
            if e.op == "NOT":
                return f"sas_not({code})", "num"
            if typ != "num":
                raise PortError("unary minus on a character value")
            if isinstance(e.operand, Num):
                return repr(-e.operand.value if e.op == "-" else e.operand.value), "num"
            return (f"(-{code})" if e.op == "-" else code), "num"
        if isinstance(e, Binary):
            lc, lt = self.expr(e.left, scope)
            rc, rt = self.expr(e.right, scope)
            if e.op == "||":
                raise PortError("character concatenation is not supported by the literal porter")
            if lt != "num" or rt != "num":
                raise PortError(f"operator {e.op} on a character value is not supported")
            if e.op in ("+", "-", "*"):
                return f"({lc} {e.op} {rc})", "num"
            if e.op == "/":
                return f"sas_div({lc}, {rc})", "num"
            if e.op == "**":
                return f"sas_pow({lc}, {rc})", "num"
            if e.op == "AND":
                return f"sas_and({lc}, {rc})", "num"
            if e.op == "OR":
                return f"sas_or({lc}, {rc})", "num"
            raise PortError(f"operator {e.op} is not supported")
        if isinstance(e, Compare):
            lc, lt = self.expr(e.left, scope)
            rc, rt = self.expr(e.right, scope)
            if lt != rt:
                raise PortError("comparison between a character and a numeric value")
            fn = (_NUM_CMP if lt == "num" else _CHAR_CMP)[e.op]
            return f"{fn}({lc}, {rc})", "num"
        if isinstance(e, InList):
            code, typ = self.expr(e.operand, scope)
            vals = [self.expr(v, scope) for v in e.values]
            if any(t != typ for _, t in vals):
                raise PortError("IN list mixes character and numeric values")
            fn = "sas_in" if typ == "num" else "sas_cin"
            out = f"{fn}({code}, [{', '.join(c for c, _ in vals)}])"
            return (f"sas_not({out})" if e.negate else out), "num"
        raise PortError(f"unsupported expression {e!r}")

    def const_value(self, e: object, scope: _Scope) -> float:
        if isinstance(e, Num):
            return e.value
        if isinstance(e, Var) and e.name in scope.consts:
            return scope.consts[e.name]
        if isinstance(e, Unary) and e.op in ("-", "+"):
            v = self.const_value(e.operand, scope)
            return -v if e.op == "-" else v
        if isinstance(e, Binary) and e.op in ("+", "-", "*"):
            a, b = self.const_value(e.left, scope), self.const_value(e.right, scope)
            return a + b if e.op == "+" else a - b if e.op == "-" else a * b
        raise PortError("array subscripts must be constant or a DO loop index")

    def var(self, name: str, scope: _Scope) -> tuple[str, str]:
        if name in scope.consts:
            return repr(float(scope.consts[name])), "num"
        if name in scope.types and name in scope.present:
            return f'v["{name}"]', scope.types[name][0]
        if name in scope.arrays:
            raise PortError(f"array {name} used without a subscript")
        self.notes.append(
            f"variable {name} is used before it is assigned (SAS: uninitialized, treated as missing)"
        )
        return "np.nan", "num"

    def call(self, e: Call, scope: _Scope) -> tuple[str, str]:
        if e.name not in _NUM_FUNCS:
            raise PortError(f"SAS function {e.name}() is not in the literal porter's function table")
        fn, lo, hi = _NUM_FUNCS[e.name]
        args: list[str] = []
        for a in e.args:
            if isinstance(a, OfList):
                for n in a.names:
                    c, t = self.var(n, scope)
                    if t != "num":
                        raise PortError(f"{e.name}(OF ...) with a character variable")
                    args.append(c)
            else:
                c, t = self.expr(a, scope)
                if t != "num":
                    raise PortError(f"{e.name}() with a character argument")
                args.append(c)
        if len(args) < lo or (hi is not None and len(args) > hi):
            raise PortError(f"{e.name}() called with {len(args)} arguments")
        return f"{fn}({', '.join(args)})", "num"

    # -- statements -----------------------------------------------------------------------------

    def ensure_present(self, name: str, typ: str, length: int | None, scope: _Scope, indent: int) -> None:
        if name in scope.present:
            return
        scope.types.setdefault(name, (typ, length))
        if typ == "num":
            self.emit(f'v["{name}"] = sas_num(np.nan, _n)', indent)
        else:
            self.emit(f'v["{name}"] = sas_char("", _n, {length!r})', indent)
        scope.present.add(name)

    def assign(
        self, name: str, code: str, typ: str, scope: _Scope, mask: str | None, indent: int, lit: object
    ) -> None:
        if name in scope.consts:
            raise PortError(f"the DO loop index {name} is assigned inside the loop")
        if name in scope.types:
            declared, length = scope.types[name]
            if declared != typ:
                raise PortError(f"{name} is {declared} but is assigned a {typ} value")
        else:
            length = len(lit.value) if isinstance(lit, Str) else None
            if typ == "char" and isinstance(lit, Var) and lit.name in scope.types:
                length = scope.types[lit.name][1]
            scope.types[name] = (typ, length)
        new = f"sas_num({code}, _n)" if typ == "num" else f"sas_char({code}, _n, {length!r})"
        if mask is None:
            self.emit(f'v["{name}"] = {new}', indent)
            scope.present.add(name)
            scope.top_assigned.add(name)
        else:
            self.ensure_present(name, typ, length, scope, indent)
            self.emit(f'v["{name}"] = np.where({mask}, {new}, v["{name}"])', indent)

    def stmt(self, s: Stmt, scope: _Scope, mask: str | None, indent: int, depth: int = 0) -> None:
        if isinstance(s, AssignStmt):
            self.sas_comment(s.text, indent, depth=depth)
            target = s.target
            if s.index is not None:
                if target not in scope.arrays:
                    raise PortError(f"{target} is not an array")
                k = int(self.const_value(s.index, scope))
                target = scope.arrays[target][k - 1]
            code, typ = self.expr(s.expr, scope)
            self.assign(target, code, typ, scope, mask, indent, s.expr)
            if isinstance(s.expr, Call) and s.expr.name == "ROUND" and s.expr.args:
                raw_code, _ = self.expr(s.expr.args[0], scope)
                raw = target + UNROUNDED_SUFFIX
                self.emit(f"# port instrumentation (not SAS): {raw} keeps the value before ROUND", indent)
                self.assign(raw, raw_code, "num", scope, mask, indent, None)
                if raw not in self.instrumented:
                    self.instrumented.append(raw)
        elif isinstance(s, SumStmt):
            self.sas_comment(s.text, indent, depth=depth)
            if s.target not in scope.top_assigned:
                raise PortError(
                    f"sum statement {s.target} + ... implies RETAIN across rows; the literal porter needs "
                    f"{s.target} to be reset earlier in the same DATA step"
                )
            code, typ = self.expr(s.expr, scope)
            if typ != "num":
                raise PortError("sum statement with a character value")
            new = f'sas_sum(v["{s.target}"], {code})'
            if mask is None:
                self.emit(f'v["{s.target}"] = {new}', indent)
            else:
                self.emit(f'v["{s.target}"] = np.where({mask}, {new}, v["{s.target}"])', indent)
        elif isinstance(s, IfStmt):
            self.sas_comment(s.text, indent, depth=depth)
            code, typ = self.expr(s.cond, scope)
            if typ != "num":
                raise PortError("a character value used as a condition")
            k = self.new_tmp()
            self.emit(f"_c{k} = sas_true({code})", indent)
            then_mask = f"_c{k}" if mask is None else f"_m{k}"
            if mask is not None:
                self.emit(f"_m{k} = {mask} & _c{k}", indent)
            if s.then is not None:
                self.stmt(s.then, scope, then_mask, indent, depth + 1)
            if s.else_ is not None:
                self.sas_comment(s.else_text, indent, depth=depth)
                self.emit(f"_e{k} = ~_c{k}" if mask is None else f"_e{k} = {mask} & ~_c{k}", indent)
                self.stmt(s.else_, scope, f"_e{k}", indent, depth + 1)
        elif isinstance(s, BlockStmt):
            self.sas_comment(s.text, indent, depth=depth)
            for b in s.body:
                self.stmt(b, scope, mask, indent, depth + 1)
            if s.text.lower().startswith("do"):
                self.sas_comment("end;", indent, depth=depth)
        elif isinstance(s, DoLoopStmt):
            self.sas_comment(s.text + " (unrolled: constant bounds)", indent, depth=depth)
            if s.var in scope.consts:
                raise PortError(f"nested DO loops reuse the index {s.var}")
            values: list[float] = []
            x = s.start
            while (s.by > 0 and x <= s.stop) or (s.by < 0 and x >= s.stop):
                values.append(x)
                x += s.by
                if len(values) > 1000:
                    raise PortError("DO loop with more than 1000 iterations")
            for value in values:
                self.emit(f"# {s.var} = {value:g}", indent)
                scope.consts[s.var] = value
                for b in s.body:
                    self.stmt(b, scope, mask, indent, depth + 1)
                del scope.consts[s.var]
            self.sas_comment(f"end;  ({s.var} leaves the loop as {x:g})", indent, depth=depth)
            self.assign(s.var, repr(float(x)), "num", scope, mask, indent, None)
        elif isinstance(s, WoeStmt):
            sp = s.spec
            self.sas_comment(s.text, indent, depth=depth)
            chain = "; else ".join(
                f"if {sp.variable} {sp.operator} {e:g} then {sp.woe_column} = {w:g}"
                for e, w in zip(sp.edges, sp.woes, strict=False)
            )
            self.sas_comment(
                f"{chain}; else {sp.woe_column} = {sp.woes[-1]:g};", indent, prefix="  ->", depth=depth
            )
            src_code, typ = self.var(sp.variable, scope)
            if typ != "num":
                raise PortError(f"WoE variable {sp.variable} is character")
            code = (
                f"sas_if_chain({src_code}, {sp.operator!r}, {[float(e) for e in sp.edges]!r}, "
                f"{[float(w) for w in sp.woes]!r})"
            )
            self.assign(sp.woe_column, code, "num", scope, mask, indent, None)
        elif isinstance(s, ArrayStmt):
            self.sas_comment(s.text, indent, depth=depth)
            for el in s.elements:
                if el not in scope.present:
                    self.ensure_present(el, "num", None, scope, indent)
            scope.arrays[s.name] = list(s.elements)
            self.emit(f"# array {s.name} = {' '.join(s.elements)}", indent)
        elif isinstance(s, LengthStmt):
            self.sas_comment(s.text, indent, depth=depth)
            for name, typ, length in s.decls:
                if name in scope.present:
                    raise PortError(f"LENGTH for {name} after it is defined")
                scope.types[name] = (typ, length)
                self.ensure_present(name, typ, length, scope, indent)
        elif isinstance(s, NoopStmt):
            self.sas_comment(s.text + f"  ({s.reason}; no effect on values)", indent, depth=depth)
        else:  # pragma: no cover - parser only builds the classes above
            raise PortError(f"unsupported statement {type(s).__name__}")

    # -- steps ----------------------------------------------------------------------------------

    def data_step(self, step: DataStep) -> None:
        self.emit("")
        self.emit(f"# ---- DATA {step.out} ({step.src}, line {step.line}) " + "-" * 40)
        self.sas_comment(step.text, 1)
        if step.input_vars is not None:
            if step.set_ds is not None:
                raise PortError("a DATA step with both INPUT and SET is not supported")
            spec = [(iv.name, iv.kind, iv.width) for iv in step.input_vars]
            self.emit(f"_input_{step.out.lower()} = {spec!r}")
            self.emit(
                f'v = _read_input(Path(workdir) / "input.csv", _input_{step.out.lower()}, {step.firstobs})'
            )
            types: dict[str, tuple[str, int | None]] = {
                iv.name: (iv.kind, iv.width) for iv in step.input_vars
            }
        elif step.set_ds is not None:
            if step.set_ds not in self.ds_types:
                raise PortError(f"SET {step.set_ds}: the dataset is not created earlier in the program")
            self.emit(f'v = {{k: a.copy() for k, a in ds["{step.set_ds}"].items()}}')
            types = dict(self.ds_types[step.set_ds])
        else:
            raise PortError(f"DATA {step.out} has neither INPUT nor SET")
        self.emit("_n = _nrows(v)")
        scope = _Scope(types=dict(types), present=set(types))
        for s in step.statements:
            self.stmt(s, scope, None, 1)
        drop, keep = step.drop, step.keep
        self.emit(f'ds["{step.out}"] = _finish_step(v, drop={drop!r}, keep={keep!r})')

        def kept(name: str) -> bool:
            match = lambda pats: any(name == p or (p.endswith(":") and name.startswith(p[:-1])) for p in pats)  # noqa: E731
            return (not keep or match(keep)) and not match(drop)

        self.ds_types[step.out] = {k: t for k, t in scope.types.items() if k in scope.present and kept(k)}

    def logistic_step(self, spec: LogisticSpec) -> None:
        if spec.data not in self.ds_types:
            raise PortError(
                f"PROC LOGISTIC data={spec.data}: the dataset is not created earlier in the program"
            )
        types = self.ds_types[spec.data]
        for name in [spec.response, *spec.covariates]:
            if name not in types or types[name][0] != "num":
                raise PortError(f"PROC LOGISTIC variable {name} is not a numeric variable of {spec.data}")
        self.emit("")
        self.emit(f"# ---- PROC LOGISTIC data={spec.data} ({spec.source}, line {spec.line}) " + "-" * 30)
        for text in spec.statements:
            self.sas_comment(text, 1)
        self.emit(f'_d = ds["{spec.data}"]')
        self.emit(f"_terms = {spec.terms!r}")
        self.emit(f'_y = _d["{spec.response}"]')
        cols = (["np.ones(len(_y))"] if spec.intercept else []) + [f'_d["{c}"]' for c in spec.covariates]
        self.emit(f"_X = np.column_stack([{', '.join(cols)}])")
        self.emit(
            "# observations with a missing response or a missing MODEL variable are not used in the fit"
        )
        self.emit("_fit = ~np.isnan(_y) & ~np.isnan(_X).any(axis=1)")
        self.emit("if frozen is None:")
        if self.variant is PortVariant.LITERAL:
            self.emit(
                "# PROC LOGISTIC -> statsmodels Logit on the response as coded (Logit models P(response = 1))",
                2,
            )
            self.emit("_event = 1.0", 2)
            self.emit("_endog = _y[_fit]", 2)
        else:
            if spec.event is not None:
                self.emit(f"# G1 fix (approved at Gate 3): MODEL {spec.response}(EVENT='{spec.event}')", 2)
                self.emit(f"_event = float({spec.event!r})", 2)
            elif spec.descending:
                self.emit(
                    "# G1 fix (approved at Gate 3): DESCENDING makes the highest ordered value the event", 2
                )
                self.emit("_event = float(np.unique(_y[_fit])[-1])", 2)
            else:
                if spec.order not in ("FORMATTED", "INTERNAL"):
                    raise PortError(f"ORDER={spec.order} is not supported by the corrected port")
                self.emit(
                    "# G1 fix (approved at Gate 3): with no DESCENDING or EVENT= option, PROC LOGISTIC", 2
                )
                self.emit(
                    "# models the lowest ordered response value (ORDER=FORMATTED; unformatted numeric", 2
                )
                self.emit("# values sort by value), so the event is the smallest observed response value.", 2)
                self.emit("_event = float(np.unique(_y[_fit])[0])", 2)
            self.emit("_endog = (_y[_fit] == _event).astype(np.float64)", 2)
        self.emit("_res = sm.Logit(_endog, _X[_fit]).fit(method='newton', maxiter=100, tol=1e-10, disp=0)", 2)
        self.emit("_beta = np.asarray(_res.params, dtype=np.float64)", 2)
        self.emit("_se = np.asarray(_res.bse, dtype=np.float64)", 2)
        self.emit("info.update(mode='fit', event_value=_event, n_fit=int(_fit.sum()), method='newton',", 2)
        self.emit("            converged=bool(_res.mle_retvals.get('converged')),", 2)
        self.emit("            iterations=int(_res.mle_retvals.get('iterations', 0)))", 2)
        self.emit("else:")
        self.emit("missing_terms = [t for t in _terms if t.upper() not in frozen]", 2)
        self.emit("if missing_terms:", 2)
        self.emit("raise ValueError(f'frozen coefficients are missing terms: {missing_terms}')", 3)
        self.emit("_beta = np.array([frozen[t.upper()] for t in _terms], dtype=np.float64)", 2)
        self.emit("_se = np.full(len(_terms), np.nan)", 2)
        self.emit(
            "info.update(mode='frozen', event_value=None, n_fit=0, method=None, converged=None, iterations=None)",
            2,
        )
        self.emit("coefficients = [")
        self.emit("{'term': t, 'estimate': float(b), 'std_error': _num_or_none(s)}", 2)
        self.emit("for t, b, s in zip(_terms, _beta, _se, strict=True)", 2)
        self.emit("]")
        out = spec.out or spec.data
        self.emit("_xb = _X @ _beta  # missing where any MODEL variable is missing (NaN propagates)")
        self.emit("_o = {k: a.copy() for k, a in _d.items()}")
        out_types = dict(types)
        if spec.xbeta:
            self.emit(f'_o["{spec.xbeta}"] = _xb  # xbeta=: the linear predictor')
            out_types[spec.xbeta] = ("num", None)
        if spec.phat:
            self.emit("with np.errstate(over='ignore'):")
            self.emit(
                f'_o["{spec.phat}"] = 1.0 / (1.0 + np.exp(-_xb))  # p=: probability of the modelled event', 2
            )
            out_types[spec.phat] = ("num", None)
        self.emit(f'ds["{out}"] = _o')
        self.ds_types[out] = out_types

    def module(self) -> PortedModule:
        prog = self.program
        spec = prog.logistic
        self.emit("def run(workdir='.'):", 0)
        self.emit('"""Execute the port in workdir; returns the result.json content."""')
        self.emit("ds = {}")
        self.emit("info = {}")
        self.emit("coefficients = []")
        self.emit("frozen = _load_frozen(workdir)")
        for step in prog.steps:
            if isinstance(step, DataStep):
                self.data_step(step)
            else:
                self.logistic_step(step.spec)
        export_ds, keep = prog.scored_export
        if export_ds not in self.ds_types:
            raise PortError(f"the exported dataset {export_ds} is never created")
        known = list(self.ds_types[export_ds])
        if keep:
            cols = [
                k for k in known if any(k == p or (p.endswith(":") and k.startswith(p[:-1])) for p in keep)
            ]
            ordered = [c for p in keep for c in cols if c == p or (p.endswith(":") and c.startswith(p[:-1]))]
            columns = list(dict.fromkeys(ordered))
        else:
            columns = list(known)
        extra = [b.variable for b in prog.bins] + self.instrumented
        columns += [c for c in extra if c in known and c not in columns]
        self.emit("")
        self.emit("# ---- outputs (the legacy %EXP calls write scored.csv and coefficients.csv) " + "-" * 20)
        self.emit(f'_final = ds["{export_ds}"]')
        self.emit(f"_columns = [c for c in {columns!r} if c in _final]")
        self.emit("pd.DataFrame({c: _final[c] for c in _columns}).to_csv(")
        self.emit('Path(workdir) / "scored.csv", index=False, float_format="%.17g"', 2)
        self.emit(")")
        self.emit("result = {")
        self.emit(f'"schema": "{PORT_RESULT_SCHEMA}",', 2)
        self.emit('"variant": VARIANT,', 2)
        self.emit(f'"response": "{spec.response}",', 2)
        self.emit('"n_rows": int(_nrows(_final)),', 2)
        self.emit('"coefficients": coefficients,', 2)
        self.emit('"scored_file": "scored.csv",', 2)
        self.emit('"columns": _columns,', 2)
        self.emit("**info,", 2)
        self.emit("}")
        self.emit('Path(workdir, "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")')
        self.emit("return result")
        body = "\n".join(self.lines)

        not_ported = "\n".join(f"  - {n}" for n in prog.notes) or "  - (none)"
        sources = "\n".join(f"  - {name}: sha256 {sha}" for name, sha in prog.source_sha256.items())
        if self.variant is PortVariant.LITERAL:
            variant_line = (
                "Variant: literal (syntax-level translation; PROC LOGISTIC fitted on the response as coded)."
            )
        else:
            variant_line = (
                "Variant: corrected (literal port plus the G1 fix to the PROC LOGISTIC response coding)."
            )
        warnings = "\n".join(f"  - {n}" for n in dict.fromkeys(self.notes)) or "  - (none)"
        header = f'''"""Literal port of {prog.main_name}, generated by mrf.parity.porter v{PORTER_VERSION}.

{variant_line}
Sources:
{sources}

Contract: run(workdir) reads workdir/input.csv, read by position as the legacy INPUT statement
does, and, if present, workdir/frozen_coefficients.json (Run A: score with frozen coefficients
instead of fitting). It writes workdir/scored.csv and workdir/result.json.

Translation rules: each SAS statement appears as a "# SAS:" comment above its translation. DATA
steps are vectorised over rows. SAS missing values are NaN and follow SAS rules through the sas_*
runtime helpers below. PROC LOGISTIC is mapped to statsmodels Logit (Newton-Raphson).
Not ported (no effect on the scored values):
{not_ported}
Port warnings:
{warnings}
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

'''
        source = (
            header
            + runtime_source()
            + _IO_HELPERS
            + f"\n\nVARIANT = {self.variant.value!r}\n\n\n"
            + body
            + '\n\n\nif __name__ == "__main__":\n    run(Path.cwd())\n'
        )
        return PortedModule(
            variant=self.variant,
            source=source,
            sha256=_sha256(source),
            program=prog,
            model_terms=tuple(spec.terms),
            output_columns=tuple(columns),
        )


def port_program(program: SasProgram, variant: PortVariant | str = PortVariant.LITERAL) -> PortedModule:
    """Generate the Python module for one variant of a parsed program."""
    return _Codegen(program, PortVariant(variant)).module()


def literal_port(
    main_source: str, includes: Mapping[str, str] | None = None, *, main_name: str = "m1_pd_scorecard.sas"
) -> PortedModule:
    """The deterministic literal port the Redevelop stage starts from (fails parity on M1 by design)."""
    return port_program(parse_sas_program(main_source, includes, main_name=main_name), PortVariant.LITERAL)


def corrected_port(
    main_source: str, includes: Mapping[str, str] | None = None, *, main_name: str = "m1_pd_scorecard.sas"
) -> PortedModule:
    """The literal port with the G1 fix, used only after a human approves that fix at Gate 3."""
    return port_program(parse_sas_program(main_source, includes, main_name=main_name), PortVariant.CORRECTED)


def port_diff(before: PortedModule, after: PortedModule) -> str:
    """Unified diff between two generated modules (the patch a reviewer approves at Gate 3)."""
    return "".join(
        difflib.unified_diff(
            before.source.splitlines(keepends=True),
            after.source.splitlines(keepends=True),
            fromfile=f"port_{before.variant.value}.py",
            tofile=f"port_{after.variant.value}.py",
            n=2,
        )
    )
