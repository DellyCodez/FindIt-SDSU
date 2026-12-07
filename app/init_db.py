"""Build the database from the single schema file. Never merges old versions."""

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
from werkzeug.security import generate_password_hash

from .demo_fixtures import CATEGORIES, LOCATIONS, demo_items
from .storage import PROJECT_ROOT, SCHEMA_VERSION, connect, database_path

SCHEMA_FILE = PROJECT_ROOT / "database" / "schema.sql"


def execute_schema(connection, path):
    """Run every statement in the schema file inside the caller's transaction."""
    statement = ""
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if statement.strip():
        raise RuntimeError(f"Incomplete statement in {path}")


def rebuild_database(path):
    """Replace the file with a fresh copy of database/schema.sql.

    Older databases are deleted rather than upgraded. Everything the app ships
    with is fictional demo data, so rebuilding is cheaper and easier to explain
    than keeping eleven migration scripts for a project that is not deployed.
    """
    for suffix in ("", "-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        execute_schema(connection, SCHEMA_FILE)
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Foreign key check failed while building the database.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(path=None, *, seed_demo=True):
    """Create or re-seed the database and return its path."""
    path = Path(path or database_path()).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    version = 0
    if path.is_file():
        with closing(connect(path)) as existing:
            version = existing.execute("PRAGMA user_version").fetchone()[0]
    fresh = version != SCHEMA_VERSION
    if fresh:
        rebuild_database(path)
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        for category in CATEGORIES:
            connection.execute("INSERT OR IGNORE INTO categories(name) VALUES (?)", (category,))
        for location in LOCATIONS:
            connection.execute("INSERT OR IGNORE INTO locations(name) VALUES (?)", (location,))
        connection.execute(
            "INSERT OR IGNORE INTO accounts(name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("SDSU Staff", "staff@sdsu.edu", generate_password_hash("FindIt123"), "staff"),
        )
        if seed_demo and connection.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
            connection.execute(
                "INSERT OR IGNORE INTO accounts(name, email, password_hash) VALUES (?, ?, ?)",
                ("Demo Reporter", "reporter@example.test", "!"),
            )
            account_id = connection.execute(
                "SELECT id FROM accounts WHERE email = ?", ("reporter@example.test",)
            ).fetchone()[0]
            for item in demo_items():
                connection.execute("""
                    INSERT INTO items
                        (account_id, category_id, location_id, title, description,
                         kind, status, report_date, image_key)
                    VALUES (
                        ?,
                        (SELECT id FROM categories WHERE name = ?),
                        (SELECT id FROM locations WHERE name = ?),
                        ?, ?, ?, ?, ?, ?
                    )
                """, (account_id, item["category"], item["location"],
                      item["title"], item["description"], item["kind"], "Open",
                      item["report_date"], item["image"]))
        connection.commit()
        return path
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description="Initialize FindIt SDSU's SQLite demo database")
    parser.add_argument("--database", type=Path, help="Optional database path for a fresh demo")
    parser.add_argument("--no-demo", action="store_true", help="Skip fictional reports on initial setup")
    args = parser.parse_args()
    path = initialize_database(args.database, seed_demo=not args.no_demo)
    print(f"Database ready: {path}")


if __name__ == "__main__":
    main()
