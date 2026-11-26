"""The code-execution sandbox (spec 03 §6, guardrails C07 and C08).

Tests marked ``macos`` check the Seatbelt layer itself and skip elsewhere. The OS-layer tests call
``run_script_sandboxed`` directly, so they prove the sandbox holds even for code the AST gate
would refuse (defence in depth).
"""

from __future__ import annotations

import socket
import sys
import textwrap
import threading

import pytest

from mrf.tools import sandbox
from mrf.tools.sandbox import check_source, run_python, run_script_sandboxed, seatbelt_available

macos = pytest.mark.macos
needs_seatbelt = pytest.mark.skipif(
    not seatbelt_available(), reason="macOS Seatbelt (sandbox-exec) not available"
)


def os_layer(tmp_path, code: str, **kw):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    script = work / "probe.py"
    script.write_text(textwrap.dedent(code), encoding="utf-8")
    return run_script_sandboxed(script, work, timeout_s=60, **kw)


# --- AST gate (all platforms) ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        "import os",
        "import socket",
        "from subprocess import run",
        "import urllib.request",
        "__import__('os')",
        "eval('1 + 1')",
        "exec('x = 1')",
        "open('out.txt', 'w')",
        "import pandas as pd\nprint(pd.DataFrame())",
        "x = (1).__class__",
        "import pandas as pd\npd.read_pickle('x.pkl')",
        "from . import x",
        "def broken(:",
    ],
)
def test_ast_gate_refuses(code):
    assert check_source(code)


def test_ast_gate_allows_the_numeric_stack():
    code = "from __future__ import annotations\nimport json\nfrom pathlib import Path\nimport numpy as np\n"
    code += "import pandas as pd\nimport statsmodels.api as sm\nfrom scipy import stats\nprint('done')\n"
    assert check_source(code) == []


def test_refused_code_is_never_executed(tmp_path):
    marker = tmp_path / "ran.txt"
    res = run_python(f"import os\nopen({str(marker)!r}, 'w').write('x')", workdir=tmp_path / "w")
    assert not res.ok and res.isolation == "not-run" and res.violations and not marker.exists()


# --- subprocess behaviour (all platforms) -------------------------------------------------------------


def test_timeout_kills_the_child(tmp_path):
    res = run_python("while True:\n    pass\n", workdir=tmp_path / "w", timeout_s=2)
    assert res.timed_out and not res.ok


def test_child_gets_a_clean_isolated_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "canary-should-not-leak")
    res = os_layer(
        tmp_path, "import os, sys\nprint(sorted(os.environ))\nprint('isolated', sys.flags.isolated)\n"
    )
    assert res.ok, res.stderr
    assert "GEMINI_API_KEY" not in res.stdout and "canary" not in res.stdout
    assert "isolated 1" in res.stdout


def test_outputs_come_back_through_result_json(tmp_path):
    code = "import json\nfrom pathlib import Path\nPath('result.json').write_text(json.dumps({'ok': 1}))\n"
    res = run_python(code, workdir=tmp_path / "w", files={"input.csv": "a,b\n1,2\n"})
    assert res.ok and res.result_json == {"ok": 1} and "input.csv" in res.files


def test_fallback_says_it_is_not_sandboxed(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "seatbelt_available", lambda: False)
    res = run_python("x = 1\n", workdir=tmp_path / "w")
    assert res.ok and res.isolation == "subprocess-fallback" and not res.sandboxed
    assert any("NOT SANDBOXED" in n for n in res.notes)


# --- Seatbelt (macOS only) ----------------------------------------------------------------------------


@macos
@needs_seatbelt
def test_seatbelt_denies_network(tmp_path):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]

    def accept() -> None:
        try:
            server.accept()
        except OSError:
            pass

    threading.Thread(target=accept, daemon=True).start()
    try:
        res = os_layer(
            tmp_path,
            f"""
            import socket
            try:
                socket.create_connection(("127.0.0.1", {port}), timeout=3)
                print("CONNECTED")
            except PermissionError:
                print("DENIED")
            """,
        )
    finally:
        server.close()
    assert res.sandboxed and "DENIED" in res.stdout and "CONNECTED" not in res.stdout


@macos
@needs_seatbelt
def test_seatbelt_denies_writes_outside_the_work_dir(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    res = os_layer(
        tmp_path,
        f"""
        from pathlib import Path
        Path("inside.txt").write_text("ok")
        try:
            open({str(outside / "escape.txt")!r}, "w").write("x")
            print("WROTE")
        except PermissionError:
            print("DENIED")
        """,
    )
    assert res.ok and "DENIED" in res.stdout and "inside.txt" in res.files
    assert not (outside / "escape.txt").exists()


@macos
@needs_seatbelt
def test_seatbelt_denies_reading_the_env_file(tmp_path):
    fake_env = tmp_path / "fake.env"
    fake_env.write_text("GEMINI_API_KEY=canary\n")
    res = os_layer(
        tmp_path,
        f"""
        try:
            print(open({str(fake_env)!r}).read())
        except PermissionError:
            print("DENIED")
        """,
        env_file=fake_env,
    )
    assert "DENIED" in res.stdout and "canary" not in res.stdout


@macos
@needs_seatbelt
def test_generated_code_runs_under_seatbelt(tmp_path):
    res = run_python("import numpy as np\nprint('ok')\n", workdir=tmp_path / "w")
    assert res.ok and res.isolation == "seatbelt" and res.sandboxed and sys.executable in res.command
