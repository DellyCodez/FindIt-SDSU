"""End-to-end integration coverage for the member and staff recovery product."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from io import BytesIO

from PIL import Image
import pytest

from app import create_app
from app.campus import campus_date
from app.claim_tracking import new_receipt
from app.demo_catalog import COMPARISON_CASES
from app.init_db import execute_migration, initialize_database
from app.matching import possible_matches
from app.storage import PROJECT_ROOT, SQLiteStore, connect
from tests.support import signed_in
from app.workspace import change_claim
from tools.demo_overhaul import populate


def form_token(client):
    client.get("/")
    with client.session_transaction() as state:
        return state["csrf_token"]


def post(client, url, **data):
    return client.post(url, data=dict(data, csrf_token=form_token(client)))


def sample(kind="Found", **updates):
    return dict(title="Fictional blue Owala bottle", description="Blue bottle with a yellow crescent sticker.",
                kind=kind, category="Drinkware", item_type="Water Bottle", brand="Owala",
                color="Blue", report_date=campus_date().isoformat(), location="Malcolm A. Love Library") | updates


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.delenv("FINDIT_PUBLIC", raising=False)
    monkeypatch.delenv("PRESENTER_PASSWORD_HASH", raising=False)
    store = SQLiteStore(initialize_database(tmp_path / "product.sqlite3", seed_demo=False))
    app = create_app(store)
    app.config.update(TESTING=True)
    return app, store


def user(app, store, name, *, staff=False):
    return signed_in(app.test_client(), store, email=f"{name}@example.test", staff=staff)


def own_id(client):
    with client.session_transaction() as state:
        return state["account_id"]


def claim_id_at(response):
    assert response.status_code == 303, response.data
    return int(response.location.rsplit("/", 1)[1])


def test_demo_catalog_has_public_photos_and_campus_discovery(tmp_path, monkeypatch):
    monkeypatch.setenv("FINDIT_DEMO", "1")
    monkeypatch.delenv("FINDIT_PUBLIC", raising=False)
    store, seeds = populate(tmp_path / "polish.sqlite3", "fictional local preview password")
    client = create_app(store).test_client()
    reports = store.list_items({})
    assert len(reports) >= 40
    assert all(item["photo_id"] for item in reports)
    assert client.get(f"/photos/{reports[0]['photo_id']}").mimetype == "image/webp"
    assert client.get(f"/items/{seeds['lost']}").status_code == 200
    library = client.get("/items?q=Love+Library")
    assert b"Love Library Circulation Desk" in library.data
    assert b"White wireless earbud case" in library.data
    assert b"Maroon baseball cap" not in library.data
    examples = client.get("/demo/comparisons")
    assert examples.status_code == 200
    by_title = {item["title"]: item for item in reports}
    for name, signal, _, lost_title, found_title in COMPARISON_CASES:
        lost, found = by_title[lost_title], by_title[found_title]
        route = f"/reports/{lost['id']}/compare/{found['id']}"
        assert route.encode() in examples.data, name
        match_ids = {match["item"]["id"] for match in possible_matches(store, lost, limit=20)}
        assert (found["id"] in match_ids) == (signal != "Conflicting clues"), name
        assert client.get(route).status_code == 200
    monkeypatch.delenv("FINDIT_DEMO")
    assert create_app(store).test_client().get("/demo/comparisons").status_code == 404


def test_directory_keeps_essential_offices_without_removing_report_locations(setup):
    app, store = setup
    directory = app.test_client().get("/locations").data
    for key in ("union", "police", "card", "library"):
        assert f'id="{key}"'.encode() in directory
    for key in ("arc", "shops", "arena", "housing"):
        assert f'id="{key}"'.encode() not in directory
    assert "Aztec Recreation Center" in store.list_locations()
    found = store.create_item(sample(location="Aztec Recreation Center", custody="Turned in",
                                     custody_office="Aztec Recreation Center"))
    client = app.test_client()
    assert b'href="https://arc.sdsu.edu/"' in client.get(f"/items/{found['id']}").data
    assert b'href="https://arc.sdsu.edu/"' in client.get("/items?location=Aztec+Recreation+Center").data


def test_staff_claim_search_combines_id_title_and_stage_filters(setup):
    app, store = setup
    member, staff = user(app, store, "owner"), user(app, store, "reviewer", staff=True)
    found = store.create_item(sample(title="Fictional silver calculator", category="Electronics", item_type="Other"))
    claim = store.submit_claim(found["id"], dict(name="Owner", contact="owner@example.test", explanation="A mark on the back."),
                               account_id=own_id(member))
    url = f"/admin/claims/{claim['id']}".encode()
    assert url in staff.get("/admin/claims?q=calculator&status=Needs+review").data
    assert url in staff.get(f"/admin/claims?q=%23{claim['id']}").data
    assert url not in staff.get(f"/admin/claims?q={claim['id']}&status=Collected").data
    assert member.get("/admin/claims?q=calculator").status_code == 403


def test_registration_logout_roles_and_legacy_isolation(setup):
    app, store = setup
    legacy = store.create_item(sample(contact_email="legacy@example.test"))
    guest = store.submit_claim(legacy["id"], dict(name="Guest student", contact="legacy@example.test",
                 explanation="There is a yellow crescent sticker on the base."))
    client = app.test_client()
    assert client.get("/items").status_code == 200
    assert client.get("/items/new").status_code == 302
    assert client.get("/account").status_code == 302
    assert client.get("/admin").status_code == 302
    assert post(client, "/register", name="Test Student", email="legacy@example.test",
                password="private fictional login password", confirm="wrong").status_code == 400
    response = post(client, "/register", name="Test Student", email="legacy@example.test",
                    password="private fictional login password", confirm="private fictional login password",
                    role="staff", next="//evil.invalid")
    assert response.status_code == 303 and response.location == "/account"
    with store.connection() as db:
        record = db.execute("SELECT role,password_hash FROM accounts").fetchone()
        assert record["role"] == "member" and record["password_hash"].startswith("scrypt:")
    assert client.get("/admin").status_code == 403
    assert client.get(f"/account/reports/{legacy['id']}/edit").status_code == 404
    assert client.get(f"/account/claims/{guest['id']}").status_code == 404
    assert post(client, "/account/settings", name="Updated Name").status_code == 303
    assert b"Updated Name" in client.get("/account").data
    assert post(client, "/sign-out").status_code == 303
    assert client.get("/account").status_code == 302
    assert post(client, "/sign-in", email="legacy@example.test", password="wrong").status_code == 400
    assert post(client, "/sign-in", email="LEGACY@example.test", password="private fictional login password").status_code == 303


def test_public_search_report_edits_privacy_and_saved_alerts(setup):
    app, store = setup
    owner, finder, watcher = [user(app, store, name) for name in ("owner", "finder", "watcher")]
    assert post(watcher, "/account/searches", q="blue Owala bottle near the library", kind="Found").status_code == 303
    lost = post(owner, "/items/new", **sample("Lost", title="Lost blue Owala bottle",
                private_details="private inscription belongs to owner", observed_time="14:25", approximate="yes"))
    assert lost.status_code == 302
    lost_id = int(lost.location.rsplit("/", 1)[1])

    buffer = BytesIO()
    Image.new("RGB", (60, 70), "blue").save(buffer, format="PNG")
    buffer.seek(0)
    found = post(finder, "/items/new", **sample(custody="Turned in", custody_office="Love Library Circulation Desk",
                 photos=[(buffer, "bottle.png")]))
    assert found.status_code == 302
    found_id = int(found.location.rsplit("/", 1)[1])
    photo = store.list_photos(found_id)[0]["id"]
    assert finder.get(f"/photos/{photo}").mimetype == "image/webp"
    assert b"private inscription" not in finder.get(lost.location).data
    assert b"Compare reports" in owner.get("/account/matches").data
    compared = owner.get(f"/reports/{lost_id}/compare/{found_id}")
    assert compared.status_code == 200 and b"Same building" in compared.data
    assert b"private inscription" not in compared.data
    assert b"saved search" in watcher.get("/account/notifications").data
    assert b"possible match" in owner.get("/account/notifications").data
    assert post(watcher, f"/items/{found_id}/save").status_code == 303
    assert b"Fictional blue Owala bottle" in watcher.get("/account/saved").data
    assert post(watcher, "/account/notifications/read", all="yes").status_code == 303
    assert b"Unread" not in watcher.get("/account/notifications").data

    assert finder.get(f"/account/reports/{lost_id}/edit").status_code == 404
    assert post(finder, f"/account/reports/{lost_id}/close", action="recover").status_code == 404
    assert post(finder, f"/account/reports/{found_id}/edit", **sample(
        title="Found Owala bottle with crescent sticker", remove_photos="yes")).status_code == 302
    assert finder.get(f"/photos/{photo}").status_code == 404
    assert b"Found Owala bottle" in watcher.get("/items?q=blue+owala+near+the+library&color=Blue").data
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM notifications WHERE kind='Match' AND account_id=?",
                          (own_id(owner),)).fetchone()[0] == 1
    assert post(owner, f"/account/reports/{lost_id}/close", action="recover").status_code == 303
    assert store.get_item(lost_id)["recovery_status"] == "Recovered"
    assert post(owner, f"/account/reports/{lost_id}/close", action="recover").status_code == 303
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM recoveries WHERE item_id=?", (lost_id,)).fetchone()[0] == 1


def test_pickup_workflow_inventory_transfer_and_private_instructions(setup):
    app, store = setup
    finder, claimant, staff, other = [user(app, store, name, staff=name=="staff") for name in
                                     ("finder", "claimant", "staff", "other")]
    found = store.create_item(sample(), account_id=own_id(finder))
    lost = store.create_item(sample("Lost"), account_id=own_id(claimant))
    inv = f"/admin/inventory/{found['id']}"
    assert post(finder, inv, action="save", location="Malcolm A. Love Library", storage="A1", condition="Good").status_code == 403
    assert post(staff, inv, action="save", location="Malcolm A. Love Library", storage="Shelf A1", condition="Good").status_code == 303
    assert post(staff, inv, action="save", location="Conrad Prebys Aztec Student Union", storage="Bin B4", condition="Good").status_code == 303
    assert b"Transferred" in staff.get(inv).data
    assert staff.get(inv + "/qr").data.startswith(b"\x89PNG")
    assert claimant.get(inv + "/qr").status_code == 403
    assert b"Bin B4" not in claimant.get(f"/items/{found['id']}").data
    explanation = "It has a small crescent scratch under the lid."
    claim_id = claim_id_at(post(claimant, f"/items/{found['id']}/claim",
                                explanation=explanation, lost_item_id=lost["id"]))
    competing = claim_id_at(post(other, f"/items/{found['id']}/claim", explanation="A different mark is under the lid."))
    own = f"/account/claims/{claim_id}"
    review = f"/admin/claims/{claim_id}"
    assert other.get(own).status_code == 404
    assert post(other, own, action="withdraw").status_code == 404
    assert b"crescent scratch" not in other.get(f"/items/{found['id']}").data
    assert b"crescent scratch" in staff.get(review).data
    assert post(staff, review, action="review").status_code == 303
    assert post(staff, review, action="request", message="What is the lid material?").status_code == 303
    assert b"What is the lid material?" in claimant.get(own).data
    assert post(claimant, own, action="reply", message="The lid is matte black plastic.").status_code == 303
    assert b"matte black plastic" in staff.get(review).data
    assert post(staff, review, action="approve", message="Meet the reviewer at the demo desk.").status_code == 303
    assert store.get_item(found["id"])["status"] == "Open"
    assert store.get_item(found["id"])["recovery_status"] == "Awaiting collection"
    assert store.get_item(lost["id"])["recovery_status"] == "Recovery in progress"
    assert b"Meet the reviewer" in claimant.get(own).data
    assert b"Meet the reviewer" not in other.get(f"/items/{found['id']}").data
    assert not change_claim(store, competing, "approve", "Wrong reservation")
    assert post(staff, review, action="collect").status_code == 303
    assert store.get_item(found["id"])["status"] == "Open"
    assert post(staff, review, action="collect", handover="yes", verification="Described hidden details correctly").status_code == 303
    assert store.get_item(found["id"])["status"] == "Returned"
    assert store.get_item(lost["id"])["recovery_status"] == "Recovered"
    assert b"Collected" in claimant.get(own).data
    assert b"Rejected" in other.get(f"/account/claims/{competing}").data
    assert not change_claim(store, claim_id, "collect", "Described hidden details correctly")
    assert post(staff, inv, action="archive").status_code == 303
    assert b"Archived" in staff.get(inv).data
    assert b"100.0%" in staff.get("/admin").data


def test_concurrent_review_and_collection_are_exclusive(setup):
    _, store = setup
    found = store.create_item(sample())
    ids = [store.submit_claim(found["id"], dict(name=f"Claimant {index}",contact=f"c{index}@example.test",
           explanation="Private test evidence over fifteen characters."))["id"] for index in (1,2)]
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda value: change_claim(store,value,"approve","Arrange pickup."), ids))
    assert results.count(True) == 1
    winner = ids[results.index(True)]
    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(lambda _: change_claim(store, winner, "collect", "Described hidden details correctly"), range(2)))
    assert outcomes.count(True) == 1
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM recoveries").fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_natural_search_synonyms_dates_and_pagination(setup):
    app, store = setup
    yesterday = (campus_date() - timedelta(days=1)).isoformat()
    for _ in range(14):
        store.create_item(dict(kind="Found", title="Black Apple earbuds",description="Black Apple earbuds in a small case.",
            category="Electronics",item_type="Earbuds",brand="Apple",color="Black",location="Malcolm A. Love Library",report_date=yesterday))
    client = app.test_client()
    query = "/items?q=Black+AirPods+near+the+library+yesterday"
    first, second = client.get(query), client.get(query + "&page=2")
    assert b"14 results" in first.data and b"Next" in first.data
    assert b"Previous" in second.data and b"Black Apple earbuds" in second.data
    assert b"No items found" in client.get(query + "&color=Blue").data
    assert client.get("/items?q=%22%27%20OR%20%2A").status_code == 200


def test_v9_return_and_old_code_are_preserved_without_new_handover(tmp_path):
    path = tmp_path / "v9.sqlite3"
    code, digest = new_receipt()
    with closing(connect(path)) as db:
        db.executescript((PROJECT_ROOT / "database/schema.sql").read_text(encoding="utf-8"))
        execute_migration(db, PROJECT_ROOT / "database/migrations/009_phase_two.sql")
        db.executescript("""
        PRAGMA user_version=9;
        INSERT INTO users(name,email) VALUES ('Fictional old user','old@example.test');
        INSERT INTO categories(name) VALUES ('Bags');
        INSERT INTO locations(name) VALUES ('Library');
        INSERT INTO items(reporter_id,category_id,location_id,title,description,kind,report_date)
          VALUES (1,1,1,'Historical bag','Canvas bag with a white zipper.','Found','2025-01-01');
        INSERT INTO claims(item_id,claimant_id,explanation) VALUES(1,1,'Historical evidence about the bag.');
        UPDATE claims SET status='Approved' WHERE id=1;
        """)
        db.execute("INSERT INTO claim_receipts VALUES (1,?)",(digest,))
    initialize_database(path)
    store = SQLiteStore(path)
    assert store.get_claim_receipt(digest)["stage"] == "Legacy returned"
    assert store.get_item(1)["status"] == "Returned"
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM recoveries").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == 0
    assert len(list(tmp_path.glob("*.before-v9-*.sqlite3"))) == 1
    client = create_app(store).test_client()
    assert post(client, "/claims/track", code=code).status_code == 303
    assert b"A separate handover was not recorded" in client.get("/claims/track").data


def test_sensitive_reports_and_withdrawal(setup):
    app, store = setup
    owner, claimant = [user(app, store, value) for value in ("owner", "claimant")]
    invalid = post(owner, "/items/new", **sample(title="Found driver’s license"))
    assert b"Use Campus locations" in invalid.data
    assert not store.list_items()
    found = store.create_item(sample())
    ident = claim_id_at(post(claimant, f"/items/{found['id']}/claim",explanation="This is my fictional orange mark."))
    assert post(claimant, f"/account/claims/{ident}", action="withdraw").status_code == 303
    assert b"Withdrawn" in claimant.get(f"/account/claims/{ident}").data
    assert not change_claim(store, ident, "approve", "Pickup here.")
    assert b"Property &amp; Evidence" in claimant.get("/locations").data


def test_airpods_and_earbuds_share_known_public_brand(setup):
    _, store = setup
    from app.matching import possible_matches
    earbud_data = sample(category="Electronics",item_type="Earbuds",color="Black",brand=None)
    lost = store.create_item(earbud_data | dict(kind="Lost",title="Black AirPods Pro",
                             description="Dark case and short stems."))
    found = store.create_item(earbud_data | dict(title="Apple earbuds",
                              description="Black wireless earbuds with a charging case."))
    generic = store.create_item(earbud_data | dict(title="JBL earbuds",brand="JBL",
                                description="Wireless earbuds with a compact charging case."))
    matches = {match["item"]["id"]: match["reasons"] for match in possible_matches(store,lost)}
    assert "Matching brand: Apple" in matches[found["id"]]
    assert generic["id"] not in matches
