"""End-to-end browser checks with Playwright and Chromium.

These drive a real browser against a throwaway SQLite database and a local Werkzeug
server, so they exercise the HTML, the JavaScript and the database together. Nothing
here touches a deployed site.

Run with:  python -m pytest tests/test_e2e_browser.py -q
The module skips itself when Playwright or its Chromium build is not installed, so the
ordinary test job does not need a browser. GitHub Actions runs it in its own job
(.github/workflows/browser.yml).
"""

from contextlib import closing
from datetime import date
from threading import Thread

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright is not installed")

from werkzeug.serving import WSGIRequestHandler, make_server  # noqa: E402

from app import create_app  # noqa: E402
from app.init_db import initialize_database  # noqa: E402
from app.storage import SQLiteStore, connect  # noqa: E402
from app.workspace import change_claim, create_account, save_item_checks  # noqa: E402

expect = sync_api.expect
PASSWORD = "BrowserDemo2026!"
TITLE = "Fictional teal notebook with QA sticker"
HANDED_OVER = "Paired or unlocked with their own device"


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
    store = SQLiteStore(path, upload_dir=tmp_path / "uploads")
    app = create_app(store)
    app.config.update(TESTING=True)
    server = make_server("127.0.0.1", 0, app, request_handler=QuietHandler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", store
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


@pytest.fixture()
def browse(browser):
    """A fresh browser context per person, with JavaScript errors collected and checked."""
    opened = []

    def new_page():
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        opened.append((context, errors))
        return page

    yield new_page
    for context, errors in opened:
        context.close()
        assert not errors, errors


def create_account_in_browser(page, origin, email="e2e-owner@example.test", name="Fictional E2E Owner"):
    page.goto(origin + "/register")
    page.locator("#name").fill(name)
    page.locator("#email").fill(email)
    page.locator("#password").fill(PASSWORD)
    page.locator("#confirm").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()


def sign_in(page, origin, email, then):
    page.goto(f"{origin}/sign-in?next={then}")
    page.locator("#email").fill(email)
    page.locator("#password").fill(PASSWORD)
    page.locator("main").get_by_role("button", name="Sign in").click()
    page.wait_for_url(f"**{then}")


def close_suggestions(page):
    dialog = page.locator("#match-suggestions")
    if dialog.count() and dialog.is_visible():
        page.get_by_role("button", name="Close match suggestions").click()
        expect(dialog).to_be_hidden()


def post_report(page, origin, title, *, kind="Lost", category="Other", item_type="Notebook",
                description="Teal notebook with a fictional QA sticker on the front cover.",
                location="Malcolm A. Love Library", brand=None, model=None, color=None):
    """Walk the four-step report wizard the way a student would."""
    page.goto(f"{origin}/items/new?kind={kind}")
    expect(page.get_by_role("radio", name=f"{kind} an item")).to_be_checked()
    page.get_by_role("button", name="Continue").click()
    page.locator("#title").fill(title)
    page.locator("#category").select_option(category)
    page.locator("#item_type").select_option(item_type)
    page.locator("#description").fill(description)
    if brand or model or color:
        page.locator("details.report-options > summary").click()
        if brand:
            page.locator("#brand").fill(brand)
        if model:
            page.locator("#model").fill(model)
        if color:
            page.locator("#color").select_option(color)
    page.get_by_role("button", name="Continue").click()
    page.locator("#location").select_option(location)
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Post report").click()
    page.wait_for_url("**/items/*")


def test_sign_up_creates_account_and_opens_an_empty_report_list(site, browse):
    origin, _ = site
    page = browse()
    create_account_in_browser(page, origin)
    expect(page.get_by_text("Fictional E2E Owner").first).to_be_visible()
    page.get_by_role("link", name="My reports", exact=True).click()
    expect(page.get_by_role("heading", name="My reports", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="No reports yet")).to_be_visible()


def test_report_creation_appears_in_my_reports_and_public_browse(site, browse):
    origin, _ = site
    page = browse()
    create_account_in_browser(page, origin)
    post_report(page, origin, TITLE)
    close_suggestions(page)
    expect(page.get_by_role("heading", name=TITLE)).to_be_visible()
    page.goto(origin + "/account/reports")
    expect(page.get_by_role("link", name=TITLE, exact=True)).to_be_visible()
    page.goto(origin + "/items?q=teal+notebook&kind=Lost&category=Other&location=Malcolm+A.+Love+Library")
    expect(page.get_by_role("link", name=TITLE, exact=True)).to_be_visible()
    page.goto(origin + "/items?q=teal+notebook&kind=Found")
    expect(page.get_by_role("heading", name="No items found")).to_be_visible()


def found_airpods(store, finder, *, title="White AirPods Pro case"):
    item = store.create_item(dict(kind="Found", title=title,
                                  description="White AirPods Pro in their case, found on a study table.",
                                  category="Electronics", item_type="Earbuds", brand="Apple", model="AirPods Pro",
                                  color="White", location="Malcolm A. Love Library",
                                  report_date=date.today().isoformat(), custody="Staff intake",
                                  private_details="Fictional clue: Padres sticker on the back."),
                             account_id=finder)
    assert save_item_checks(store, item["id"], [("What is on the outside of the case?", "A Padres sticker on the back")])
    return item["id"]


def test_lost_report_to_match_to_claim_to_approval_to_handover(site, browse):
    """The core story: report, see the match, claim it, staff approve, then hand it over."""
    origin, store = site
    staff = create_account(store, "Fictional Desk Staff", "desk@example.test", PASSWORD, staff=True)
    finder = create_account(store, "Fictional Finder", "finder@example.test", PASSWORD)
    found = found_airpods(store, finder)

    student = browse()
    create_account_in_browser(student, origin, "owner@example.test", "Fictional Owner")
    post_report(student, origin, "Lost white AirPods Pro", category="Electronics", item_type="Earbuds",
                description="White AirPods Pro case with a Padres sticker, left at a library study table.",
                brand="Apple", model="AirPods Pro", color="White")
    lost = int(student.url.split("?")[0].rstrip("/").split("/")[-1])
    # The post-report dialog suggests the found pair, and says a match is not proof.
    dialog = student.locator("#match-suggestions")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("heading", name="White AirPods Pro case")).to_be_visible()
    expect(dialog).to_contain_text("not proof")
    close_suggestions(student)
    expect(student.locator(".matches-section")).to_contain_text("White AirPods Pro case")

    student.goto(f"{origin}/items/{found}")
    expect(student.locator("body")).not_to_contain_text("Padres sticker on the back.")  # private clue stays private
    student.get_by_role("link", name="Claim this item").click()
    student.get_by_label("What is on the outside of the case?").fill("A Padres sticker")
    student.locator("details.more-proof > summary").click()
    student.locator("#lost_item_id").select_option(str(lost))
    student.get_by_role("button", name="Send claim").click()
    expect(student.get_by_role("heading", name="Staff are checking your answers")).to_be_visible()
    claim = int(student.url.split("?")[0].rstrip("/").split("/")[-1])

    desk = browse()
    sign_in(desk, origin, "desk@example.test", f"/admin/claims/{claim}")
    expect(desk.locator("body")).to_contain_text("A Padres sticker")      # staff see the blind answer
    desk.locator("label[for=pick-approve]").click()
    desk.locator("#instructions").fill("Pick it up at the Love Library circulation desk.")
    desk.get_by_role("button", name="Approve and send").click()
    desk.goto(f"{origin}/admin/claims/{claim}")
    expect(desk.get_by_role("heading", name="Ready for pickup")).to_be_visible()
    with closing(connect(store.path)) as db:  # approval reserves, it does not return the item
        assert db.execute("SELECT status FROM items WHERE id=?", (found,)).fetchone()[0] == "Open"
        assert db.execute("SELECT count(*) FROM recoveries").fetchone()[0] == 0

    desk.locator("#verification").select_option(HANDED_OVER)
    desk.locator("input[name=handover]").check()
    desk.get_by_role("button", name="Confirm handover").click()
    desk.goto(f"{origin}/admin/claims/{claim}")
    expect(desk.locator("body")).to_contain_text("Handed over")

    student.goto(f"{origin}/account/claims/{claim}")
    expect(student.get_by_role("heading", name="You have it back")).to_be_visible()
    with closing(connect(store.path)) as db:
        assert db.execute("SELECT stage FROM claims WHERE id=?", (claim,)).fetchone()[0] == "Collected"
        assert db.execute("SELECT status FROM items WHERE id=?", (found,)).fetchone()[0] == "Returned"
        assert db.execute("SELECT resolution FROM items WHERE id=?", (lost,)).fetchone()[0] == "Recovered"
        recovery = db.execute("SELECT claim_id, actor_id, method, verification FROM recoveries WHERE item_id=?",
                              (found,)).fetchone()
        assert tuple(recovery) == (claim, staff, "Handover", HANDED_OVER)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_competing_claims_stay_blocked_while_ownership_is_disputed(site, browse):
    origin, store = site
    create_account(store, "Fictional Desk Staff", "desk@example.test", PASSWORD, staff=True)
    finder = create_account(store, "Fictional Finder", "finder@example.test", PASSWORD)
    found = found_airpods(store, finder)
    claims = {}
    for name in ("alex", "blair"):
        member = create_account(store, f"Fictional {name.title()}", f"{name}@example.test", PASSWORD)
        claims[name] = store.submit_claim(found, dict(name=name, contact=f"{name}@example.test",
                                                      explanation="My fictional case has a Padres sticker."),
                                          account_id=member)["id"]

    desk = browse()
    sign_in(desk, origin, "desk@example.test", f"/admin/claims/{claims['alex']}")
    expect(desk.locator("body")).to_contain_text("Fictional Blair")   # the competing claim is shown to staff
    desk.locator("details.quiet-option > summary", has_text="More options").click()
    desk.locator("#dispute-reason").fill("Both describe the same sticker. Desk check needed.")
    desk.get_by_role("button", name="Mark disputed").click()
    desk.goto(f"{origin}/admin/claims/{claims['blair']}")
    expect(desk.get_by_role("button", name="Settle dispute")).to_be_visible()
    expect(desk.locator("label[for=pick-approve]")).to_have_count(0)  # no approval while disputed
    # Even a direct attempt is refused by the database trigger.
    assert not change_claim(store, claims["blair"], "approve", "Pick up at the desk.", None)

    blair = browse()
    sign_in(blair, origin, "blair@example.test", f"/account/claims/{claims['blair']}")
    expect(blair.locator("body")).not_to_contain_text("Fictional Alex")  # claimants never see each other

    desk.locator("#resolution").fill("Alex played a sound from Find My at the desk.")
    desk.get_by_role("button", name="Settle dispute").click()
    desk.goto(f"{origin}/admin/claims/{claims['alex']}")
    desk.locator("label[for=pick-approve]").click()
    desk.locator("#instructions").fill("Pick it up at the Love Library circulation desk.")
    desk.get_by_role("button", name="Approve and send").click()
    desk.goto(f"{origin}/admin/claims/{claims['alex']}")
    desk.locator("#verification").select_option(HANDED_OVER)
    desk.locator("input[name=handover]").check()
    desk.get_by_role("button", name="Confirm handover").click()
    desk.goto(f"{origin}/admin/claims/{claims['alex']}")
    with closing(connect(store.path)) as db:
        stages = dict(db.execute("SELECT id, stage FROM claims").fetchall())
        assert stages == {claims["alex"]: "Collected", claims["blair"]: "Rejected"}
        assert db.execute("SELECT count(*) FROM ownership_disputes WHERE resolved_at IS NULL").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM recoveries WHERE item_id=?", (found,)).fetchone()[0] == 1
