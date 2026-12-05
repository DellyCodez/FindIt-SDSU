"""Database operations for authenticated students and custodial recovery workflows."""
from contextlib import contextmanager
import json
import sqlite3

from werkzeug.security import generate_password_hash


CLAIM_STAGES = ("Submitted", "In review", "Information requested", "Awaiting collection",
                "Collected", "Rejected", "Withdrawn", "Legacy returned")
WAITING = CLAIM_STAGES[:3]
ACCOUNT_FIELDS = "id, name, email, role"
CLAIM_SELECT = """
    SELECT c.id, c.item_id, c.account_id, c.lost_item_id, c.explanation, c.stage,
           c.created_at, c.collection_instructions, i.visibility,
           CASE WHEN i.visibility = 'Visible' THEN i.title END AS title,
           i.custody, i.custody_office
    FROM claims c JOIN items i ON i.id=c.item_id
"""


@contextmanager
def transaction(store):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        else:
            db.commit()


def create_account(store, name, email, password, *, staff=False):
    hashed = generate_password_hash(password)
    with store.connection() as db:
        row = db.execute("""INSERT INTO accounts(name,email,password_hash,role)
            VALUES(?,?,?,?) ON CONFLICT(email) DO NOTHING RETURNING id""",
            (name, email, hashed, "staff" if staff else "member")).fetchone()
    return row[0] if row else None


def account(store, *, account_id=None, email=None):
    with store.connection() as db:
        row = db.execute("SELECT " + ACCOUNT_FIELDS + ", password_hash FROM accounts WHERE " +
                         ("id = ?" if account_id is not None else "email = ?"),
                         (account_id if account_id is not None else email,)).fetchone()
    return dict(row) if row else None


def account_counts(store, owner):
    with store.connection() as db:
        reports = dict(db.execute("""SELECT kind, count(*) FROM items WHERE account_id = ?
                      AND resolution IS NULL AND status='Open' GROUP BY kind""", (owner,)))
        pending = db.execute("""SELECT count(*) FROM claims WHERE account_id=? AND stage IN
                             ('Submitted','In review','Information requested','Awaiting collection')""", (owner,)).fetchone()[0]
        recovered = db.execute("""SELECT count(*) FROM claims WHERE account_id=? AND stage='Collected'""", (owner,)).fetchone()[0]
        recovered += db.execute("""SELECT count(*) FROM recoveries WHERE actor_id=? AND method='Independent'""", (owner,)).fetchone()[0]
    return reports.get("Lost", 0), reports.get("Found", 0), pending, recovered


def report_for_owner(store, item_id, owner):
    with store.connection() as db:
        row = db.execute("""SELECT i.*, c.name AS category, l.name AS location FROM items i
          JOIN categories c ON c.id=i.category_id JOIN locations l ON l.id=i.location_id
          WHERE i.id=? AND i.account_id=?""", (item_id, owner)).fetchone()
    return dict(row) if row else None


def eligible_report(db, item_id, owner):
    return db.execute("""SELECT id,kind FROM items WHERE id=? AND account_id=? AND status='Open'
        AND visibility='Visible' AND resolution IS NULL AND NOT EXISTS (
            SELECT 1 FROM inventory iv WHERE iv.item_id=items.id
        ) AND NOT EXISTS (SELECT 1 FROM claims WHERE (item_id=items.id OR lost_item_id=items.id)
            AND stage IN ('Submitted','In review','Information requested','Awaiting collection'))""", (item_id, owner)).fetchone()


def close_report(store, item_id, owner, action):
    if action not in ("close", "recover"):
        return False
    with transaction(store) as db:
        item = eligible_report(db, item_id, owner)
        if not item or (action == "recover" and item["kind"] != "Lost"):
            return False
        if action == "recover":
            db.execute("INSERT INTO recoveries(item_id,actor_id,method) VALUES (?,?,'Independent')",
                       (item_id, owner))
        db.execute("UPDATE items SET resolution=? WHERE id=?",
                   ("Recovered" if action == "recover" else "Closed", item_id))
    return True


def claim_event(db, claim_id, actor, stage, note=None):
    db.execute("INSERT INTO claim_events(claim_id,actor_id,stage,note) VALUES (?,?,?,?)",
               (claim_id, actor, stage, note or None))


def get_claim(store, claim_id, owner=None):
    with store.connection() as db:
        sql = CLAIM_SELECT + " WHERE c.id = ?"
        params = (claim_id,)
        if owner is not None:
            sql += " AND c.account_id = ?"
            params += (owner,)
        row = db.execute(sql, params).fetchone()
        events = db.execute("SELECT stage,note,created_at FROM claim_events WHERE claim_id=? ORDER BY id",
                            (claim_id,)).fetchall() if row else []
    return (dict(row), events) if row else (None, [])


def change_claim(store, claim_id, action, text="", actor=None, *, claimant=False):
    with transaction(store) as db:
        row = db.execute(CLAIM_SELECT + " WHERE c.id=?", (claim_id,)).fetchone()
        if not row or (claimant and row["account_id"] != actor):
            return False
        stage = row["stage"]
        if claimant:
            decisions = {"reply": ("In review", ("Information requested",)),
                         "withdraw": ("Withdrawn", WAITING)}
        else:
            decisions = {"review": ("In review", ("Submitted",)),
                         "request": ("Information requested", WAITING[:2]),
                         "approve": ("Awaiting collection", WAITING),
                         "reject": ("Rejected", WAITING + ("Awaiting collection",)),
                         "collect": ("Collected", ("Awaiting collection",))}
        decision = decisions.get(action)
        if not decision or stage not in decision[1] or len(text) > 600:
            return False
        next_stage = decision[0]
        if action in ("request", "reply", "approve") and len(text.strip()) < 5:
            return False
        try:
            if action == "collect":
                db.execute("INSERT INTO recoveries(item_id,claim_id,actor_id,method) VALUES (?,?,?,'Handover')",
                           (row["item_id"], claim_id, actor))
            db.execute("""UPDATE claims SET stage=?, collection_instructions=
                          CASE WHEN ?='approve' THEN ? ELSE collection_instructions END WHERE id=?""",
                       (next_stage, action, text, claim_id))
        except sqlite3.IntegrityError:
            db.rollback()
            return False
        claim_event(db, claim_id, actor, next_stage, text if action in ("request", "reply", "reject") else None)
        if action == "collect":
            db.execute("UPDATE items SET status='Returned' WHERE id=?", (row["item_id"],))
            if row["lost_item_id"]:
                db.execute("UPDATE items SET resolution='Recovered' WHERE id=? AND resolution IS NULL",
                           (row["lost_item_id"],))
            competing = db.execute("""UPDATE claims SET stage='Rejected' WHERE id<>? AND
                (item_id=? OR lost_item_id=?) AND stage IN ('Submitted','In review','Information requested')
                RETURNING id""", (claim_id, row["item_id"], row["lost_item_id"])).fetchall()
            for other in competing:
                claim_event(db, other[0], actor, "Rejected", "The item has already been recovered.")
            db.execute("""INSERT INTO inventory_events(item_id,actor_id,action,location_id,storage)
                          SELECT item_id,?,'Collected',location_id,storage FROM inventory WHERE item_id=?""",
                       (actor, row["item_id"]))
    return True


def save_item(store, account_id, item_id, save):
    with store.connection() as db:
        if not save:
            db.execute("DELETE FROM saved_items WHERE account_id=? AND item_id=?", (account_id, item_id))
            return
        db.execute("""INSERT OR IGNORE INTO saved_items(account_id,item_id)
                      SELECT ?, id FROM items WHERE id=? AND visibility='Visible'""", (account_id, item_id))


def save_search(store, account_id, filters):
    criteria = json.dumps({key: value for key, value in filters.items() if value}, sort_keys=True)
    with transaction(store) as db:
        if db.execute("SELECT count(*) FROM saved_searches WHERE account_id=?", (account_id,)).fetchone()[0] >= 20:
            return False
        db.execute("INSERT OR IGNORE INTO saved_searches(account_id,criteria) VALUES (?,?)", (account_id, criteria))
    return True


def notifications(store, owner, limit=50):
    with store.connection() as db:
        return db.execute("""SELECT n.*, i.title FROM notifications n
            LEFT JOIN items i ON i.id=n.item_id WHERE n.account_id=?
            AND (n.item_id IS NULL OR (i.visibility='Visible' AND i.resolution IS NULL))
            AND (n.related_item_id IS NULL OR EXISTS (SELECT 1 FROM items x WHERE x.id=n.related_item_id
                  AND x.visibility='Visible' AND x.resolution IS NULL))
            ORDER BY n.id DESC LIMIT ?""", (owner, limit)).fetchall()


def unread_notifications(store, owner):
    with store.connection() as db:
        return db.execute("""SELECT count(*) FROM notifications n
            LEFT JOIN items i ON i.id=n.item_id WHERE n.account_id=? AND n.read_at IS NULL
            AND (n.item_id IS NULL OR (i.visibility='Visible' AND i.resolution IS NULL))
            AND (n.related_item_id IS NULL OR EXISTS (SELECT 1 FROM items x WHERE x.id=n.related_item_id
                  AND x.visibility='Visible' AND x.resolution IS NULL))""", (owner,)).fetchone()[0]


def record_inventory(store, item, actor, action, data):
    with transaction(store) as db:
        current = db.execute("""SELECT i.kind,i.status,i.resolution,i.location_id AS report_location,
            iv.location_id,iv.storage,iv.archived_at FROM items i LEFT JOIN inventory iv ON iv.item_id=i.id
            WHERE i.id=?""", (item,)).fetchone()
        if not current or current["kind"] != "Found" or current["archived_at"]:
            return False
        if action == "archive":
            if not current["storage"] or current["status"] != "Returned":
                return False
            db.execute("UPDATE inventory SET archived_at=CURRENT_TIMESTAMP WHERE item_id=?", (item,))
            location, storage, event = current["location_id"], current["storage"], "Archived"
        else:
            if current["status"] != "Open" or current["resolution"]:
                return False
            storage, condition, note = (data.get(key, "").strip() for key in ("storage", "condition", "notes"))
            if not 1 <= len(storage) <= 80 or condition not in ("Good","Worn","Damaged","Unknown") or len(note) > 600:
                return False
            location = db.execute("SELECT id FROM locations WHERE name=?", (data.get("location"),)).fetchone()
            if not location:
                return False
            location = location[0]
            if current["storage"]:
                event = "Transferred" if location != current["location_id"] else "Updated"
                db.execute("UPDATE inventory SET location_id=?,storage=?,condition=?,notes=? WHERE item_id=?",
                           (location, storage, condition, note, item))
            else:
                event = "Received"
                db.execute("""INSERT INTO inventory(item_id,location_id,storage,condition,notes,received_by)
                              VALUES (?,?,?,?,?,?)""", (item, location, storage, condition, note, actor))
        db.execute("INSERT INTO inventory_events(item_id,actor_id,action,location_id,storage) VALUES (?,?,?,?,?)",
                   (item, actor, event, location, storage))
    return True
