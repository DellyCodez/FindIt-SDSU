"""Time the queries FindIt depends on, on fake data, at several sizes.

    python -m database.benchmark_phase2                  # print JSON
    python -m database.benchmark_phase2 --write          # also update docs/phase2-benchmark.json

Every comparison runs two queries that mean the same thing (the script checks they
return the same rows first), so the timings compare access paths, not different answers.
Each size gets its own throwaway database. Times are warm medians on one machine and
are only meaningful next to each other.
"""

import argparse
import json
import platform
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from app.init_db import initialize_database
from app.storage import PROJECT_ROOT, SQLiteStore

SIZES = (3_000, 12_000, 48_000)
MAIN_SIZE = 12_000       # the size quoted in the report and slides
REPEATS = 40
DATE_LIMIT = "2025-08-01"
RESULTS = PROJECT_ROOT / "docs" / "phase2-benchmark.json"

# Phase 1 search: substring match over the joined text, then sort.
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
# The query possible_matches() starts from (app/storage.py match_candidates).
CANDIDATES = """
SELECT i.id FROM items AS i
WHERE i.kind = 'Found' AND i.status = 'Open' AND i.visibility = 'Visible' AND i.category_id = ?
  AND i.report_date BETWEEN ? AND ? AND (i.item_type = ? OR i.item_type IS NULL OR i.item_type = 'Other')
ORDER BY i.report_date DESC, i.id DESC LIMIT 300
"""
# A browse page needs each report's recovery status from the report_2_status view (joins and EXISTS).
STATUS_PAGE = """
SELECT i.id, c.name, l.name, rs.recovery_status FROM items AS i
JOIN categories AS c ON c.id = i.category_id JOIN locations AS l ON l.id = i.location_id
JOIN report_2_status AS rs ON rs.id = i.id
WHERE i.visibility = 'Visible' AND i.kind = 'Found'
ORDER BY i.report_date DESC, i.id DESC LIMIT 24
"""
# The staff "Needs a decision" queue: open claims, newest first, with the item title.
STAFF_QUEUE = """
SELECT cl.id, i.title, cl.stage FROM claims AS cl JOIN items AS i ON i.id = cl.item_id
WHERE cl.stage IN ('Submitted', 'In review') ORDER BY cl.id DESC LIMIT 25
"""


def without_indexes(sql, table):
    """The same query, with SQLite told not to use any index on the driving table."""
    return sql.replace(f"FROM {table}", f"FROM {table} NOT INDEXED", 1)


def seed(db, rows):
    anchor = date(2025, 9, 1)
    items = []
    for index in range(rows):
        mark = "zorbic" if index % 601 == 0 else "ordinary"
        items.append((index % 7 + 1, (index // 7) % 7 + 1, f"Fictional {mark} bag {index:05}",
                      f"Synthetic item {index:05} with a sample fabric texture.",
                      "Found" if index % 6 == 0 else "Lost",
                      "Hidden" if index % 17 == 0 else "Visible",
                      (anchor - timedelta(days=index % 365)).isoformat(),
                      ("Backpack", "Earbuds", "Keys", None)[index % 4]))
    db.execute("BEGIN IMMEDIATE")
    db.executemany("""INSERT INTO items(reporter_id, category_id, location_id, title, description, kind,
                      visibility, report_date, item_type) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)""", items)
    # One claim on every 25th visible found report, so the staff queue and status view have work to do.
    found = [row[0] for row in db.execute(
        "SELECT id FROM items WHERE kind = 'Found' AND visibility = 'Visible' ORDER BY id")][::25]
    db.executemany("INSERT INTO claims(item_id, claimant_id, explanation) VALUES (?, 1, ?)",
                   [(item, "A fictional claim used only for timing queries.") for item in found])
    db.commit()
    db.execute("ANALYZE")
    return len(found)


def timed(db, sql, params):
    times = []
    for _ in range(REPEATS):
        start = perf_counter()
        db.execute(sql, params).fetchall()
        times.append(1000 * (perf_counter() - start))
    return round(median(times), 4)


def compare(db, before, after):
    """Same answer first, then the plans and warm medians of both. before/after are (sql, params)."""
    plan = lambda sql, params: [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + sql, params)]
    first, second = db.execute(*before).fetchall(), db.execute(*after).fetchall()
    assert [tuple(row) for row in first] == [tuple(row) for row in second], "the two queries disagree"
    return {"before_ms": timed(db, *before), "after_ms": timed(db, *after), "result_count": len(first),
            "before_plan": plan(*before), "after_plan": plan(*after)}


def integrity(db):
    # FTS5's own check compares the index with its content view and raises if they disagree.
    db.execute("INSERT INTO report_search(report_search) VALUES ('integrity-check')")
    return {
        "integrity_check": db.execute("PRAGMA integrity_check").fetchone()[0],
        "foreign_key_violations": len(db.execute("PRAGMA foreign_key_check").fetchall()),
        "fts_integrity_check": "ok",
        "fts_rows_match_items": db.execute("SELECT count(*) FROM report_search").fetchone()[0]
        == db.execute("SELECT count(*) FROM items").fetchone()[0],
    }


def measure(rows):
    with TemporaryDirectory(prefix="findit-benchmark-") as directory:
        store = SQLiteStore(initialize_database(Path(directory) / "benchmark.sqlite3", seed_demo=False))
        with store.connection() as db:
            claims = seed(db, rows)
            window = (1, "2025-06-01", "2025-07-16", "Backpack")
            return dict(
                rows=rows, claims=claims,
                # 'zorbic' only appears as a whole word, so substring and FTS5 prefix search mean the same.
                search=compare(db, (OLD_SEARCH, ("zorbic",)), (NEW_SEARCH, ('"zorbic"*',))),
                browse=compare(db, (OLD_BROWSE, (DATE_LIMIT,)), (NEW_BROWSE, (DATE_LIMIT,))),
                match_candidates=compare(db, (without_indexes(CANDIDATES, "items AS i"), window), (CANDIDATES, window)),
                status_page=compare(db, (without_indexes(STATUS_PAGE, "items AS i"), ()), (STATUS_PAGE, ())),
                staff_queue=compare(db, (without_indexes(STAFF_QUEUE, "claims AS cl"), ()), (STAFF_QUEUE, ())),
                integrity=integrity(db),
            )


def run():
    sizes = {rows: measure(rows) for rows in SIZES}
    main = sizes[MAIN_SIZE]
    return {"rows": MAIN_SIZE, "repeats": REPEATS, "sqlite": sqlite3.sqlite_version,
            "python": platform.python_version(), "machine": f"{platform.system()} {platform.machine()}",
            "search": main["search"], "browse": main["browse"], "sizes": sizes}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help=f"Save the results to {RESULTS.relative_to(PROJECT_ROOT)}")
    args = parser.parse_args()
    results = run()
    text = json.dumps(results, indent=2)
    print(text)
    if args.write:
        RESULTS.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
