"""Release coverage for migration, public search, tracking, and reviewer workflows."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import sqlite3

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.campus import campus_date
from app.analytics import dashboard_data
from app.init_db import initialize_database
from app.init_db import columns
from app.storage import SCHEMA_VERSION, PROJECT_ROOT, SQLiteStore, connect
from tests.support import signed_in
from app.workspace import change_claim
from app.claim_tracking import new_receipt


def report(kind="Found", **overrides):
    return dict(title="Blue Atlas notebook", description="Canvas cover with a crescent stamp.",
                kind=kind, category="Other", item_type="Notebook", location="Malcolm A. Love Library",
                report_date=campus_date().isoformat(), contact_email="finder@example.test") | overrides


def claim(index=1):
    return dict(name=f"Demo Claimant {index}", contact=f"claim{index}@example.test",
                explanation="There is a tiny penciled moon on the last page.")


def csrf(client):
    with client.session_transaction() as session:
        return session["csrf_token"]


@pytest.fixture
def store(tmp_path):
    return SQLiteStore(initialize_database(tmp_path / "demo.sqlite3", seed_demo=False))


def test_fts_filters_pagination_and_updates(store):
    app = create_app(store)
    client = app.test_client()
    for index in range(25):
        store.create_item(report(title=f"Blue Atlas notebook {index:02}", brand="Átlas"))
    store.create_item(report(kind="Lost", title="Blue Atlas notebook lost"))
    current = campus_date().isoformat()
    url = f"/items?q=library+atlas+noteb&kind=Found&status=Open&from={current}&to={current}&sort=oldest"
    first = client.get(url).data
    second = client.get(url + "&page=2").data
    third = client.get(url + "&page=3").data
    assert b"Blue Atlas notebook 00" in first and b"Blue Atlas notebook 12" not in first
    assert b"Blue Atlas notebook 12" in second and b"Blue Atlas notebook 24" in third
    assert b"Blue Atlas notebook lost" not in first
    assert b"start date must be" in client.get("/items?from=2025-12-01&to=2025-01-01").data
    assert client.get("/items?q=%22%27%20OR%20%2A").status_code == 200
    with store.connection() as db:
        db.execute("UPDATE items SET title = 'Purple portfolio' WHERE id = 1")
        db.execute("UPDATE locations SET name = 'Main Library' WHERE name = 'Malcolm A. Love Library'")
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert [item["id"] for item in store.list_items({"q": "purple main library"})] == [1]
    assert not store.list_items({"q": "finder example"})
    store.set_item_visibility(1, "Hidden")
    assert not store.list_items({"q": "purple"})
    with store.connection() as db:
        db.execute("UPDATE items SET visibility = 'Visible' WHERE id = 1")
        db.execute("DELETE FROM items WHERE id = 26")
    assert not store.list_items({"q": "atlas", "kind": "Lost"})


def test_private_code_tracks_across_browsers_and_audits_review(store):
    app = create_app(store)
    original = app.test_client()
    newcomer = app.test_client()
    item = store.create_item(report())
    code, digest = new_receipt()
    store.submit_claim(item["id"], claim(), receipt_digest=digest)
    with store.connection() as db:
        assert db.execute("SELECT digest FROM claim_receipts").fetchone()[0] == sha256(code.encode()).hexdigest()
    track = "/claims/track"
    assert b"Blue Atlas notebook" not in newcomer.get(track).data
    assert newcomer.post(track, data={"code": code}).status_code == 400
    assert newcomer.post(track, data={"code": "x" * 43, "csrf_token": csrf(newcomer)}).status_code == 400
    assert newcomer.post(track, data={"code": code, "csrf_token": csrf(newcomer)}).location == track
    assert b"Submitted" in newcomer.get(track).data
    claim_id = store.list_claims()[0]["id"]
    assert store.review_claim(claim_id, "approve")
    latest = newcomer.get(track)
    assert b"Awaiting collection" in latest.data and b"claim1@example.test" not in latest.data
    assert b"tiny penciled moon" not in latest.data
    newcomer.post("/claims/forget", data={"csrf_token": csrf(newcomer)})
    assert b"Blue Atlas notebook" not in newcomer.get(track).data
    assert store.get_item(item["id"])["status"] == "Open"
    assert change_claim(store, claim_id, "collect", "Described hidden details correctly")
    assert store.get_item(item["id"])["status"] == "Returned"


def test_duplicate_report_submission_does_not_write_a_second_row(store):
    client = signed_in(create_app(store).test_client(),store)
    client.get("/items/new")
    data = report() | {"csrf_token": csrf(client)}
    assert client.post("/items/new", data=data).status_code == 302
    assert client.post("/items/new", data=data).status_code == 409
    assert len(store.list_items()) == 1


def test_hidden_claim_integrity_and_accurate_analytics(store):
    item = store.create_item(report())
    store.create_item(report("Lost", report_date="2020-01-01"))
    first = store.submit_claim(item["id"], claim())["id"]
    second = store.submit_claim(item["id"], claim(2))["id"]
    store.set_item_visibility(item["id"], "Hidden")
    assert store.submit_claim(item["id"], claim(3)) is None
    assert not store.review_claim(first, "approve")
    with store.connection() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("""UPDATE claims SET stage = 'Awaiting collection',
                          collection_instructions = 'Pick up at the desk' WHERE id = ?""", (first,))
    store.set_item_visibility(item["id"], "Visible")
    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(lambda key: store.review_claim(key, "approve"), (first, second)))
    assert outcomes.count(True) == 1
    winner = first if outcomes[0] else second
    assert change_claim(store, winner, "collect", "Described hidden details correctly")

    current = campus_date().isoformat()
    utc_today = datetime.now(UTC).date().isoformat()
    stats = dashboard_data(store, min(current, utc_today), max(current, utc_today))
    assert stats["reports"]["total"] == stats["reports"]["found"] == stats["reports"]["returned"] == 1
    assert stats["return_rate"] == 100
    assert stats["claims"]["Collected"] == stats["claims"]["Rejected"] == 1
    assert {"Awaiting collection", "Collected", "Rejected", "Hidden", "Visible"} <= {row["action"] for row in stats["activity"]}
    assert [dict(row) for row in stats["breakdowns"]["location"]] == [{"label": "Malcolm A. Love Library", "amount": 1}]
    assert dashboard_data(store, "2000-01-01", "2000-02-01")["return_rate"] is None


def test_admin_analytics_requires_login_and_sets_privacy_headers(store, monkeypatch):
    monkeypatch.setenv("FINDIT_PUBLIC", "1")
    monkeypatch.setenv("SECRET_KEY", "fictional-test-secret")
    monkeypatch.setenv("PRESENTER_PASSWORD_HASH", generate_password_hash("Fictional password"))
    client = create_app(store).test_client()
    origin = "https://finditsdsu.pythonanywhere.com"
    response = client.get("/admin", base_url=origin)
    assert response.status_code == 302
    assert client.head("/admin", base_url=origin).status_code == 302
    assert "no-store" in response.headers["Cache-Control"]
    client.get(response.location, base_url=origin)
    with client.session_transaction(base_url=origin) as session:
        token = session["csrf_token"]
    client.post("/admin/login", base_url=origin, data={"csrf_token": token, "password": "Fictional password"})
    response = client.get("/admin", base_url=origin)
    assert response.status_code == 200
    assert b"Recent administrative activity" in response.data
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Strict-Transport-Security"]


def test_v8_migration_backup_preserves_wal_data_and_is_repeatable(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    with closing(connect(db_path)) as legacy:
        legacy.execute("PRAGMA journal_mode = WAL")
        legacy.executescript((PROJECT_ROOT / "database/schema.sql").read_text(encoding="utf-8"))
        legacy.executescript("""
            PRAGMA user_version = 8;
            INSERT INTO users VALUES (1, 'Fictional Reporter', 'reporter@example.test');
            INSERT INTO categories VALUES (1, 'Bags');
            INSERT INTO locations VALUES (1, 'Library');
            INSERT INTO items(id,reporter_id,category_id,location_id,title,description,kind,report_date)
            VALUES (1,1,1,1,'Canvas schoolbag','Two patches and a side pocket.','Found','2025-01-01');
            INSERT INTO claims(item_id,claimant_id,explanation) VALUES (1,1,'Has a hidden pencil mark.');
        """)
        initialize_database(db_path)
    [backup] = list(tmp_path.glob("legacy.sqlite3.before-v8-*.sqlite3"))
    with closing(connect(backup)) as before, closing(connect(db_path)) as after:
        assert before.execute("PRAGMA user_version").fetchone()[0] == 8
        assert after.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        for table in ("items", "claims"):
            # Migration 013 retires claims.status (its value lives on in claims.stage),
            # so compare every column the two versions share.
            shared = sorted(set(columns(before, table)) & set(columns(after, table)))
            assert "status" not in columns(after, "claims")
            query = f"SELECT {', '.join(shared)} FROM {table} ORDER BY id"
            assert [tuple(row) for row in before.execute(query)] == [tuple(row) for row in after.execute(query)]
        assert after.execute("SELECT stage FROM claims WHERE id = 1").fetchone()[0] == "Submitted"
        assert not after.execute("PRAGMA foreign_key_check").fetchall()
    assert SQLiteStore(db_path).list_items({"q": "canvas patches"})[0]["id"] == 1
    initialize_database(db_path)
    assert list(tmp_path.glob("legacy.sqlite3.before-v8-*.sqlite3")) == [backup]
