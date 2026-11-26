"""The report HTML is built from LLM text and legacy (untrusted) documents: nothing executable survives."""

from mrf.report.render import md_table, rag_badge, sanitize_html, to_html


def test_table_cells_escape_html_but_keep_our_badges():
    md = md_table(["a", "b"], [["<script>alert(1)</script>", rag_badge("Red")]])
    assert "&lt;script&gt;" in md and '<span class="rag rag-red">' in md


def test_sanitizer_removes_scripts_handlers_and_js_urls():
    body = '<p>ok</p><script>x()</script><img src=x onerror=alert(1)><a href="javascript:alert(1)">l</a><iframe src=e></iframe>'
    out = sanitize_html(body)
    assert "<script" not in out and "onerror" not in out and "javascript:" not in out and "<iframe" not in out
    assert "<p>ok</p>" in out


def test_report_html_from_hostile_markdown_is_inert():
    html = to_html("<script>bad()</script>\n\n<img src=x onload=bad()>", "Report <b>")
    assert "<script" not in html.lower().replace("<style>", "") and "onload" not in html
    assert "<title>Report &lt;b&gt;</title>" in html


def test_reviewer_bypass_probes_are_neutralised():
    for probe in [
        "<svg/onload=alert(1)>",
        '<a href="&#106;avascript:alert(1)">x</a>',
        '<a href="JaVaScRiPt:x()">y</a>',
    ]:
        out = sanitize_html(probe)
        assert "onload" not in out and "javascript" not in out.lower() and "<svg" not in out
    assert sanitize_html('<a href="#fn:1">1</a>') == '<a href="#fn:1">1</a>'  # footnote links survive


def test_only_exact_badges_skip_escaping_and_reports_carry_a_csp():
    fake = '<span class="rag x" onmouseover=alert(1)>Red</span>'
    assert "&lt;span" in md_table(["a"], [[fake]])
    assert "Content-Security-Policy" in to_html("x", "t") and "script-src" not in to_html("x", "t")


def test_parity_badges_are_kept_and_lookalikes_escaped():
    """I-02: the parity table's PASS/FAIL badges are our own markup; anything else that looks like one is text."""
    from mrf.report.render import parity_table

    md = parity_table(
        [
            {"run": "A", "level": "L2", "metric": "probabilities", "passed": True},
            {"run": "B", "level": "L1", "metric": "coefficients", "passed": False},
        ]
    )
    assert '<span class="rag rag-green">PASS</span>' in md and '<span class="rag rag-red">FAIL</span>' in md
    assert "&lt;span" not in md
    lookalike = md_table(["a"], [['<span class="rag rag-green" onclick="x()">PASS</span>']])
    assert "&lt;span" in lookalike
