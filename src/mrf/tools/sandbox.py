"""Run generated Python in a restricted subprocess (spec 03 §6; guardrails C07 and C08).

Three layers:

1. **Static gate (C07).** An AST check runs before anything executes. Every import must be on the
   allow-list (numpy, pandas, scipy, statsmodels, sklearn, math, json, csv, pathlib, ...). The gate
   refuses ``eval``, ``exec``, ``compile``, ``__import__``, ``getattr``-style reflection, write-mode
   ``open()``, dunder attribute access, pickle I/O and ``print`` of anything but a constant string
   (printing data frames could leak rows into an LLM context).
2. **OS sandbox (C08), macOS.** ``sandbox-exec`` with the Seatbelt profile tested in spec 03 §6:
   no network at all, no file writes outside the work directory, no reads of the repo's ``.env`` or
   ``~/.ssh``. The child gets a clean environment (the equivalent of ``env -i``), runs as
   ``python -I -B``, and has a CPU limit and a wall-clock timeout. Output comes back only through
   files in the work directory; the caller validates ``result.json`` against its own schema, and
   stderr is cut to 300 characters.
3. **Fallback (Linux CI, or macOS without sandbox-exec).** The same subprocess, environment, flags,
   limits and AST gate, but **no** network or file-system isolation. ``SandboxResult.isolation`` is
   ``"subprocess-fallback"`` and ``notes`` says so; never present a fallback run as sandboxed.

Residual risk (spec 03 §6): files outside the denied paths stay readable inside the sandbox, but
with no network and a file-only output channel there is no route to send them anywhere.
"""

from __future__ import annotations

import ast
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

#: Spec 03 §6, tested on macOS 26.6.2 with Python 3.13.5 (5 Nov 2026). Do not loosen.
SEATBELT_PROFILE = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "WORKDIR")) (literal "/dev/null"))
(deny file-read* (literal (param "ENV_FILE")) (subpath (string-append (param "HOME") "/.ssh")))
"""
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
DEFAULT_ALLOWED_IMPORTS: frozenset[str] = frozenset(
    {
        "__future__",
        "numpy",
        "pandas",
        "scipy",
        "statsmodels",
        "sklearn",
        "optbinning",
        "math",
        "json",
        "csv",
        "pathlib",
        "typing",
        "dataclasses",
        "collections",
        "itertools",
        "functools",
        "decimal",
        "fractions",
        "statistics",
        "re",
        "datetime",
        "enum",
        "warnings",
    }
)
BANNED_CALLS = frozenset(
    {"eval", "exec", "compile", "__import__", "breakpoint", "input", "globals", "locals", "vars",
     "getattr", "setattr", "delattr", "memoryview", "help"}
)  # fmt: skip
BANNED_ATTRIBUTES = frozenset({"read_pickle", "to_pickle", "eval", "query", "system", "popen"})
STDERR_LIMIT = 300
STDOUT_LIMIT = 2000
TIMEOUT_S = 180.0
CPU_LIMIT_S = 120
MAX_FILE_BYTES = 2 * 1024**3


class SandboxResult(BaseModel):
    ok: bool
    returncode: int | None = None
    timed_out: bool = False
    duration_s: float = 0.0
    isolation: Literal["seatbelt", "subprocess-fallback", "not-run"]
    sandboxed: bool = False
    notes: list[str] = Field(default_factory=list)
    violations: list[str] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    workdir: str | None = None
    files: list[str] = Field(default_factory=list)
    result_json: dict | None = None
    command: list[str] = Field(default_factory=list)


def seatbelt_available() -> bool:
    """True on macOS when /usr/bin/sandbox-exec exists."""
    return platform.system() == "Darwin" and Path(SANDBOX_EXEC).exists()


def isolation_mode() -> str:
    return "seatbelt" if seatbelt_available() else "subprocess-fallback"


def _default_env_file() -> Path:
    from mrf.config import ROOT

    return ROOT / ".env"


# ------------------------------------------------------------------------------------------------
# Layer 1: AST gate
# ------------------------------------------------------------------------------------------------


class _Gate(ast.NodeVisitor):
    def __init__(self, allowed: frozenset[str]) -> None:
        self.allowed = allowed
        self.violations: list[str] = []

    def bad(self, node: ast.AST, msg: str) -> None:
        self.violations.append(f"line {getattr(node, 'lineno', '?')}: {msg}")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            top = alias.name.split(".")[0]
            if top not in self.allowed:
                self.bad(node, f"import of {alias.name!r} is not on the allow-list")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level:
            self.bad(node, "relative imports are not allowed")
        top = (node.module or "").split(".")[0]
        if top not in self.allowed:
            self.bad(node, f"import from {node.module!r} is not on the allow-list")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        fn = node.func
        name = fn.id if isinstance(fn, ast.Name) else None
        if name in BANNED_CALLS:
            self.bad(node, f"call to {name}() is not allowed")
        if name == "open":
            mode = (
                node.args[1]
                if len(node.args) > 1
                else next((k.value for k in node.keywords if k.arg == "mode"), None)
            )
            if mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
                self.bad(node, "open() with a computed mode is not allowed")
            elif isinstance(mode, ast.Constant) and set(str(mode.value)) & set("wax+"):
                self.bad(node, "open() in write mode is not allowed (write outputs with pandas or Path)")
        if name == "print":
            if not all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args):
                self.bad(node, "print() of anything but a constant string is not allowed (no data to stdout)")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr.startswith("__") and node.attr.endswith("__"):
            self.bad(node, f"dunder attribute access .{node.attr} is not allowed")
        if node.attr in BANNED_ATTRIBUTES:
            self.bad(node, f"attribute .{node.attr} is not allowed")
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id in ("__builtins__", "__loader__", "__spec__"):
            self.bad(node, f"name {node.id} is not allowed")
        self.generic_visit(node)


def check_source(source: str, allowed_imports: frozenset[str] | None = None) -> list[str]:
    """Static gate (C07): the violations found in ``source`` (empty when it may run)."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"line {exc.lineno}: syntax error: {exc.msg}"]
    gate = _Gate(allowed_imports or DEFAULT_ALLOWED_IMPORTS)
    gate.visit(tree)
    return gate.violations


# ------------------------------------------------------------------------------------------------
# Layer 2/3: subprocess
# ------------------------------------------------------------------------------------------------


def _tail(text: str, limit: int) -> str:
    return text if len(text) <= limit else "…" + text[-limit:]


def _clean_env(workdir: str, home: str, extra: Mapping[str, str] | None) -> dict[str, str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": home,
        "TMPDIR": workdir,
        "MPLCONFIGDIR": workdir,
        "LC_ALL": "C",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "VECLIB_MAXIMUM_THREADS": "1",
    }
    env.update(extra or {})
    return env


def run_script_sandboxed(
    script: Path,
    workdir: Path,
    *,
    timeout_s: float = TIMEOUT_S,
    cpu_limit_s: int = CPU_LIMIT_S,
    env_file: Path | None = None,
    python: str | None = None,
    extra_env: Mapping[str, str] | None = None,
) -> SandboxResult:
    """OS layer only: run ``script`` with the Seatbelt profile (or the fallback). No AST gate.

    Product code should call :func:`run_python`, which runs the AST gate first. This function is
    public so tests can show that the OS layer holds even for code the gate would refuse.
    """
    py = python or sys.executable
    return _run_sandboxed(
        [py, "-I", "-B", str(script)], workdir, timeout_s=timeout_s, cpu_limit_s=cpu_limit_s,
        env_file=env_file, extra_env=extra_env,
    )  # fmt: skip


def run_rscript(
    script: Path,
    args: list[str],
    workdir: Path,
    *,
    timeout_s: float = TIMEOUT_S,
    cpu_limit_s: int = CPU_LIMIT_S,
) -> SandboxResult:
    """Run legacy R code (untrusted, docs/RULES.md rule 9) with ``Rscript --vanilla`` under the same OS layer.

    There is no AST gate for R: the Seatbelt profile (no network, writes only inside ``workdir``) is
    the containment, and the fallback off macOS says it is not sandboxed.
    """
    rscript = shutil.which("Rscript")
    if rscript is None:
        return SandboxResult(
            ok=False, isolation="not-run", notes=["Rscript not found on PATH: legacy R not rerun"]
        )
    return _run_sandboxed(
        [rscript, "--vanilla", str(script), *args], workdir, timeout_s=timeout_s, cpu_limit_s=cpu_limit_s
    )


def _run_sandboxed(
    argv: list[str],
    workdir: Path,
    *,
    timeout_s: float = TIMEOUT_S,
    cpu_limit_s: int = CPU_LIMIT_S,
    env_file: Path | None = None,
    extra_env: Mapping[str, str] | None = None,
) -> SandboxResult:
    work = os.path.realpath(workdir)
    home = os.path.realpath(os.path.expanduser("~"))
    env_path = os.path.realpath(env_file or _default_env_file())
    notes: list[str] = []
    inner = list(argv)
    if os.name == "posix" and Path("/bin/sh").exists():
        blocks = MAX_FILE_BYTES // 512
        # one resource per ulimit call: dash (Ubuntu's /bin/sh) does not take several in one call
        limits = f'ulimit -t {int(cpu_limit_s)}; ulimit -f {blocks}; exec "$@"'
        inner = ["/bin/sh", "-c", limits, "sh", *inner]
    else:
        notes.append("CPU and file-size limits not applied (no POSIX shell); the timeout still applies")
    if seatbelt_available():
        isolation = "seatbelt"
        cmd = [SANDBOX_EXEC, "-p", SEATBELT_PROFILE, "-D", f"WORKDIR={work}", "-D", f"ENV_FILE={env_path}",
               "-D", f"HOME={home}", *inner]  # fmt: skip
        shown = [SANDBOX_EXEC, "-p", "<spec 03 §6 profile>", "-D", f"WORKDIR={work}", "-D", f"ENV_FILE={env_path}",
                 "-D", f"HOME={home}", *inner]  # fmt: skip
        notes.append(
            "macOS Seatbelt: network denied, writes only inside the work directory, .env and ~/.ssh unreadable"
        )
    else:
        isolation = "subprocess-fallback"
        cmd = shown = inner
        notes.append(
            f"NOT SANDBOXED: Seatbelt (sandbox-exec) is macOS only and this is {platform.system() or 'unknown'}. "
            "Network access and writes outside the work directory are not blocked; only the AST gate, a clean "
            "environment, python -I, the CPU limit and the timeout apply."
        )
    start = time.monotonic()
    timed_out = False
    proc = subprocess.Popen(
        cmd,
        cwd=work,
        env=_clean_env(work, home, extra_env),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, AttributeError):
            proc.kill()
        out, err = proc.communicate()
        notes.append(f"killed after the {timeout_s:g} s timeout")
    duration = time.monotonic() - start
    files = sorted(str(p.relative_to(work)) for p in Path(work).rglob("*") if p.is_file())
    result_json = None
    rj = Path(work) / "result.json"
    if rj.exists():
        try:
            loaded = json.loads(rj.read_text(encoding="utf-8"))
            result_json = loaded if isinstance(loaded, dict) else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            notes.append("result.json is not valid JSON")
    return SandboxResult(
        ok=(not timed_out and proc.returncode == 0),
        returncode=proc.returncode,
        timed_out=timed_out,
        duration_s=round(duration, 3),
        isolation=isolation,  # type: ignore[arg-type]
        sandboxed=isolation == "seatbelt",
        notes=notes,
        stdout=_tail(out.decode("utf-8", errors="replace"), STDOUT_LIMIT),
        stderr=_tail(err.decode("utf-8", errors="replace"), STDERR_LIMIT),
        workdir=work,
        files=files,
        result_json=result_json,
        command=shown,
    )


def run_python(
    source: str,
    *,
    workdir: Path | None = None,
    files: Mapping[str, bytes | str | Path] | None = None,
    script_name: str = "candidate.py",
    timeout_s: float = TIMEOUT_S,
    cpu_limit_s: int = CPU_LIMIT_S,
    env_file: Path | None = None,
    allowed_imports: frozenset[str] | None = None,
    python: str | None = None,
) -> SandboxResult:
    """AST gate, then run ``source`` as ``workdir/script_name`` in the sandbox.

    ``files`` are copied into the work directory first (name -> bytes, text or a path to copy).
    When ``workdir`` is None a fresh temporary directory is created and left for the caller to
    read and delete (``SandboxResult.workdir``).
    """
    violations = check_source(source, allowed_imports)
    if violations:
        return SandboxResult(
            ok=False,
            isolation="not-run",
            violations=violations,
            notes=["refused by the AST gate (C07): nothing was executed"],
        )
    work = Path(workdir) if workdir is not None else Path(tempfile.mkdtemp(prefix="mrf-sbx-"))
    work.mkdir(parents=True, exist_ok=True)
    for name, content in (files or {}).items():
        target = work / name
        if target.resolve().parent != work.resolve():
            raise ValueError(f"input file name {name!r} must be a plain file name inside the work directory")
        if isinstance(content, Path):
            shutil.copyfile(content, target)
        elif isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")
    script = work / script_name
    script.write_text(source, encoding="utf-8")
    return run_script_sandboxed(
        script, work, timeout_s=timeout_s, cpu_limit_s=cpu_limit_s, env_file=env_file, python=python
    )
