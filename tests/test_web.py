"""Web flow and SQLite integration checks for the local demonstration app."""

from datetime import date
from contextlib import closing
import sqlite3

import pytest

from app import create_app
from app.campus import campus_date
from app.init_db import initialize_database
from app.storage import SQLiteStore, connect
from tests.support import signed_in
from app.workspace import change_claim, create_account


def client_and_store(tmp_path):
    path = initialize_database(tmp_path / "findit.sqlite3")
    store = SQLiteStore(path)
    app = create_app(store)
    app.config.update(TESTING=True)
    return signed_in(app.test_client(), store, staff=True), store, path


def token(client):
    client.get("/")
    with client.session_transaction() as session:
        return session["csrf_token"]


# ==============================================================================
# SECTION: NETWORKING & ROUTE ACCESSIBILITY
# ==============================================================================

# Networking: verifies all GET routes return 200, missing resources return 404, and search filtering works.
def test_pages_and_filters(tmp_path):
    client, _, _ = client_and_store(tmp_path)
    for path in ("/", "/items", "/items/new", "/items/1", "/items/2/claim", "/review/claims"):
        assert client.get(path).status_code == 200
    assert client.get("/items/999").status_code == 404
    assert client.get("/items/1/claim").status_code == 404
    page = client.get("/items?q=earbuds&kind=Found&category=Electronics&location=Conrad+Prebys+Aztec+Student+Union")
    assert b"Black wireless earbuds" in page.data
    assert b"Red water bottle" not in page.data
    assert b"No items found" in client.get("/items?q=unfindable").data


# ==============================================================================
# SECTION: SECURITY & PRIVACY CONTROLS
# ==============================================================================

# Security: verifies reporter email redaction from public pages, private claim details only for reviewers, and CSRF protection.
def test_technical_report_is_linked_and_served_as_pdf(tmp_path):
    client, _, _ = client_and_store(tmp_path)
    report_path = "/static/docs/phase1-technical-report.pdf"
    resources = client.get("/resources")
    assert resources.status_code == 200
    assert resources.data.count(f'href="{report_path}"'.encode()) == 1
    response = client.get(report_path)
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF-")


def test_report_claim_review_journey_and_privacy(tmp_path):
    client, store, path = client_and_store(tmp_path)
    csrf = token(client)
    baseline = len(store.list_items())
    assert client.post("/items/new", data={"title": "Bad", "csrf_token": csrf}).status_code == 200
    assert len(store.list_items()) == baseline
    report = dict(csrf_token=csrf, kind="Found", title="Striped umbrella",
                  description="Navy and cream stripes with a wooden handle.",
                  category="Other", item_type="Other", location="Malcolm A. Love Library", report_date=campus_date().isoformat(),
                  contact_email="private-reporter@example.test")
    response = client.post("/items/new", data=report, follow_redirects=True)
    assert response.status_code == 200
    assert b"Striped umbrella" in response.data
    assert len(store.list_items()) == baseline + 1
    assert b"Striped umbrella" in client.get("/items?q=umbrella&kind=Found").data
    item_id = store.list_items({"q": "umbrella"})[0]["id"]
    assert b"private-reporter@example.test" not in client.get(f"/items/{item_id}").data
    assert b"private-reporter@example.test" not in client.get("/items?q=umbrella").data
    claimant = signed_in(create_app(store).test_client(),store,email="claimant@example.test")
    claim = dict(csrf_token=token(claimant), explanation="The handle has a tiny star etched near the base.")
    response = claimant.post(f"/items/{item_id}/claim", data=claim, follow_redirects=True)
    assert response.status_code == 200
    assert b"already have an active claim" in claimant.post(f"/items/{item_id}/claim", data=claim).data
    competing = signed_in(create_app(store).test_client(),store,email="competitor@example.test")
    assert competing.post(f"/items/{item_id}/claim",data={**claim,"csrf_token":token(competing)}).status_code == 303
    assert b"tiny star" not in client.get(f"/items/{item_id}").data
    detail = client.get("/admin/claims/1").data
    assert b"tiny star" in detail and b"private-reporter@example.test" in detail
    assert client.post("/review/claims/1",data={"csrf_token":csrf,"action":"approve","message":"Collect at the demo desk."}).status_code == 303
    assert store.get_item(item_id)["recovery_status"] == "Awaiting collection"
    assert store.get_item(item_id)["status"] == "Open"
    assert client.post("/review/claims/1",data={"csrf_token":csrf,"action":"collect","handover":"yes","verification":"Described hidden details correctly"}).status_code == 303
    assert store.get_item(item_id)["status"] == "Returned"
    assert [claim["status"] for claim in store.list_claims()] == ["Rejected","Collected"]
    assert client.get(f"/items/{item_id}/claim").status_code == 404
    # A new app/store instance reads the same reports and review decisions.
    restarted = SQLiteStore(path)
    assert restarted.get_item(item_id)["status"] == "Returned"
    assert len(restarted.list_claims()) == 2
    new_app = create_app(restarted)
    assert b"Striped umbrella" in new_app.test_client().get("/items?q=umbrella").data


# ==============================================================================
# SECTION: BOUNDARY & VALIDATION EDGE CASES
# ==============================================================================

# Boundary: verifies rejection of wrong CSRF token, future dates, exposed contact info in descriptions, and bad emails.
def test_bad_input_and_csrf_rejected(tmp_path):
    client, store, _ = client_and_store(tmp_path)
    csrf = token(client)
    baseline = len(store.list_items())
    assert client.post("/items/new", data={"csrf_token": "wrong"}).status_code == 400
    invalid_report = client.post("/items/new", data=dict(csrf_token=csrf, kind="Lost", title="Future item",
        description="A made up item description", category="Other", location="Malcolm A. Love Library",
        report_date="2999-01-01"))
    assert invalid_report.status_code == 200
    assert b'aria-invalid="true"' in invalid_report.data
    assert b"Please check the highlighted fields" in invalid_report.data
    assert len(store.list_items()) == baseline
    exposed_contact = client.post("/items/new", data=dict(csrf_token=csrf, kind="Lost",
        title="Fictional item", description="Call 619-555-0123 to find this item.",
        category="Other", item_type="Other", location="Malcolm A. Love Library", report_date=campus_date().isoformat()))
    assert b"Keep email addresses and phone numbers out of public details" in exposed_contact.data
    assert len(store.list_items()) == baseline
    compact_date = client.post("/items/new", data=dict(csrf_token=csrf, kind="Lost",
        title="Invalid date format", description="This fictional report has a compact date.",
        category="Other", location="Malcolm A. Love Library", report_date=campus_date().strftime("%Y%m%d")))
    assert compact_date.status_code == 200
    assert b"Choose a valid date" in compact_date.data
    assert len(store.list_items()) == baseline
    invalid_claim = client.post("/items/2/claim", data=dict(csrf_token=csrf, name="A",
        contact="not-an-email", explanation="too short"))
    assert invalid_claim.status_code == 200
    assert b'aria-invalid="true"' in invalid_claim.data
    assert store.list_claims() == []


# ==============================================================================
# SECTION: PERSISTENCE & DATA SURVIVABILITY
# ==============================================================================

# Persistence: verifies that reports and rejected claims survive full server/store restarts without data loss.
def test_lost_report_and_rejected_claim_survive_restart(tmp_path):
    client, store, path = client_and_store(tmp_path)
    csrf = token(client)
    response = client.post("/items/new", data=dict(
        csrf_token=csrf, kind="Lost", title="Purple pencil pouch",
        description="Small canvas pouch with a silver zipper.",
        category="Other", item_type="Other", location="Malcolm A. Love Library", report_date=campus_date().isoformat(),
    ), follow_redirects=True)
    assert response.status_code == 200
    lost_id = store.list_items({"q": "pencil pouch"})[0]["id"]
    assert store.get_item(lost_id)["kind"] == "Lost"
    assert client.get(f"/items/{lost_id}/claim").status_code == 404
    assert b"Purple pencil pouch" in client.get("/items?q=pencil&kind=Lost&location=Malcolm+A.+Love+Library").data

    assert client.post("/items/2/claim", data=dict(
        csrf_token=csrf, name="Fictional Student", contact="student@example.test",
        explanation="There is a white scratch on the inside of the case.",
    )).status_code == 303
    claim_id = store.list_claims()[0]["id"]
    assert client.post(f"/review/claims/{claim_id}", data={
        "csrf_token": csrf, "action": "reject",
    }).status_code == 303
    restarted = SQLiteStore(path)
    assert restarted.get_item(lost_id)["title"] == "Purple pencil pouch"
    assert restarted.get_item(2)["status"] == "Open"
    assert restarted.list_claims()[0]["status"] == "Rejected"


# ==============================================================================
# SECTION: DIRECT SQL CONSTRAINTS & CONCURRENCY
# ==============================================================================

# Integrity: verifies SQLite foreign keys pragma, direct invalid inserts, and trigger rollbacks on direct SQL operations.
def test_database_constraints_and_repeatable_setup(tmp_path):
    client, store, path = client_and_store(tmp_path)
    baseline = len(store.list_items())
    initialize_database(path)
    assert len(store.list_items()) == baseline  # setup preserves existing reports
    with closing(connect(path)) as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO items(account_id, category_id, location_id, title,
                                  description, kind, report_date)
                VALUES (99999, 1, 1, 'Invalid item', 'This report has no reporter.',
                        'Lost', '2026-10-17')
            """)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO items(account_id, category_id, location_id, title,
                                  description, kind, report_date)
                VALUES (1, 1, 1, 'Invalid item', 'This report has a bad status.',
                        'Borrowed', '2026-10-17')
            """)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO claims(item_id, account_id, explanation)
                VALUES (1, 1, 'A lost report cannot be claimed.')
            """)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO claims(item_id, account_id, explanation)
                VALUES (99999, 1, 'This report does not exist at all.')
            """)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO items(account_id, category_id, location_id, title,
                                  description, kind, status, report_date)
                VALUES (1, 1, 1, 'Invalid item', 'This report starts as returned.',
                        'Found', 'Returned', '2026-10-17')
            """)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO items(account_id, category_id, location_id, title,
                                  description, kind, report_date)
                VALUES (1, 1, 1, 'Invalid item', 'This report has an invalid date.',
                        'Found', '2026-02-30')
            """)
    demo_id = create_account(store, "Demo Student", "demo@example.test", "unused")
    second_id = create_account(store, "Second Student", "second@example.test", "unused")
    third_id = create_account(store, "Third Student", "third@example.test", "unused")
    store.submit_claim(2, dict(name="Demo Student", contact="demo@example.test",
                               explanation="A small silver mark is inside the case."), account_id=demo_id)
    store.submit_claim(2, dict(name="Second Student", contact="second@example.test",
                               explanation="A small star is scratched inside the case."), account_id=second_id)
    assert store.review_claim(1,"approve")
    assert not store.review_claim(2,"approve")
    assert change_claim(store, 1, "collect", "Described hidden details correctly")
    assert not store.review_claim(1, "approve")
    assert store.submit_claim(2, dict(name="Third Student", contact="third@example.test",
                                      explanation="A returned item cannot be claimed."), account_id=third_id) is None
    with closing(connect(path)) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("UPDATE items SET kind = 'Lost' WHERE id = 2")
        assert connection.execute("SELECT status FROM items WHERE id = 2").fetchone()[0] == "Returned"
        assert connection.execute("SELECT stage FROM claims WHERE id = 2").fetchone()[0] == "Rejected"
        for sql in ("UPDATE claims SET item_id = 4 WHERE id = 1",
                    "DELETE FROM claims WHERE id = 1",
                    "INSERT INTO claims(item_id, account_id, explanation) VALUES (2,1,'A returned item cannot be claimed.')"):
            with pytest.raises(sqlite3.IntegrityError):
                connection.execute(sql)
