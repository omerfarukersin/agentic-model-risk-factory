"""A parity check that could not run (no R on the machine) is reported as not run; it must not break the report."""

from mrf.report.render import TEMPLATE_DIR, _env


def test_checks_that_did_not_run_are_reported_with_their_reason() -> None:
    source = (TEMPLATE_DIR / "validation_report.md.j2").read_text()
    start, end = source.index("{% if parity.held_out %}"), source.index("{{ tables.edge_cases }}")
    not_run = {"status": "NOT_RUN", "engine": "R emulation", "reason": "Rscript not found on PATH"}
    text = _env.from_string(source[start:end] + "{% endif %}").render(
        parity={"held_out": not_run, "edge": not_run}, tables={}
    )
    assert "**Held-out split.** Not run: Rscript not found on PATH" in text
    assert "**Edge cases.** Not run: Rscript not found on PATH" in text
    assert "synthetic cases" not in text and "reshuffled" not in text
