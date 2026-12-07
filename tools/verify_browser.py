"""Click through FindIt in Edge or Chrome on fake data and take screenshots."""
import argparse
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from threading import Thread

from PIL import Image
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server

from app import create_app
from app.storage import PROJECT_ROOT
from tools.demo_overhaul import populate


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


def capture(page, directory, name):
    if not directory:
        return
    page.evaluate("document.fonts.ready")
    page.evaluate("""Promise.all(Array.from(document.images, img => {
      img.loading = 'eager';
      return img.decode().catch(() => {});
    }))""")
    assert page.locator("main img").evaluate_all(
        "(images) => images.every(image => image.complete && image.naturalWidth > 0)"
    ), f"Broken photo on {name}"
    png = directory / f"{name}.png"
    page.screenshot(path=png, animations="disabled")
    with Image.open(png) as source:
        source.convert("RGB").save(directory / f"{name}.webp", quality=84, method=4)
    png.unlink()


def log_in(page, origin, email, password):
    page.goto(origin + "/sign-in")
    page.locator("#email").fill(email)
    page.locator("#password").fill(password)
    page.locator("main").get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()


def report(page, origin, kind, photo_path=None):
    page.goto(origin + f"/items/new?kind={kind}")
    expect(page.get_by_role("radio", name=f"{kind} an item")).to_be_checked()
    page.get_by_role("button", name="Continue").click()
    expect(page.locator("#title")).to_be_focused()
    page.locator("#title").fill(f"Fictional cyan Owala bottle ({kind.lower()})")
    page.locator("#category").select_option("Drinkware")
    page.locator("#item_type").select_option("Water Bottle")
    page.get_by_text("Add brand, color or identifying clues", exact=True).click()
    page.locator("#brand").fill("Owala")
    page.locator("#color").select_option("Blue")
    page.locator("#description").fill("Blue bottle with a silver star sticker on the body.")
    page.get_by_role("button", name="Continue").click()
    expect(page.get_by_role("heading", name="Where and when")).to_be_focused()
    page.locator("#location").select_option("Malcolm A. Love Library")
    page.get_by_role("button", name="Continue").click()
    if photo_path:
        page.locator("#photos").set_input_files([photo_path, photo_path])
        expect(page.locator(".photo-preview")).to_have_count(2)
        page.get_by_role("button", name="Remove photo 2", exact=False).click()
        expect(page.locator(".photo-preview")).to_have_count(1)
    page.get_by_role("button", name="Continue").click()
    expect(page.locator('[data-review="location"]')).to_have_text("Malcolm A. Love Library")
    if photo_path:
        expect(page.locator('[data-review="photos"]')).to_have_text("1")
    page.get_by_role("button", name="Back", exact=True).click()
    expect(page.get_by_role("heading", name="Photos and private details")).to_be_focused()
    if photo_path:
        expect(page.locator(".photo-preview")).to_have_count(1)
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Post report").click()
    expect(page.get_by_role("heading", name=f"Fictional cyan Owala bottle ({kind.lower()})")).to_be_visible()
    expect(page.locator(".report-success")).to_contain_text("posted")
    return int(page.url.rsplit("/", 1)[1])


def verify(origin, output, channel, password, seeds):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel)
        context = browser.new_context(viewport={"width":1440,"height":1000})
        errors = []
        public = context.new_page()
        public.on("pageerror", lambda error: errors.append(str(error)))
        public.goto(origin)
        expect(public.get_by_role("heading", name="Lost on campus? Start here.")).to_be_visible()
        public.keyboard.press("Tab")
        expect(public.get_by_role("link",name="Skip to content")).to_be_focused()
        public.keyboard.press("Enter")
        expect(public.locator("main")).to_be_focused()
        public.get_by_role("link",name="I lost something").click()
        expect(public.locator("main").get_by_role("heading",name="Sign in")).to_be_visible()

        public.goto(origin + "/register")
        public.locator("#name").fill("Fictional Browser Owner")
        public.locator("#email").fill("browser-owner@example.test")
        public.locator("#password").fill(password)
        public.locator("#confirm").fill(password)
        public.get_by_role("button",name="Create account").click()
        expect(public.get_by_role("heading",name="Overview",exact=True)).to_be_visible()

        finder_context = browser.new_context(viewport={"width":1440,"height":1000})
        finder = finder_context.new_page()
        finder.on("pageerror", lambda error: errors.append(str(error)))
        log_in(finder, origin, "finder@example.test", password)

        staff_context = browser.new_context(viewport={"width":1440,"height":1000})
        staff = staff_context.new_page()
        staff.on("pageerror", lambda error: errors.append(str(error)))
        log_in(staff, origin, "staff@example.test", password)

        member_context = browser.new_context(viewport={"width":1440,"height":1000})
        member = member_context.new_page()
        member.on("pageerror", lambda error: errors.append(str(error)))
        log_in(member, origin, "student@example.test", password)

        guest_context = browser.new_context(viewport={"width":1440,"height":1000},reduced_motion="reduce")
        guest = guest_context.new_page()
        guest.on("pageerror", lambda error: errors.append(str(error)))
        for width, height in ((1440,1000),(1024,960),(390,844)):
            for surface in (guest, public, staff, member):
                surface.set_viewport_size({"width":width,"height":height})
            routes = [
                (guest,"/","home"), (guest,"/items","browse"), (guest,"/locations","locations"),
                (guest,"/demo/comparisons","examples"),
                (guest,"/sign-in","sign-in"), (guest,"/register","registration"),
                (guest,"/product",None), (guest,"/resources",None), (guest,"/about",None),
                (guest,"/blog",None), (guest,"/claims/track",None),
                (guest,f"/items/{seeds['lost']}","item"),
                (guest,f"/reports/{seeds['lost']}/compare/{seeds['found']}","compare"),
                (member,"/account","account"), (member,"/account/reports",None),
                (member,"/account/matches",None),(member,"/account/claims",None),
                (member,"/account/saved",None),(member,"/account/notifications","notifications"),
                (member,"/account/settings",None), (public,"/items/new?kind=Found","report"),
                (staff,"/admin","staff"), (staff,"/admin/inventory","inventory"),
                (staff,"/admin/items",None), (staff,"/admin/claims","staff-claims"), (staff,"/admin/claims/2","staff-review"),
                (staff,"/admin/matches",None), (staff,"/admin/accounts",None),
                (staff,"/admin/inventory/3",None), (staff,"/admin/inventory/3/label",None),
            ]
            for surface, route, name in routes:
                response = surface.goto(origin+route)
                assert response.ok and response.url == origin+route, (width,route,response.status,response.url)
                assert surface.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (width,route)
                if name:
                    capture(surface, output, f"{name}-{width}")
                if output and name == "staff":
                    surface.locator(".operations-analytics").evaluate("(section) => section.scrollIntoView()")
                    capture(surface, output, f"staff-analytics-{width}")

        for width in (320, 768, 850, 900):
            for surface, routes in ((guest, ("/","/items","/locations")),
                                    (member, ("/account","/account/reports","/items/new")),
                                    (staff, ("/admin","/admin/inventory","/admin/claims"))):
                surface.set_viewport_size({"width":width,"height":800})
                for route in routes:
                    assert surface.goto(origin + route).ok
                    assert surface.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (width, route)
        guest.set_viewport_size({"width":390,"height":844})
        guest.goto(origin + "/items?category=Accessories")
        expect(guest.get_by_role("link", name="Accessories", exact=True)).to_be_in_viewport()
        staff.set_viewport_size({"width":390,"height":844})
        public.set_viewport_size({"width":390,"height":844})
        guest.goto(origin + "/demo/comparisons")
        expect(guest.locator(".example-card")).to_have_count(10)
        guest.get_by_role("link", name="Red vs. pink bottle").click()
        expect(guest.get_by_text("These reports aren’t suggested as a match.", exact=False)).to_be_visible()
        expect(guest.get_by_role("heading", name="Differences to check")).to_be_visible()
        member.goto(origin+"/items")
        member.get_by_label("Search reports", exact=True).fill("Malcolm A. Love Library")
        member.get_by_role("button", name="Search", exact=True).click()
        expect(member.get_by_role("combobox", name="Location", exact=True)).to_have_value("Malcolm A. Love Library")
        member.get_by_role("link", name="Electronics", exact=True).click()
        expect(member.get_by_role("link", name="Electronics", exact=True)).to_have_attribute("aria-current", "page")
        member.get_by_text("Filters", exact=True).click()
        member.get_by_role("button", name="Apply filters").focus()
        member.keyboard.press("Tab")
        expect(member.get_by_role("link", name="All items", exact=True)).to_be_focused()
        member.get_by_role("combobox", name="Status", exact=True).press("Escape")
        expect(member.get_by_text("Filters", exact=True)).to_be_focused()
        member.get_by_text("Filters", exact=True).click()
        member.get_by_role("combobox", name="Status", exact=True).select_option("Open")
        member.get_by_role("button", name="Apply filters").click()
        save = member.get_by_role("button", name="Save White wireless earbud case")
        save.click()
        expect(member.get_by_role("button", name="Remove from saved items White wireless earbud case")).to_have_attribute("aria-pressed", "true")
        staff.goto(origin+"/admin/claims")
        staff.get_by_label("Search claims").fill("#2")
        staff.get_by_role("button", name="Filter claims").click()
        expect(staff.get_by_role("link", name="Open claim #2")).to_be_visible()
        expect(staff.locator("tbody tr")).to_have_count(1)
        photo = PROJECT_ROOT / "app/static/images/bottle.webp"
        lost = report(public, origin, "Lost")
        found = report(finder, origin, "Found", photo)
        public.goto(origin+f"/items/{lost}")
        public.get_by_role("link",name="Compare reports").first.click()
        expect(public.get_by_role("heading",name="Shared clues")).to_be_visible()
        public.get_by_role("link",name="Claim the found item").click()
        expect(public.locator("#lost_item_id")).to_have_value(str(lost))
        public.locator("#explanation").fill("The base has a crescent engraving and a small scratch.")
        public.get_by_role("button",name="Submit claim").click()
        expect(public.locator("main .stage").first).to_have_text("Submitted")
        claim_url = public.url
        claim = int(claim_url.rsplit("/", 1)[1])

        staff.goto(origin+f"/admin/inventory/{found}")
        staff.locator("#storage").fill("Demo shelf D2")
        staff.get_by_role("button",name="Confirm receipt").click()
        expect(staff.get_by_text("Received",exact=True)).to_be_visible()
        staff.locator("#location").select_option("Conrad Prebys Aztec Student Union")
        staff.get_by_role("button",name="Save custody details").click()
        expect(staff.get_by_text("Transferred",exact=True)).to_be_visible()

        staff.goto(origin+f"/admin/claims/{claim}")
        staff.get_by_text("Request more information",exact=True).click()
        staff.locator("#question").fill("What does the engraving say?")
        staff.get_by_role("button",name="Send question").click()
        public.reload()
        expect(public.locator("main .stage").first).to_have_text("Information requested")
        public.locator("#message").fill("The engraving says East Ridge.")
        public.get_by_role("button",name="Send private reply").click()
        staff.reload()
        expect(staff.get_by_text("The engraving says East Ridge.",exact=True)).to_be_visible()
        staff.locator("#instructions").fill("Ask for the fictional reviewer at the demo desk.")
        staff.get_by_role("button",name="Approve and reserve").click()
        public.reload()
        expect(public.locator("main .stage").first).to_have_text("Awaiting collection")
        expect(public.get_by_role("heading",name="Collection instructions")).to_be_visible()
        capture(public,output,"awaiting-collection-390")
        finder.goto(origin+f"/items/{found}")
        expect(finder.get_by_role("heading",name="Awaiting collection")).to_be_visible()

        staff.get_by_role("checkbox").check()
        staff.get_by_role("button",name="Confirm collection").click()
        public.reload()
        expect(public.locator("main .stage").first).to_have_text("Collected")
        capture(public,output,"collected-390")
        public.goto(origin+f"/items/{lost}")
        expect(public.get_by_role("heading",name="Recovered",exact=True)).to_be_visible()
        public.goto(origin+"/account/notifications")
        expect(public.get_by_text("Claim update: Collected",exact=True)).to_be_visible()
        public.get_by_role("button",name="Mark all as read").click()
        assert not errors, errors
        browser.close()
    print("Browser suite passed: 30 routes at 1440, 1024 and 390 px; narrow and keyboard checks; comparison examples; guided reports, image preview, claims, private replies, custody transfers and confirmed collection.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", default="msedge")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    os.environ["FINDIT_DEMO"] = "1"
    with TemporaryDirectory(prefix="findit-2-browser-") as directory:
        password = secrets.token_urlsafe(16)
        store, seeds = populate(Path(directory) / "browser.sqlite3", password)
        app = create_app(store)
        app.config["TESTING"] = True
        server = make_server("127.0.0.1", 0, app, request_handler=QuietHandler)
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            verify(f"http://127.0.0.1:{server.server_port}",args.screenshots,args.channel,password,seeds)
        finally:
            server.shutdown()
            worker.join()
            server.server_close()


if __name__ == "__main__":
    main()
