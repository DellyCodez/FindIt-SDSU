"""Compare Phase 1 search with our Phase 2 indexes on fake data."""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from app.init_db import initialize_database
from app.storage import SQLiteStore


ROWS = 12_000
REPEATS = 40
DATE_LIMIT = "2025-08-01"

OLD_SEARCH = """
SELECT i.id FROM items AS i
JOIN locations AS l ON l.id = i.location_id
WHERE i.visibility = 'Visible' AND instr(lower(i.title || ' ' || i.description || ' ' ||
      coalesce(i.distinguishing_features, '') || ' ' || l.name || ' ' ||
      coalesce(i.brand, '') || ' ' || coalesce(i.model, '')), lower(?)) > 0
ORDER BY i.report_date DESC, i.id DESC LIMIT 13
"""
NEW_SEARCH = """
SELECT i.id FROM report_search
JOIN items AS i ON i.id = report_search.rowid
WHERE report_search MATCH ? AND i.visibility = 'Visible'
ORDER BY i.report_date DESC, i.id DESC LIMIT 13
"""
OLD_BROWSE = """
SELECT i.id FROM items AS i INDEXED BY idx_items_visibility_date
WHERE i.visibility = 'Visible' AND i.kind = 'Found' AND i.status = 'Open'
AND i.report_date >= ? ORDER BY i.report_date DESC, i.id DESC LIMIT 13
"""
NEW_BROWSE = OLD_BROWSE.replace(" INDEXED BY idx_items_visibility_date", "")


def seed(db):
    anchor = date(2025, 9, 1)
    rows = []
    for index in range(ROWS):
        mark = "zorbic" if index % 601 == 0 else "ordinary"
        rows.append((index % 7 + 1, (index // 7) % 7 + 1, f"Fictional {mark} bag {index:05}",
                     f"Synthetic item {index:05} with a sample fabric texture.",
                     "Found" if index % 6 == 0 else "Lost",
                     "Hidden" if index % 17 == 0 else "Visible",
                     (anchor - timedelta(days=index % 365)).isoformat()))
    db.execute("BEGIN IMMEDIATE")
    db.execute(
        "INSERT OR IGNORE INTO accounts(name, email, password_hash) VALUES (?, ?, ?)",
        ("Benchmark Reporter", "benchmark@example.test", "!"),
    )
    account_id = db.execute(
        "SELECT id FROM accounts WHERE email = ?", ("benchmark@example.test",)
    ).fetchone()[0]
    db.executemany("""INSERT INTO items(account_id, category_id, location_id, title, description, kind,
                      visibility, report_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                   [(account_id, *row) for row in rows])
    db.commit()
    db.execute("ANALYZE")


def evaluate_pair(db, pairs):
    plans = [[row[3] for row in db.execute("EXPLAIN QUERY PLAN " + sql, params)] for sql, params in pairs]
    medians = [[], []]
    results = [db.execute(sql, params).fetchall() for sql, params in pairs]
    assert results[0] == results[1]
    for _ in range(REPEATS):
        for index, (sql, params) in enumerate(pairs):
            start = perf_counter()
            db.execute(sql, params).fetchall()
            medians[index].append(1000 * (perf_counter() - start))
    return {
        "before_ms": round(median(medians[0]), 4),
        "after_ms": round(median(medians[1]), 4),
        "result_count": len(results[0]), "before_plan": plans[0], "after_plan": plans[1],
    }


def run():
    with TemporaryDirectory(prefix="findit-benchmark-") as directory:
        store = SQLiteStore(initialize_database(Path(directory) / "benchmark.sqlite3", seed_demo=False))
        with store.connection() as db:
            seed(db)
            return dict(
                rows=ROWS, repeats=REPEATS, sqlite=sqlite3.sqlite_version,
                search=evaluate_pair(db, [(OLD_SEARCH, ("zorbic",)), (NEW_SEARCH, ('"zorbic"*',))]),
                browse=evaluate_pair(db, [(OLD_BROWSE, (DATE_LIMIT,)), (NEW_BROWSE, (DATE_LIMIT,))]),
            )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
