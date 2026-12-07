"""Dedicated QA and database verification tests for FindIt SDSU.

These tests independently verify SQLite constraints, triggers, foreign keys,
concurrency safety, and execution performance against database/schema.sql.
"""

from contextlib import closing
from datetime import date
import sqlite3

import pytest

from app.init_db import initialize_database
from app.storage import SQLiteStore, connect
from app.workspace import change_claim
from database.evaluate import run as run_database_evaluation


# ==============================================================================
# SECTION: BENCHMARKS & QUERY PLANS
# ==============================================================================

# Benchmark: verifies synthetic generation (4,800 rows), foreign key pragma, and candidate index performance.
def test_database_evaluation_benchmark_and_query_plans():
    run_database_evaluation()


# ==============================================================================
# SECTION: DATA INTEGRITY & BOUNDARY CHECKS
# ==============================================================================

# Boundary: verifies strict CHECK constraints on user email regex and valid ISO calendar dates.
def test_schema_constraints_email_and_dates(tmp_path):
    path = initialize_database(tmp_path / "constraints.sqlite3")
    with closing(connect(path)) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO accounts(name, email, password_hash) VALUES ('Bad User', 'invalid-email-address', 'unused')")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO accounts(name, email, password_hash) VALUES ('Space User', 'user with spaces@example.com', 'unused')")

        conn.execute("INSERT INTO accounts(name, email, password_hash) VALUES ('Valid User', 'valid.user@sdsu.edu', 'unused')")
        account_id = conn.execute("SELECT id FROM users LIMIT 1").fetchone()[0]

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO items(reporter_id, category_id, location_id, title,
                                  description, kind, report_date)
                VALUES (?, 1, 1, 'Impossible Date Item', 'Testing impossible calendar date.',
                        'Lost', '2026-02-30')
            """, (account_id,))

        conn.execute("""
            INSERT INTO items(reporter_id, category_id, location_id, title,
                              description, kind, report_date)
            VALUES (?, 1, 1, 'Valid Date Item', 'Testing valid calendar date.',
                    'Lost', '2026-10-18')
        """, (account_id,))


# Boundary & Corruption: verifies string length checks, trim constraints, and disallows empty or whitespace-only names/titles.
def test_schema_string_boundaries_and_empty_field_rejection(tmp_path):
    path = initialize_database(tmp_path / "string_bounds.sqlite3")
    with closing(connect(path)) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO accounts(name, email, password_hash) VALUES ('   ', 'empty@sdsu.edu', 'unused')")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO categories(name) VALUES ('   ')")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO locations(name) VALUES ('')")
        account_id = conn.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, report_date)
                VALUES (?, 1, 1, 'abc', 'Short description here.', 'Lost', '2026-10-18')
            """, (account_id,))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, report_date)
                VALUES (?, 1, 1, 'Valid Title', ?, 'Lost', '2026-10-18')
            """, (account_id, "x" * 1201))
        # The public description drives search and matching, so it needs at least 12 characters.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, report_date)
                VALUES (?, 1, 1, 'Valid Title', '', 'Lost', '2026-10-18')
            """, (account_id,))


# ==============================================================================
# SECTION: STATE TRANSITIONS & LIFECYCLE TRIGGERS
# ==============================================================================

# State lifecycle: verifies triggers enforcing report starts Open, immutable claim identity, and no reopening approved items.
def test_schema_triggers_lifecycle_and_immutability(tmp_path):
    path = initialize_database(tmp_path / "triggers.sqlite3")
    with closing(connect(path)) as conn:
        account_id = conn.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError, match="a new report must start open"):
            conn.execute("""
                INSERT INTO items(reporter_id, category_id, location_id, title,
                                  description, kind, status, report_date)
                VALUES (?, 1, 1, 'Bad Start Item', 'Should not start as returned.',
                        'Found', 'Returned', '2026-10-18')
            """, (account_id,))

        cursor = conn.execute("""
            INSERT INTO items(reporter_id, category_id, location_id, title,
                              description, kind, status, report_date)
            VALUES (?, 1, 1, 'Found Sunglasses', 'Black sunglasses found on bench.',
                    'Found', 'Open', '2026-10-18')
        """, (account_id,))
        item_id = cursor.lastrowid

        conn.execute("INSERT INTO users(name, email) VALUES ('Claimant A', 'claimant.a@example.com')")
        conn.execute("INSERT INTO users(name, email) VALUES ('Claimant B', 'claimant.b@example.com')")
        user_a = conn.execute("SELECT id FROM users WHERE email='claimant.a@example.com'").fetchone()[0]
        user_b = conn.execute("SELECT id FROM users WHERE email='claimant.b@example.com'").fetchone()[0]

        cursor_a = conn.execute("INSERT INTO claims(item_id, claimant_id, explanation) VALUES (?, ?, ?)",
                                (item_id, user_a, 'Distinct scratch on the left lens frame.'))
        claim_a_id = cursor_a.lastrowid

        cursor_b = conn.execute("INSERT INTO claims(item_id, claimant_id, explanation) VALUES (?, ?, ?)",
                                (item_id, user_b, 'Has a tiny case with a red sticker.'))
        claim_b_id = cursor_b.lastrowid

        with pytest.raises(sqlite3.IntegrityError, match="an item with claims cannot change kind"):
            conn.execute("UPDATE items SET kind = 'Lost' WHERE id = ?", (item_id,))

        with pytest.raises(sqlite3.IntegrityError, match="a claim cannot change its item or claimant"):
            conn.execute("UPDATE claims SET item_id = 999 WHERE id = ?", (claim_a_id,))

        conn.execute("""UPDATE claims SET stage = 'Awaiting collection',
                        collection_instructions = 'Ask for it at the Library desk'
                        WHERE id = ?""", (claim_a_id,))
        assert conn.execute("SELECT stage FROM claims WHERE id = ?", (claim_a_id,)).fetchone()[0] == 'Awaiting collection'
        assert conn.execute("SELECT status FROM items WHERE id = ?", (item_id,)).fetchone()[0] == 'Open'

        # one_reserved_claim stops a second reservation on the same found item.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""UPDATE claims SET stage = 'Awaiting collection',
                            collection_instructions = 'Ask for it at the Library desk'
                            WHERE id = ?""", (claim_b_id,))

        with pytest.raises(sqlite3.IntegrityError, match="an approved claim cannot be deleted"):
            conn.execute("DELETE FROM claims WHERE id = ?", (claim_a_id,))

        # Collecting an item requires a valid handover verification and writes a recovery record.
        store = SQLiteStore(path)
        assert not change_claim(store, claim_a_id, "collect", "")
        assert conn.execute("SELECT status FROM items WHERE id = ?", (item_id,)).fetchone()[0] == 'Open'
        assert change_claim(store, claim_a_id, "collect", "Described hidden details correctly")
        assert conn.execute("SELECT status FROM items WHERE id = ?", (item_id,)).fetchone()[0] == 'Returned'
        assert conn.execute("SELECT method FROM recoveries WHERE item_id = ?", (item_id,)).fetchone()[0] == 'Handover'


# Concurrency & Invariants: verifies the partial unique index one_reserved_claim prevents two reservations on one found item.
def test_partial_unique_index_single_approved_claim(tmp_path):
    path = initialize_database(tmp_path / "single_approval.sqlite3")
    with closing(connect(path)) as conn:
        account_id = conn.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        conn.execute("""
            INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, status, report_date)
            VALUES (?, 1, 1, 'Found Keys', 'A set of brass keys with SDSU lanyard.', 'Found', 'Open', '2026-10-18')
        """, (account_id,))
        item_id = conn.execute("SELECT id FROM items WHERE title='Found Keys'").fetchone()[0]
        conn.execute("INSERT INTO users(name, email) VALUES ('User 1', 'u1@sdsu.edu')")
        conn.execute("INSERT INTO users(name, email) VALUES ('User 2', 'u2@sdsu.edu')")
        u1_id = conn.execute("SELECT id FROM users WHERE email='u1@sdsu.edu'").fetchone()[0]
        u2_id = conn.execute("SELECT id FROM users WHERE email='u2@sdsu.edu'").fetchone()[0]

        c1 = conn.execute("INSERT INTO claims(item_id, claimant_id, explanation) VALUES (?, ?, ?)",
                          (item_id, u1_id, 'Has a red SDSU tag attached.')).lastrowid
        c2 = conn.execute("INSERT INTO claims(item_id, claimant_id, explanation) VALUES (?, ?, ?)",
                          (item_id, u2_id, 'Has an SDSU logo on the ring.')).lastrowid

        conn.execute("""UPDATE claims SET stage = 'Awaiting collection',
                        collection_instructions = 'Collect from the Student Union desk'
                        WHERE id = ?""", (c1,))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""UPDATE claims SET stage = 'Awaiting collection',
                            collection_instructions = 'Collect from the Student Union desk'
                            WHERE id = ?""", (c2,))


# ==============================================================================
# SECTION: FOREIGN KEY CASCADE & REFERENTIAL INTEGRITY
# ==============================================================================

# Referential integrity: verifies PRAGMA foreign_keys = ON blocks orphan child records and cascades photo deletion.
def test_foreign_key_delete_restrict_and_cascade(tmp_path):
    path = initialize_database(tmp_path / "fk_cascade.sqlite3")
    with closing(connect(path)) as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, report_date)
                VALUES (9999, 1, 1, 'Orphan Item', 'This reporter does not exist.', 'Lost', '2026-10-18')
            """)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM categories WHERE id = 1")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM locations WHERE id = 1")

        item_id = conn.execute("SELECT id FROM items LIMIT 1").fetchone()[0]
        fake_photo = "f" * 32 + ".webp"
        conn.execute("""
            INSERT INTO item_photos(item_id, file_name, position, mime_type, width, height, byte_count)
            VALUES (?, ?, 1, 'image/webp', 80, 80, 500)
        """, (item_id, fake_photo))
        assert conn.execute("SELECT COUNT(*) FROM item_photos WHERE item_id = ?", (item_id,)).fetchone()[0] == 1
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        assert conn.execute("SELECT COUNT(*) FROM item_photos WHERE item_id = ?", (item_id,)).fetchone()[0] == 0


# Regression: guards the rules Andy's audit found keyed on the retired claims.status column,
# plus value formats the application used to enforce alone (migration 013).
def test_schema_enforces_recovery_lifecycle_and_value_formats(tmp_path):
    path = initialize_database(tmp_path / "hardening.sqlite3", seed_demo=False)
    with closing(connect(path)) as conn:
        assert "status" not in {row[1] for row in conn.execute("PRAGMA table_info(claims)")}
        staff = conn.execute("""INSERT INTO accounts(name,email,password_hash,role)
                                VALUES ('Desk Staff','staff@example.test','unused','staff')""").lastrowid
        reporter = conn.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        claimant = conn.execute("INSERT INTO users(name,email) VALUES ('Claimant','claimant@example.test')").lastrowid
        found_id = conn.execute("""
            INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, report_date)
            VALUES (?, 1, 1, 'Found umbrella', 'Navy umbrella with a wooden handle.', 'Found', '2026-10-18')
        """, (reporter,)).lastrowid
        lost_id = conn.execute("""
            INSERT INTO items(reporter_id, category_id, location_id, title, description, kind, report_date)
            VALUES (?, 1, 1, 'Lost umbrella', 'Navy umbrella with a wooden handle.', 'Lost', '2026-10-18')
        """, (reporter,)).lastrowid
        claim_id = conn.execute("INSERT INTO claims(item_id, claimant_id, explanation) VALUES (?, ?, ?)",
                                (found_id, claimant, 'A tiny star etched near the base.')).lastrowid

        # A submitted claim cannot be relinked to a different lost report.
        with pytest.raises(sqlite3.IntegrityError, match="link are fixed"):
            conn.execute("UPDATE claims SET lost_item_id = ? WHERE id = ?", (lost_id, claim_id))
        # Times are clock times, not any five characters.
        with pytest.raises(sqlite3.IntegrityError, match="HH:MM"):
            conn.execute("UPDATE items SET observed_time = 'abcde' WHERE id = ?", (found_id,))
        with pytest.raises(sqlite3.IntegrityError, match="HH:MM"):
            conn.execute("UPDATE items SET observed_time = '24:00' WHERE id = ?", (found_id,))
        conn.execute("UPDATE items SET observed_time = '23:59' WHERE id = ?", (found_id,))
        # Photo names are 32 lowercase hex characters plus .webp.
        with pytest.raises(sqlite3.IntegrityError, match="generated by the server"):
            conn.execute("""
                INSERT INTO item_photos(item_id, file_name, position, mime_type, width, height, byte_count)
                VALUES (?, ?, 1, 'image/webp', 80, 60, 100)
            """, (found_id, "z" * 32 + ".webp"))
        # The optional indoor area only accepts the listed values.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE items SET area = 'Room 214' WHERE id = ?", (found_id,))
        conn.execute("UPDATE items SET area = 'Study area' WHERE id = ?", (found_id,))
        # A found report cannot be marked recovered, and nothing is returned without a handover.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE items SET resolution = 'Recovered' WHERE id = ?", (found_id,))
        with pytest.raises(sqlite3.IntegrityError, match="requires a handover"):
            conn.execute("UPDATE items SET status = 'Returned' WHERE id = ?", (found_id,))

        # Reserving the claim and recording the handover makes reopening illegal.
        conn.execute("""UPDATE claims SET stage = 'Awaiting collection',
                        collection_instructions = 'Collect at the Library desk'
                        WHERE id = ?""", (claim_id,))
        conn.execute("""INSERT INTO recoveries(item_id, claim_id, actor_id, method, verification)
                        VALUES (?, ?, ?, 'Handover', 'Described hidden details correctly')""",
                     (found_id, claim_id, staff))
        conn.execute("UPDATE items SET status = 'Returned' WHERE id = ?", (found_id,))
        with pytest.raises(sqlite3.IntegrityError, match="cannot be reopened"):
            conn.execute("UPDATE items SET status = 'Open' WHERE id = ?", (found_id,))
        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            conn.execute("DELETE FROM claims WHERE id = ?", (claim_id,))

        # Linked-loss and per-item stage lookups have their own indexes, and SQLite uses them.
        plan = " ".join(row[3] for row in conn.execute(
            "EXPLAIN QUERY PLAN SELECT 1 FROM claims WHERE lost_item_id = ? AND stage = 'Awaiting collection'", (lost_id,)))
        assert "idx_claims_lost_item" in plan
        plan = " ".join(row[3] for row in conn.execute(
            "EXPLAIN QUERY PLAN SELECT 1 FROM claims WHERE item_id = ? AND stage = 'Awaiting collection'", (found_id,)))
        assert "idx_claims_item_stage" in plan or "one_reserved_claim" in plan
