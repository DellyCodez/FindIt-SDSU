"""Ownership review: identical items, competing claims, evidence privacy, disputes, receipt and handover."""
from io import BytesIO
import sqlite3

from PIL import Image
import pytest

from app.matching import possible_matches
from tests.test_feedback import PODS, answer_fields
from tests.test_overhaul import claim_id_at, own_id, post, sample, setup, user  # noqa: F401
from app.workspace import (CHECK_QUESTIONS, assess_claim, change_claim, custody_timeline, notifications,
                           record_inventory, save_item_checks)

OUTSIDE, DAMAGE = CHECK_QUESTIONS[1], CHECK_QUESTIONS[3]
SECRET = "Fictional private clue: tiny star scratched under the lid"


def photo_upload(name="earlier.jpg"):
    data = BytesIO()
    Image.new("RGB", (40, 30), (200, 30, 30)).save(data, "JPEG")
    data.seek(0)
    return data, name


def shelve(store, item_id, staff_id, storage):
    assert record_inventory(store, item_id, staff_id, "save",
                            dict(location="Malcolm A. Love Library", storage=storage, condition="Good", notes=""))


@pytest.fixture
def pods(setup):
    """Two students lose white AirPods Pro; two physically separate pairs are handed in."""
    app, store = setup
    a, b, staff = (user(app, store, name, staff=name == "staff") for name in ("alex", "blair", "staff"))
    lost_a = store.create_item(sample("Lost", **PODS), account_id=own_id(a))
    lost_b = store.create_item(sample("Lost", **PODS), account_id=own_id(b))
    pair_1 = store.create_item(sample(**PODS, custody="Staff intake", private_details=SECRET), account_id=own_id(staff))
    pair_2 = store.create_item(sample(**PODS, custody="Staff intake"), account_id=own_id(staff))
    for item, storage in ((pair_1, "A5"), (pair_2, "A6")):
        shelve(store, item["id"], own_id(staff), storage)
    assert save_item_checks(store, pair_1["id"], [(OUTSIDE, "Padres sticker on the back"), (DAMAGE, "Loose lid hinge")])
    assert save_item_checks(store, pair_2["id"], [(OUTSIDE, "Plain white, nothing on it"), (DAMAGE, "Left tip is torn")])
    return app, store, dict(a=a, b=b, staff=staff, lost_a=lost_a, lost_b=lost_b, pair_1=pair_1, pair_2=pair_2)


def claim(client, item_id, *answers, **extra):
    return claim_id_at(post(client, f"/items/{item_id}/claim", **answer_fields(client, item_id, *answers), **extra))


def stage(store, claim_id):
    with store.connection() as db:
        return db.execute("SELECT stage FROM claims WHERE id=?", (claim_id,)).fetchone()[0]


def test_identical_reports_stay_separate_records_with_their_own_inventory_reference(setup):
    app, store = setup
    finder, staff = user(app, store, "finder"), user(app, store, "staff", staff=True)
    form = dict(kind="Found", title=PODS["title"], description=PODS["description"], category="Electronics",
                item_type="Earbuds", brand="Apple", model="AirPods Pro", color="White", location="Malcolm A. Love Library",
                report_date=sample()["report_date"], custody="With finder")
    first = post(finder, "/items/new", **form)
    assert first.status_code == 302
    again = post(finder, "/items/new", **form)
    assert again.status_code == 409 and b"separate physical item" in again.data
    second = post(finder, "/items/new", separate_item="yes", **form)
    assert second.status_code == 302
    ids = [int(response.location.rsplit("/", 1)[1]) for response in (first, second)]
    assert ids[0] != ids[1]
    for item_id, storage in zip(ids, ("A1", "A2")):
        shelve(store, item_id, own_id(staff), storage)
    pages = [staff.get(f"/admin/inventory/{item_id}").data for item_id in ids]
    assert b"INV-%06d" % ids[0] in pages[0] and b"INV-%06d" % ids[1] in pages[1]
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM inventory WHERE item_id IN (?,?)", ids).fetchone()[0] == 2


def test_multiple_matches_coexist_and_owners_hear_it_is_ambiguous(pods):
    app, store, s = pods
    for found in (s["pair_1"], s["pair_2"]):
        ids = {match["item"]["id"] for match in possible_matches(store, store.get_item(found["id"]))}
        assert ids == {s["lost_a"]["id"], s["lost_b"]["id"]}
    for lost in (s["lost_a"], s["lost_b"]):
        ids = {match["item"]["id"] for match in possible_matches(store, store.get_item(lost["id"]))}
        assert ids == {s["pair_1"]["id"], s["pair_2"]["id"]}
    messages = [row["message"] for row in notifications(store, own_id(s["a"]))]
    assert any("and with other people's" in message for message in messages)
    assert not any("blair" in message.lower() for message in messages)
    staff_page = s["staff"].get("/admin/matches").data
    assert b"Ambiguous: this found item fits 2 lost reports" in staff_page


def test_best_answers_never_approve_and_only_one_owner_can_be_approved(pods):
    app, store, s = pods
    right = claim(s["a"], s["pair_1"]["id"], "A Padres sticker on the back", "The hinge is loose")
    wrong = claim(s["b"], s["pair_1"]["id"], "Nothing on it", "One tip is torn")
    assert stage(store, right) == stage(store, wrong) == "Submitted"
    assert b"2 of 2 answers match" in s["staff"].get(f"/admin/claims/{right}").data
    staff_id = own_id(s["staff"])
    assert change_claim(store, right, "approve", "Pick up at the Library desk.", staff_id)
    assert not change_claim(store, wrong, "approve", "Pick up at the Library desk.", staff_id)
    with store.connection() as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE claims SET stage='Awaiting collection' WHERE id=?", (wrong,))
    with store.connection() as db:
        assert db.execute("""SELECT count(*) FROM claims WHERE item_id=?
            AND stage IN ('Awaiting collection','Collected')""", (s["pair_1"]["id"],)).fetchone()[0] == 1


def test_approval_is_not_collection(pods):
    app, store, s = pods
    right = claim(s["a"], s["pair_1"]["id"], "Padres sticker", "Loose hinge", lost_item_id=s["lost_a"]["id"])
    rival = claim(s["b"], s["pair_1"]["id"], "Nothing", "Torn tip")
    staff = s["staff"]
    assert post(staff, f"/admin/claims/{right}", action="approve", message="Bring your phone to the desk.").status_code == 303
    item = store.get_item(s["pair_1"]["id"])
    assert stage(store, right) == "Awaiting collection" and item["status"] == "Open"
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM recoveries WHERE item_id=?", (item["id"],)).fetchone()[0] == 0
    labels = {label: done for label, done, _ in custody_timeline(store, item)}
    assert labels["Awaiting collection"] and not labels["Collected"]
    approved_page = staff.get(f"/admin/claims/{right}").data
    assert b"Ready for pickup" in approved_page and b"Confirm handover" in approved_page
    post(staff, f"/admin/claims/{right}", action="collect", verification="Paired or unlocked with their own device", handover="yes")
    assert stage(store, right) == "Collected" and stage(store, rival) == "Rejected"
    with store.connection() as db:
        assert db.execute("SELECT status FROM items WHERE id=?", (item["id"],)).fetchone()[0] == "Returned"
        assert db.execute("SELECT count(*) FROM recoveries WHERE item_id=?", (item["id"],)).fetchone()[0] == 1


def test_a_disputed_item_stays_unresolved_until_staff_decide(pods):
    app, store, s = pods
    one = claim(s["a"], s["pair_2"]["id"], "Plain white", "Torn tip")
    two = claim(s["b"], s["pair_2"]["id"], "Plain white case", "The left tip is torn")
    staff = s["staff"]
    post(staff, f"/admin/claims/{one}", action="dispute", message="Both describe the same pair. Need to see both in person.")
    page = staff.get(f"/admin/claims/{one}").data
    assert b"Ownership is disputed" in page and b"Approve and reserve" not in page
    post(staff, f"/admin/claims/{one}", action="approve", message="Pick up at the desk.")
    assert stage(store, one) != "Awaiting collection"
    with store.connection() as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE claims SET stage='Awaiting collection' WHERE id=?", (two,))
    for client in (s["a"], s["b"]):
        messages = [row["message"] for row in notifications(store, own_id(client))]
        assert "Staff need more time to confirm who owns this item" in messages
    claimant_page = s["a"].get(f"/account/claims/{one}").data
    assert b"Review is taking longer" in claimant_page and b"blair" not in claimant_page.lower()
    assert b"Ownership disputed" in staff.get("/admin/claims").data
    post(staff, f"/admin/claims/{one}", action="resolve", message="Blair played a sound from Find My in person.")
    assert post(staff, f"/admin/claims/{two}", action="approve", message="Pick up at the desk.").status_code == 303
    assert stage(store, two) == "Awaiting collection"


def test_other_claimants_never_see_competing_claims_or_private_evidence(pods):
    app, store, s = pods
    mine = claim(s["a"], s["pair_1"]["id"], "Padres sticker", "Loose hinge",
                 evidence_serial_number="Fictional serial ends in 1234", earlier_photos=photo_upload())
    theirs = claim(s["b"], s["pair_1"]["id"], "Nothing", "Torn tip")
    with store.connection() as db:
        photo_id = db.execute("SELECT id FROM claim_photos WHERE claim_id=?", (mine,)).fetchone()[0]
    assert s["a"].get(f"/claims/photos/{photo_id}").status_code == 200
    assert s["staff"].get(f"/claims/photos/{photo_id}").status_code == 200
    assert s["b"].get(f"/claims/photos/{photo_id}").status_code == 404
    assert app.test_client().get(f"/claims/photos/{photo_id}").status_code == 404
    assert s["b"].get(f"/account/claims/{mine}").status_code == 404
    assert s["b"].get(f"/admin/claims/{mine}").status_code == 403
    rival_view = s["b"].get(f"/account/claims/{theirs}").data
    assert b"Someone else has also claimed this item" in rival_view
    for secret in (b"ends in 1234", b"Alex", b"Padres sticker", b"Loose lid hinge", SECRET.encode()):
        assert secret not in rival_view
    public = app.test_client()
    item_id = s["pair_1"]["id"]
    for url in (f"/items/{item_id}", "/items?q=AirPods", f"/reports/{s['lost_a']['id']}/compare/{item_id}"):
        body = public.get(url).data
        assert SECRET.encode() not in body and b"Padres sticker on the back" not in body and b"ends in 1234" not in body
    staff_view = s["staff"].get(f"/admin/claims/{theirs}").data
    assert SECRET.encode() in staff_view and b"Serial number" in staff_view


def test_evidence_is_by_category_optional_and_never_asks_for_secrets(pods):
    app, store, s = pods
    form = s["a"].get(f"/items/{s['pair_1']['id']}/claim").data
    assert b"support.apple.com/108041" in form and b"support.apple.com/109020" in form
    assert b"Never share passwords" in form and b'type="password"' not in form
    for field in (b"evidence_serial_number", b"evidence_device_model", b"evidence_paired_device", b"evidence_purchase_record"):
        assert field in form
    bag = store.create_item(sample(title="Black backpack", category="Bags", item_type="Backpack", brand="", color="Black"))
    bag_form = s["a"].get(f"/items/{bag['id']}/claim").data
    assert b"evidence_contents" in bag_form and b"evidence_serial_number" not in bag_form
    wallet = store.create_item(sample(title="Black leather wallet", category="Accessories", item_type="Wallet",
                                      brand="", color="Black"))
    wallet_form = s["a"].get(f"/items/{wallet['id']}/claim").data
    assert b"Staff will check your photo ID in person" in wallet_form and b"evidence_" not in wallet_form
    too_many = post(s["a"], f"/items/{s['pair_2']['id']}/claim",
                    **answer_fields(s["a"], s["pair_2"]["id"], "Plain", "Torn"),
                    earlier_photos=[photo_upload("a.jpg"), photo_upload("b.jpg"), photo_upload("c.jpg")])
    assert too_many.status_code == 200 and b"no more than two earlier photos" in too_many.data


def test_insufficient_and_contradictory_evidence_are_flagged_not_decided(pods):
    app, store, s = pods
    found = dict(store.get_item(s["pair_1"]["id"]))
    lost = dict(store.get_item(s["lost_a"]["id"]))
    _, _, missing = assess_claim(found, None, [], [], [], False)
    assert "No lost report linked to this claim" in missing
    assert any("No category evidence" in line for line in missing)
    _, conflicts, _ = assess_claim(found, dict(lost, brand="Samsung"), [], [], [], True)
    assert any("Brand: lost report says Samsung" in line for line in conflicts)
    compatible, _, _ = assess_claim(found, lost, [], [], [], True)
    assert "Brand: Apple" in compatible and "Model: AirPods Pro" in compatible
    vague = claim(s["b"], s["pair_1"]["id"], "I don't know", "Not sure")
    page = s["staff"].get(f"/admin/claims/{vague}").data.decode()
    assert "know 2 of 2 owner questions" in page
    assert stage(store, vague) == "Submitted"


def test_messages_requests_and_checks_form_one_private_thread_with_unread_markers(pods):
    app, store, s = pods
    mine = claim(s["a"], s["pair_1"]["id"], "Padres", "Loose")
    staff = s["staff"]
    post(staff, f"/admin/claims/{mine}", action="request", message="What app do these show up in on your phone?")
    assert b"New message" in s["a"].get("/account/claims").data
    page = s["a"].get(f"/account/claims/{mine}").data
    assert b"Information request" in page and b"What app do these show up in" in page
    assert b"New message" not in s["a"].get("/account/claims").data
    post(s["a"], f"/account/claims/{mine}", action="reply", message="Find My on my iPhone.")
    assert b"New message" in staff.get("/admin/claims").data
    post(staff, f"/admin/claims/{mine}", action="verify", message="Bring your iPhone to the desk and play a sound from Find My.")
    messages = [row["message"] for row in notifications(store, own_id(s["a"]))]
    assert "Staff arranged an in-person ownership check" in messages
    assert "New message from the review team" not in messages
    post(staff, f"/admin/claims/{mine}/messages", body="See you at 2 pm.")
    assert "New message from the review team" in [row["message"] for row in notifications(store, own_id(s["a"]))]
    post(staff, f"/admin/claims/{mine}", action="checked", outcome="Passed")
    assert stage(store, mine) == "In review"
    thread = s["a"].get(f"/account/claims/{mine}").data
    assert b"Verification" in thread and b"Result: passed" in thread
    post(staff, f"/admin/claims/{mine}", action="hold", message="Waiting for the other claimant.")
    assert stage(store, mine) == "In review"
    post(staff, f"/admin/claims/{mine}", action="approve", message="Pick up from cabinet A5 with your ID.")
    assert b"Collection instructions" in s["a"].get(f"/account/claims/{mine}").data
    assert s["b"].get(f"/account/claims/{mine}").status_code == 404


def test_receipt_is_only_confirmed_by_staff_not_by_a_reported_drop_off(setup):
    app, store = setup
    finder, staff = user(app, store, "finder"), user(app, store, "staff", staff=True)
    item = store.create_item(sample(custody="Turned in", custody_office="Love Library Circulation Desk"),
                             account_id=own_id(finder))
    steps = {label: done for label, done, _ in custody_timeline(store, store.get_item(item["id"]))}
    assert steps["Finder reports a drop-off"] and not steps["Receipt confirmed by staff"]
    page = app.test_client().get(f"/items/{item['id']}").data
    assert b"Finder reports a drop-off" in page and b"only counts as received once a FindIt reviewer confirms it" in page
    owner = user(app, store, "owner")
    claim_id_at(post(owner, f"/items/{item['id']}/claim", explanation="Yellow crescent sticker is peeling at one corner."))
    assert not any("now held by staff" in row["message"] for row in notifications(store, own_id(owner)))
    shelve(store, item["id"], own_id(staff), "Desk bin 4")
    steps = {label: done for label, done, _ in custody_timeline(store, store.get_item(item["id"]))}
    assert steps["Receipt confirmed by staff"] and steps["Claim under review"] and not steps["Awaiting collection"]
    assert any("now held by staff" in row["message"] for row in notifications(store, own_id(owner)))


def test_demo_covers_every_ownership_scenario_without_leaking_private_evidence(tmp_path, monkeypatch):
    from app import create_app
    from tools.demo_overhaul import populate
    monkeypatch.setenv("FINDIT_DEMO", "1")
    monkeypatch.delenv("FINDIT_PUBLIC", raising=False)
    store, seeds = populate(tmp_path / "demo.sqlite3", "fictional local preview password")
    # Two identical found pairs get exactly the same suggestions: public details cannot tell them apart.
    first, second = (possible_matches(store, store.get_item(seeds[pair])) for pair in ("airpods", "airpods_2"))
    assert [(m["item"]["id"], m["score"]) for m in first] == [(m["item"]["id"], m["score"]) for m in second]
    assert {m["item"]["title"] for m in first[:2]} == {"AirPods Pro left in Love Library", "White AirPods Pro case"}
    with store.connection() as db:
        stages = {key: db.execute("SELECT stage FROM claims WHERE id=?", (seeds[key],)).fetchone()[0]
                  for key in ("airpods_claim", "airpods_rival", "airpods_2_claim", "bag_owner", "bag_contradictory",
                              "gym_a", "gym_b", "serial_claim", "vague_claim", "no_receipt", "completed")}
        disputes = db.execute("SELECT item_id FROM ownership_disputes WHERE resolved_at IS NULL").fetchall()
        refs = db.execute("SELECT count(*) FROM inventory WHERE item_id IN (?,?,?,?,?,?)",
                          tuple(seeds[key] for key in ("airpods", "airpods_2", "bag_x", "bag_y", "laptop_1", "laptop_2"))).fetchone()[0]
        checks = db.execute("SELECT claim_id, outcome FROM claim_verifications").fetchall()
        private = [row[0] for row in db.execute("SELECT private_details FROM items WHERE kind='Found' AND private_details IS NOT NULL")]
    assert stages == {"airpods_claim": "In review", "airpods_rival": "Information requested", "airpods_2_claim": "In review",
                      "bag_owner": "In review", "bag_contradictory": "Rejected", "gym_a": "In review", "gym_b": "In review",
                      "serial_claim": "In review", "vague_claim": "Information requested", "no_receipt": "Awaiting collection",
                      "completed": "Collected"}
    assert [row[0] for row in disputes] == [seeds["bag_y"]] and refs == 6
    assert dict(checks) == {seeds["airpods_claim"]: None, seeds["airpods_2_claim"]: None, seeds["no_receipt"]: "Passed"}
    client = create_app(store).test_client()
    pages = b"".join(client.get(url).data for url in ["/items", "/items?q=AirPods", "/items?q=MacBook", "/items?q=backpack"] +
                     [f"/items/{seeds[key]}" for key in ("airpods", "airpods_2", "bag_x", "bag_y", "laptop_1", "laptop_2")])
    assert private and not any(note.encode() in pages for note in private)
    assert b"Ends in Q6LR" not in pages and b"Initials JT" not in pages


def test_one_account_cannot_claim_every_lookalike_item(setup):
    """Claim fishing: a cap on open claims per category, and the history staff see on review."""
    app, store = setup
    fisher, staff = user(app, store, "fisher"), user(app, store, "staff", staff=True)
    pods = [store.create_item(sample(**PODS), account_id=own_id(staff)) for _ in range(4)]
    bottle = store.create_item(sample(), account_id=own_id(staff))
    why = dict(explanation="Mine has a small scratch near the hinge of the case.")
    ids = [claim(fisher, item["id"], **why) for item in pods[:3]]
    refused = post(fisher, f"/items/{pods[3]['id']}/claim", **why)
    assert refused.status_code == 200 and b"open claims on Electronics items" in refused.data
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM claims WHERE item_id=?", (pods[3]["id"],)).fetchone()[0] == 0
    claim(fisher, bottle["id"], **why)  # other categories are unaffected
    review = staff.get(f"/admin/claims/{ids[0]}").data
    assert b"Other claims by this person: 3" in review and b"Has 2 other open claims on Electronics items" in review
    # History informs the reviewer; it never rejects anyone by itself.
    assert all(stage(store, claim_id) == "Submitted" for claim_id in ids)
    for claim_id in ids[:2]:
        change_claim(store, claim_id, "reject", "Description does not fit this pair.", own_id(staff))
    claim(fisher, pods[3]["id"], **why)  # rejected claims free the slot
    review = staff.get(f"/admin/claims/{ids[2]}").data
    assert b"2 earlier claims were rejected." in review


def test_a_first_time_claimant_shows_a_clean_history(pods):
    app, store, s = pods
    claim_a = claim(s["a"], s["pair_1"]["id"], "Padres sticker", "Loose hinge")
    assert b"First claim by this person" in s["staff"].get(f"/admin/claims/{claim_a}").data


def webp_photo():
    data = BytesIO()
    Image.new("RGB", (40, 30), (240, 240, 240)).save(data, "WEBP")
    raw = data.getvalue()
    return dict(data=raw, mime_type="image/webp", width=40, height=30, byte_count=len(raw))


def test_staff_compare_found_and_earlier_photos_side_by_side(setup):
    app, store = setup
    a, b, staff = (user(app, store, name, staff=name == "staff") for name in ("alex", "blair", "staff"))
    found = store.create_item(sample(**PODS), [webp_photo()], account_id=own_id(staff))
    why = dict(explanation="Mine has a small scratch near the hinge of the case.")
    claim_a = claim(a, found["id"], earlier_photos=photo_upload(), **why)
    claim_b = claim(b, found["id"], earlier_photos=photo_upload("b.jpg"), **why)
    review = staff.get(f"/admin/claims/{claim_a}").data.decode()
    assert "data-photo-compare" in review and "Compare photos" in review
    photo_ids = {}
    with store.connection() as db:
        for claim_id in (claim_a, claim_b):
            photo_ids[claim_id] = db.execute("SELECT id FROM claim_photos WHERE claim_id=?", (claim_id,)).fetchone()[0]
        item_photo = db.execute("SELECT id FROM item_photos WHERE item_id=?", (found["id"],)).fetchone()[0]
    assert f"/photos/{item_photo}" in review
    # This claimant's photos first, then the competing claimant's, behind a switch.
    assert review.index(f"/claims/photos/{photo_ids[claim_a]}") < review.index(f"/claims/photos/{photo_ids[claim_b]}")
    assert 'data-compare-show="%d"' % claim_b in review
    # Claimants never get the comparison or each other's photos.
    for client, own, other in ((a, claim_a, claim_b), (b, claim_b, claim_a)):
        response = client.get(f"/account/claims/{own}")
        assert response.status_code == 200
        page = response.data.decode()
        assert f"/claims/photos/{photo_ids[own]}" in page  # their own photo is there
        assert "data-photo-compare" not in page and f"/claims/photos/{photo_ids[other]}" not in page
        assert client.get(f"/claims/photos/{photo_ids[other]}").status_code == 404


def test_no_comparison_without_claimant_photos(pods):
    app, store, s = pods
    claim_a = claim(s["a"], s["pair_1"]["id"], "Padres sticker", "Loose hinge")
    assert "data-photo-compare" not in s["staff"].get(f"/admin/claims/{claim_a}").data.decode()
