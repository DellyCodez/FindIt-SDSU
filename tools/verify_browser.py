"""Exercise the release in a real browser against a disposable local database."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from PIL import Image
from playwright.sync_api import expect, sync_playwright
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from app import create_app
from app.init_db import initialize_database
from app.storage import PROJECT_ROOT, SQLiteStore


def report(page, origin, kind, picture):
    title = f"Fictional Sierra bottle ({kind.lower()})"
    page.goto(f"{origin}/items/new?kind={kind}")
    expect(page.get_by_role("radio", name=f"{kind} an item")).to_be_checked()
    page.locator("#title").fill(title)
    page.locator("#category").select_option("Drinkware")
    page.locator("#item_type").select_option("Water Bottle")
    page.locator("#brand").fill("Sierra")
    page.locator("#color").select_option("Red")
    page.locator("#description").fill("Red trail bottle with a turquoise crescent sticker.")
    page.locator("#distinguishing_features").fill("Turquoise crescent sticker")
    page.locator("#contact_email").fill("reporter@example.test")
    page.locator("#location").select_option("Library")
    if picture:
        page.locator("#photos").set_input_files([picture, picture])
        expect(page.locator(".photo-preview")).to_have_count(2)
        page.get_by_role("button", name="Remove photo 2", exact=False).click()
        expect(page.locator(".photo-preview")).to_have_count(1)
    page.get_by_role("button", name="Post report").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()
    assert "reporter@example.test" not in page.content()
    return page.url


def capture(page, output, name, *, full=False):
    if not output:
        return
    page.evaluate("document.fonts.ready")
    for image in page.locator("img").all():
        image.evaluate("(element) => { element.loading = 'eager'; }")
    page.evaluate("Promise.all(Array.from(document.images, image => image.decode().catch(() => {})))")
    raw = output / f"{name}.png"
    page.screenshot(path=raw, full_page=full, animations="disabled")
    with Image.open(raw) as picture:
        picture.convert("RGB").save(output / f"{name}.webp", quality=85, method=6)
    raw.unlink()


def verify(origin, output, channel):
    image_path = PROJECT_ROOT / "app/static/images/bottle.webp"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel)
        desktop = browser.new_context(viewport={"width": 1440, "height": 960})
        page = desktop.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.goto(origin)
        expect(page.get_by_role("heading", name="Campus lost & found.")).to_be_visible()
        capture(page, output, "home")
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("main")).to_be_focused()
        page.goto(origin + "/items")
        capture(page, output, "browse")

        lost = report(page, origin, "Lost", None)
        found = report(page, origin, "Found", image_path)
        expect(page.locator(".gallery-main-image")).to_be_visible()
        page.goto(lost)
        expect(page.get_by_role("heading", name="Possible matches")).to_be_visible()
        expect(page.locator(".match-reasons")).to_contain_text("Matching brand: Sierra")
        capture(page, output, "comparison", full=True)

        page.goto(origin + "/items")
        page.locator("#browse-q").fill("sierra bottle")
        page.locator('select[name="kind"]').select_option("Found")
        page.locator('select[name="status"]').select_option("Open")
        page.get_by_role("button", name="Apply filters").click()
        expect(page.locator(".item-card")).to_have_count(1)
        expect(page.get_by_role("heading", name="Fictional Sierra bottle (found)")).to_be_visible()

        page.goto(found)
        page.get_by_role("link", name="Claim this item").click()
        page.locator("#name").fill("Demo Student")
        page.locator("#contact").fill("claimant@example.test")
        page.locator("#explanation").fill("There is a tiny star beneath the lid.")
        page.get_by_role("button", name="Submit claim").click()
        expect(page.get_by_role("heading", name="Claim received")).to_be_visible()
        code = page.locator("#receipt-code").input_value()
        assert len(code) == 43 and code not in page.url

        second = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        second.goto(origin + "/claims/track")
        second.locator("#code").fill(code)
        second.get_by_role("button", name="Check status").click()
        expect(second.locator(".tracking-result")).to_contain_text("Pending")
        assert "claimant@example.test" not in second.content()
        capture(second, output, "tracking-mobile")

        page.goto(origin + "/admin")
        expect(page.get_by_role("heading", name="Admin sign in")).to_be_visible()
        page.locator("#password").fill("local fictional presentation password")
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("heading", name="Administration")).to_be_visible()
        page.get_by_role("link", name="Claims", exact=True).click()
        page.get_by_role("button", name="Approve & mark returned").click()
        expect(page.locator(".claim-card")).to_contain_text("Approved")
        second.reload()
        expect(second.locator(".tracking-result")).to_contain_text("Approved")
        page.get_by_role("link", name="Analytics", exact=True).click()
        expect(page.locator(".metrics")).to_contain_text("Returned reports")
        expect(page.locator(".activity")).to_contain_text("Approved")
        capture(page, output, "analytics")

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, reduced_motion="reduce")
        phone = mobile.new_page()
        phone.goto(origin)
        capture(phone, output, "home-mobile")
        phone.goto(origin + "/items/new?kind=Found")
        capture(phone, output, "report-mobile")
        for width in (320, 390, 768, 1280):
            phone.set_viewport_size({"width": width, "height": 840})
            for route in ("/", "/items", "/items/new", "/about", "/product", "/blog", "/resources", "/claims/track"):
                assert phone.goto(origin + route).ok, (width, route)
                assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (width, route)
        assert not errors, errors
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", default="msedge", help="Playwright Chromium channel")
    parser.add_argument("--screenshots", type=Path, help="Write sanitized WebP screenshots to this directory")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="findit-browser-") as directory:
        path = initialize_database(Path(directory) / "browser.sqlite3")
        app = create_app(SQLiteStore(path))
        app.config.update(PRESENTER_AUTH_ENABLED=True, TESTING=True,
                          PRESENTER_PASSWORD_HASH=generate_password_hash("local fictional presentation password"))
        server = make_server("127.0.0.1", 0, app)
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            verify(f"http://127.0.0.1:{server.server_port}", args.screenshots, args.channel)
        finally:
            server.shutdown()
            worker.join()
            server.server_close()
    print("Browser journey passed. Checked keyboard focus, reports, photo previews, match evidence, filters, claim, cross-browser tracking, approval, analytics, and 320–1280 px layouts.")


if __name__ == "__main__":
    main()
