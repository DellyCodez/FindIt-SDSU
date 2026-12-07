"""Live, read-only tour of the FindIt database for the "Inside the database" page.

Everything here is computed from the running SQLite file when the page loads:
schema inventory, curated course-concept queries with their real results and
query plans, and integrity demonstrations. The demonstrations run against an
in-memory copy of the database, with practice rows that exist only in that copy,
so they can never change real records.
Only fixed SQL written in this module is executed; nothing comes from the request.
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

FTS_SHADOW = {"report_search_data", "report_search_idx", "report_search_docsize", "report_search_config"}

GROUPS = [
    ("Reports and lookups", ["items", "categories", "locations", "item_photos", "users"]),
    ("Claims and recovery", ["claims", "claim_events", "claim_receipts", "recoveries", "inventory", "inventory_events"]),
    ("Proving ownership", ["item_checks", "claim_answers", "claim_evidence", "claim_photos",
                           "claim_verifications", "ownership_disputes", "claim_messages", "claim_reads"]),
    ("Accounts and activity", ["accounts", "saved_items", "saved_searches", "notifications"]),
    ("Safety and moderation", ["moderation_events", "report_deduplication", "submission_attempts"]),
]

CONCEPTS = [
    ("Entity-relationship model", "Diagram drawn from the live foreign keys", "model"),
    ("Primary and foreign keys", "Every table, key and reference", "schema"),
    ("Normalization", "Buildings and categories live in lookup tables", "model"),
    ("Joins, aggregates, subqueries", "Six questions answered live", "queries"),
    ("Constraints, views, triggers", "Rules SQLite enforces on its own", "rules"),
    ("Transactions", "An all-or-nothing handover", "transaction"),
    ("Indexes and query plans", "The same query with and without an index", "indexing"),
    ("Database programming", "What each button in the app runs", "app-sql"),
]

QUERIES = [
    {
        "slug": "hotspots",
        "question": "Which buildings collect the most found items?",
        "concepts": ["JOIN", "GROUP BY", "COUNT"],
        "why": "Tells campus staff where a drop box would help most.",
        "sql": """SELECT l.name AS building,
       COUNT(*) AS found_items,
       SUM(i.status = 'Open') AS still_waiting
FROM items AS i
JOIN locations AS l ON l.id = i.location_id
WHERE i.kind = 'Found' AND i.visibility = 'Visible'
GROUP BY l.id
ORDER BY found_items DESC, building
LIMIT 6;""",
    },
    {
        "slug": "balance",
        "question": "Which categories are lost more often than they are found?",
        "concepts": ["Conditional aggregation", "HAVING"],
        "why": "Shows where students should label belongings before they go missing.",
        "sql": """SELECT c.name AS category,
       SUM(i.kind = 'Lost')  AS lost,
       SUM(i.kind = 'Found') AS found
FROM items AS i
JOIN categories AS c ON c.id = i.category_id
WHERE i.visibility = 'Visible'
GROUP BY c.id
HAVING lost > 0
ORDER BY lost - found DESC, category;""",
    },
    {
        "slug": "matches",
        "question": "Which lost reports have a plausible found twin?",
        "concepts": ["Self-join", "Date math"],
        "why": "The same idea powers the Possible matches panel on every item page.",
        "sql": """SELECT lost.title AS lost_report,
       found.title AS found_report,
       CAST(julianday(found.report_date) - julianday(lost.report_date) AS INTEGER) AS days_apart
FROM items AS lost
JOIN items AS found
  ON found.kind = 'Found' AND found.status = 'Open'
 AND found.category_id = lost.category_id
 AND found.item_type IS lost.item_type
 AND found.report_date BETWEEN lost.report_date AND date(lost.report_date, '+14 days')
WHERE lost.kind = 'Lost' AND lost.resolution IS NULL
  AND lost.visibility = 'Visible' AND found.visibility = 'Visible'
ORDER BY days_apart, lost_report
LIMIT 6;""",
    },
    {
        "slug": "pipeline",
        "question": "Where is every report in the recovery pipeline?",
        "concepts": ["VIEW", "CASE", "EXISTS subquery"],
        "why": "report_2_status is a stored view, so the app and staff analytics share one definition.",
        "sql": """SELECT recovery_status,
       COUNT(*) AS reports,
       SUM(kind = 'Found') AS found,
       SUM(kind = 'Lost')  AS lost
FROM report_2_status
WHERE visibility = 'Visible'
GROUP BY recovery_status
ORDER BY reports DESC;""",
    },
    {
        "slug": "custody",
        "question": "Which items have waited in custody the longest?",
        "concepts": ["NOT EXISTS", "Correlated subquery", "julianday()"],
        "why": "Helps staff decide what to move to long-term storage.",
        "sql": """SELECT 'INV-' || printf('%06d', inv.item_id) AS tag,
       i.title,
       l.name AS desk,
       CAST(julianday('now') - julianday(inv.received_at) AS INTEGER) AS days_held
FROM inventory AS inv
JOIN items AS i ON i.id = inv.item_id
JOIN locations AS l ON l.id = inv.location_id
WHERE inv.archived_at IS NULL
  AND NOT EXISTS (SELECT 1 FROM recoveries AS r WHERE r.item_id = inv.item_id)
ORDER BY days_held DESC, tag
LIMIT 6;""",
    },
    {
        "slug": "contested",
        "question": "Which found items have more than one person claiming them?",
        "concepts": ["GROUP BY", "HAVING", "LEFT JOIN"],
        "why": "This is the identical-AirPods problem. Staff see these first, and an open dispute blocks any release. Only report numbers are shown here; claimants stay private.",
        "sql": """SELECT 'Report #' || i.id AS report,
       cat.name AS category,
       COUNT(c.id) AS open_claims,
       COUNT(d.id) AS open_disputes
FROM items AS i
JOIN categories AS cat ON cat.id = i.category_id
JOIN claims AS c ON c.item_id = i.id
     AND c.stage IN ('Submitted', 'In review', 'Information requested', 'Awaiting collection')
LEFT JOIN ownership_disputes AS d ON d.item_id = i.id AND d.resolved_at IS NULL
WHERE i.kind = 'Found'
GROUP BY i.id
HAVING COUNT(DISTINCT c.id) > 1
ORDER BY open_claims DESC, i.id
LIMIT 6;""",
    },
    {
        "slug": "search",
        "question": "How does search find “black” items so quickly?",
        "concepts": ["FTS5 index", "bm25 ranking", "Triggers"],
        "why": "Triggers keep the full-text index in sync whenever a report or building name changes.",
        "sql": """SELECT i.title,
       i.kind,
       round(bm25(report_search), 2) AS relevance
FROM report_search
JOIN items AS i ON i.id = report_search.rowid
WHERE report_search MATCH 'black*'
  AND i.visibility = 'Visible'
ORDER BY relevance
LIMIT 6;""",
    },
]

RULES = [
    {
        "slug": "transition",
        "title": "A claim cannot skip straight to Collected",
        "kind": "Trigger",
        "object": "claim_v2_transition",
        "table": "claims",
        "target": "open_claim",
        "sql": "UPDATE claims SET stage = 'Collected' WHERE id = :id;",
        "explain": "Stages must go through review, then awaiting collection, then a recorded handover.",
    },
    {
        "slug": "one-reservation",
        "title": "Only one claim per item can be reserved for pickup",
        "kind": "Partial unique index",
        "object": "one_reserved_claim",
        "table": "claims",
        "target": "competing_claim",
        "sql": "UPDATE claims SET stage = 'Awaiting collection', collection_instructions = 'Desk pickup' WHERE id = :id;",
        "explain": "Another claim on this item is already approved. Even if two staff click Approve at the same moment, the index lets only one through.",
    },
    {
        "slug": "dispute",
        "title": "A disputed item cannot be released",
        "kind": "Trigger",
        "object": "disputed_item_blocks_release",
        "table": "claims",
        "target": "disputed_claim",
        "sql": "UPDATE claims SET stage = 'Awaiting collection', collection_instructions = 'Desk pickup' WHERE id = :id;",
        "explain": "While a dispute is open, no claim on the item can be approved or collected.",
    },
    {
        "slug": "immutable",
        "title": "An approved claim cannot be deleted",
        "kind": "Trigger",
        "object": "claim_recovery_immutable",
        "table": "claims",
        "target": "approved_claim",
        "sql": "DELETE FROM claims WHERE id = :id;",
        "explain": "Once staff approve a claim it is part of the handover record, so it can never be deleted.",
    },
    {
        "slug": "check",
        "title": "Report dates must be real calendar dates",
        "kind": "CHECK constraint",
        "object": "items.report_date",
        "table": "items",
        "target": "item",
        "sql": "UPDATE items SET report_date = '2026-02-30' WHERE id = :id;",
        "explain": "The column checks the format and that date() round-trips, so February 30 is refused.",
    },
    {
        "slug": "time",
        "title": "Times are real clock times",
        "kind": "Trigger",
        "object": "items_time_format_update",
        "table": "items",
        "target": "item",
        "sql": "UPDATE items SET observed_time = '25:61' WHERE id = :id;",
        "explain": "Added in migration 013. The form already sends HH:MM, and now the database checks it too.",
    },
    {
        "slug": "fk",
        "title": "A report must point at a real building",
        "kind": "Foreign key",
        "object": "items.location_id → locations.id",
        "table": "items",
        "target": "item",
        "sql": "UPDATE items SET location_id = 999999 WHERE id = :id;",
        "explain": "PRAGMA foreign_keys is switched on for every connection the app opens.",
    },
]

# What the app runs for each main action, and the schema objects that keep it honest.
# test_showcase.py checks every object named here still exists, so this cannot go stale.
APP_SQL = [
    ("Search the board", "SELECT ... FROM report_search MATCH ? JOIN items", ["report_search", "report_search_insert", "idx_items_browse_kind_status_date"]),
    ("Suggest possible matches", "SELECT ... FROM items WHERE kind = ? AND category_id = ? AND report_date BETWEEN ? AND ?", ["idx_items_match_type", "report_2_status"]),
    ("Send a claim", "INSERT INTO claims, claim_answers, claim_evidence, claim_photos (one transaction)", ["claim_link_valid", "one_active_claim_per_account", "claim_answer_same_item"]),
    ("Approve a claim", "UPDATE claims SET stage = 'Awaiting collection'", ["claim_v2_transition", "one_reserved_claim", "disputed_item_blocks_release"]),
    ("Mark ownership disputed", "INSERT INTO ownership_disputes", ["one_open_dispute", "dispute_open_item_only", "dispute_notification"]),
    ("Confirm the handover", "INSERT INTO recoveries; UPDATE claims, items (one transaction)", ["recovery_valid", "handover_needs_verification", "returned_needs_handover"]),
    ("Record physical receipt", "INSERT INTO inventory, inventory_events", ["inventory_found_only", "desk_intake_notification"]),
]

INDEX_DEMO = """SELECT i.id FROM items AS i
WHERE i.kind = 'Found' AND i.status = 'Open' AND i.category_id = 1
  AND i.report_date BETWEEN date('now', '-45 days') AND date('now')"""

TRANSACTION_SQL = """BEGIN;
INSERT INTO claim_events (claim_id, stage, note)
VALUES (:id, 'In review', 'Staff opened the claim');
UPDATE claims SET stage = 'Collected' WHERE id = :id;  -- refused
COMMIT;  -- never reached, so the app issues ROLLBACK"""


def _readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


def _user_objects(connection, kind):
    rows = connection.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type = ? ORDER BY name", (kind,)
    ).fetchall()
    return [row for row in rows if not row["name"].startswith("sqlite_") and row["name"] not in FTS_SHADOW]


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _is_virtual(row):
    return (row["sql"] or "").upper().startswith("CREATE VIRTUAL TABLE")


def schema_overview(connection):
    tables = []
    for row in _user_objects(connection, "table"):
        if _is_virtual(row):
            continue
        name = row["name"]
        columns = connection.execute(f"PRAGMA table_info({_quote(name)})").fetchall()
        foreign = connection.execute(f"PRAGMA foreign_key_list({_quote(name)})").fetchall()
        fk_columns = {fk["from"] for fk in foreign}
        tables.append({
            "name": name,
            "rows": connection.execute(f"SELECT COUNT(*) FROM {_quote(name)}").fetchone()[0],
            "columns": [{"name": c["name"], "type": c["type"] or "ANY", "pk": bool(c["pk"]),
                         "required": bool(c["notnull"]) or bool(c["pk"]), "fk": c["name"] in fk_columns}
                        for c in columns],
            "references": sorted({(fk["table"], fk["from"]) for fk in foreign}),
            "checks": len(re.findall(r"\bCHECK\s*\(", row["sql"] or "", flags=re.I)),
        })
    by_name = {table["name"]: table for table in tables}
    grouped, seen = [], set()
    for title, names in GROUPS:
        members = [by_name[name] for name in names if name in by_name]
        seen.update(table["name"] for table in members)
        if members:
            grouped.append((title, members))
    rest = [table for table in tables if table["name"] not in seen]
    if rest:
        grouped.append(("Other", rest))
    triggers = [{"name": row["name"], "table": row["tbl_name"], "guard": "RAISE(ABORT" in (row["sql"] or "")}
                for row in _user_objects(connection, "trigger")]
    return {
        "tables": tables,
        "groups": grouped,
        "views": [row["name"] for row in _user_objects(connection, "view")],
        "triggers": triggers,
        "index_count": sum(1 for row in _user_objects(connection, "index") if row["sql"]),
        "fts": [row["name"] for row in _user_objects(connection, "table") if _is_virtual(row)],
        "guard_count": sum(1 for trigger in triggers if trigger["guard"]),
        "relationship_count": sum(len(table["references"]) for table in tables),
        "check_count": sum(table["checks"] for table in tables),
        "row_count": sum(table["rows"] for table in tables),
        "schema_version": connection.execute("PRAGMA user_version").fetchone()[0],
    }


ER_BOX_W, ER_HEAD, ER_ROW, ER_GAP_X, ER_GAP_Y, ER_PAD = 212, 32, 21, 118, 22, 14


def er_diagram(tables):
    """Lay the live schema out as an SVG-ready entity-relationship diagram.

    Tables are placed in columns by foreign-key depth (parents to the left), then
    ordered inside each column by the average position of the tables they link to,
    which keeps most connector lines short. Only key columns are drawn; the schema
    reference below the diagram lists every column.
    """
    by_name = {t["name"]: t for t in tables}
    parents = {t["name"]: [p for p, _ in t["references"] if p in by_name and p != t["name"]] for t in tables}
    depth = {}

    def level(name, trail=()):
        if name not in depth:
            depth[name] = 0 if name in trail else 1 + max((level(p, trail + (name,)) for p in parents[name]), default=-1)
        return depth[name]

    for name in by_name:
        level(name)
    columns = [sorted(n for n in by_name if depth[n] == d) for d in range(max(depth.values()) + 1)]
    children = {n: [c for c in by_name if n in parents[c]] for n in by_name}

    def rank(col):
        return {n: (i + .5) / len(col) for i, n in enumerate(col)}

    for _ in range(4):  # barycentre sweeps: forward on parents, backward on children
        for i in range(1, len(columns)):
            pos = {}
            for col in columns[:i]:
                pos.update(rank(col))
            columns[i].sort(key=lambda n: sum(pos[p] for p in parents[n]) / len(parents[n]) if parents[n] else 1)
        for i in range(len(columns) - 2, -1, -1):
            pos = {}
            for col in columns[i + 1:]:
                pos.update(rank(col))
            columns[i].sort(key=lambda n: (sum(pos[c] for c in children[n] if c in pos) /
                                           max(1, sum(c in pos for c in children[n]))) if children[n] else 1)

    def keys(table):
        return [c for c in table["columns"] if c["pk"] or c["fk"]] or table["columns"][:1]

    heights = [sum(ER_HEAD + ER_ROW * len(keys(by_name[n])) + 8 for n in col) + ER_GAP_Y * (len(col) - 1) for col in columns]
    height = max(heights) + ER_PAD * 2
    boxes = {}
    for ci, col in enumerate(columns):
        x = ER_PAD + ci * (ER_BOX_W + ER_GAP_X)
        y = ER_PAD + (height - ER_PAD * 2 - heights[ci]) / 2
        for name in col:
            table = by_name[name]
            rows = [{"name": c["name"], "pk": c["pk"], "fk": c["fk"], "required": c["required"],
                     "y": y + ER_HEAD + ER_ROW * i + ER_ROW / 2 + 2} for i, c in enumerate(keys(table))]
            h = ER_HEAD + ER_ROW * len(rows) + 8
            boxes[name] = {"name": name, "rows": table["rows"], "x": x, "y": y, "w": ER_BOX_W, "h": h,
                           "columns": rows, "links": sorted(set(parents[name]) | set(children[name]))}
            y += h + ER_GAP_Y
    edges = []
    for table in tables:
        child = boxes[table["name"]]
        for parent_name, column in table["references"]:
            parent = boxes.get(parent_name)
            row = next((r for r in child["columns"] if r["name"] == column), None)
            if parent is None or row is None or parent is child:
                continue
            x1, y1 = parent["x"] + parent["w"], parent["y"] + ER_HEAD / 2
            x2, y2 = child["x"], row["y"]
            bend = max(40, (x2 - x1) * .45)
            edges.append({"from": table["name"], "to": parent_name, "column": column, "required": row["required"],
                          "d": f"M{x1:.1f} {y1:.1f} C{x1 + bend:.1f} {y1:.1f} {x2 - bend:.1f} {y2:.1f} {x2:.1f} {y2:.1f}"})
    width = ER_PAD * 2 + len(columns) * ER_BOX_W + (len(columns) - 1) * ER_GAP_X
    return {"width": width, "height": height, "tables": list(boxes.values()), "edges": edges,
            "levels": len(columns)}


def run_queries(connection):
    results = []
    for query in QUERIES:
        started = time.perf_counter()
        columns, rows, error, plan = [], [], None, []
        try:
            cursor = connection.execute(query["sql"])
            rows = [list(row) for row in cursor.fetchall()]
            columns = [d[0] for d in cursor.description or []]
        except sqlite3.Error as exc:  # shown on the page instead of failing the whole tour
            error = str(exc)
        elapsed = (time.perf_counter() - started) * 1000
        if error is None:
            plan = [row["detail"] for row in connection.execute("EXPLAIN QUERY PLAN " + query["sql"])]
        results.append({**query, "columns": columns, "rows": rows, "elapsed": elapsed, "plan": plan,
                         "uses_index": any("INDEX" in step or "VIRTUAL TABLE" in step for step in plan),
                         "error": error})
    return results


def _sandbox(source):
    sandbox = sqlite3.connect(":memory:", isolation_level=None)
    source.backup(sandbox)
    sandbox.row_factory = sqlite3.Row
    sandbox.execute("PRAGMA foreign_keys = ON")
    return sandbox


def _stage_practice(sandbox):
    """Create practice reports and claims inside the in-memory copy only.

    Every row goes through the same triggers as the app. The real file is never opened
    for writing, so the demonstrations always have the same rows to work on.
    """
    reporter = sandbox.execute("INSERT INTO users (name, email) VALUES ('Practice reporter', 'practice@tour.invalid') "
                               "RETURNING id").fetchone()["id"]
    category = sandbox.execute("SELECT id FROM categories ORDER BY id LIMIT 1").fetchone()["id"]
    location = sandbox.execute("SELECT id FROM locations ORDER BY id LIMIT 1").fetchone()["id"]

    def found(title):
        return sandbox.execute("""INSERT INTO items (reporter_id, category_id, location_id, title, description, kind, report_date)
            VALUES (?, ?, ?, ?, 'Practice report that only exists in this copy.', 'Found', date('now')) RETURNING id""",
                               (reporter, category, location, title)).fetchone()["id"]

    def claim(item):
        return sandbox.execute("""INSERT INTO claims (item_id, claimant_id, explanation)
            VALUES (?, ?, 'Practice claim created inside the in-memory copy for this tour.') RETURNING id""",
                               (item, reporter)).fetchone()["id"]

    reserved_item, disputed_item = found("Practice earbuds"), found("Practice backpack")
    approved, competing, disputed = claim(reserved_item), claim(reserved_item), claim(disputed_item)
    sandbox.execute("UPDATE claims SET collection_instructions = 'Pick up at the desk', stage = 'Awaiting collection' "
                    "WHERE id = ?", (approved,))
    sandbox.execute("INSERT INTO ownership_disputes (item_id, reason) VALUES (?, 'Two people described the same item.')",
                    (disputed_item,))
    return {"item": reserved_item, "open_claim": competing, "competing_claim": competing,
            "approved_claim": approved, "disputed_claim": disputed}


def _transaction_demo(sandbox, claim_id):
    count_sql = "SELECT COUNT(*) FROM claim_events WHERE claim_id = ?"
    before = during = sandbox.execute(count_sql, (claim_id,)).fetchone()[0]
    error = None
    sandbox.execute("BEGIN")
    try:
        sandbox.execute("INSERT INTO claim_events (claim_id, stage, note) VALUES (?, 'In review', 'Staff opened the claim')",
                        (claim_id,))
        during = sandbox.execute(count_sql, (claim_id,)).fetchone()[0]
        sandbox.execute("UPDATE claims SET stage = 'Collected' WHERE id = ?", (claim_id,))
        sandbox.execute("COMMIT")
    except sqlite3.Error as exc:
        error = str(exc)
        sandbox.execute("ROLLBACK")
    after = sandbox.execute(count_sql, (claim_id,)).fetchone()[0]
    return {"sql": TRANSACTION_SQL, "before": before, "during": during, "after": after,
            "error": error, "target": claim_id}


def index_demo(connection):
    """The candidate query matching uses, planned with and without its indexes."""
    plan = lambda sql: [row["detail"] for row in connection.execute("EXPLAIN QUERY PLAN " + sql)]
    return {"sql": INDEX_DEMO, "indexed": plan(INDEX_DEMO),
            "scan": plan(INDEX_DEMO.replace("FROM items AS i", "FROM items AS i NOT INDEXED"))}


def app_sql(connection):
    names = {row["name"] for row in connection.execute("SELECT name FROM sqlite_master")}
    return [{"action": action, "sql": sql, "objects": [(name, name in names) for name in objects]}
            for action, sql, objects in APP_SQL]


def run_rules(source):
    sandbox = _sandbox(source)
    try:
        practice = _stage_practice(sandbox)
        outcomes = []
        for rule in RULES:
            target = practice[rule["target"]]
            snapshot = f"SELECT * FROM {_quote(rule['table'])} WHERE id = ?"
            before = [tuple(row) for row in sandbox.execute(snapshot, (target,))]
            try:
                sandbox.execute(rule["sql"], {"id": target})
                blocked, message = False, "Accepted"
            except sqlite3.Error as exc:
                blocked, message = True, " ".join(str(exc).split())
            after = [tuple(row) for row in sandbox.execute(snapshot, (target,))]
            outcomes.append({**rule, "skipped": False, "target": target, "blocked": blocked,
                             "message": message, "unchanged": before == after})
        return outcomes, _transaction_demo(sandbox, practice["open_claim"]), True
    finally:
        sandbox.close()


def build_tour(path):
    connection = _readonly(Path(path))
    try:
        started = time.perf_counter()
        schema = schema_overview(connection)
        queries = run_queries(connection)
        rules, transaction, staged = run_rules(connection)
        return {
            "schema": schema,
            "diagram": er_diagram(schema["tables"]),
            "queries": queries,
            "rules": rules,
            "transaction": transaction,
            "staged": staged,
            "indexing": index_demo(connection),
            "app_sql": app_sql(connection),
            "concepts": CONCEPTS,
            "total_ms": (time.perf_counter() - started) * 1000,
            "sqlite_version": sqlite3.sqlite_version,
        }
    finally:
        connection.close()
