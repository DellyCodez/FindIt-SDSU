"""Known fictional pairs and safe upgrade checks for possible matches."""

from contextlib import closing
from datetime import timedelta

from app import create_app
from app.campus import campus_date
from app.init_db import initialize_database
from tests.support import signed_in
from app.workspace import change_claim
from app.matching import possible_matches, words
from app.storage import SQLiteStore, connect


def _account_id(store, email="tester@example.test"):
    with store.connection() as db:
        db.execute("""INSERT OR IGNORE INTO accounts(name, email, password_hash)
                   VALUES ('Fictional Tester', ?, 'unused')""", (email,))
        return db.execute("SELECT id FROM accounts WHERE email = ?", (email,)).fetchone()[0]


def report(store, kind, title, description, category="Drinkware", location="Malcolm A. Love Library", days_ago=0, **attributes):
    account_id = attributes.pop("account_id", None) or _account_id(store)
    return store.create_item(dict(
        kind=kind, title=title, description=description,
        category=category, location=location,
        report_date=(campus_date() - timedelta(days=days_ago)).isoformat(),
        **attributes), account_id=account_id)


# ==============================================================================
# SECTION: STRING PARSING & TOKENIZATION
# ==============================================================================

# Parsing: verifies that stopwords, demo labels, and long synthetic numbers are excluded from matching word sets.
def test_match_explanations_ignore_demo_labels_and_long_generated_numbers():
    assert words("Fictional demo bottle 1792298462624 with crescent sticker") == {"crescent", "sticker"}


# ==============================================================================
# SECTION: ATTRIBUTE BOUNDARIES & MODEL MATCHING
# ==============================================================================

# Boundary: verifies that structured phone matching correctly isolates exact model and excludes generic cases or earbuds.
def test_structured_phone_matching_rejects_earbuds_and_generic_case(tmp_path):
    path = initialize_database(tmp_path / "phone.sqlite3")
    store = SQLiteStore(path)
    lost = report(store, "Lost", "iPhone 14 Pro Max", "Black phone with a chipped camera ring and crescent sticker.",
                  category="Electronics", item_type="Smartphone", brand="Apple", model="iPhone 14 Pro Max", color="Black")
    earbuds = report(store, "Found", "Black earbuds in case", "Black case with a crescent sticker near the library.",
                     category="Electronics", item_type="Earbuds", color="Black")
    unrelated = report(store, "Found", "Black iPhone", "Black case with a plain protective cover.",
                       category="Electronics", item_type="Smartphone", brand="Apple", color="Black")
    correct = report(store, "Found", "iPhone 14 Pro Max", "Black phone with chipped camera ring and crescent sticker.",
                     category="Electronics", item_type="Smartphone", brand="Apple", model="iPhone 14 Pro Max", color="Black")
    wrong_model = report(store, "Found", "iPhone 13 Pro Max", "Black phone with a chipped camera ring and crescent sticker.",
                         category="Electronics", item_type="Smartphone", brand="Apple", model="iPhone 13 Pro Max", color="Black")
    matches = possible_matches(SQLiteStore(path), lost, limit=10)
    assert [match["item"]["id"] for match in matches] == [correct["id"]]
    assert earbuds["id"] not in [match["item"]["id"] for match in matches]
    assert unrelated["id"] not in [match["item"]["id"] for match in matches]
    assert wrong_model["id"] not in [match["item"]["id"] for match in matches]
    assert "Matching model: iPhone 14 Pro Max" in matches[0]["reasons"]
    assert all("probability" not in reason.lower() for reason in matches[0]["reasons"])


# ==============================================================================
# SECTION: HEURISTIC RANKING & FALSE-LEAD EXCLUSION
# ==============================================================================

# Heuristics: verifies score explanations, category/location weights, and exclusion of stale or opposite-category items.
def test_known_pair_reasons_and_false_leads(tmp_path):
    path = initialize_database(tmp_path / "matching.sqlite3")
    store = SQLiteStore(path)
    lost = store.get_item(1)  # fictional red water bottle in Library
    found = report(store, "Found", "Red water bottle",
                   "A matte red bottle with a dark loop lid.")
    report(store, "Found", "Blue water bottle",
           "A blue bottle with a silver lid.")
    report(store, "Found", "Red water bottle",
           "A matte red bottle found long before the loss.", days_ago=80)
    report(store, "Found", "Red water bottle",
           "A matte red bottle in another category.", category="Other")
    report(store, "Lost", "Red water bottle",
           "Another lost red bottle near the library.")

    matches = possible_matches(store, lost)
    assert [match["item"]["id"] for match in matches] == [found["id"]]
    # 55 is the notification/staff cut-off, so this text-only known pair still alerts.
    assert matches[0]["score"] >= 55
    assert "Same category" in matches[0]["reasons"]
    assert "Same location" in matches[0]["reasons"]
    assert "red" in matches[0]["reasons"][-1]
    reverse = possible_matches(store, found)
    assert lost["id"] in [match["item"]["id"] for match in reverse]
    assert all(match["item"]["kind"] == "Lost" for match in reverse)
    assert [match["item"]["id"] for match in possible_matches(SQLiteStore(path), lost)] == [found["id"]]

    page = create_app(store).test_client().get(f"/items/{lost['id']}")
    assert b"Possible matches" in page.data
    assert b"Red water bottle" in page.data
    assert b"Compare reports" in page.data
    assert b"proof of ownership" in page.data


# Edge case: verifies ranking order when multiple items share attributes, and ensures approved/returned items stop matching.
def test_public_evidence_ranking_returned_items_and_private_claims(tmp_path):
    store = SQLiteStore(initialize_database(tmp_path / "ranking.sqlite3"))
    lost = report(store, "Lost", "Purple jacket with moon patch",
                  "Purple jacket with an embroidered moon patch and orange zipper.",
                  category="Clothing", days_ago=20)
    best = report(store, "Found", "Purple jacket with moon patch",
                  "Purple jacket with a moon patch and orange zipper.",
                  category="Clothing", days_ago=19)
    away = report(store, "Found", "Purple jacket with moon patch",
                  "Purple jacket with a moon patch and orange zipper.",
                  category="Clothing", location="Campus Green", days_ago=19)
    later = report(store, "Found", "Purple jacket with moon patch",
                  "Purple jacket with a moon patch and orange zipper.",
                  category="Clothing", days_ago=0)
    color_only = report(store, "Found", "Purple scarf",
                        "Purple wool scarf with tassels.",
                        category="Clothing", days_ago=19)
    report(store, "Lost", "Purple jacket with moon patch",
           "Purple jacket with a moon patch and orange zipper.",
           category="Clothing", days_ago=19)

    matches = possible_matches(store, lost, limit=10)
    by_id = {match["item"]["id"]: match for match in matches}
    assert best["id"] == matches[0]["item"]["id"]
    assert set(by_id) == {best["id"], away["id"], later["id"]}
    assert by_id[best["id"]]["score"] > by_id[away["id"]]["score"]
    assert by_id[best["id"]]["score"] > by_id[later["id"]]["score"]
    assert "Same location" in by_id[best["id"]]["reasons"]
    assert "Same location" not in by_id[away["id"]]["reasons"]
    assert "Dates close together" not in by_id[later["id"]]["reasons"]
    assert color_only["id"] not in by_id
    assert all(match["item"]["kind"] == "Found" for match in matches)
    assert all(match["item"]["kind"] == "Lost" for match in possible_matches(store, best))

    private_detail = "A stitched name hidden under the inside collar."
    claim = store.submit_claim(best["id"], dict(
        name="Fictional Claimant", contact="claimant@example.test",
        explanation=private_detail), account_id=_account_id(store, "claimant@example.test"))
    client = create_app(store).test_client()
    assert private_detail.encode() not in client.get(f"/items/{lost['id']}").data
    assert private_detail.encode() not in client.get(f"/items/{best['id']}").data
    reviewer = signed_in(client, store, email="reviewer@example.test", staff=True)
    assert private_detail.encode() in reviewer.get(f"/admin/claims/{claim['id']}").data
    assert store.review_claim(claim["id"], "approve")
    assert store.get_item(best["id"])["status"] == "Open"
    assert change_claim(store, claim["id"], "collect", "Described hidden details correctly")
    assert store.get_item(best["id"])["status"] == "Returned"
    assert best["id"] not in [m["item"]["id"] for m in possible_matches(store, lost, limit=10)]
    assert possible_matches(store, store.get_item(best["id"])) == []


# Networking & Query: verifies sorting filters (newest, oldest, relevance) and query parameter handling.
def test_relevance_sort_and_active_filters(tmp_path):
    store = SQLiteStore(initialize_database(tmp_path / "sort.sqlite3"))
    older = report(store, "Lost", "Canvas camera pouch",
                   "A canvas pouch used for my camera.", days_ago=10)
    newer = report(store, "Lost", "Black tote bag",
                   "A black tote bag carrying a camera pouch.", days_ago=0)
    assert [item["id"] for item in store.list_items({"q": "camera", "sort": "oldest"})] == [older["id"], newer["id"]]
    assert [item["id"] for item in store.list_items({"q": "camera", "sort": "newest"})] == [newer["id"], older["id"]]
    assert [item["id"] for item in store.list_items({"q": "camera", "sort": "relevance"})] == [older["id"], newer["id"]]
    page = create_app(store).test_client().get("/items?q=camera&kind=Lost&sort=relevance")
    assert b"Showing:" in page.data
    assert b"Best match" in page.data
    assert page.data.index(b"Canvas camera pouch") < page.data.index(b"Black tote bag")


# ==============================================================================
# SECTION: SCHEMA MIGRATION & BACKWARD COMPATIBILITY
# ==============================================================================

