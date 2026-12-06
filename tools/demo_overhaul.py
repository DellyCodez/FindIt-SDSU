"""Seed a separate FindIt demonstration database with fictional recovery scenarios."""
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
from app.workspace import change_claim, create_account, record_inventory, save_search
from werkzeug.datastructures import FileStorage


def photo(name):
    source = PROJECT_ROOT / "app" / "static" / "images" / f"{name}.webp"
    return prepare_photos([FileStorage(stream=BytesIO(source.read_bytes()), filename=source.name)])


def populate(path, password):
    if path.exists():
        raise FileExistsError("Choose a new path for the fictional demo database.")
    store = SQLiteStore(initialize_database(path, seed_demo=False))
    student, finder, staff = [
        create_account(store, name, email, password, staff=role) for name, email, role in DEMO_ACCOUNTS
    ]
    save_search(store, student, {"q": "earbuds", "kind": "Found", "location": "Student Union"})
    today = campus_date()

    def add(kind, title, description, category, item_type, place, days, owner, *, image=None, **fields):
        return store.create_item(dict(kind=kind, title=title, description=description, category=category,
                                      item_type=item_type, location=place, report_date=(today-timedelta(days=days)).isoformat(),
                                      **fields), photo(image) if image else [], account_id=owner)

    lost = add("Lost", "Red trail bottle", "Matte red bottle with a black loop lid and crescent sticker.",
               "Drinkware", "Water Bottle", "Library", 1, student, image="demo/trail-lost", brand="Sierra", color="Red")
    found = add("Found", "Red trail bottle with black lid", "Matte red bottle with crescent sticker near the library.",
                "Drinkware", "Water Bottle", "Library", 0, finder, image="demo/trail-found", brand="Sierra", color="Red", custody="With finder",
                private_details="Fictional demo clue: small engraving under the lid.")
    earbuds = add("Found", "Black wireless earbuds", "Black earbuds in a compact charging case.",
                 "Electronics", "Earbuds", "Student Union", 0, staff, image="demo/buds-found", color="Black", custody="Staff intake")
    backpack = add("Found", "Navy canvas backpack with front zip", "Canvas backpack with a fabric zipper pull.",
                   "Bags", "Backpack", "Engineering Building", 1, staff, image="demo/navy-backpack", color="Blue", custody="Staff intake")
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
    receipts = [(earbuds, "Student Union", "Demo cabinet A2"), (backpack, "Engineering Building", "Demo shelf B1"),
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

    def claim(item, explanation, linked=None):
        return store.submit_claim(item["id"], dict(name="Demo Student",contact="student@example.test",
                explanation=explanation), account_id=student, lost_item_id=linked)["id"]

    claim(keys, "The shorter key has a small filed mark beside the hole.")
    question = claim(earbuds, "There is a small scratch on the charging case hinge.")
    awaiting = claim(pickup, "The adjustment strap has a small sewn marker on the inside.")
    completed = claim(returned, "The inside cover has a small constellation drawn in pencil.")
    assert change_claim(store, question, "request", "What color is the mark inside the case?", staff)
    assert change_claim(store, awaiting, "approve", "Fictional demo pickup: check in at the demonstration desk.", staff)
    assert change_claim(store, completed, "approve", "Fictional demo pickup coordinated by the reviewer.", staff)
    assert change_claim(store, completed, "collect", actor=staff)
    return store, {"student":student,"finder":finder,"staff":staff,"lost":lost["id"],"found":found["id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True, help="A new file for fictional examples only")
    args = parser.parse_args()
    password = secrets.token_urlsafe(16)
    populate(args.database.expanduser().resolve(), password)
    print("Fictional demo logins: student@example.test, finder@example.test, staff@example.test")
    print(f"Password for this disposable demo only: {password}")


if __name__ == "__main__":
    main()
