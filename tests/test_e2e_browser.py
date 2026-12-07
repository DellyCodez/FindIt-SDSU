"""End-to-end browser checks for account creation and item lists.

These drive a real Chromium window through Playwright against a throwaway SQLite
database and a local Werkzeug server, so they exercise the HTML, the wizard
JavaScript and the database together rather than a test client.

Run with:  python -m pytest tests/test_e2e_browser.py -q
The module skips itself when Playwright or its Chromium build is not installed,
so the ordinary unit-test job does not need a browser.
"""

from threading import Thread

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright is not installed")

from werkzeug.serving import WSGIRequestHandler, make_server  # noqa: E402

from app import create_app  # noqa: E402
from app.init_db import initialize_database  # noqa: E402
from app.storage import SQLiteStore  # noqa: E402

PASSWORD = "BrowserDemo2026!"
TITLE = "Fictional teal notebook with QA sticker"


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except Exception as error:  # browser binary not downloaded on this machine
            pytest.skip(f"Chromium is not available for Playwright: {error}")
        yield instance
        instance.close()


@pytest.fixture()
def site(tmp_path):
    path = initialize_database(tmp_path / "e2e.sqlite3", seed_demo=False)
    app = create_app(SQLiteStore(path))
    app.config.update(TESTING=True)
    server = make_server("127.0.0.1", 0, app, request_handler=QuietHandler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


@pytest.fixture()
def page(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    page.set_default_timeout(8000)
    yield page
    context.close()


def create_account(page, origin, email="e2e-owner@example.test"):
    page.goto(origin + "/register")
    page.locator("#name").fill("Fictional E2E Owner")
    page.locator("#email").fill(email)
    page.locator("#password").fill(PASSWORD)
    page.locator("#confirm").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    sync_api.expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()


def post_report(page, origin, title):
    """Walk the four-step report wizard the way a student would."""
    page.goto(origin + "/items/new?kind=Lost")
    sync_api.expect(page.get_by_role("radio", name="Lost an item")).to_be_checked()
    page.get_by_role("button", name="Continue").click()
    page.locator("#title").fill(title)
    page.locator("#category").select_option("Other")
    page.locator("#item_type").select_option("Notebook")
    page.locator("#description").fill("Teal notebook with a fictional QA sticker on the front cover.")
    page.get_by_role("button", name="Continue").click()
    page.locator("#location").select_option("Malcolm A. Love Library")
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Post report").click()
    sync_api.expect(page.get_by_role("heading", name=title)).to_be_visible()


def test_sign_up_creates_account_and_opens_an_empty_report_list(site, page):
    create_account(page, site)
    sync_api.expect(page.get_by_text("Fictional E2E Owner").first).to_be_visible()

    page.get_by_role("link", name="My reports", exact=True).click()
    sync_api.expect(page.get_by_role("heading", name="My reports", exact=True)).to_be_visible()
    sync_api.expect(page.get_by_role("heading", name="No reports yet")).to_be_visible()


def test_report_creation_appears_in_my_reports_and_public_browse(site, page):
    create_account(page, site)
    post_report(page, site, TITLE)

    page.goto(site + "/account/reports")
    sync_api.expect(page.get_by_role("link", name=TITLE, exact=True)).to_be_visible()

    page.goto(site + "/items?q=teal+notebook&kind=Lost&category=Other&location=Malcolm+A.+Love+Library")
    sync_api.expect(page.get_by_role("link", name=TITLE, exact=True)).to_be_visible()

    page.goto(site + "/items?q=teal+notebook&kind=Found")
    sync_api.expect(page.get_by_role("heading", name="No items found")).to_be_visible()
