"""Phase 1 presentation feedback: look-alike items, owner checks, messages and desk alerts."""
import re
import sqlite3

import pytest

from app.matching import answer_overlap, possible_matches, shared_clues
from tests.test_overhaul import claim_id_at, own_id, post, sample, setup, user  # noqa: F401
from app.workspace import CHECK_QUESTIONS, item_checks, notifications, save_item_checks
from tools.demo_overhaul import populate

PODS = dict(title="White AirPods Pro", description="White AirPods Pro in their case.", category="Electronics",
            item_type="Earbuds", brand="Apple", model="AirPods Pro", color="White", location="Malcolm A. Love Library")
BOTTLE = dict(title="Black Sierra bottle", description="Black insulated bottle with a flip lid.", brand="Sierra",
              color="Black", location="Aztec Recreation Center")
INSIDE, OUTSIDE, _, DAMAGE, WHERE, _ = CHECK_QUESTIONS


def answer_fields(client, item_id, *answers):
    """Read the question ids from the claim form, the way a claimant's browser would."""
    page = client.get(f"/items/{item_id}/claim").data.decode()
    questions = [int(value) for value in re.findall(r'name="answer_(\d+)"', page)]
    return {f"answer_{check_id}": text for check_id, text in zip(questions, answers)}


def test_identical_black_bottles_are_told_apart_without_a_serial_number(setup):
    app, store = setup
    finder, owner, lookalike, staff = (user(app, store, name, staff=name == "staff")
                                       for name in ("finder", "owner", "lookalike", "staff"))
    mine = store.create_item(sample("Lost", **BOTTLE), account_id=own_id(owner))
    theirs = store.create_item(sample("Lost", **BOTTLE), account_id=own_id(lookalike))
    response = post(finder, "/items/new", kind="Found", category="Drinkware", item_type="Water Bottle",
                    report_date=sample()["report_date"], custody="With finder",
                    check_question_1=INSIDE, check_answer_1="Iced coffee, about half full",
                    check_question_2=OUTSIDE, check_answer_2="Dent near the bottom. Nothing stuck on it.",
                    **{key: value for key, value in BOTTLE.items()})
    assert response.status_code == 302, response.data
    found_id = int(response.location.rsplit("/", 1)[1])
    assert [check["question"] for check in item_checks(store, found_id)] == [INSIDE, OUTSIDE]
    assert {match["item"]["id"] for match in possible_matches(store, store.get_item(found_id))} == {mine["id"], theirs["id"]}

    form = lookalike.get(f"/items/{found_id}/claim").data
    assert INSIDE.encode() in form and b"Iced coffee" not in form and b"Dent near" not in form
    assert b"Iced coffee" not in lookalike.get(f"/items/{found_id}").data

    wrong = claim_id_at(post(lookalike, f"/items/{found_id}/claim", lost_item_id=theirs["id"],
                             **answer_fields(lookalike, found_id, "Water", "An Aztecs sticker on the side")))
    right = claim_id_at(post(owner, f"/items/{found_id}/claim", lost_item_id=mine["id"],
                             **answer_fields(owner, found_id, "Cold brew coffee with ice, maybe half left", "A dent at the bottom")))
    page = staff.get(f"/admin/claims/{right}").data
    assert b"2 of 2 answers match the item" in page and b"Same words: coffee, half" in page
    assert b"0 of 2 answers match" in page and b"2 people have claimed this item" in page
    assert b"Another claim matches the item better" in staff.get(f"/admin/claims/{wrong}").data
    assert b"Iced coffee" not in owner.get(f"/account/claims/{right}").data
    assert b"A dent at the bottom" in owner.get(f"/account/claims/{right}").data

    assert post(staff, f"/admin/claims/{right}", action="approve", message="Pick up at the ARC front desk.").status_code == 303
    assert post(staff, f"/admin/claims/{right}", action="collect", handover="yes",
                verification="Serial number matched").status_code == 303
    assert store.get_item(found_id)["status"] == "Open"
    assert post(staff, f"/admin/claims/{right}", action="collect", handover="yes",
                verification="Described hidden details correctly").status_code == 303
    assert store.get_item(found_id)["status"] == "Returned"
    with store.connection() as db:
        assert db.execute("SELECT stage FROM claims WHERE id=?", (wrong,)).fetchone()[0] == "Rejected"
    assert store.get_item(theirs["id"])["recovery_status"] == "Open"


def test_staff_add_questions_at_the_desk_and_equal_answers_are_flagged(setup):
    app, store = setup
    one, two, staff = (user(app, store, name, staff=name == "staff") for name in ("one", "two", "staff"))
    found = store.create_item(sample(**PODS, custody="Staff intake"), account_id=own_id(staff))
    assert post(staff, f"/admin/inventory/{found['id']}", action="checks",
                check_question_1=OUTSIDE, check_answer_1="Small Padres sticker on the back").status_code == 303
    assert post(staff, f"/admin/inventory/{found['id']}", action="checks",
                check_question_1=OUTSIDE, check_answer_1="x").status_code == 303
    assert item_checks(store, found["id"])[0]["answer"] == "Small Padres sticker on the back"
    first = claim_id_at(post(one, f"/items/{found['id']}/claim", **answer_fields(one, found["id"], "Padres sticker")))
    claim_id_at(post(two, f"/items/{found['id']}/claim", **answer_fields(two, found["id"], "A Padres sticker on it")))
    page = staff.get(f"/admin/claims/{first}").data
    assert b"These claims answer equally well" in page and b"Find My on their own phone" in page
    assert not save_item_checks(store, found["id"], [(OUTSIDE, "Something else")])
    assert b"already answered these" in staff.get(f"/admin/inventory/{found['id']}").data
    with store.connection() as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE item_checks SET answer='Blue dot' WHERE item_id=?", (found["id"],))


def test_each_person_gets_one_try_at_the_questions(setup):
    app, store = setup
    finder, guesser = (user(app, store, name) for name in ("finder", "guesser"))
    found = store.create_item(sample(), account_id=own_id(finder))
    assert save_item_checks(store, found["id"], [(INSIDE, "Iced coffee")])
    claim = claim_id_at(post(guesser, f"/items/{found['id']}/claim", **answer_fields(guesser, found["id"], "Water")))
    assert post(guesser, f"/account/claims/{claim}", action="withdraw").status_code == 303
    retry = post(guesser, f"/items/{found['id']}/claim", **answer_fields(guesser, found["id"], "Coffee"))
    assert retry.status_code == 200 and b"Each person gets one try" in retry.data
    missing = post(guesser, f"/items/{found['id']}/claim")
    assert b"Answer every question" in missing.data


def test_answer_overlap_ignores_generic_words():
    assert answer_overlap("Iced coffee, about half full", "Cold brew coffee, maybe half") == ["coffee", "half"]
    assert answer_overlap("Small Padres sticker", "A little Padres sticker on the back") == ["padres", "sticker"]
    assert answer_overlap("Dent near the bottom", "Nothing, it is plain") == []
    assert answer_overlap("Small Padres sticker on the back", "") == []


def test_shared_clues_ignore_generic_words():
    assert shared_clues("Serial ends in 4F2K, blue dot on the back", "My serial ends in 4f2k") == ["4f2k"]
    assert shared_clues("Blue dot of nail polish on the case", "A blue nail polish dot") == ["dot", "nail", "polish"]
    assert shared_clues("", "anything") == []


def test_claim_messages_reach_the_other_side_and_close_with_the_claim(setup):
    app, store = setup
    finder, claimant, staff, stranger = (user(app, store, name, staff=name == "staff")
                                         for name in ("finder", "claimant", "staff", "stranger"))
    found = store.create_item(sample(), account_id=own_id(finder))
    claim = claim_id_at(post(claimant, f"/items/{found['id']}/claim", explanation="Crescent scratch under the lid."))
    assert post(stranger, f"/account/claims/{claim}/messages", body="Let me in").status_code == 303
    assert post(claimant, f"/account/claims/{claim}/messages", body="Can I pick it up after 3 pm?").status_code == 303
    staff_page = f"/admin/claims/{claim}"
    assert b"Can I pick it up after 3 pm?" in staff.get(staff_page).data
    assert b"Let me in" not in staff.get(staff_page).data
    assert b"New message" in staff.get("/admin/claims").data
    assert post(claimant, staff_page + "/messages", body="Not staff").status_code == 403
    assert post(staff, staff_page + "/messages", body="Yes, the desk is open until 5 pm.").status_code == 303
    assert b"open until 5 pm" in claimant.get(f"/account/claims/{claim}").data
    assert any(row["message"] == "New message from the review team" for row in notifications(store, own_id(claimant)))
    assert post(claimant, f"/account/claims/{claim}", action="withdraw").status_code == 303
    assert post(claimant, f"/account/claims/{claim}/messages", body="One more thing").status_code == 303
    assert b"One more thing" not in staff.get(staff_page).data


def test_checking_an_item_in_at_a_desk_alerts_matched_owners_and_claimants(setup):
    app, store = setup
    finder, owner, claimant, staff = (user(app, store, name, staff=name == "staff")
                                      for name in ("finder", "owner", "claimant", "staff"))
    store.create_item(sample("Lost"), account_id=own_id(owner))
    found = store.create_item(sample(), account_id=own_id(finder))
    claim_id_at(post(claimant, f"/items/{found['id']}/claim", explanation="Crescent scratch under the lid."))
    assert post(staff, f"/admin/inventory/{found['id']}", action="save", location="Conrad Prebys Aztec Student Union",
                storage="Shelf A1", condition="Good").status_code == 303
    for member in (owner, claimant):
        messages = [row["message"] for row in notifications(store, own_id(member))]
        assert any("now held by staff (Conrad Prebys Aztec Student Union)" in message for message in messages)
    assert b"now held by staff" in owner.get("/account/notifications").data


def test_demo_includes_the_look_alike_cases(tmp_path, monkeypatch):
    monkeypatch.setenv("FINDIT_DEMO", "1")
    monkeypatch.delenv("FINDIT_PUBLIC", raising=False)
    store, seeds = populate(tmp_path / "demo.sqlite3", "fictional local preview password")
    # Both lost AirPods reports come first. A plain white earbud case lost in the same library
    # is a weaker third suggestion: matching suggests, it never decides.
    top = possible_matches(store, store.get_item(seeds["airpods"]))
    assert [match["item"]["title"] for match in top[:2]] == ["AirPods Pro left in Love Library", "White AirPods Pro case"]
    assert all(match["score"] > top[2]["score"] for match in top[:2])
    with store.connection() as db:
        stages = dict(db.execute("SELECT id, stage FROM claims WHERE item_id=?", (seeds["airpods"],)).fetchall())
        answered = db.execute("""SELECT count(*) FROM claim_answers a JOIN claims c ON c.id=a.claim_id
                                 WHERE c.item_id IN (?,?)""", (seeds["airpods"], seeds["bottle"])).fetchone()[0]
    assert stages == {seeds["airpods_claim"]: "In review", seeds["airpods_rival"]: "Information requested"}
    assert answered == 10
    assert "serial" not in " ".join(check["answer"].lower() for check in item_checks(store, seeds["airpods"]))


def test_directory_links_each_office_to_directions(setup):
    app, _ = setup
    page = app.test_client().get("/locations").data
    assert page.count(b"https://www.google.com/maps/search/?api=1&amp;query=") == 4
