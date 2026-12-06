"""Print the technical report HTML to the PDF that the site links to.

Needs Playwright (pip install playwright) and Microsoft Edge or Chrome.
The report is one flowing document, so the browser handles page breaks.
"""

from playwright.sync_api import sync_playwright

from app.storage import PROJECT_ROOT

FOOTER = (
    '<div style="width:100%;font:9px Arial,sans-serif;color:#555;text-align:center">'
    '<span class="pageNumber"></span></div>'
)


def main():
    source = PROJECT_ROOT / "docs" / "phase2-technical-report.html"
    output = PROJECT_ROOT / "app" / "static" / "docs" / "phase2-technical-report.pdf"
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
