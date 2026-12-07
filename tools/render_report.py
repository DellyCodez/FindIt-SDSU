"""Print the technical report HTML to the PDF that the site links to.

Uses Playwright with Microsoft Edge when it is installed. Without Playwright it falls back
to Edge or Chrome's own headless printing (page numbers then come from the report's
@page CSS). The report is one flowing document, so the browser handles page breaks.
"""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from app.storage import PROJECT_ROOT

SOURCE = PROJECT_ROOT / "docs" / "phase2-technical-report.html"
OUTPUT = PROJECT_ROOT / "app" / "static" / "docs" / "phase2-technical-report.pdf"
BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge", "google-chrome", "chromium", "chromium-browser",
)


def print_with_browser():
    """Headless Edge or Chrome, no Python packages needed."""
    browser = next((path for path in BROWSERS if Path(path).is_file() or shutil.which(path)), None)
    if browser is None:
        raise SystemExit("Install Playwright or Edge/Chrome to print the report.")
    with tempfile.TemporaryDirectory(prefix="findit-print-") as profile:
        subprocess.run([shutil.which(browser) or browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={OUTPUT}", SOURCE.as_uri()],
                       check=True, timeout=120, env=dict(os.environ))
    print(OUTPUT)

FOOTER = (
    '<div style="width:100%;font:9px Arial,sans-serif;color:#555;text-align:center">'
    '<span class="pageNumber"></span></div>'
)


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return print_with_browser()
    source, output = SOURCE, OUTPUT
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        page = browser.new_page()
        page.goto(source.as_uri(), wait_until="networkidle")
        page.emulate_media(media="print")
        page.evaluate("document.fonts.ready")
        missing = page.locator("img").evaluate_all(
            "imgs => imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src'))"
        )
        if missing:
            raise RuntimeError(f"Images did not load: {missing}")
        page.pdf(
            path=output,
            print_background=True,
            prefer_css_page_size=True,
            display_header_footer=True,
            header_template="<span></span>",
            footer_template=FOOTER,
            tagged=True,
        )
        browser.close()
    print(output)


if __name__ == "__main__":
    main()
