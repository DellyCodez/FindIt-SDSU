"""Our SQLite layer: everything the public pages read and write."""

from contextlib import contextmanager
import os
from pathlib import Path
import json
import sqlite3
import time
from uuid import uuid4

from .matching import ALERT_AT, possible_matches
from .search import fts_expression
from .workspace import OPEN_CLAIM_LIMIT, claim_event, change_claim, eligible_report


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = PROJECT_ROOT / "instance" / "findit.sqlite3"
DEMO_REPORTER_EMAIL = "reporter@example.test"
SCHEMA_VERSION = 13


def database_path():
    return Path(os.environ.get("FINDIT_DB_PATH", DEFAULT_DATABASE)).expanduser().resolve()


def connect(path):
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


class SQLiteStore:
    def __init__(self, path=None, upload_dir=None):
        self.path = Path(path or database_path()).resolve()
        self.upload_dir = Path(upload_dir or os.environ.get("FINDIT_UPLOAD_DIR") or
                               self.path.parent / "uploads").expanduser().resolve()
        if not self.path.is_file():
            raise RuntimeError(f"Database missing at {self.path}. Run: python -m app.init_db")
        with self.connection() as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise RuntimeError("Database schema version is unknown. Run the documented setup.")

    @contextmanager
    def connection(self):
        connection = connect(self.path)
        try:
            yield connection
        finally:
            connection.close()

    def list_categories(self):
        with self.connection() as connection:
            return [row[0] for row in connection.execute("SELECT name FROM categories ORDER BY id")]

    def reserve_submission(self, action, actor_key, limit, window_seconds):
        """Atomically count attempts across workers without storing a raw address."""
        now = int(time.time())
        with self.connection() as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("DELETE FROM submission_attempts WHERE created_at < ?", (now - 86400,))
                count = connection.execute("""SELECT COUNT(*) FROM submission_attempts
                    WHERE action = ? AND actor_key = ? AND created_at > ?""",
                    (action, actor_key, now - window_seconds)).fetchone()[0]
                if count >= limit:
                    connection.rollback()
                    return False
                connection.execute("""INSERT INTO submission_attempts(action, actor_key, created_at)
                    VALUES (?, ?, ?)""", (action, actor_key, now))
                connection.commit()
                return True
            except Exception:
                connection.rollback()
                raise

    def list_locations(self):
        with self.connection() as connection:
            return [row[0] for row in connection.execute("SELECT name FROM locations ORDER BY id")]

    ITEM_SELECT = """
        SELECT i.id, i.kind, i.title, i.description, i.report_date, i.status, i.visibility,
               i.category_id, i.location_id, i.area, i.item_type, i.brand, i.model, i.color,
               i.distinguishing_features, i.account_id, i.precision, i.observed_time,
               i.custody, i.custody_office, iv.item_id IS NOT NULL AS in_inventory,
               rs.recovery_status,
               i.image_key AS image, c.name AS category, l.name AS location,
               cover.id AS photo_id
        FROM items AS i
        JOIN categories AS c ON c.id = i.category_id
        JOIN locations AS l ON l.id = i.location_id
        JOIN report_2_status AS rs ON rs.id = i.id
        LEFT JOIN inventory AS iv ON iv.item_id = i.id
        LEFT JOIN item_photos AS cover ON cover.item_id = i.id AND cover.position = 1
    """

    def item_query(self, filters, *, item_id=None, ordering=True):
        conditions, values = ["i.visibility = 'Visible'"], []
        query = filters.get("q", "")[:120].strip()
        terms = fts_expression(query)
        sql = self.ITEM_SELECT
        if terms:
            sql += " JOIN report_search ON report_search.rowid = i.id"
            conditions.append("report_search MATCH ?")
            values.append(terms)
        elif query:
            conditions.append("0")
        for key, column in (("kind", "i.kind"), ("category", "c.name"), ("location", "l.name"),
                            ("brand", "i.brand COLLATE NOCASE"), ("color", "i.color"),
                            ("status", "rs.recovery_status")):
            if filters.get(key):
                conditions.append(f"{column} = ?")
                values.append(filters[key])
        for key, operator in (("from", ">="), ("to", "<=")):
            if filters.get(key):
                conditions.append(f"i.report_date {operator} ?")
                values.append(filters[key])
        if item_id is not None:
            conditions.append("i.id = ?")
            values.append(item_id)
        sql += " WHERE " + " AND ".join(conditions)
        if ordering:
            sort = filters.get("sort", "newest")
            if sort == "oldest":
                sql += " ORDER BY i.report_date ASC, i.id ASC"
            elif sort == "relevance" and terms:
                sql += " ORDER BY bm25(report_search, 10, 1, 2, 3, 4, 4, 2, 2, 2), i.report_date DESC, i.id DESC"
            else:
                sql += " ORDER BY i.report_date DESC, i.id DESC"
        return sql, values

    def list_items(self, filters=None, *, limit=None, offset=0):
        sql, values = self.item_query(filters or {})
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            values.extend((limit, offset))
        with self.connection() as connection:
            return [dict(row) for row in connection.execute(sql, values)]

    def count_items(self, filters):
        sql, values = self.item_query(filters, ordering=False)
        with self.connection() as db:
            return db.execute(f"SELECT count(*) FROM ({sql})", values).fetchone()[0]

    def brands(self):
        with self.connection() as db:
            return [r[0] for r in db.execute("""SELECT min(brand) FROM items WHERE visibility='Visible'
                AND brand IS NOT NULL GROUP BY brand COLLATE NOCASE ORDER BY min(brand) LIMIT 100""")]

    def saved_item_ids(self, account_id):
        with self.connection() as db:
            return {row[0] for row in db.execute("SELECT item_id FROM saved_items WHERE account_id=?", (account_id,))}

    def owned_items(self, owner):
        with self.connection() as db:
            return [dict(row) for row in db.execute(self.ITEM_SELECT +
                " WHERE i.account_id=? ORDER BY i.id DESC LIMIT 100", (owner,))]

    def saved_items(self, owner):
        with self.connection() as db:
            return [dict(row) for row in db.execute(self.ITEM_SELECT + """ JOIN saved_items s ON s.item_id=i.id
                WHERE s.account_id=? AND i.visibility='Visible' ORDER BY s.created_at DESC,i.id DESC LIMIT 100""", (owner,))]

    def match_candidates(self, item, first_date, last_date, *, connection=None):
        """Fetch plausible opposite-type reports using the composite matching index."""
        kind = "Found" if item["kind"] == "Lost" else "Lost"
        sql = self.ITEM_SELECT + """
            WHERE i.kind = ? AND i.status = 'Open' AND i.visibility = 'Visible' AND i.category_id = ?
              AND i.report_date BETWEEN ? AND ? AND i.id != ? AND rs.recovery_status = 'Open'
        """
        values = [kind, item["category_id"], first_date, last_date, item["id"]]
        if item.get("item_type") and item["item_type"] != "Other":
            sql += " AND (i.item_type = ? OR i.item_type IS NULL OR i.item_type = 'Other')"
            values.append(item["item_type"])
        if item.get("color") and item["color"] != "Other":
            sql += " AND (i.color IS NULL OR i.color = 'Other' OR i.color = ?)"
            values.append(item["color"])
        sql += " ORDER BY i.report_date DESC, i.id DESC LIMIT 300"
        if connection is not None:
            return [dict(row) for row in connection.execute(sql, values)]
        with self.connection() as connection:
            return [dict(row) for row in connection.execute(sql, values)]

    def get_item(self, item_id):
        with self.connection() as connection:
            row = connection.execute(self.ITEM_SELECT + " WHERE i.id = ? AND i.visibility = 'Visible'", (item_id,)).fetchone()
            return dict(row) if row else None

    def list_photos(self, item_id):
        with self.connection() as connection:
            return [dict(row) for row in connection.execute("""
                SELECT id, item_id, position, width, height FROM item_photos
                WHERE item_id = ? ORDER BY position
            """, (item_id,))]

    def get_photo(self, photo_id):
        with self.connection() as connection:
            row = connection.execute("""
                SELECT p.file_name, p.mime_type FROM item_photos AS p
                JOIN items AS i ON i.id = p.item_id
                WHERE p.id = ? AND i.visibility = 'Visible'
            """, (photo_id,)).fetchone()
            return dict(row) if row else None

    def create_item(self, data, photos=None, *, fingerprint=None, account_id=None):
        photos = photos or []
        if len(photos) > 3:
            raise ValueError("An item can have at most three photos")
        written = []
        with self.connection() as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                if fingerprint:
                    now = int(time.time())
                    connection.execute("DELETE FROM report_deduplication WHERE created_at < ?", (now - 900,))
                    existing = connection.execute(
                        "SELECT item_id FROM report_deduplication WHERE digest = ?", (fingerprint,)).fetchone()
                    if existing:
                        connection.rollback()
                        return None
                # users keeps the contact recorded with each submission (Phase 1 guest reports had
                # no account). A signed-in reporter's own name and email are that contact.
                reporter_email = DEMO_REPORTER_EMAIL
                if account_id:
                    owner = connection.execute("SELECT name, email FROM accounts WHERE id = ?", (account_id,)).fetchone()
                    if owner:
                        connection.execute("INSERT INTO users(name, email) VALUES (?, ?) ON CONFLICT(email) DO NOTHING",
                                           (owner["name"], owner["email"]))
                        reporter_email = owner["email"]
                cursor = connection.execute("""
                    INSERT INTO items
                        (reporter_id, category_id, location_id, title, description, kind,
                         report_date, item_type, brand, model, color, contact_email,
                         distinguishing_features, account_id, precision, observed_time, custody, custody_office,
                         private_details, area)
                    VALUES (
                        (SELECT id FROM users WHERE email = ?),
                        (SELECT id FROM categories WHERE name = ?),
                        (SELECT id FROM locations WHERE name = ?),
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                """, (reporter_email, data["category"], data["location"],
                      data["title"], data["description"], data["kind"], data["report_date"],
                      data.get("item_type") or None, data.get("brand") or None,
                      data.get("model") or None, data.get("color") or None,
                      data.get("contact_email") or None,
                      data.get("distinguishing_features") or None, account_id, data.get("precision", "Exact"),
                      data.get("observed_time") or None, data.get("custody") or None, data.get("custody_office") or None,
                      data.get("private_details") or None, data.get("area") or None))
                self.write_photos(connection, cursor.lastrowid, photos, written)
                if fingerprint:
                    connection.execute("INSERT INTO report_deduplication VALUES (?, ?, ?)",
                                       (fingerprint, cursor.lastrowid, now))
                item = connection.execute(self.ITEM_SELECT + " WHERE i.id = ?", (cursor.lastrowid,)).fetchone()
                if account_id:
                    self.notify_report(connection, dict(item))
                connection.commit()
            except Exception:
                connection.rollback()
                for path in written:
                    path.unlink(missing_ok=True)
                raise
        return dict(item)

    def write_photos(self, db, item_id, photos, written):
        if not photos:
            return
        self.upload_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        for position, photo in enumerate(photos, 1):
            file_name = uuid4().hex + ".webp"
            path = self.upload_dir / file_name
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as output:
                written.append(path)
                output.write(photo["data"])
            db.execute("""INSERT INTO item_photos(item_id,file_name,position,mime_type,width,height,byte_count)
                          VALUES(?,?,?,?,?,?,?)""", (item_id, file_name, position, photo["mime_type"],
                                                    photo["width"], photo["height"], photo["byte_count"]))

    def edit_item(self, item_id, owner, data, photos):
        written, replaced = [], []
        with self.connection() as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                if not eligible_report(db, item_id, owner):
                    db.rollback()
                    return False
                db.execute("""UPDATE items SET category_id=(SELECT id FROM categories WHERE name=?),
                    location_id=(SELECT id FROM locations WHERE name=?), title=?,description=?,report_date=?,
                    item_type=?,brand=?,model=?,color=?,contact_email=?,distinguishing_features=?,
                    precision=?,observed_time=?,custody=?,custody_office=?,private_details=?,area=? WHERE id=?""",
                    (data["category"],data["location"],data["title"],data["description"],data["report_date"],
                     data["item_type"],data["brand"] or None,data["model"] or None,data["color"] or None,
                     data["contact_email"] or None,data["distinguishing_features"] or None,data["precision"],
                     data["observed_time"] or None,data["custody"] or None,data["custody_office"] or None,
                     data["private_details"] or None,data.get("area") or None,item_id))
                if photos or data.get("remove_photos"):
                    replaced = [row[0] for row in db.execute("DELETE FROM item_photos WHERE item_id=? RETURNING file_name", (item_id,))]
                    self.write_photos(db, item_id, photos, written)
                item = db.execute(self.ITEM_SELECT + " WHERE i.id=?", (item_id,)).fetchone()
                self.notify_report(db, dict(item))
                db.commit()
            except Exception:
                db.rollback()
                for path in written:
                    path.unlink(missing_ok=True)
                raise
        for filename in replaced:
            try:
                (self.upload_dir / filename).unlink(missing_ok=True)
            except OSError:
                # A stale file without metadata cannot be served and can be cleaned up later.
                pass
        return True

    def notify_report(self, db, item):
        def write(owner, key, kind, main, other, message):
            db.execute("""INSERT OR IGNORE INTO notifications(account_id,dedupe,kind,item_id,related_item_id,message)
                VALUES (?,?,?,?,?,?)""", (owner,key,kind,main,other,message))
        matches = possible_matches(self, item, limit=20, minimum=ALERT_AT, candidate_query=self.match_candidates,
                                   connection=db)
        # One found item that fits several lost reports is ambiguous: say so, without naming anyone.
        several = item["kind"] == "Found" and len(matches) > 1
        for match in matches:
            other = match["item"]
            key = ":".join(map(str, sorted((item["id"], other["id"]))))
            if item["account_id"] != other["account_id"]:
                for report, related in ((item, other), (other, item)):
                    if report["account_id"]:
                        message = "A possible match shares details with your report."
                        if several:
                            message = ("Several lost reports share details with this found item."
                                       if report["kind"] == "Found" else
                                       "A found item shares details with your report, and with other people's. "
                                       "Staff will check proof of ownership before anyone collects it.")
                        write(report["account_id"], "match:" + key, "Match", report["id"], related["id"], message)
        for search in db.execute("SELECT id,account_id,criteria FROM saved_searches WHERE account_id<>?", (item["account_id"],)):
            sql, values = self.item_query(json.loads(search["criteria"]), item_id=item["id"], ordering=False)
            if db.execute(sql, values).fetchone():
                write(search["account_id"], f"search:{search['id']}:{item['id']}", "Search", item["id"], None,
                      "A new or updated report matches your saved search.")

    def submit_claim(self, item_id, data, *, receipt_digest=None, account_id=None, lost_item_id=None, answers=None,
                     evidence=None, photos=None):
        written = []
        with self.connection() as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                item = connection.execute(
                    "SELECT id FROM report_2_status WHERE id = ? AND kind = 'Found' AND recovery_status = 'Open' AND visibility = 'Visible'",
                    (item_id,),
                ).fetchone()
                if item is None:
                    connection.rollback()
                    return None
                connection.execute("""
                    INSERT INTO users(name, email) VALUES (?, ?)
                    ON CONFLICT(email) DO NOTHING
                """, (data["name"], data["contact"]))
                claimant_id = connection.execute(
                    "SELECT id FROM users WHERE email = ?", (data["contact"],)
                ).fetchone()[0]
                if connection.execute(
                    """SELECT 1 FROM claims WHERE item_id = ? AND stage NOT IN ('Rejected','Withdrawn')
                         AND ((? IS NULL AND account_id IS NULL AND claimant_id=?) OR account_id=?)""",
                    (item_id, account_id, claimant_id, account_id),
                ).fetchone():
                    connection.rollback()
                    return {"error": "duplicate"}
                # Blind questions only work if nobody can keep guessing: one try per account and item.
                if account_id and connection.execute("SELECT 1 FROM item_checks WHERE item_id=?", (item_id,)).fetchone()                         and connection.execute("SELECT 1 FROM claims WHERE item_id=? AND account_id=?",
                                               (item_id, account_id)).fetchone():
                    connection.rollback()
                    return {"error": "answered"}
                # Someone claiming every lookalike pair of AirPods is fishing. Cap open claims per category.
                if account_id and connection.execute(
                    """SELECT count(*) FROM claims c JOIN items i ON i.id=c.item_id
                       WHERE c.account_id=? AND c.stage IN ('Submitted','In review','Information requested','Awaiting collection')
                         AND i.category_id=(SELECT category_id FROM items WHERE id=?)""",
                    (account_id, item_id),
                ).fetchone()[0] >= OPEN_CLAIM_LIMIT:
                    connection.rollback()
                    return {"error": "limit"}
                cursor = connection.execute("""
                    INSERT INTO claims(item_id, claimant_id, explanation, account_id, lost_item_id)
                    VALUES (?, ?, ?, ?, ?)
                """, (item_id, claimant_id, data["explanation"], account_id, lost_item_id))
                claim_event(connection, cursor.lastrowid, account_id, "Submitted")
                connection.executemany("INSERT INTO claim_answers(claim_id,check_id,answer) VALUES (?,?,?)",
                                       [(cursor.lastrowid, check, text) for check, text in (answers or {}).items()])
                connection.executemany("INSERT INTO claim_evidence(claim_id,kind,detail) VALUES (?,?,?)",
                                       [(cursor.lastrowid, kind, text) for kind, text in (evidence or {}).items()])
                self.write_claim_photos(connection, cursor.lastrowid, photos or [], written)
                if receipt_digest:
                    connection.execute("INSERT INTO claim_receipts VALUES (?, ?)",
                                       (cursor.lastrowid, receipt_digest))
                connection.commit()
            except Exception:
                connection.rollback()
                for path in written:
                    path.unlink(missing_ok=True)
                raise
        return {"id": cursor.lastrowid}

    def write_claim_photos(self, db, claim_id, photos, written):
        """Earlier photos a claimant owns. Stored like item photos but served only to the claimant and staff."""
        if not photos:
            return
        self.upload_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        for photo in photos[:2]:
            file_name = uuid4().hex + ".webp"
            path = self.upload_dir / file_name
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as output:
                written.append(path)
                output.write(photo["data"])
            db.execute("INSERT INTO claim_photos(claim_id,file_name,width,height) VALUES (?,?,?,?)",
                       (claim_id, file_name, photo["width"], photo["height"]))

    def get_claim_receipt(self, digest):
        with self.connection() as connection:
            row = connection.execute("""
                SELECT cl.id, cl.item_id, cl.stage, cl.stage AS status, cl.created_at, i.visibility,
                       CASE WHEN cl.stage='Awaiting collection' THEN cl.collection_instructions END AS collection_instructions,
                       CASE WHEN i.visibility = 'Visible' THEN i.title END AS title
                FROM claim_receipts AS r
                JOIN claims AS cl ON cl.id = r.claim_id
                JOIN items AS i ON i.id = cl.item_id WHERE r.digest = ?
            """, (digest,)).fetchone()
            return dict(row) if row else None

    def list_claims(self, status=None, limit=-1, offset=0, *, query=""):
        stage = " AND cl.stage = ?" if status else ""
        params = (status,) if status else ()
        if status == "Needs review":
            stage = " AND cl.stage IN ('Submitted','In review')"
            params = ()
        with self.connection() as connection:
            rows = connection.execute("""
                SELECT cl.id, cl.item_id, cl.explanation, cl.stage AS status, cl.created_at,
                       coalesce(a.name,u.name) AS name, coalesce(a.email,u.email) AS contact, i.title AS item_title,
                       cl.lost_item_id, i.private_details, cl.collection_instructions, iv.storage,
                       l.title AS lost_title, i.description AS item_description,
                       i.status AS item_status, i.visibility AS item_visibility,
                       i.contact_email AS reporter_contact,
                       CASE WHEN i.visibility = 'Visible' THEN cover.id END AS photo_id,
                       (SELECT count(*) FROM claims x WHERE x.item_id = cl.item_id
                          AND x.stage NOT IN ('Rejected','Withdrawn')) AS claim_count,
                       (SELECT w.role <> 'staff' FROM claim_messages m JOIN accounts w ON w.id = m.author_id
                          WHERE m.claim_id = cl.id ORDER BY m.id DESC LIMIT 1) AS new_message,
                       EXISTS (SELECT 1 FROM ownership_disputes d WHERE d.item_id = cl.item_id
                          AND d.resolved_at IS NULL) AS disputed
                FROM claims AS cl
                JOIN users AS u ON u.id = cl.claimant_id
                JOIN items AS i ON i.id = cl.item_id
                LEFT JOIN accounts a ON a.id=cl.account_id
                LEFT JOIN inventory iv ON iv.item_id=i.id
                LEFT JOIN items l ON l.id=cl.lost_item_id
                LEFT JOIN item_photos AS cover ON cover.item_id = i.id AND cover.position = 1
                WHERE (?='' OR instr(lower(i.title),lower(?))>0 OR CAST(cl.id AS TEXT)=?)
                """ + stage + " ORDER BY cl.id DESC LIMIT ? OFFSET ?",
                (query, query, query.removeprefix("#")) + params + (limit, offset)).fetchall()
        return [dict(**{key: row[key] for key in row.keys() if key != "item_title"},
                     item={"title": row["item_title"]}) for row in rows]

    def inventory_records(self, *, query="", state="", sort="newest", limit=13, offset=0):
        order = "ASC" if sort == "oldest" else "DESC"
        with self.connection() as db:
            return db.execute(f"""
                SELECT iv.*, i.title, i.status, l.name AS location, c.name AS category,
                       CASE WHEN i.visibility='Visible' THEN p.id END AS photo_id
                FROM inventory iv
                JOIN items i ON i.id=iv.item_id JOIN locations l ON l.id=iv.location_id
                JOIN categories c ON c.id=i.category_id
                LEFT JOIN item_photos p ON p.item_id=i.id AND p.position=1
                WHERE (?='' OR instr(lower(i.title||' '||iv.storage||' '||l.name||' INV-'||printf('%06d',i.id)),lower(?))>0)
                  AND (?='' OR (?='Archived' AND iv.archived_at IS NOT NULL) OR
                       (?='In custody' AND iv.archived_at IS NULL AND i.status='Open') OR
                       (?='Collected' AND iv.archived_at IS NULL AND i.status='Returned'))
                ORDER BY iv.received_at {order}, iv.item_id {order} LIMIT ? OFFSET ?
            """, (query, query, state, state, state, state, limit, offset)).fetchall()

    def list_moderation_items(self, visibility=None, limit=-1, offset=0, *, kind="", query=""):
        with self.connection() as connection:
            return [dict(row) for row in connection.execute(self.ITEM_SELECT + """
                WHERE (?='' OR i.visibility=?) AND (?='' OR i.kind=?)
                AND (?='' OR instr(lower(i.title||' '||i.description),lower(?))>0)
                ORDER BY i.id DESC LIMIT ? OFFSET ?""",
                (visibility or "",visibility,kind,kind,query,query,limit,offset))]
    def set_item_visibility(self, item_id, visibility):
        if visibility not in ("Visible", "Hidden"):
            return False
        with self.connection() as connection:
            cursor = connection.execute(
                "UPDATE items SET visibility = ? WHERE id = ? AND visibility != ?",
                (visibility, item_id, visibility),
            )
            return cursor.rowcount == 1

    def review_claim(self, claim_id, action):
        return change_claim(self, claim_id, action, "Contact the review team to arrange collection." if action == "approve" else "")
