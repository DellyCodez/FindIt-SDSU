"""Set up or upgrade the database. Never deletes or resets existing data.

A new file gets database/schema.sql plus every migration. An older FindIt file is
backed up, upgraded inside one transaction, checked, and only then committed.
Anything this script does not recognise is refused and left exactly as it was.
"""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp

from .demo_fixtures import CATEGORIES, LOCATIONS, demo_items
from .storage import DEMO_REPORTER_EMAIL, PROJECT_ROOT, SCHEMA_VERSION, connect, database_path

MIGRATIONS = PROJECT_ROOT / "database" / "migrations"
# Migration 013 uses ALTER TABLE ... DROP COLUMN, added in SQLite 3.35 (2021).
MINIMUM_SQLITE = (3, 35, 0)


class SchemaError(RuntimeError):
    """The database is not one this version of FindIt can safely change."""


def execute_migration(connection, path):
    """Run each migration statement inside the caller's active transaction."""
    statement = ""
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if statement.strip():
        raise RuntimeError(f"Incomplete migration: {path}")


def backup_database(path, version):
    """Copy committed data using SQLite's backup API, including WAL contents."""
    descriptor, name = mkstemp(prefix=f"{path.name}.before-v{version}-", suffix=".sqlite3", dir=path.parent)
    os.close(descriptor)
    try:
        with closing(connect(path)) as source, closing(sqlite3.connect(name)) as backup:
            source.backup(backup)
            if backup.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise RuntimeError("SQLite backup did not pass its integrity check")
    except Exception:
        Path(name).unlink(missing_ok=True)
        raise
    return Path(name)


def table_names(connection):
    return {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}


def columns(connection, table):
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def apply_schema(connection, version):
    """Bring a database at `version` up to SCHEMA_VERSION. Runs in the caller's transaction."""
    tables = table_names(connection)
    if version == 0:
        execute_migration(connection, PROJECT_ROOT / "database" / "schema.sql")
    else:
        if version == 1:
            execute_migration(connection, MIGRATIONS / "002_match_candidates.sql")
        if version <= 2:
            execute_migration(connection, MIGRATIONS / "003_item_photos.sql")
        if version <= 3:
            execute_migration(connection, MIGRATIONS / "004_item_attributes.sql")
    # The published work/app v4 schema used primary_color and filename.
    # Keep its original columns and data while adding the unified names.
    item_columns = columns(connection, "items")
    if "color" not in item_columns:
        connection.execute("""ALTER TABLE items ADD COLUMN color TEXT
            CHECK (color IS NULL OR length(trim(color)) BETWEEN 1 AND 30)""")
        if "primary_color" in item_columns:
            connection.execute("""UPDATE items SET color = primary_color
                WHERE primary_color IS NOT NULL AND length(trim(primary_color)) BETWEEN 1 AND 30""")
    if "contact_email" not in item_columns:
        execute_migration(connection, MIGRATIONS / "005_private_report_contact.sql")
    if "distinguishing_features" not in item_columns:
        execute_migration(connection, MIGRATIONS / "006_distinguishing_features.sql")
    photo_columns = columns(connection, "item_photos")
    if "filename" in photo_columns and "file_name" not in photo_columns:
        connection.execute("ALTER TABLE item_photos RENAME COLUMN filename TO file_name")
    if "byte_size" in photo_columns and "byte_count" not in photo_columns:
        connection.execute("ALTER TABLE item_photos RENAME COLUMN byte_size TO byte_count")
    if "mime_type" not in photo_columns:
        connection.execute("""ALTER TABLE item_photos ADD COLUMN mime_type TEXT NOT NULL
            DEFAULT 'image/webp' CHECK (mime_type = 'image/webp')""")
    connection.execute("""CREATE INDEX IF NOT EXISTS idx_items_match_type
        ON items(kind, status, category_id, item_type, report_date)""")
    if "submission_attempts" not in tables:
        execute_migration(connection, MIGRATIONS / "007_submission_attempts.sql")
    if "visibility" not in item_columns:
        execute_migration(connection, MIGRATIONS / "008_report_visibility.sql")
    for number, name in ((9, "009_phase_two.sql"), (10, "010_recovery_workspace.sql"),
                         (11, "011_owner_verification.sql"), (12, "012_ownership_review.sql"),
                         (13, "013_final_integration.sql")):
        if version < number:
            execute_migration(connection, MIGRATIONS / name)


def schema_signature(connection):
    """What a FindIt schema contains, ignoring column order and SQL formatting."""
    objects = {(kind, name) for kind, name in connection.execute(
        "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND type IN ('table','index','trigger','view')")}
    table_columns = {name: columns(connection, name) for kind, name in objects if kind == "table"}
    return objects, table_columns


def reference_signature():
    """Build the current schema in memory, the same way a new install does."""
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as reference:
        reference.execute("PRAGMA foreign_keys = ON")
        reference.execute("BEGIN")
        apply_schema(reference, 0)
        return schema_signature(reference)


def schema_problems(connection):
    """Differences from a fresh install. Extra legacy columns are allowed, nothing else is."""
    objects, table_columns = schema_signature(connection)
    expected_objects, expected_columns = reference_signature()
    problems = [f"missing {kind} {name}" for kind, name in sorted(expected_objects - objects)]
    problems += [f"unexpected {kind} {name}" for kind, name in sorted(objects - expected_objects)]
    for table, wanted in expected_columns.items():
        if table in table_columns and wanted - table_columns[table]:
            problems.append(f"{table} is missing {', '.join(sorted(wanted - table_columns[table]))}")
    return problems


def rebuild_only_layout(connection, tables):
    """Andy's test/database-tests branch reset user_version to 3 with a different schema.

    Those files have no users table and store the reporter on items.account_id only.
    Treating them as Alexander's version 3 would run the wrong migrations, so they are refused.
    """
    return "items" in tables and ("users" not in tables or "reporter_id" not in columns(connection, "items"))


def rows_breaking_013(connection):
    """Existing rows that the value-format rules added in migration 013 would reject."""
    checks = {
        "reports with an observed time that is not HH:MM": """SELECT count(*) FROM items
            WHERE observed_time IS NOT NULL AND NOT (observed_time GLOB '[01][0-9]:[0-5][0-9]'
                  OR observed_time GLOB '2[0-3]:[0-5][0-9]')""",
        "photos with a name the server did not generate": """SELECT count(*) FROM item_photos
            WHERE substr(file_name, 1, 32) GLOB '*[^0-9a-f]*'""",
        "found reports marked recovered": "SELECT count(*) FROM items WHERE resolution = 'Recovered' AND kind <> 'Lost'",
    }
    tables, item_columns = table_names(connection), columns(connection, "items")
    if "accounts" in tables:
        checks["accounts with an email address that is not valid"] = """SELECT count(*) FROM accounts
            WHERE email NOT LIKE '%_@_%._%' OR instr(email, ' ') > 0"""
    if "claim_photos" in tables:
        checks["claim photos with a name the server did not generate"] = """SELECT count(*) FROM claim_photos
            WHERE substr(file_name, 1, 32) GLOB '*[^0-9a-f]*' OR substr(file_name, -5) <> '.webp'"""
    if "resolution" not in item_columns:
        checks.pop("found reports marked recovered")
    if "observed_time" not in item_columns:
        checks.pop("reports with an observed time that is not HH:MM")
    if "file_name" not in columns(connection, "item_photos"):
        checks.pop("photos with a name the server did not generate")
    found = {label: connection.execute(sql).fetchone()[0] for label, sql in checks.items()}
    return {label: count for label, count in found.items() if count}


def initialize_database(path=None, *, seed_demo=True):
    """Create a new database or upgrade an existing FindIt one, then return its path."""
    path = Path(path or database_path()).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = table_names(connection)
        if not 0 <= version <= SCHEMA_VERSION or (version == 0 and tables):
            raise SchemaError(f"Refusing to change an unknown database at {path}")
        if version and rebuild_only_layout(connection, tables):
            raise SchemaError(
                f"{path} was made by the old rebuild-only schema (test/database-tests). It only held "
                "disposable demo data, so make a new database instead. Nothing was changed.")
        if version < SCHEMA_VERSION and sqlite3.sqlite_version_info < MINIMUM_SQLITE:
            raise SchemaError(f"SQLite {sqlite3.sqlite_version} is too old. FindIt needs 3.35 or newer. "
                              "Nothing was changed.")
        if 0 < version < SCHEMA_VERSION:
            broken = rows_breaking_013(connection)
            if broken:
                details = "; ".join(f"{count} {label}" for label, count in broken.items())
                raise SchemaError(f"Fix these rows before upgrading (nothing was changed): {details}")
            backup_database(path, version)
        if version < SCHEMA_VERSION:
            apply_schema(connection, version)
        connection.execute("INSERT OR IGNORE INTO users(name, email) VALUES (?, ?)",
                           ("Demo Reporter", DEMO_REPORTER_EMAIL))
        for category in CATEGORIES:
            connection.execute("INSERT OR IGNORE INTO categories(name) VALUES (?)", (category,))
        for location in LOCATIONS:
            connection.execute("INSERT OR IGNORE INTO locations(name) VALUES (?)", (location,))
        if version == 0 and seed_demo:
            for item in demo_items():
                connection.execute("""
                    INSERT INTO items
                        (reporter_id, category_id, location_id, title, description,
                         kind, status, report_date, image_key)
                    VALUES (
                        (SELECT id FROM users WHERE email = ?),
                        (SELECT id FROM categories WHERE name = ?),
                        (SELECT id FROM locations WHERE name = ?),
                        ?, ?, ?, ?, ?, ?
                    )
                """, (DEMO_REPORTER_EMAIL, item["category"], item["location"],
                      item["title"], item["description"], item["kind"], "Open",
                      item["report_date"], item["image"]))
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise SchemaError("Foreign key check failed. The database was not changed.")
        problems = schema_problems(connection)
        if problems:
            raise SchemaError("The schema does not match this version of FindIt, so nothing was changed: "
                              + "; ".join(problems[:8]))
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.commit()
        return path
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", type=Path, help="Database file (default: FINDIT_DB_PATH or instance/findit.sqlite3)")
    parser.add_argument("--no-demo", action="store_true", help="Skip the few fictional sample reports on a new database")
    args = parser.parse_args()
    try:
        path = initialize_database(args.database, seed_demo=not args.no_demo)
    except SchemaError as error:
        parser.exit(1, f"{error}\n")
    print(f"Database ready: {path}")


if __name__ == "__main__":
    main()
