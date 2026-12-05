"""Print the editable technical report and verify all authored pages fit."""

from playwright.sync_api import sync_playwright

from app.storage import PROJECT_ROOT


def main():
    source = PROJECT_ROOT / "docs" / "phase2-technical-report.html"
    output = PROJECT_ROOT / "app" / "static" / "docs" / "phase2-technical-report.pdf"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        page = browser.new_page()
        page.goto(source.as_uri(), wait_until="networkidle")
        page.emulate_media(media="print")
        page.evaluate("document.fonts.ready")
        overflow = page.locator("article.page").evaluate_all("""
            pages => pages.flatMap((page, index) => {
                const footer = page.querySelector('footer').getBoundingClientRect();
                const end = page.querySelector('footer').previousElementSibling.getBoundingClientRect();
                return end.bottom > footer.top - 10 ? [index + 1] : [];
            })
        """)
        if overflow:
            raise RuntimeError(f"Content meets the footer on authored pages {overflow}")
        page.pdf(path=output, print_background=True, prefer_css_page_size=True, tagged=True)
        browser.close()
    print(output)


if __name__ == "__main__":
    main()
