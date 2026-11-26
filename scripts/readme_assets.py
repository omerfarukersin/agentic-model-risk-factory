"""Render the README's images into docs/img/readme/.

Run from the repository root:  uv run --with playwright --with pillow python scripts/readme_assets.py

- The banner and the "how a run moves" diagram are drawn here as HTML and SVG and saved as PNG at 2x, the diagram in
  a light and a dark variant so that GitHub shows it in either theme (the README picks one with <picture>).
- The screenshots are element captures of replayed runs on this machine (runs/ is git-ignored). Nothing is mocked
  up: change RUN_M1 and RUN_M3 when the final signed runs exist, and run the script again.

- The app capture (app-gate.png) needs the Streamlit app running on port 8599 with a run waiting at G4, for example
  a replay of M1 whose scripted approvals stop after G3; without the app the script skips it.

The colours carry the tagline: violet for the agents that draft, teal for the code that proves, amber for the people
who sign.
"""

from __future__ import annotations

import re
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img" / "readme"
RUNS = ROOT / "runs"
RUN_M1 = "R-M1-PACK"  # the committed sample run (docs/samples, I-57): a replay with scripted sign-offs
RUN_M3 = "R-M3-DECK2"  # a replay of recording R-M3-DEMO on the committed sample (D-056)

THEMES = {
    "light": {
        "text": "#1F2328",
        "muted": "#59636E",
        "line": "#8C959F",
        "violet": "#8250DF",
        "violet_bg": "#F7F2FF",
        "teal": "#0B6B63",
        "teal_bg": "#E9F5F3",
        "amber": "#9A6700",
        "amber_bg": "#FFF8E1",
        "store_bg": "#F6F8FA",
        "store_line": "#D0D7DE",
    },
    "dark": {
        "text": "#E6EDF3",
        "muted": "#9198A1",
        "line": "#6E7681",
        "violet": "#B28CFF",
        "violet_bg": "#231A36",
        "teal": "#4CC2B2",
        "teal_bg": "#0F2C29",
        "amber": "#E3B341",
        "amber_bg": "#2D2410",
        "store_bg": "#161B22",
        "store_line": "#3D444D",
    },
}

FONT = "'Avenir Next', 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "Menlo, Consolas, monospace"

BANNER = f"""
<div id="banner" style="width:1000px;height:260px;border-radius:18px;background:#0F1722;position:relative;
  overflow:hidden;font-family:{FONT}">
  <svg width="1000" height="260" style="position:absolute;left:0;top:0">
    <defs>
      <radialGradient id="glow" cx="78%" cy="40%" r="55%">
        <stop offset="0" stop-color="#1B6F67" stop-opacity="0.55"/>
        <stop offset="1" stop-color="#0F1722" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="1000" height="260" fill="url(#glow)"/>
  </svg>
  <div style="position:absolute;left:56px;top:44px;color:#8FA3B8;font-size:12.5px;letter-spacing:2.2px;
    font-weight:600">TRINITY DATA &amp; AI HACKATHON 2026 &middot; SECOND PLACE</div>
  <div style="position:absolute;left:52px;top:62px;color:#FFFFFF;font-size:74px;font-weight:700;
    letter-spacing:-1px">Proofline</div>
  <div style="position:absolute;left:56px;top:158px;font-size:25px;font-weight:600">
    <span style="color:#B28CFF">Agents draft.</span>
    <span style="color:#4CC2B2">Code proves.</span>
    <span style="color:#E3B341">People sign.</span></div>
  <div style="position:absolute;left:56px;top:198px;color:#B8C4D2;font-size:16.5px">
    Legacy models in. Evidence mapped to SS1/23 out, ready for people to sign.</div>
  <svg width="420" height="160" style="position:absolute;left:572px;top:52px" font-family="{FONT}">
    <line x1="28" y1="78" x2="380" y2="78" stroke="#2C5E59" stroke-width="2"/>
    {
    "".join(
        f'<text x="{28 + i * 78}" y="40" text-anchor="middle" fill="#9FB0C3" font-size="12.5">{name}</text>'
        f'<circle cx="{28 + i * 78}" cy="78" r="19" fill="#0F1722" stroke="#E3B341" stroke-width="2.4"/>'
        f'<text x="{28 + i * 78}" y="83" text-anchor="middle" fill="#E3B341" font-size="13.5" '
        f'font-weight="700">G{i + 1}</text>'
        for i, name in enumerate(["Discover", "Document", "Redevelop", "Validate", "Report"])
    )
}
    <circle cx="394" cy="78" r="14" fill="#4CC2B2"/>
    <path d="M387 78 l5 5 l9 -10" fill="none" stroke="#0F1722" stroke-width="2.6" stroke-linecap="round"
      stroke-linejoin="round"/>
    <text x="211" y="128" text-anchor="middle" fill="#7F93A8" font-size="12.5">every gate waits for a named person</text>
  </svg>
</div>
"""


def diagram_svg(c: dict[str, str]) -> str:
    """How a run moves: agents draft words, code computes and stores every number, people sign each gate."""
    stages = [
        ("Discover", "inventory · tier"),
        ("Document", "new doc · drift"),
        ("Redevelop", "rebuild · parity"),
        ("Validate", "tests · findings"),
        ("Report", "SS1/23 report"),
    ]
    roles = [
        ("developer +", "validator"),
        ("developer", ""),
        ("developer", ""),
        ("independent", "validator"),
        ("approver", ""),
    ]
    xs = [150 + i * 168 for i in range(5)]  # stage boxes, 108 wide; each gate sits 30px after its box
    parts = [
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c["line"]}"/></marker>'
        '<marker id="arrowT" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c["teal"]}"/></marker></defs>',
        # lane labels
        f'<text x="16" y="52" fill="{c["violet"]}" font-size="12" font-weight="700" letter-spacing="1.4">AGENTS</text>',
        f'<text x="16" y="68" fill="{c["violet"]}" font-size="12" font-weight="700" letter-spacing="1.4">DRAFT</text>',
        f'<text x="16" y="272" fill="{c["amber"]}" font-size="12" font-weight="700" letter-spacing="1.4">PEOPLE</text>',
        f'<text x="16" y="288" fill="{c["amber"]}" font-size="12" font-weight="700" letter-spacing="1.4">SIGN</text>',
        f'<text x="16" y="344" fill="{c["teal"]}" font-size="12" font-weight="700" letter-spacing="1.4">CODE</text>',
        f'<text x="16" y="360" fill="{c["teal"]}" font-size="12" font-weight="700" letter-spacing="1.4">PROVES</text>',
        # agents band
        f'<rect x="150" y="20" width="780" height="72" rx="12" fill="{c["violet_bg"]}" stroke="{c["violet"]}" '
        'stroke-width="1.5" stroke-dasharray="6 4"/>',
        f'<text x="540" y="50" text-anchor="middle" fill="{c["violet"]}" font-size="16" font-weight="700">'
        "AI agents (Gemini) write the words</text>",
        f'<text x="540" y="74" text-anchor="middle" fill="{c["muted"]}" font-size="13">Discover · Document · '
        "Redevelop · Validator, behind an information barrier · Report writer</text>",
        # what crosses the boundary
        f'<line x1="204" y1="172" x2="204" y2="98" stroke="{c["line"]}" stroke-width="1.6" marker-end="url(#arrow)"/>',
        f'<text x="216" y="128" fill="{c["muted"]}" font-size="13">code, schemas, documents, aggregates (no data rows)</text>',
        f'<line x1="876" y1="96" x2="876" y2="170" stroke="{c["line"]}" stroke-width="1.6" marker-end="url(#arrow)"/>',
        f'<text x="864" y="156" text-anchor="end" fill="{c["muted"]}" font-size="13">words with '
        f'<tspan font-family="{MONO}" font-size="12">{{{{E:…}}}}</tspan> placeholders; typed numbers blocked</text>',
        # legacy model in
        f'<rect x="14" y="176" width="116" height="64" rx="10" fill="{c["store_bg"]}" stroke="{c["store_line"]}"/>',
        f'<text x="72" y="203" text-anchor="middle" fill="{c["text"]}" font-size="14" font-weight="600">'
        "Legacy model</text>",
        f'<text x="72" y="223" text-anchor="middle" fill="{c["muted"]}" font-size="12">code · data · doc</text>',
        f'<line x1="130" y1="208" x2="146" y2="208" stroke="{c["line"]}" stroke-width="1.6" marker-end="url(#arrow)"/>',
    ]
    for i, ((name, sub), x) in enumerate(zip(stages, xs, strict=True)):
        gx = x + 138
        parts += [
            f'<rect x="{x}" y="176" width="108" height="64" rx="10" fill="{c["teal_bg"]}" stroke="{c["teal"]}" '
            'stroke-width="1.5"/>',
            f'<text x="{x + 54}" y="202" text-anchor="middle" fill="{c["text"]}" font-size="15" font-weight="700">'
            f"{name}</text>",
            f'<text x="{x + 54}" y="223" text-anchor="middle" fill="{c["muted"]}" font-size="12">{sub}</text>',
            f'<line x1="{x + 108}" y1="208" x2="{gx - 17}" y2="208" stroke="{c["line"]}" stroke-width="1.6" '
            'marker-end="url(#arrow)"/>',
            f'<circle cx="{gx}" cy="208" r="15" fill="{c["amber_bg"]}" stroke="{c["amber"]}" stroke-width="2"/>',
            f'<text x="{gx}" y="212.5" text-anchor="middle" fill="{c["amber"]}" font-size="12" font-weight="700">'
            f"G{i + 1}</text>",
            f'<text x="{gx}" y="258" text-anchor="middle" fill="{c["amber"]}" font-size="12">{roles[i][0]}</text>',
            f'<text x="{gx}" y="273" text-anchor="middle" fill="{c["amber"]}" font-size="12">{roles[i][1]}</text>',
        ]
        if i < 4:  # gate to the next stage
            parts.append(
                f'<line x1="{gx + 15}" y1="208" x2="{xs[i + 1] - 3}" y2="208" stroke="{c["line"]}" '
                'stroke-width="1.6" marker-end="url(#arrow)"/>'
            )
            parts.append(  # every stage stores its numbers as evidence
                f'<line x1="{x + 54}" y1="242" x2="{x + 54}" y2="314" stroke="{c["line"]}" stroke-width="1.6" '
                'marker-end="url(#arrow)"/>'
            )
    parts += [
        f'<text x="216" y="290" fill="{c["muted"]}" font-size="12">numbers</text>',
        f'<line x1="876" y1="318" x2="876" y2="246" stroke="{c["teal"]}" stroke-width="1.8" '
        'marker-end="url(#arrowT)"/>',
        f'<text x="866" y="300" text-anchor="end" fill="{c["teal"]}" font-size="12">filled + footnoted</text>',
        # evidence store
        f'<rect x="150" y="318" width="780" height="62" rx="12" fill="{c["store_bg"]}" stroke="{c["teal"]}" '
        'stroke-width="1.5"/>',
        f'<text x="540" y="344" text-anchor="middle" fill="{c["teal"]}" font-size="15" font-weight="700">'
        "Evidence store</text>",
        f'<text x="540" y="366" text-anchor="middle" fill="{c["muted"]}" font-size="12.5">every number gets an '
        f'evidence ID (e.g. <tspan font-family="{MONO}" font-size="11.5">E:MET-DISC-01-GINI-HOLDOUT</tspan>); '
        "a separate hash-chained log records each sign-off</text>",
    ]
    return (
        f'<svg id="diagram" xmlns="http://www.w3.org/2000/svg" width="1040" height="396" viewBox="0 0 1040 396" '
        f'font-family="{FONT}" role="img" aria-label="How a Proofline run moves">{"".join(parts)}</svg>'
    )


def frame(png: bytes, out: Path, radius: int = 22, border: str = "#D0D7DE") -> None:
    """A screenshot as a card: rounded corners and a hairline border, transparent outside the corners."""
    im = Image.open(BytesIO(png)).convert("RGBA")
    pad = 28
    card = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (255, 255, 255, 255))
    card.paste(im, (pad, pad), im)
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=radius, fill=255)
    out_im = Image.new("RGBA", card.size, (0, 0, 0, 0))
    out_im.paste(card, (0, 0), mask)
    ImageDraw.Draw(out_im).rounded_rectangle(
        (0, 0, card.width - 1, card.height - 1), radius=radius, outline=border, width=2
    )
    out_im.save(out, optimize=True)
    print(out.relative_to(ROOT), out_im.size)


def hide_cols(page: Page, table_text: str, cols: list[int]) -> None:
    sel = ", ".join(f"th:nth-child({n}), td:nth-child({n})" for n in cols)
    page.evaluate(
        """([t, sel]) => { const tb = [...document.querySelectorAll('table')].find(x => x.innerText.includes(t));
        tb.querySelectorAll(sel).forEach(e => e.style.display = 'none'); }""",
        [table_text, sel],
    )


def rows(page: Page, table_text: str, row_texts: list[str], head: bool = True) -> bytes:
    table = page.locator("table", has_text=table_text).first
    shots = [table.locator("thead tr").first.screenshot()] if head else []
    shots += [table.locator("tbody tr", has_text=t).first.screenshot() for t in row_texts]
    ims = [Image.open(BytesIO(b)).convert("RGB") for b in shots]
    canvas = Image.new("RGB", (max(i.width for i in ims), sum(i.height for i in ims)), "white")
    y = 0
    for im in ims:
        canvas.paste(im, (0, y))
        y += im.height
    buf = BytesIO()
    canvas.save(buf, "PNG")
    return buf.getvalue()


def app_gate(page: Page, out: Path, url: str = "http://localhost:8599/", run_id: str | None = None) -> None:
    """The app at G4: the headline and the floor, the points to check, the first draft findings beside the tests in
    the red zone, then the independent validator's sign-off form. `run_id` opens that run (else the newest)."""
    try:
        urllib.request.urlopen(url + "_stcore/health", timeout=2)
    except OSError:
        print("app-gate.png skipped: start the app with a run waiting at G4 first")
        return
    # tall enough that the first findings sit inside the window: the app scrolls inside its own container
    page.set_viewport_size({"width": 1440, "height": 2400})
    page.goto(url + (f"?run={run_id}" if run_id else ""), wait_until="networkidle")
    page.wait_for_timeout(5000)
    head = page.get_by_role("heading", name=re.compile(r"Gate G4")).first.bounding_box()
    last = page.locator("li", has_text="F-03").first.bounding_box()
    top = page.screenshot(
        full_page=True,
        clip={
            "x": head["x"] - 16,
            "y": head["y"] - 12,
            "width": 1000,
            "height": last["y"] + last["height"] - head["y"] + 24,
        },
    )
    form = page.locator("[data-testid='stForm']").first.screenshot()
    a, b = (Image.open(BytesIO(x)).convert("RGB") for x in (top, form))
    gap = 90
    canvas = Image.new("RGB", (max(a.width, b.width), a.height + gap + b.height), "white")
    canvas.paste(a, (0, 0))
    draw = ImageDraw.Draw(canvas)
    for k in range(3):  # an ellipsis: the other draft findings, the failed test and the owner question
        cx, cy = canvas.width // 2 - 30 + k * 30, a.height + gap // 2
        draw.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill="#8C959F")
    canvas.paste(b, (0, a.height + gap))
    buf = BytesIO()
    canvas.save(buf, "PNG")
    frame(buf.getvalue(), out)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1100, "height": 600}, device_scale_factor=2)

        page.set_content(f"<body style='margin:0;padding:10px;background:transparent'>{BANNER}</body>")
        page.locator("#banner").screenshot(path=OUT / "banner.png", omit_background=True)
        print("docs/img/readme/banner.png")
        for theme, colours in THEMES.items():
            page.set_content(
                f"<body style='margin:0;padding:10px;background:transparent'>{diagram_svg(colours)}</body>"
            )
            page.locator("#diagram").screenshot(path=OUT / f"how-it-works-{theme}.png", omit_background=True)
            print(f"docs/img/readme/how-it-works-{theme}.png")

        page.set_viewport_size({"width": 880, "height": 900})
        page.goto((RUNS / RUN_M1 / "report.html").as_uri())
        kf = page.locator("p", has_text="Key findings (written by code").first
        box = [kf.bounding_box(), kf.locator("xpath=following-sibling::ul[1]").bounding_box()]
        clip = {
            "x": min(b["x"] for b in box) - 4,
            "y": box[0]["y"] - 4,
            "width": max(b["x"] + b["width"] for b in box) - min(b["x"] for b in box) + 8,
            "height": box[1]["y"] + box[1]["height"] - box[0]["y"] + 8,
        }
        frame(page.screenshot(clip=clip, full_page=True), OUT / "key-findings.png")
        frame(rows(page, "woe_per_row", ["L0", "L1", "L2", "L3", "L4"]), OUT / "parity.png")
        hide_cols(page, "Adverse impact ratio for AGE_BAND", [4, 6])
        frame(
            rows(
                page, "Adverse impact ratio for AGE_BAND", ["Adverse impact ratio for AGE_BAND"], head=False
            ),
            OUT / "finding.png",
        )
        frame(page.locator("li[id^='fn']", has_text="FAIR-04").first.screenshot(), OUT / "footnote.png")

        page.goto((RUNS / RUN_M1 / "model_doc.html").as_uri())
        hide_cols(page, "Legacy document says", [5])
        frame(
            rows(page, "Legacy document says", ["DRIFT-02", "DRIFT-03", "DRIFT-04", "DRIFT-07"]),
            OUT / "drift.png",
        )

        page.goto((RUNS / RUN_M3 / "model_doc.html").as_uri())
        hide_cols(page, "DRIFT-05", [5])
        frame(rows(page, "DRIFT-05", ["DRIFT-05"]), OUT / "injection.png")
        app_gate(page, OUT / "app-gate.png")
        browser.close()


if __name__ == "__main__":
    main()
