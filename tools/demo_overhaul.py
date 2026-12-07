"""Build a separate demo database full of fake lost-and-found cases."""
import argparse
from datetime import timedelta
from io import BytesIO
from pathlib import Path
import secrets

from app.campus import campus_date
from app.demo_catalog import COMPARISON_REPORTS, DEMO_ACCOUNTS, catalog_reports
from app.init_db import initialize_database
from app.photo_uploads import prepare_photos
from app.storage import PROJECT_ROOT, SQLiteStore
from app.workspace import (CHECK_QUESTIONS, arrange_verification, change_claim, create_account, item_checks,
                           keep_in_review, mark_disputed, record_inventory, record_verification, save_item_checks,
                           save_search)
from werkzeug.datastructures import FileStorage


def photo(name):
    source = PROJECT_ROOT / "app" / "static" / "images" / f"{name}.webp"
    return prepare_photos([FileStorage(stream=BytesIO(source.read_bytes()), filename=source.name)])


def describe_matches(store):
    """Reword the automatic match alerts so the demo inbox reads like word from a finder.

    The running app only knows that report text overlaps, so its alert stays vague on purpose.
    This is fictional demo data, so it can name the found report and the desk that took it in.
    """
    with store.connection() as db:
        rows = db.execute("""SELECT n.*, lost.title AS lost, found.title AS found, l.name AS place
            FROM notifications n JOIN items lost ON lost.id = n.item_id
            JOIN items found ON found.id = n.related_item_id JOIN locations l ON l.id = found.location_id
            WHERE n.kind = 'Match' AND n.dedupe LIKE 'match:%'
              AND lost.kind = 'Lost' AND found.kind = 'Found'""").fetchall()
        for row in rows:
            # Re-inserting keeps the dedupe key but puts these alerts at the top of the demo inbox.
            db.execute("DELETE FROM notifications WHERE id=?", (row["id"],))
            db.execute("""INSERT INTO notifications(account_id,dedupe,kind,item_id,related_item_id,claim_id,message)
                          VALUES (?,?,?,?,?,?,?)""", (row["account_id"], row["dedupe"], row["kind"], row["item_id"],
                                                     row["related_item_id"], row["claim_id"],
                                                     f"Someone reported finding '{row['found']}' at {row['place']} "
                                                     f"(report #{row['related_item_id']}). "
                                                     f"It may match your '{row['lost']}' report."))


def populate(path, password):
    if path.exists():
        raise FileExistsError("Choose a new path for the fictional demo database.")
    store = SQLiteStore(initialize_database(path, seed_demo=False))
    student, student2, finder, staff, student3 = [
        create_account(store, name, email, password, staff=role) for name, email, role in DEMO_ACCOUNTS
    ]
    people = {student: DEMO_ACCOUNTS[0], student2: DEMO_ACCOUNTS[1], student3: DEMO_ACCOUNTS[4]}
    save_search(store, student, {"q": "earbuds", "kind": "Found", "location": "Conrad Prebys Aztec Student Union"})
    today = campus_date()

    def add(kind, title, description, category, item_type, place, days, owner, *, image=None, **fields):
        return store.create_item(dict(kind=kind, title=title, description=description, category=category,
                                      item_type=item_type, location=place, report_date=(today-timedelta(days=days)).isoformat(),
                                      **fields), photo(image) if image else [], account_id=owner)

    lost = add("Lost", "Red trail bottle", "Matte red bottle with a black loop lid and crescent sticker.",
               "Drinkware", "Water Bottle", "Malcolm A. Love Library", 1, student, image="demo/trail-lost", brand="Sierra", color="Red")
    found = add("Found", "Red trail bottle with black lid", "Matte red bottle with crescent sticker near the library.",
                "Drinkware", "Water Bottle", "Malcolm A. Love Library", 0, finder, image="demo/trail-found", brand="Sierra", color="Red", custody="With finder",
                private_details="Fictional demo clue: small engraving under the lid.")
    earbuds = add("Found", "Black wireless earbuds", "Black earbuds in a compact charging case.",
                 "Electronics", "Earbuds", "Conrad Prebys Aztec Student Union", 0, staff, image="demo/buds-found", color="Black", custody="Staff intake")
    backpack = add("Found", "Navy canvas backpack with front zip", "Canvas backpack with a fabric zipper pull.",
                   "Bags", "Backpack", "Engineering", 1, staff, image="demo/navy-backpack", color="Blue", custody="Staff intake")
    keys = add("Found", "Silver keys on a wrist loop", "Two silver keys on a red fabric wrist loop.",
               "Keys", "Keys", "West Commons", 2, finder, image="demo/red-key-loop", custody="With finder")
    returned = add("Found", "Green notebook with worn cover", "Green spiral notebook with a folded inside cover.",
                   "Other", "Notebook", "Campus Green", 3, staff, image="demo/green-notebook", custody="Staff intake")
    add("Lost", "Sage insulated water bottle", "Sage bottle with a locking flip-top cap.",
        "Drinkware", "Water Bottle", "Aztec Recreation Center", 1, student, image="demo/sage-bottle", color="Green")
    # The navy backpack must stay open to show the black/navy comparison.
    # Use a different inventory item for the pickup example.
    pickup = add("Found", "Burgundy cap ready for pickup", "A curved cotton cap with an adjustable back.",
                 "Clothing", "Clothing", "Viejas Arena", 4, staff,
                 image="demo/maroon-cap", color="Red", custody="Staff intake")
    for image, kind, title, description, category, item_type, place, days, attributes in COMPARISON_REPORTS:
        owner = student if kind == "Lost" else finder
        if image == "yellow-bottle":
            owner = student
        if kind == "Found":
            attributes = dict(attributes, custody="With finder")
        add(kind, title, description, category, item_type, place, days, owner, image=f"demo/{image}", **attributes)
    used = {"navy-backpack", "red-key-loop", "green-notebook", "sage-bottle", "maroon-cap"}
    checked_in = {"demo/black-headphones": "Demo cabinet A3", "demo/silver-charger": "Demo cabinet A4"}
    receipts = [(earbuds, "Conrad Prebys Aztec Student Union", "Demo cabinet A2"), (backpack, "Engineering", "Demo shelf B1"),
                (returned, "Campus Green", "Demo bin C3"), (pickup, "Viejas Arena", "Demo shelf B2")]
    for sample in catalog_reports():
        image = sample.pop("image")
        if image.removeprefix("demo/") in used:
            continue
        if sample["kind"] == "Found":
            sample["custody"] = "With finder"
        item = store.create_item(sample, photo(image), account_id=finder)
        if image in checked_in:
            receipts.append((item, sample["location"], checked_in[image]))
    for item, location, storage in receipts:
        assert record_inventory(store, item["id"], staff, "save",
                                dict(location=location, storage=storage, condition="Good", notes="Fictional demonstration entry."))

    def claim(item, explanation, linked=None, owner=student, answers=(), evidence=None, photos=None):
        name, email, _ = people[owner]
        checks = item_checks(store, item["id"], answers=False)
        return store.submit_claim(item["id"], dict(name=name, contact=email, explanation=explanation),
                                  account_id=owner, lost_item_id=linked, evidence=evidence, photos=photos,
                                  answers={check["id"]: text for check, text in zip(checks, answers)})["id"]

    def shelve(item, location, storage):
        assert record_inventory(store, item["id"], staff, "save",
                                dict(location=location, storage=storage, condition="Good", notes="Fictional demonstration entry."))

    inside, outside, _, damage, where, _ = CHECK_QUESTIONS

    # Two people lose white AirPods Pro in the same building on the same day; one pair is turned in.
    # Nobody knows their serial number. The desk writes down what it can see, and each claimant answers blind.
    pods = dict(brand="Apple", model="AirPods Pro", color="White")
    pods_a = add("Lost", "AirPods Pro left in Love Library", "White AirPods Pro in their case, left on a second-floor study table.",
                 "Electronics", "Earbuds", "Malcolm A. Love Library", 1, student, image="demo/airpods-lost-a",
                 private_details="Small Padres sticker on the back of the case. The lid hinge is loose.", **pods)
    pods_b = add("Lost", "White AirPods Pro case", "White AirPods Pro case with both earbuds, last seen near the library study tables.",
                 "Electronics", "Earbuds", "Malcolm A. Love Library", 1, student2, image="demo/airpods-lost-b",
                 private_details="One earbud tip is torn.", **pods)
    pods_found = add("Found", "White AirPods Pro at Library desk", "White AirPods Pro in their case, turned in at the Love Library circulation desk.",
                     "Electronics", "Earbuds", "Malcolm A. Love Library", 0, staff, image="demo/white-earbud-case", custody="Staff intake", **pods)
    assert record_inventory(store, pods_found["id"], staff, "save",
                            dict(location="Malcolm A. Love Library", storage="Demo cabinet A5", condition="Good", notes="Fictional demonstration entry."))
    assert save_item_checks(store, pods_found["id"], [
        (outside, "Small Padres sticker on the back of the case"),
        (damage, "Lid hinge is loose"),
        (where, "Second floor study tables by the windows, turned in around 11 am")])
    owner_claim = claim(pods_found, "Mine have a Padres sticker on the back.", pods_a["id"],
                        answers=("A little Padres sticker on the back", "The hinge is loose so the lid wobbles",
                                 "Second floor by the windows, about 10:30"),
                        photos=photo("demo/airpods-lost-a"))  # an older photo from their own phone
    other_claim = claim(pods_found, "They are white AirPods Pro and I lost them in the library yesterday.", pods_b["id"], student2,
                        answers=("Nothing, it's plain white", "One earbud tip is torn", "By the printers downstairs, mid afternoon"),
                        photos=photo("demo/airpods-lost-b"))
    assert change_claim(store, owner_claim, "review", actor=staff)
    assert change_claim(store, other_claim, "request",
                        "Your answers don't match the pair we're holding. Is there anything else on your case or earbuds we could check?", staff)
    assert arrange_verification(store, owner_claim, staff,
                                "Bring your iPhone to the Library desk. We'll ask you to play a sound on these AirPods from Find My.")
    # The check outcome, approval and handover are left for the walkthrough: nothing is decided automatically.

    # A second, physically separate pair turns up the same afternoon. It gets its own record and inventory
    # reference even though its public description is identical. Its owner questions tell it apart.
    pods_found_2 = add("Found", "White AirPods Pro at Library desk", "White AirPods Pro in their case, turned in at the Love Library circulation desk.",
                       "Electronics", "Earbuds", "Malcolm A. Love Library", 0, staff, image="demo/white-earbud-case", custody="Staff intake", **pods)
    shelve(pods_found_2, "Malcolm A. Love Library", "Demo cabinet A6")
    assert save_item_checks(store, pods_found_2["id"], [
        (outside, "Plain white case, no stickers"),
        (damage, "Left earbud tip is torn"),
        (where, "Ground floor near the printers, turned in mid afternoon")])
    second_claim = claim(pods_found_2, "I already claimed the other pair by mistake. Mine have a torn tip.", pods_b["id"], student2,
                         answers=("Nothing on it, just plain white", "The left tip is ripped", "Downstairs by the printers"),
                         evidence={"Device model": "AirPods Pro (2nd generation)",
                                   "Paired device": "They show up in Find My on my iPhone"})
    assert change_claim(store, second_claim, "review", actor=staff)
    assert arrange_verification(store, second_claim, staff,
                                "Bring your iPhone to the Library desk. We'll watch you open Find My and play a sound on this pair.")

    # Two black insulated bottles of the same brand go missing at the gym. Nothing about the outside tells them
    # apart from across the room, but what is inside each one does.
    jug = dict(brand="Sierra", color="Black")
    jug_a = add("Lost", "Black insulated bottle at the ARC", "Black Sierra insulated bottle with a flip lid, left by the treadmills.",
                "Drinkware", "Water Bottle", "Aztec Recreation Center", 1, student, image="demo/black-bottle-lost-a",
                private_details="It had water in it. There's an Aztecs sticker on the side.", **jug)
    jug_b = add("Lost", "Black Sierra bottle", "Black Sierra bottle with a flip lid. I think I left it on the bench near the weights.",
                "Drinkware", "Water Bottle", "Aztec Recreation Center", 1, student2, image="demo/black-bottle-lost-b",
                private_details="Half full of iced coffee. Dented at the bottom.", **jug)
    jug_found = add("Found", "Black Sierra bottle at the ARC front desk", "Black Sierra insulated bottle with a flip lid, handed in at the ARC front desk.",
                    "Drinkware", "Water Bottle", "Aztec Recreation Center", 0, staff, image="demo/black-bottle-found",
                    custody="Staff intake", **jug)
    assert record_inventory(store, jug_found["id"], staff, "save",
                            dict(location="Aztec Recreation Center", storage="Demo shelf B3", condition="Good",
                                 notes="Fictional demonstration entry."))
    assert save_item_checks(store, jug_found["id"], [
        (inside, "Iced coffee, about half full"),
        (outside, "Dent near the bottom. Nothing stuck on it.")])
    claim(jug_found, "It's my black Sierra bottle from the ARC.", jug_a["id"],
          answers=("Water", "An Aztecs sticker on the side"))
    claim(jug_found, "I left it near the weights after my workout.", jug_b["id"], student2,
          answers=("Cold brew coffee with ice, maybe half left", "A dent at the bottom"))

    # Two identical black backpacks. Only what is inside tells them apart.
    bag = dict(brand="JanSport", color="Black")
    bag_x = add("Found", "Black JanSport backpack", "Plain black JanSport backpack with one front pocket.",
                "Bags", "Backpack", "Conrad Prebys Aztec Student Union", 1, staff, image="demo/black-backpack", custody="Staff intake", **bag)
    bag_y = add("Found", "Black JanSport backpack", "Plain black JanSport backpack with one front pocket.",
                "Bags", "Backpack", "Conrad Prebys Aztec Student Union", 1, staff, image="demo/black-backpack", custody="Staff intake", **bag)
    shelve(bag_x, "Conrad Prebys Aztec Student Union", "Demo shelf B4")
    shelve(bag_y, "Conrad Prebys Aztec Student Union", "Demo shelf B5")
    assert save_item_checks(store, bag_x["id"], [(inside, "Blue CHEM 200 binder and a graphing calculator")])
    assert save_item_checks(store, bag_y["id"], [(inside, "Gym clothes, running shoes and a towel")])
    lost_bag = add("Lost", "Black JanSport backpack", "Black JanSport backpack, left at a Student Union table at lunch.",
                   "Bags", "Backpack", "Conrad Prebys Aztec Student Union", 2, student3, image="demo/black-backpack", **bag)
    lost_bag_2 = add("Lost", "Black backpack with gym stuff", "Black JanSport backpack with my gym things in it.",
                     "Bags", "Backpack", "Conrad Prebys Aztec Student Union", 2, student2, image="demo/black-backpack", **bag)
    lost_bag_3 = add("Lost", "Black Herschel backpack", "Black Herschel backpack with a laptop sleeve.",
                     "Bags", "Backpack", "Conrad Prebys Aztec Student Union", 2, student, image="demo/black-backpack", brand="Herschel", color="Black")
    bag_owner = claim(bag_x, "My chemistry things are in it.", lost_bag["id"], student3,
                      answers=("A blue chemistry binder and my calculator",),
                      evidence={"Contents": "CHEM 200 binder, TI-84 calculator", "Hidden marking": "Initials JT on the inside tag"})
    contradictory = claim(bag_x, "It's my black backpack from the Union.", lost_bag_3["id"], student,
                          answers=("My laptop and its charger",), evidence={"Contents": "MacBook and charger"})
    assert change_claim(store, bag_owner, "review", actor=staff)
    assert change_claim(store, contradictory, "reject",
                        "The bag we're holding is a different brand and has different things inside. Your report stays open.", staff)
    gym_a = claim(bag_y, "That's my gym bag.", lost_bag_2["id"], student2, answers=("Gym clothes and running shoes",))
    gym_b = claim(bag_y, "I left my gym bag at the Union too.", None, student3, answers=("Running shoes and a towel",))
    assert change_claim(store, gym_a, "review", actor=staff)
    assert change_claim(store, gym_b, "review", actor=staff)
    assert mark_disputed(store, bag_y["id"], staff,
                         "Both claimants describe gym clothes and running shoes. Waiting to see both in person before deciding.")

    # Two silver laptops of the same model. The serial number settles one; the other owner has no receipt
    # but unlocks it in front of staff.
    book = dict(brand="Apple", model="MacBook Air 13-inch", color="Silver")
    laptop_1 = add("Found", "Silver MacBook Air", "Silver 13-inch MacBook Air, no case, left in a Student Union lounge.",
                   "Electronics", "Laptop", "Conrad Prebys Aztec Student Union", 1, staff, image="demo/laptop-found", custody="Staff intake",
                   private_details="Serial on the underside ends in Q6LR. Small dent on the back left corner.", **book)
    laptop_2 = add("Found", "Silver MacBook Air", "Silver 13-inch MacBook Air, no case, left in a Student Union lounge.",
                   "Electronics", "Laptop", "Conrad Prebys Aztec Student Union", 1, staff, image="demo/laptop-found", custody="Staff intake",
                   private_details="Serial on the underside ends in 7KMD. Faint sticker residue on the lid.", **book)
    shelve(laptop_1, "Conrad Prebys Aztec Student Union", "Demo locker L1")
    shelve(laptop_2, "Conrad Prebys Aztec Student Union", "Demo locker L2")
    serial_claim = claim(laptop_1, "It's my MacBook Air. The serial number is on my order.", None, student,
                         evidence={"Device model": "MacBook Air 13-inch", "Serial number": "Ends in Q6LR",
                                   "Purchase record": "Online order confirmation"})
    vague_claim = claim(laptop_1, "It's a silver MacBook, I lost one at the Union.", None, student2)
    no_receipt = claim(laptop_2, "It was a gift, so I don't have a receipt. I can unlock it in front of you.", None, student3,
                       evidence={"Paired device": "Unlocks with my Apple Watch", "Damage or wear": "Sticker residue on the lid"})
    assert change_claim(store, serial_claim, "review", actor=staff)
    assert keep_in_review(store, serial_claim, staff, "Serial matches. Waiting for the claimant to come in with the order.")
    assert change_claim(store, vague_claim, "request",
                        "Can you tell us anything about this laptop that isn't in the listing, such as marks, the serial, or what it pairs with?", staff)
    assert arrange_verification(store, no_receipt, staff,
                                "Come to the Student Union desk and unlock the laptop yourself while staff watch. Don't tell us your password.")
    assert record_verification(store, no_receipt, staff, "Passed")
    assert change_claim(store, no_receipt, "approve",
                        "Fictional demo pickup: Student Union desk, locker L2. Bring your student ID.", staff)

    claim(keys, "The shorter key has a small filed mark beside the hole.")
    question = claim(earbuds, "There is a small scratch on the charging case hinge.")
    awaiting = claim(pickup, "The adjustment strap has a small sewn marker on the inside.")
    completed = claim(returned, "The inside cover has a small constellation drawn in pencil.")
    assert change_claim(store, question, "request", "What color is the mark inside the case?", staff)
    assert change_claim(store, awaiting, "approve", "Fictional demo pickup: check in at the demonstration desk.", staff)
    assert change_claim(store, completed, "approve", "Fictional demo pickup coordinated by the reviewer.", staff)
    assert change_claim(store, completed, "collect", "Described hidden details correctly", staff)
    describe_matches(store)
    return store, {"student":student,"student2":student2,"student3":student3,"finder":finder,"staff":staff,
                   "lost":lost["id"],"found":found["id"],
                   "airpods":pods_found["id"],"airpods_claim":owner_claim,"airpods_rival":other_claim,
                   "airpods_2":pods_found_2["id"],"airpods_2_claim":second_claim,
                   "bottle":jug_found["id"],"bag_x":bag_x["id"],"bag_y":bag_y["id"],"bag_owner":bag_owner,
                   "bag_contradictory":contradictory,"gym_a":gym_a,"gym_b":gym_b,
                   "laptop_1":laptop_1["id"],"laptop_2":laptop_2["id"],"serial_claim":serial_claim,
                   "vague_claim":vague_claim,"no_receipt":no_receipt,"completed":completed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True, help="A new file for fictional examples only")
    parser.add_argument("--password", help="Password for every demo account; default is a random one printed below")
    args = parser.parse_args()
    if args.password is not None and not 8 <= len(args.password) <= 32:
        parser.error("Use a password of 8 to 32 characters.")
    password = args.password or secrets.token_urlsafe(16)
    populate(args.database.expanduser().resolve(), password)
    print("Fictional demo logins: student@example.test, student2@example.test, student3@example.test, "
          "finder@example.test, staff@example.test")
    print(f"Password for this disposable demo only: {password}")


if __name__ == "__main__":
    main()
