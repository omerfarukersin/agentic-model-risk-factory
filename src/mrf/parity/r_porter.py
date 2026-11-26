"""Deterministic, statement-level literal port of a legacy base-R WoE scorecard program (S1).

What "literal" means here
-------------------------
The porter behaves like a conventional R-to-Python converter: each R statement is matched against a
table of base-R idioms and translated into numpy code, with the R statement copied as an ``# R:``
comment above its translation. Supported idioms (the ones M2 uses):

* numeric constants (``PDO <- 50``), ``read.csv``, a row subset ``dev <- app[app$split == "DEV", ]``;
* ``cut(x, c(...))`` and ``factor(x)`` or ``factor(ifelse(x %in% c(...), "a", ifelse(x == k, "b", ...)))``;
* a WoE function built on ``table(x, y)``, applied with ``lapply`` and looked up per row;
* ``glm(..., family = binomial(), data = dev)``, ``predict(fit, newdata = app, type = "link"|"response")``;
* score and decision assignments built from arithmetic, ``log``, ``round`` and ``ifelse``.

Statements that only build output files or console text are listed as "not ported". Anything else
raises :class:`~mrf.parity.porter.PortError` (escalate to a human).

The literal variant maps ``cut()`` the way an idiomatic numpy translation does, with
``np.digitize``'s default ``right=False``: intervals ``[a, b)``. R's ``cut()`` is right-closed by
default (``right = TRUE``: ``(a, b]``), a default the R code never states. That gap is M2's planted
parity test (D-071), the R counterpart of M1's SAS event order (D-015). The corrected variant differs
only in that argument (the R1 fix, run after a human approves it at Gate 3).

Other R defaults are kept by the runtime helpers in both variants: NA propagates through ``cut()``,
``factor()``, ``==``, the WoE lookup and ``predict()``; ``%in%`` is FALSE for NA; ``table()`` drops NA;
``glm`` drops rows with a missing response or input (``na.omit``); factor levels sort as R sorts them
(numbers by value, text in C-locale order).
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field

from mrf.parity.porter import PORT_RESULT_SCHEMA, UNROUNDED_SUFFIX, PortError, PortVariant

R_PORTER_VERSION = "1"
R_INTERCEPT = "(Intercept)"


# ------------------------------------------------------------------------------------------------
# Parsed program model
# ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RCut:
    """``frame$target <- cut(frame$source, c(breaks))``."""

    target: str
    source: str
    breaks: tuple[float, ...]
    line: int


@dataclass(frozen=True)
class RFactor:
    """``frame$target <- factor(...)``: rules are (op, values, label), first match wins; default None
    means ``as.character(source)``. No rules and no default: ``factor(source)`` itself."""

    target: str
    source: str
    rules: tuple[tuple[str, tuple[float, ...], str], ...]
    default: str | None
    line: int


@dataclass(frozen=True)
class RStmt:
    text: str
    line: int
    kind: str
    data: dict = field(default_factory=dict, hash=False, compare=False)


@dataclass
class RProgram:
    """A parsed base-R scorecard program, plus everything the parity engine needs from it."""

    main_name: str
    source_sha256: dict[str, str]
    statements: list[RStmt]
    consts: dict[str, float]
    frame: str
    cuts: list[RCut]
    factors: list[RFactor]
    response: str
    covariates: tuple[str, ...]
    export_columns: list[str]
    notes: list[str]
    cutoff: float | None = None
    language: str = "r"

    @property
    def bins(self) -> list:
        """SAS-style IF-chain bins (G4, G7): an R program has none; its cuts are in ``cuts`` (R1)."""
        return []

    @property
    def model_terms(self) -> tuple[str, ...]:
        return (R_INTERCEPT, *self.covariates)


# ------------------------------------------------------------------------------------------------
# Source splitting
# ------------------------------------------------------------------------------------------------


def _strip_comments(text: str) -> str:
    out, quote = [], None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < len(text):
                out.append(text[i + 1])
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif ch == "#":
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def split_statements(text: str) -> list[tuple[str, int]]:
    """Top-level statements with their 1-based start line (newline or ``;`` at depth 0 ends one)."""
    text = _strip_comments(text)
    stmts: list[tuple[str, int]] = []
    buf: list[str] = []
    depth, quote, line, start = 0, None, 1, 1
    for ch in text:
        if ch == "\n":
            line += 1
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if depth == 0 and ch in "\n;":
            s = " ".join("".join(buf).split())
            if s and not s.endswith(("<-", "+", "-", "*", "/", ",", "|", "&")):
                stmts.append((s, start))
                buf = []
            elif s:
                buf.append(" ")
                continue
            start = line
            buf = [] if not s else buf
            continue
        if not buf or "".join(buf).isspace():
            start = line
        buf.append(ch)
    s = " ".join("".join(buf).split())
    if s:
        stmts.append((s, start))
    return stmts


# ------------------------------------------------------------------------------------------------
# Expressions (constants, score and decision)
# ------------------------------------------------------------------------------------------------

_EXPR_TOKEN = re.compile(
    r"\s*(?:(?P<num>\d+(?:\.\d*)?(?:[eE][-+]?\d+)?|\.\d+)|(?P<str>\"[^\"]*\")|"
    r"(?P<name>[A-Za-z.][\w.]*(?:\$[A-Za-z.][\w.]*)?)|(?P<op>>=|<=|==|!=|[-+*/^()<>,]))"
)
_FUNCS = {"log": "np.log", "exp": "np.exp", "sqrt": "np.sqrt", "abs": "np.abs"}
_CMP = {">=", "<=", "==", "!=", ">", "<"}


def _tokens(text: str) -> list[tuple[str, str]]:
    toks, pos = [], 0
    text = text.strip()
    while pos < len(text):
        m = _EXPR_TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise PortError(f"cannot read R expression near {text[pos : pos + 20]!r}")
        kind = m.lastgroup or ""
        toks.append((kind, m.group(kind)))
        pos = m.end()
    return toks


class _Expr:
    """Recursive descent over R arithmetic: an AST of tuples ("num", v) ("col", c) ("const", n) (op, a, b)."""

    def __init__(self, text: str, frame: str | None, consts: dict[str, float]) -> None:
        self.toks, self.i, self.frame, self.consts = _tokens(text), 0, frame, consts

    def parse(self) -> tuple:
        node = self.compare()
        if self.i != len(self.toks):
            raise PortError(f"unexpected {self.toks[self.i][1]!r} in R expression")
        return node

    def peek(self) -> str | None:
        return self.toks[self.i][1] if self.i < len(self.toks) else None

    def take(self, value: str | None = None) -> tuple[str, str]:
        if self.i >= len(self.toks) or (value is not None and self.toks[self.i][1] != value):
            raise PortError(f"expected {value!r} in R expression")
        self.i += 1
        return self.toks[self.i - 1]

    def compare(self) -> tuple:
        left = self.additive()
        if self.peek() in _CMP:
            op = self.take()[1]
            return (op, left, self.additive())
        return left

    def additive(self) -> tuple:
        node = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()[1]
            node = (op, node, self.term())
        return node

    def term(self) -> tuple:
        node = self.unary()
        while self.peek() in ("*", "/"):
            op = self.take()[1]
            node = (op, node, self.unary())
        return node

    def unary(self) -> tuple:
        if self.peek() == "-":
            self.take()
            return ("neg", self.unary())
        return self.power()

    def power(self) -> tuple:
        base = self.atom()
        if self.peek() == "^":
            self.take()
            return ("^", base, self.unary())
        return base

    def atom(self) -> tuple:
        kind, value = self.take()
        if kind == "num":
            return ("num", float(value))
        if kind == "str":
            return ("str", value[1:-1])
        if value == "(":
            node = self.compare()
            self.take(")")
            return node
        if kind == "name":
            if self.peek() == "(":
                self.take("(")
                arg = self.compare()
                self.take(")")
                if value not in _FUNCS and value != "round":
                    raise PortError(f"R function {value}() is not in the R porter's function table")
                return ("call", value, arg)
            if "$" in value:
                frame, col = value.split("$", 1)
                if frame != self.frame:
                    raise PortError(f"{value}: the R porter follows one data frame ({self.frame})")
                return ("col", col)
            if value in self.consts:
                return ("const", value)
            if value in ("Inf", "-Inf"):
                return ("num", math.inf)
            raise PortError(f"{value} is not a constant or a column of {self.frame}")
        raise PortError(f"unexpected {value!r} in R expression")


def _const(node: tuple, consts: dict[str, float]) -> float:
    op = node[0]
    if op == "num":
        return node[1]
    if op == "const":
        return consts[node[1]]
    if op == "neg":
        return -_const(node[1], consts)
    if op == "call" and node[1] in _FUNCS:
        return float(getattr(math, "fabs" if node[1] == "abs" else node[1])(_const(node[2], consts)))
    if op in ("+", "-", "*", "/", "^"):
        a, b = _const(node[1], consts), _const(node[2], consts)
        return (
            a + b
            if op == "+"
            else a - b
            if op == "-"
            else a * b
            if op == "*"
            else a / b
            if op == "/"
            else a**b
        )
    raise PortError("constant expressions may use numbers, constants and arithmetic only")


def _lit(x: float) -> str:
    return ("-np.inf" if x < 0 else "np.inf") if math.isinf(x) else repr(float(x))


def _py(node: tuple, consts: dict[str, float]) -> str:
    op = node[0]
    if op == "num":
        return _lit(node[1])
    if op == "str":
        return repr(node[1])
    if op == "const":
        return _lit(consts[node[1]])
    if op == "col":
        return f'v["{node[1]}"]'
    if op == "neg":
        return f"(-{_py(node[1], consts)})"
    if op == "call":
        if node[1] == "round":
            raise PortError("round() is supported only around a whole assignment")
        return f"{_FUNCS[node[1]]}({_py(node[2], consts)})"
    if op == "^":
        return f"({_py(node[1], consts)} ** {_py(node[2], consts)})"
    if op in ("+", "-", "*", "/") or op in _CMP:
        return f"({_py(node[1], consts)} {op} {_py(node[2], consts)})"
    raise PortError(f"unsupported R expression {node!r}")


def _num_list(text: str, consts: dict[str, float]) -> tuple[float, ...]:
    m = re.fullmatch(r"c\((.*)\)", text.strip())
    if not m:
        raise PortError(f"expected a c(...) vector, got {text!r}")
    return tuple(_const(_Expr(x, None, consts).parse(), consts) for x in _split_top(m.group(1)))


def _str_list(text: str, names: dict[str, list[str]]) -> list[str]:
    text = text.strip()
    if text in names:
        return list(names[text])
    m = re.fullmatch(r"c\((.*)\)", text)
    if not m:
        raise PortError(f"expected a c(...) vector of names, got {text!r}")
    out: list[str] = []
    for part in _split_top(m.group(1)):
        part = part.strip()
        if re.fullmatch(r'"[^"]*"', part):
            out.append(part[1:-1])
        elif part in names:
            out += names[part]
        else:
            raise PortError(f"{part} is not a known vector of names")
    return out


def _split_top(text: str) -> list[str]:
    parts, depth, cur, quote = [], 0, [], None
    for ch in text:
        if quote:
            cur.append(ch)
            quote = None if ch == quote else quote
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur))
    return [p.strip() for p in parts]


def _call_args(text: str, name: str) -> list[str] | None:
    """Arguments of ``name(...)`` when ``text`` is exactly that call."""
    text = text.strip()
    if not text.startswith(name + "(") or not text.endswith(")"):
        return None
    inner = text[len(name) + 1 : -1]
    depth = 0
    for ch in inner:
        depth += ch == "("
        depth -= ch == ")"
        if depth < 0:
            return None
    return _split_top(inner)


# ------------------------------------------------------------------------------------------------
# Parser
# ------------------------------------------------------------------------------------------------

_OUTPUT_CALLS = ("cat(", "print(", "dir.create(", "write.csv(", "writeLines(", "names(")


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.consts: dict[str, float] = {}
        self.names: dict[str, list[str]] = {}
        self.frame: str | None = None
        self.subset: dict[str, tuple[str, str]] = {}
        self.cuts: list[RCut] = []
        self.factors: list[RFactor] = []
        self.woe_fn: dict[str, dict] = {}
        self.stmts: list[RStmt] = []
        self.notes: list[str] = []
        self.output_only: dict[str, int] = {}
        self.fit: dict | None = None
        self.export: list[str] = []
        self.cutoff: float | None = None
        self.columns: set[str] = set()

    def add(self, text: str, line: int, kind: str, **data: object) -> None:
        self.stmts.append(RStmt(text, line, kind, dict(data)))

    def col(self, ref: str) -> str:
        m = re.fullmatch(r"([A-Za-z.][\w.]*)\$([A-Za-z.][\w.]*)", ref.strip())
        if not m or m.group(1) != self.frame:
            raise PortError(f"{ref}: expected a column of the data frame {self.frame}")
        return m.group(2)

    def parse(self) -> None:
        for text, line in split_statements(self.text):
            self.statement(text, line)
        if self.frame is None:
            raise PortError("the program never reads its input with read.csv()")
        if self.fit is None:
            raise PortError("the program has no glm(..., family = binomial()) fit")
        used = " ".join(s.text for s in self.stmts if s.kind != "noop")
        for name, line in self.output_only.items():
            if re.search(rf"(?<![\w.$]){re.escape(name)}(?![\w.])", used):
                raise PortError(
                    f"{name} (line {line}) is used by the model but the R porter cannot translate it"
                )

    def statement(self, s: str, line: int) -> None:
        if s.startswith(_OUTPUT_CALLS):
            self.add(s, line, "noop", reason="console or output file")
            return
        if m := re.fullmatch(r"for \((\w+) in (.+?)\) (.+)", s):
            self.for_stmt(s, line, m.group(1), m.group(2), m.group(3))
            return
        m = re.fullmatch(r"([A-Za-z.][\w.]*(?:\$[A-Za-z.][\w.]*)?)\s*<-\s*(.+)", s)
        if not m:
            raise PortError(f"line {line}: the R porter cannot translate {s[:60]!r}")
        target, rhs = m.group(1), m.group(2).strip()
        if "$" in target:
            self.column_assign(s, line, self.col(target), rhs)
        else:
            self.assign(s, line, target, rhs)

    # -- plain assignments ----------------------------------------------------------------------

    def assign(self, s: str, line: int, name: str, rhs: str) -> None:
        if rhs.startswith("commandArgs(") or rhs.startswith("if (length(args)"):
            self.add(s, line, "noop", reason="command-line arguments; the harness passes input.csv")
            return
        if _call_args(rhs, "read.csv") is not None:
            self.frame = name
            self.add(s, line, "read", frame=name)
            return
        if m := re.fullmatch(r"function\((\w+), (\w+)\) \{(.*)\}", rhs):
            self.woe_fn[name] = self.woe_semantics(name, m.group(1), m.group(2), m.group(3), line)
            self.add(s, line, "woe_fn", name=name, **self.woe_fn[name])
            return
        if m := re.fullmatch(r"(\w+)\[(\w+)\$(\w+) == \"([^\"]*)\", \]", rhs):
            if m.group(1) != self.frame or m.group(2) != self.frame:
                raise PortError(f"line {line}: a subset of another data frame")
            self.subset[name] = (m.group(3), m.group(4))
            self.add(s, line, "subset", name=name, column=m.group(3), value=m.group(4))
            return
        if m := re.fullmatch(
            r"lapply\((\w+), function\((\w+)\) (\w+)\((\w+)\[\[\2\]\], (\w+)\$(\w+)\)\)", rhs
        ):
            vars_, _, fn, data, data2, target = m.groups()
            if fn not in self.woe_fn or data != data2 or data not in self.subset or vars_ not in self.names:
                raise PortError(
                    f"line {line}: lapply() over an unknown WoE function, subset or variable list"
                )
            self.add(s, line, "woe_table", table=name, vars=vars_, fn=fn, subset=data, target=target)
            return
        if rhs.startswith("glm("):
            self.glm(s, line, name, rhs)
            return
        if rhs.startswith("c(") and all(re.fullmatch(r'"[^"]*"', p) for p in _split_top(rhs[2:-1])):
            self.names[name] = _str_list(rhs, {})
            self.add(s, line, "names", name=name, values=self.names[name])
            return
        if m := re.fullmatch(r'paste0\("([^"]*)", (\w+)\)', rhs):
            if m.group(2) in self.names:
                self.names[name] = [m.group(1) + x for x in self.names[m.group(2)]]
                self.add(s, line, "names", name=name, values=self.names[name])
                return
        if m := re.fullmatch(r"(\w+)\[, (c\(.*\))\]", rhs):
            if m.group(1) == self.frame:
                self.export = _str_list(m.group(2), self.names)
                self.output_only[name] = line
                self.add(
                    s, line, "noop", reason="scored extract: the port writes these columns to scored.csv"
                )
                return
        try:
            self.consts[name] = _const(_Expr(rhs, None, self.consts).parse(), self.consts)
            self.add(s, line, "const", name=name, value=self.consts[name])
            return
        except PortError:
            pass
        self.output_only[name] = line
        self.add(s, line, "noop", reason="builds an output table only")

    def woe_semantics(self, name: str, x: str, y: str, body: str, line: int) -> dict:
        """Read the WoE formula from the function body: smoothing constant and the ln(%a / %b) orientation."""
        b = " ".join(body.replace(";", " ; ").split())
        tbl = re.search(rf"(\w+) <- table\({x}, {y}\)", b)
        if not tbl:
            raise PortError(f"line {line}: {name}() does not build table({x}, {y})")
        t = tbl.group(1)
        rates = {
            r.group(1): (r.group(2), float(r.group(3)))
            for r in re.finditer(rf'(\w+) <- \({t}\[, "([01])"\] \+ ([\d.]+)\) / sum\({t}\[, "\2"\]\)', b)
        }
        log = re.search(r"log\((\w+) / (\w+)\)\s*$", b.strip(" ;"))
        if len(rates) != 2 or not log or {log.group(1), log.group(2)} != set(rates):
            raise PortError(
                f"line {line}: {name}() is not a recognised WoE formula (ln of two smoothed shares)"
            )
        num_event, smooth = rates[log.group(1)]
        if rates[log.group(2)][1] != smooth or rates[log.group(2)][0] == num_event:
            raise PortError(f"line {line}: {name}() smooths the two shares differently")
        return {"numerator_event": float(num_event), "smooth": smooth}

    def glm(self, s: str, line: int, name: str, rhs: str) -> None:
        args = _call_args(rhs, "glm") or []
        formula, family, data = (args + ["", "", ""])[:3]
        kw = dict(a.split("=", 1) for a in args[1:] if "=" in a)
        kw = {k.strip(): v.strip() for k, v in kw.items()}
        if kw.get("family") not in ("binomial()", "binomial", 'binomial(link = "logit")'):
            raise PortError(f"line {line}: glm() without family = binomial() (logit)")
        data = kw.get("data", "")
        if data not in self.subset:
            raise PortError(f"line {line}: glm() data = {data} is not a known subset of {self.frame}")
        m = re.fullmatch(
            r'as\.formula\(paste\("(\w+) ~", paste0\("([^"]*)", (\w+), collapse = " \+ "\)\)\)', formula
        )
        if m and m.group(3) in self.names:
            response, covs = m.group(1), [m.group(2) + v for v in self.names[m.group(3)]]
        elif m2 := re.fullmatch(r"(\w+) ~ (.+)", formula):
            response, covs = m2.group(1), [c.strip() for c in m2.group(2).split("+")]
        else:
            raise PortError(f"line {line}: glm() formula not recognised: {formula[:60]!r}")
        factors = {f.target for f in self.factors} | {c.target for c in self.cuts}
        if bad := [c for c in covs if c in factors]:
            raise PortError(
                f"line {line}: factor terms in glm() ({', '.join(bad)}) are not supported by the R porter"
            )
        self.fit = {"name": name, "response": response, "covariates": covs, "subset": data}
        self.add(s, line, "glm", **self.fit)

    # -- column assignments ---------------------------------------------------------------------

    def column_assign(self, s: str, line: int, target: str, rhs: str) -> None:
        if (args := _call_args(rhs, "cut")) is not None:
            if len(args) != 2 or "=" in args[1]:
                raise PortError(f"line {line}: cut() with options other than the breaks")
            cut = RCut(target, self.col(args[0]), _num_list(args[1], self.consts), line)
            self.cuts.append(cut)
            self.add(s, line, "cut", cut=cut)
            return
        if (args := _call_args(rhs, "factor")) is not None:
            if len(args) != 1:
                raise PortError(f"line {line}: factor() with options")
            fac = self.factor(target, args[0], line)
            self.factors.append(fac)
            self.add(s, line, "factor", factor=fac)
            return
        if (args := _call_args(rhs, "predict")) is not None:
            kw = {k.strip(): v.strip() for k, v in (a.split("=", 1) for a in args[1:] if "=" in a)}
            if not self.fit or args[0] != self.fit["name"] or kw.get("newdata") != self.frame:
                raise PortError(f"line {line}: predict() of an unknown fit or data frame")
            kind = kw.get("type", '"link"').strip('"')
            if kind not in ("link", "response"):
                raise PortError(f"line {line}: predict(type = {kind!r}) is not supported")
            self.add(s, line, "predict", target=target, type=kind)
            return
        if (args := _call_args(rhs, "ifelse")) is not None:
            cond = _Expr(args[0], self.frame, self.consts).parse()
            if cond[0] not in _CMP or len(args) != 3:
                raise PortError(f"line {line}: ifelse() needs a comparison and two values")
            yes, no = (_Expr(a, self.frame, self.consts).parse() for a in args[1:])
            if yes[0] != "str" or no[0] != "str":
                raise PortError(f"line {line}: ifelse() with non-text results")
            if cond[1][0] == "col" and cond[2][0] in ("num", "const"):
                self.cutoff = _const(cond[2], self.consts)  # the decision cut-off (G9)
            self.add(s, line, "decision", target=target, cond=cond, yes=yes[1], no=no[1])
            return
        if (args := _call_args(rhs, "round")) is not None:
            if len(args) != 1:
                raise PortError(f"line {line}: round() with digits")
            node = _Expr(args[0], self.frame, self.consts).parse()
            self.add(s, line, "round", target=target, expr=node)
            return
        node = _Expr(rhs, self.frame, self.consts).parse()
        self.add(s, line, "expr", target=target, expr=node)

    def factor(self, target: str, arg: str, line: int) -> RFactor:
        if re.fullmatch(r"[A-Za-z.][\w.]*\$[A-Za-z.][\w.]*", arg):
            return RFactor(target, self.col(arg), (), None, line)
        rules: list[tuple[str, tuple[float, ...], str]] = []
        source: str | None = None
        node = arg
        while (args := _call_args(node, "ifelse")) is not None:
            if len(args) != 3 or not re.fullmatch(r'"[^"]*"', args[1]):
                raise PortError(f"line {line}: factor(ifelse(...)) needs text labels")
            if m := re.fullmatch(r"(\S+) %in% (c\(.*\))", args[0]):
                op, col, vals = "in", self.col(m.group(1)), _num_list(m.group(2), self.consts)
            elif m := re.fullmatch(r"(\S+) == (\S+)", args[0]):
                op, col, vals = (
                    "eq",
                    self.col(m.group(1)),
                    (_const(_Expr(m.group(2), None, self.consts).parse(), self.consts),),
                )
            else:
                raise PortError(f"line {line}: ifelse() condition not recognised: {args[0]!r}")
            if source not in (None, col):
                raise PortError(f"line {line}: factor(ifelse(...)) over more than one column")
            source = col
            rules.append((op, vals, args[1][1:-1]))
            node = args[2]
        if source is None:
            raise PortError(f"line {line}: factor() of an unsupported expression")
        if re.fullmatch(r'"[^"]*"', node):
            default: str | None = node[1:-1]
        elif (a := _call_args(node, "as.character")) is not None and len(a) == 1 and self.col(a[0]) == source:
            default = None
        else:
            raise PortError(f"line {line}: the last ifelse() branch must be a label or as.character(x)")
        return RFactor(target, source, tuple(rules), default, line)

    def for_stmt(self, s: str, line: int, var: str, over: str, body: str) -> None:
        m = re.fullmatch(
            rf'(\w+)\[\[paste0\("([^"]*)", {var}\)\]\] <- as\.numeric\((\w+)\[\[{var}\]\]\[as\.character\((\w+)\[\[{var}\]\]\)\]\)',
            body,
        )
        if m and m.group(1) == self.frame == m.group(4) and over in self.names:
            self.add(s, line, "woe_apply", vars=over, prefix=m.group(2), table=m.group(3))
            return
        m = re.fullmatch(r"(\w+)\[\[\w+\]\] <- (.+)", body)
        if m and m.group(1) in self.output_only:
            self.add(s, line, "noop", reason="formats the output table")
            return
        raise PortError(f"line {line}: the R porter cannot translate this for loop")


def parse_r_program(source: str, *, main_name: str) -> RProgram:
    p = _Parser(source)
    p.parse()
    assert p.fit is not None and p.frame is not None
    notes = [f"line {s.line}: {s.text[:70]} ({s.data['reason']})" for s in p.stmts if s.kind == "noop"]
    return RProgram(
        main_name=main_name,
        source_sha256={main_name: hashlib.sha256(source.encode("utf-8")).hexdigest()},
        statements=p.stmts,
        consts=p.consts,
        frame=p.frame,
        cuts=p.cuts,
        factors=p.factors,
        response=p.fit["response"],
        covariates=tuple(p.fit["covariates"]),
        export_columns=p.export,
        notes=notes,
        cutoff=p.cutoff,
    )


# ------------------------------------------------------------------------------------------------
# Code generation
# ------------------------------------------------------------------------------------------------

R_RUNTIME = '''
def _r_chr(x):
    """as.character() of a numeric vector: whole numbers print without decimals; NA stays None."""
    out = np.empty(len(x), dtype=object)
    for i, a in enumerate(x):
        out[i] = None if a != a else (str(int(a)) if float(a).is_integer() else repr(float(a)))
    return out


def _interval_code(x, breaks, right):
    """0-based interval of each value; NA outside the breaks or for NA input (as cut() gives NA)."""
    x = np.asarray(x, dtype=np.float64)
    k = np.digitize(x, breaks, right=right) - 1
    ok = ~np.isnan(x) & (k >= 0) & (k < len(breaks) - 1)
    return np.where(ok, k, np.nan).astype(np.float64)


def _labels(x, rules, default):
    """Nested ifelse(): first matching rule wins; %in% is FALSE for NA, == gives NA for NA."""
    x = np.asarray(x, dtype=np.float64)
    out = np.empty(len(x), dtype=object)
    out[:] = None
    open_ = np.ones(len(x), dtype=bool)
    for op, values, label in rules:
        if op == "eq":
            open_ &= ~np.isnan(x)
            hit = x == values[0]
        else:
            hit = np.isin(x, values)
        out[open_ & hit] = label
        open_ &= ~hit
    out[open_] = default if default is not None else _r_chr(x)[open_]
    return out


def _factor_codes(labels, levels):
    """Level index of each label (NaN for NA)."""
    index = {lv: k for k, lv in enumerate(levels)}
    return np.array([np.nan if a is None else float(index[a]) for a in labels], dtype=np.float64)


def _levels_numeric(x):
    """factor(x) of a number: levels sorted by value, printed by as.character()."""
    x = np.asarray(x, dtype=np.float64)
    return list(_r_chr(np.unique(x[~np.isnan(x)])))


def _levels_text(labels):
    """factor(x) of text: levels sorted in C-locale order."""
    return sorted({a for a in labels if a is not None})


def _rows(x, value):
    """frame[frame$col == value, ]: refuses NA in the condition (R would add a row of NAs)."""
    if any(a is None or a != a for a in x):
        raise ValueError("NA in the subset condition: R would add rows of NA; escalate")
    return np.array([str(a) == value for a in x], dtype=bool)


def _woe(codes, y, n_levels, smooth, numerator_event):
    """table(x, y) drops NA; WoE = log(share_a / share_b), smoothed per cell (log from libm, as R)."""
    ok = ~np.isnan(codes) & ~np.isnan(y)
    c, yy = codes[ok].astype(int), y[ok]
    n1 = np.bincount(c[yy == 1], minlength=n_levels).astype(np.float64)
    n0 = np.bincount(c[yy == 0], minlength=n_levels).astype(np.float64)
    s1 = (n1 + smooth) / n1.sum()
    s0 = (n0 + smooth) / n0.sum()
    a, b = (s1, s0) if numerator_event == 1 else (s0, s1)
    return np.array([math.log(p / q) for p, q in zip(a, b, strict=True)], dtype=np.float64)


def _woe_lookup(table, codes):
    """WOE[[v]][as.character(x)]: NA for NA."""
    out = np.full(len(codes), np.nan)
    ok = ~np.isnan(codes)
    out[ok] = table[codes[ok].astype(int)]
    return out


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


@dataclass(frozen=True)
class RPortedModule:
    variant: PortVariant
    source: str
    sha256: str
    program: RProgram
    model_terms: tuple[str, ...]
    output_columns: tuple[str, ...]


class _RCodegen:
    def __init__(self, program: RProgram, variant: PortVariant) -> None:
        self.p, self.variant, self.lines = program, variant, []
        self.levels: dict[str, str] = {}

    def emit(self, line: str, indent: int = 1) -> None:
        self.lines.append(("    " * indent + line) if line else "")

    def r_comment(self, text: str, indent: int = 1) -> None:
        width, words, cur = 96, text.split(" "), ""
        chunks: list[str] = []
        for w in words:
            if cur and len(cur) + 1 + len(w) > width:
                chunks.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}" if cur else w
        chunks.append(cur)
        for i, c in enumerate(chunks):
            self.emit(f"# R: {c}" if i == 0 else f"#    {c}", indent)

    def stmt(self, s: RStmt) -> None:
        d = s.data
        if s.kind == "noop":
            self.r_comment(f"{s.text[:90]}  (not ported: {d['reason']})")
            return
        self.r_comment(s.text)
        if s.kind == "read":
            self.emit(
                '_raw = pd.read_csv(Path(workdir) / "input.csv", na_values=["NA", ""], keep_default_na=False)'
            )
            self.emit("v = {c: _raw[c].to_numpy() for c in _raw.columns}")
            self.emit("_n = len(_raw)")
        elif s.kind == "const":
            self.emit(f"# {d['name']} = {d['value']!r} (inlined below)")
        elif s.kind == "names":
            self.emit(f"{d['name'].upper()} = {d['values']!r}")
        elif s.kind == "cut":
            c: RCut = d["cut"]
            right = self.variant is PortVariant.CORRECTED
            if right:
                self.emit(
                    "# R1 fix (approved at Gate 3): cut() is right-closed by default (right = TRUE): (a, b]"
                )
            else:
                self.emit("# cut() -> np.digitize, whose default is right=False: intervals [a, b)")
            self.emit(
                f'v["{c.target}"] = _interval_code(v["{c.source}"], [{", ".join(_lit(b) for b in c.breaks)}], right={right})'
            )
            self.levels[c.target] = repr(len(c.breaks) - 1)
        elif s.kind == "factor":
            f: RFactor = d["factor"]
            if not f.rules and f.default is None:
                self.emit(f'_lv["{f.target}"] = _levels_numeric(v["{f.source}"])')
                self.emit(f'v["{f.target}"] = _factor_codes(_r_chr(v["{f.source}"]), _lv["{f.target}"])')
            else:
                rules = [(op, list(vals), lab) for op, vals, lab in f.rules]
                self.emit(f'_lab = _labels(v["{f.source}"], {rules!r}, {f.default!r})')
                self.emit(f'_lv["{f.target}"] = _levels_text(_lab)')
                self.emit(f'v["{f.target}"] = _factor_codes(_lab, _lv["{f.target}"])')
            self.levels[f.target] = f'len(_lv["{f.target}"])'
        elif s.kind == "woe_fn":
            self.emit(
                f"# WoE = log(share of response {d['numerator_event']:g} / the other share), +{d['smooth']:g} per cell"
            )
        elif s.kind == "subset":
            self.emit(f'{d["name"]} = _rows(v["{d["column"]}"], {d["value"]!r})')
        elif s.kind == "woe_table":
            fn = next(x.data for x in self.p.statements if x.kind == "woe_fn" and x.data["name"] == d["fn"])
            self.emit(f"{d['table']} = {{}}")
            self.emit(f"for _b in {d['vars'].upper()}:")
            self.emit(
                f'{d["table"]}[_b] = _woe(v[_b][{d["subset"]}], v["{d["target"]}"][{d["subset"]}].astype(np.float64), '
                f"_nlv[_b], {fn['smooth']!r}, {fn['numerator_event']!r})",
                2,
            )
        elif s.kind == "woe_apply":
            self.emit(f"for _b in {d['vars'].upper()}:")
            self.emit(f'v["{d["prefix"]}" + _b] = _woe_lookup({d["table"]}[_b], v[_b])', 2)
        elif s.kind == "glm":
            self.glm(d)
        elif s.kind == "predict":
            if d["type"] == "link":
                self.emit(f'v["{d["target"]}"] = _xb  # NA where any input is NA (predict uses na.pass)')
            else:
                self.emit("with np.errstate(over='ignore'):")
                self.emit(f'v["{d["target"]}"] = 1.0 / (1.0 + np.exp(-_xb))  # plogis', 2)
        elif s.kind == "round":
            raw = d["target"] + UNROUNDED_SUFFIX
            self.emit(
                f'v["{raw}"] = {_py(d["expr"], self.p.consts)}  # port instrumentation: value before round()'
            )
            self.emit(
                f'v["{d["target"]}"] = np.round(v["{raw}"])  # R round() and np.round both round halves to even'
            )
        elif s.kind == "expr":
            self.emit(f'v["{d["target"]}"] = {_py(d["expr"], self.p.consts)}')
        elif s.kind == "decision":
            cond = _py(d["cond"], self.p.consts)
            self.emit(f"_c = {cond}")
            self.emit(f"_na = np.isnan(np.asarray({_py(d['cond'][1], self.p.consts)}, dtype=np.float64))")
            self.emit(
                f'v["{d["target"]}"] = np.where(_na, "", np.where(_c, {d["yes"]!r}, {d["no"]!r}))  # NA stays NA'
            )
        else:  # pragma: no cover - the parser builds only the kinds above
            raise PortError(f"unsupported statement kind {s.kind}")

    def glm(self, d: dict) -> None:
        sub = d["subset"]
        self.emit(f"_terms = {list(self.p.model_terms)!r}")
        self.emit(f'_y = np.asarray(v["{d["response"]}"], dtype=np.float64)')
        cols = ", ".join(f'v["{c}"]' for c in d["covariates"])
        self.emit(f"_X = np.column_stack([np.ones(_n), {cols}]).astype(np.float64)")
        self.emit("if frozen is None:")
        self.emit("# glm(family = binomial()) models P(response = 1); na.omit drops rows with any NA", 2)
        self.emit(f"_fit = {sub} & ~np.isnan(_y) & ~np.isnan(_X).any(axis=1)", 2)
        self.emit(
            "_res = sm.GLM(_y[_fit], _X[_fit], family=sm.families.Binomial()).fit(tol=1e-12, maxiter=100)", 2
        )
        self.emit("_beta = np.asarray(_res.params, dtype=np.float64)", 2)
        self.emit("_se = np.asarray(_res.bse, dtype=np.float64)", 2)
        self.emit("info.update(mode='fit', event_value=1.0, n_fit=int(_fit.sum()), method='irls',", 2)
        self.emit(
            "            converged=bool(_res.converged), iterations=int(_res.fit_history['iteration']))", 2
        )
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
        self.emit("_xb = _X @ _beta")

    def module(self) -> RPortedModule:
        p = self.p
        self.emit("def run(workdir='.'):", 0)
        self.emit('"""Execute the port in workdir; returns the result.json content."""')
        self.emit("info = {}")
        self.emit("coefficients = []")
        self.emit("frozen = _load_frozen(workdir)")
        self.emit("_lv = {}")
        for s in p.statements:
            if s.kind == "woe_table":
                nlv = ", ".join(f'"{b}": {self.levels[b]}' for b in self.levels)
                self.emit(f"_nlv = {{{nlv}}}")
            self.stmt(s)
        derived = [c.target for c in p.cuts] + [f.target for f in p.factors]
        sources = [c.source for c in p.cuts]
        columns = list(dict.fromkeys([*p.export_columns, *sources, *derived, "score" + UNROUNDED_SUFFIX]))
        self.emit("")
        self.emit(
            "# ---- outputs (the legacy write.csv calls write scored.csv and coefficients.csv) " + "-" * 14
        )
        self.emit(f"_columns = [c for c in {columns!r} if c in v]")
        self.emit("pd.DataFrame({c: v[c] for c in _columns}).to_csv(")
        self.emit('Path(workdir) / "scored.csv", index=False, float_format="%.17g"', 2)
        self.emit(")")
        self.emit("result = {")
        self.emit(f'"schema": "{PORT_RESULT_SCHEMA}",', 2)
        self.emit('"variant": VARIANT,', 2)
        self.emit(f'"response": "{p.response}",', 2)
        self.emit('"n_rows": int(_n),', 2)
        self.emit('"coefficients": coefficients,', 2)
        self.emit('"scored_file": "scored.csv",', 2)
        self.emit('"columns": _columns,', 2)
        self.emit("**info,", 2)
        self.emit("}")
        self.emit('Path(workdir, "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")')
        self.emit("return result")
        not_ported = "\n".join(f"  - {n}" for n in p.notes) or "  - (none)"
        shas = "\n".join(f"  - {n}: sha256 {h}" for n, h in p.source_sha256.items())
        variant_line = (
            "Variant: literal (statement-level translation; cut() mapped to np.digitize's default right=False)."
            if self.variant is PortVariant.LITERAL
            else "Variant: corrected (literal port plus the R1 fix: cut() intervals right-closed, as R's default)."
        )
        header = f'''"""Literal port of {p.main_name}, generated by mrf.parity.r_porter v{R_PORTER_VERSION}.

{variant_line}
Sources:
{shas}

Contract: run(workdir) reads workdir/input.csv (read.csv: header row, "NA" and blank are missing) and,
if present, workdir/frozen_coefficients.json (Run A: score with frozen coefficients instead of
fitting). It writes workdir/scored.csv and workdir/result.json.

Translation rules: each R statement appears as a "# R:" comment above its translation. Columns are
numpy vectors; NA is NaN (None for text) and propagates as in R through the helpers below. glm with
family = binomial() is mapped to statsmodels GLM (IRLS), as R fits it.
Not ported (no effect on the scored values):
{not_ported}
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
'''
        source = (
            header
            + R_RUNTIME
            + f"\n\nVARIANT = {self.variant.value!r}\n\n\n"
            + "\n".join(self.lines)
            + '\n\n\nif __name__ == "__main__":\n    run(Path.cwd())\n'
        )
        return RPortedModule(
            variant=self.variant,
            source=source,
            sha256=hashlib.sha256(source.encode("utf-8")).hexdigest(),
            program=p,
            model_terms=p.model_terms,
            output_columns=tuple(columns),
        )


def port_r_program(program: RProgram, variant: PortVariant | str = PortVariant.LITERAL) -> RPortedModule:
    """Generate the Python module for one variant of a parsed R program."""
    return _RCodegen(program, PortVariant(variant)).module()
