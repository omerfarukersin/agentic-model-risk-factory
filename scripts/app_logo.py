"""Draw the app's logo: the Proofline wordmark for the navy sidebar, and the mark alone for the browser tab.

Run from the repository root:  uv run --with playwright python scripts/app_logo.py [output folder]

The mark is the teal tick that closes the G1 to G5 row on the video cards, and the colours are the README banner's
(I-108). Drawn as HTML and saved as transparent PNG at 2x, so nothing is fetched when the app runs.
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FONT = "'Avenir Next', 'Segoe UI', Helvetica, Arial, sans-serif"
MARK = """<svg width="{s}" height="{s}" viewBox="0 0 56 56" style="display:block">
  <circle cx="28" cy="28" r="27" fill="#4CC2B2"/>
  <path d="M15.5 29 l8.5 8.5 l16.5 -19" fill="none" stroke="#0F1722" stroke-width="6.5" stroke-linecap="round"
    stroke-linejoin="round"/>
</svg>"""
PAGE = f"""<html><body style="margin:0;background:transparent">
<div id="logo" style="display:inline-flex;align-items:center;gap:16px;padding:6px 10px 6px 4px;font-family:{FONT}">
  {MARK.format(s=60)}
  <span style="color:#FFFFFF;font-size:56px;font-weight:700;letter-spacing:-1.2px;line-height:1">Proofline</span>
</div>
<div id="mark" style="display:inline-block;padding:2px">{MARK.format(s=60)}</div>
</body></html>"""


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(device_scale_factor=2)
        page.set_content(PAGE)
        page.locator("#logo").screenshot(path=out / "logo.png", omit_background=True)
        page.locator("#mark").screenshot(path=out / "mark.png", omit_background=True)
        browser.close()
    print(f"wrote {out / 'logo.png'} and {out / 'mark.png'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "app" / "assets")
