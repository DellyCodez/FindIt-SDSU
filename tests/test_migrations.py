"""Setting up and upgrading the database must never lose or reset data.

tests/fixtures/v12_demo.sqlite3 was made by the phase-2-polish code (schema version 12)
with tools/demo_overhaul.py, so it is a real, populated version 12 file: fictional
accounts, reports, claims, photos, evidence, inventory, messages and a recovery.
"""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import shutil
import sqlite3

import pytest

from app import init_db
from app.init_db import SchemaError, initialize_database, schema_problems
from app.storage import SCHEMA_VERSION, SQLiteStore, connect
from tests.legacy_fixture import RENAMED_IN_013

FIXTURE = Path(__file__).parent / "fixtures" / "v12_demo.sqlite3"
KEPT = ("accounts", "users", "items", "claims", "item_photos", "claim_photos", "claim_evidence",
        "claim_answers", "item_checks", "claim_messages", "notifications", "inventory",
        "inventory_events", "recoveries", "claim_events", "ownership_disputes",
        "claim_verifications", "claim_receipts", "saved_searches", "categories", "locations")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def rows(connection, table):
    cursor = connection.execute(f"SELECT * FROM {table} ORDER BY rowid")
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


@pytest.fixture
def v12(tmp_path):
    path = tmp_path / "findit.sqlite3"
    shutil.copy(FIXTURE, path)
    return path


def test_a_new_database_is_version_13_and_matches_the_reference_schema(tmp_path):
    path = initialize_database(tmp_path / "new.sqlite3", seed_demo=False)
    with closing(connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 13
        assert schema_problems(db) == []
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert "status" not in {row[1] for row in db.execute("PRAGMA table_info(claims)")}
        assert "area" in {row[1] for row in db.execute("PRAGMA table_info(items)")}


def test_upgrading_a_populated_version_12_file_keeps_every_record(v12):
    with closing(connect(v12)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 12
        before = {table: rows(db, table) for table in KEPT}
    initialize_database(v12)
    [backup] = list(v12.parent.glob("findit.sqlite3.before-v12-*.sqlite3"))
    with closing(connect(backup)) as copy:
        assert copy.execute("PRAGMA user_version").fetchone()[0] == 12
        assert {table: rows(copy, table) for table in KEPT} == before
    with closing(connect(v12)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 13
        assert schema_problems(db) == []
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        for table in KEPT:
            after = rows(db, table)
            if table == "locations":
                # Same ids, full names. New directory buildings are added after the old rows.
                assert [dict(row, name=RENAMED_IN_013.get(row["name"], row["name"])) for row in before[table]] \
                    == after[:len(before[table])]
                continue
            assert len(after) == len(before[table]), table
            for old, new in zip(before[table], after):
                old = {key: value for key, value in old.items() if not (table == "claims" and key == "status")}
                assert {key: new[key] for key in old} == old, (table, old.get("id"))
        # The old approved/pending column is gone, but every decision is still recorded in stage.
        assert {row["stage"] for row in rows(db, "claims")} >= {"Awaiting collection", "Collected", "Submitted"}
        # The search index was rebuilt for the renamed buildings.
        hits = db.execute("""SELECT count(*) FROM report_search WHERE report_search MATCH '"Malcolm"'""").fetchone()[0]
        assert hits == db.execute("""SELECT count(*) FROM items i JOIN locations l ON l.id = i.location_id
                                     WHERE l.name = 'Malcolm A. Love Library'""").fetchone()[0] > 0
    store = SQLiteStore(v12)
    assert store.list_items({"q": "AirPods", "location": "Malcolm A. Love Library"})
    # Running setup again is a no-op: no second backup, no duplicated rows.
    initialize_database(v12)
    assert len(list(v12.parent.glob("findit.sqlite3.before-v*.sqlite3"))) == 1
    with closing(connect(v12)) as db:
        assert len(rows(db, "items")) == len(before["items"])


def test_the_rebuild_only_version_3_layout_is_refused_and_left_untouched(tmp_path):
    """Andy's branch stamped a different schema as version 3. It must not be 'upgraded'."""
    path = tmp_path / "andy.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, email TEXT, password_hash TEXT, role TEXT);
            CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE locations (id INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE items (id INTEGER PRIMARY KEY, account_id INTEGER, category_id INTEGER,
                                location_id INTEGER, area TEXT, title TEXT, description TEXT, kind TEXT,
                                status TEXT, report_date TEXT);
            INSERT INTO accounts VALUES (1, 'Demo Reporter', 'reporter@example.test', '!', 'member');
            INSERT INTO items VALUES (1, 1, 1, 1, NULL, 'Red bottle', 'Matte red bottle.', 'Lost', 'Open', '2026-12-01');
            PRAGMA user_version = 3;
        """)
    before = digest(path)
    with pytest.raises(SchemaError, match="rebuild-only"):
        initialize_database(path)
    assert digest(path) == before
    assert not list(tmp_path.glob("andy.sqlite3.before-*"))


@pytest.mark.parametrize("setup", [
    "CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT);",            # someone else's file
    "CREATE TABLE notes (id INTEGER PRIMARY KEY); PRAGMA user_version = 99;",  # from the future
])
def test_unknown_databases_are_refused_and_left_untouched(tmp_path, setup):
    path = tmp_path / "other.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(setup)
    before = digest(path)
    with pytest.raises(SchemaError):
        initialize_database(path)
    assert digest(path) == before


def test_a_failed_upgrade_rolls_back_to_the_original_version_12_file(v12):
    """Something already named like a 013 index makes the migration fail halfway through."""
    with closing(connect(v12)) as db:
        db.execute("CREATE INDEX idx_claims_lost_item ON claims(lost_item_id)")
        tables_before = {table: rows(db, table) for table in KEPT}
    with pytest.raises(sqlite3.OperationalError, match="already exists"):
        initialize_database(v12)
    with closing(connect(v12)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 12
        assert "status" in {row[1] for row in db.execute("PRAGMA table_info(claims)")}
        assert "area" not in {row[1] for row in db.execute("PRAGMA table_info(items)")}
        assert {table: rows(db, table) for table in KEPT} == tables_before


def test_rows_the_new_rules_would_reject_stop_the_upgrade_before_anything_changes(v12):
    with closing(connect(v12)) as db:
        db.execute("UPDATE items SET observed_time = '9:5am' WHERE id = 1")
    before = digest(v12)
    with pytest.raises(SchemaError, match="observed time"):
        initialize_database(v12)
    assert digest(v12) == before
    assert not list(v12.parent.glob("findit.sqlite3.before-*"))


def test_an_old_sqlite_is_refused_instead_of_half_upgrading(v12, monkeypatch):
    monkeypatch.setattr(init_db.sqlite3, "sqlite_version_info", (3, 31, 1))
    before = digest(v12)
    with pytest.raises(SchemaError, match="too old"):
        initialize_database(v12)
    assert digest(v12) == before


def test_a_version_13_file_with_a_missing_rule_is_refused(tmp_path):
    """The version number alone is not trusted: the schema itself is compared."""
    path = initialize_database(tmp_path / "tampered.sqlite3", seed_demo=False)
    with closing(connect(path)) as db:
        db.execute("DROP TRIGGER disputed_item_blocks_release")
    with pytest.raises(SchemaError, match="disputed_item_blocks_release"):
        initialize_database(path)
