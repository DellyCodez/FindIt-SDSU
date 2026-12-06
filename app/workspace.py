"""Database operations for authenticated students and custodial recovery workflows."""
from contextlib import contextmanager
import json
import sqlite3

from werkzeug.security import generate_password_hash


CLAIM_STAGES = ("Submitted", "In review", "Information requested", "Awaiting collection",
                "Collected", "Rejected", "Withdrawn", "Legacy returned")
WAITING = CLAIM_STAGES[:3]
OPEN_CLAIM = WAITING + ("Awaiting collection",)
OPEN_CLAIM_LIMIT = 3  # open claims one account may hold at once in a single category
VERIFICATIONS = ("Described hidden details correctly", "Paired or unlocked with their own device",
                 "Showed an earlier photo of it", "Serial number or receipt matched")
# Questions anyone can answer about their own things without looking anything up.
CHECK_QUESTIONS = (
    "What is inside it, or clipped or attached to it?",
    "What is on the outside, such as stickers, writing, scratches or dents?",
    "What color is its case, cover, strap or lid?",
    "Is anything missing, broken or worn on it?",
    "Where exactly did you leave it, and about what time?",
    "What was with it, such as a bag, a charger or keys?",
)
ANSWERS_ONLY = "Answered the owner questions for this item."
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
        if action == "collect" and text not in VERIFICATIONS:
            return False
        try:
            if action == "collect":
                db.execute("""INSERT INTO recoveries(item_id,claim_id,actor_id,method,verification)
                              VALUES (?,?,?,'Handover',?)""", (row["item_id"], claim_id, actor, text))
            db.execute("""UPDATE claims SET stage=?, collection_instructions=
                          CASE WHEN ?='approve' THEN ? ELSE collection_instructions END WHERE id=?""",
                       (next_stage, action, text, claim_id))
        except sqlite3.IntegrityError:
            db.rollback()
            return False
        claim_event(db, claim_id, actor, next_stage, text if action in ("request", "reply", "reject") else None)
        kind = {"request": "Information request", "reply": "Reply", "approve": "Collection instructions"}.get(action)
        if kind:
            add_thread_entry(db, claim_id, actor, text, kind)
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


def claim_messages(store, claim_id):
    with store.connection() as db:
        return db.execute("""SELECT m.id, m.body, m.kind, m.created_at, a.name, a.role FROM claim_messages m
            JOIN accounts a ON a.id=m.author_id WHERE m.claim_id=? ORDER BY m.id""", (claim_id,)).fetchall()


def send_claim_message(store, claim_id, author, body, *, staff=False):
    """Claimants write on their own open claims; staff may write on any open claim."""
    body = body.strip()
    if not 1 <= len(body) <= 600:
        return False
    with transaction(store) as db:
        claim = db.execute("SELECT account_id, stage FROM claims WHERE id=?", (claim_id,)).fetchone()
        if not claim or claim["stage"] not in OPEN_CLAIM or not (staff or claim["account_id"] == author):
            return False
        db.execute("INSERT INTO claim_messages(claim_id,author_id,body) VALUES (?,?,?)", (claim_id, author, body))
    return True


def read_checks(form):
    """Up to three question and answer pairs from a form, plus an error message if any pair is incomplete."""
    pairs, seen = [], set()
    for position in (1, 2, 3):
        question = form.get(f"check_question_{position}", "").strip()
        answer = " ".join(form.get(f"check_answer_{position}", "").split())
        if not question and not answer:
            continue
        if question not in CHECK_QUESTIONS or question in seen:
            return pairs, "Choose a different question from the list for each answer."
        if not 2 <= len(answer) <= 200:
            return pairs, "Write a short answer (2 to 200 characters) for each question you choose."
        seen.add(question)
        pairs.append((question, answer))
    return pairs, None


def item_checks(store, item_id, *, answers=True):
    """The owner questions on a found item. Answers are for the finder and staff only."""
    with store.connection() as db:
        rows = db.execute("SELECT id, position, question" + (", answer" if answers else "") +
                          " FROM item_checks WHERE item_id=? ORDER BY position", (item_id,)).fetchall()
    return [dict(row) for row in rows]


def checks_locked(store, item_id):
    with store.connection() as db:
        return db.execute("""SELECT 1 FROM claim_answers a JOIN item_checks k ON k.id=a.check_id
                             WHERE k.item_id=?""", (item_id,)).fetchone() is not None


def save_item_checks(store, item_id, pairs):
    """Replace a found item's questions. Refused once a claimant has answered them."""
    try:
        with transaction(store) as db:
            if db.execute("""SELECT 1 FROM claim_answers a JOIN item_checks k ON k.id=a.check_id
                             WHERE k.item_id=?""", (item_id,)).fetchone():
                return False
            db.execute("DELETE FROM item_checks WHERE item_id=?", (item_id,))
            db.executemany("INSERT INTO item_checks(item_id,position,question,answer) VALUES (?,?,?,?)",
                           [(item_id, position, question, answer)
                            for position, (question, answer) in enumerate(pairs, 1)])
    except sqlite3.IntegrityError:
        return False
    return True


def claim_answers(store, claim_id):
    """Each question with the hidden answer, what the claimant said, and the words they share."""
    from .matching import answer_overlap
    with store.connection() as db:
        rows = db.execute("""SELECT k.position, k.question, k.answer AS expected, a.answer AS given
            FROM claims c JOIN item_checks k ON k.item_id=c.item_id
            LEFT JOIN claim_answers a ON a.check_id=k.id AND a.claim_id=c.id
            WHERE c.id=? ORDER BY k.position""", (claim_id,)).fetchall()
    return [dict(row, shared=answer_overlap(row["expected"], row["given"])) for row in rows]


def own_answers(store, claim_id):
    """A claimant's own answers, without the hidden ones."""
    with store.connection() as db:
        return db.execute("""SELECT k.question, a.answer FROM claim_answers a
            JOIN item_checks k ON k.id=a.check_id WHERE a.claim_id=? ORDER BY k.position""", (claim_id,)).fetchall()


def answer_score(rows):
    answered = [row for row in rows if row["given"]]
    return sum(1 for row in answered if row["shared"]), len(rows)


def competing_claims(store, claim):
    """Other live claims on the same found item, with each claimant's evidence."""
    with store.connection() as db:
        return db.execute("""SELECT c.id, c.stage, c.explanation, c.lost_item_id, coalesce(a.name,u.name) AS name,
                lost.title AS lost_title, lost.private_details AS lost_private
            FROM claims c JOIN users u ON u.id=c.claimant_id LEFT JOIN accounts a ON a.id=c.account_id
            LEFT JOIN items lost ON lost.id=c.lost_item_id
            WHERE c.item_id=? AND c.id<>? AND c.stage NOT IN ('Rejected','Withdrawn')
            ORDER BY c.id""", (claim["item_id"], claim["id"])).fetchall()


def claim_history(store, claim_id):
    """Everything else this claimant has claimed, so staff can spot someone claiming every lookalike item.
    History only informs the reviewer. It never rejects a claim by itself."""
    open_stages = ",".join("?" * len(OPEN_CLAIM))
    with store.connection() as db:
        row = db.execute(f"""SELECT count(o.id) AS total,
                coalesce(sum(o.stage='Rejected'),0) AS rejected,
                coalesce(sum(o.stage='Collected'),0) AS collected,
                coalesce(sum(o.stage IN ({open_stages})),0) AS open,
                coalesce(sum(o.stage IN ({open_stages}) AND oi.category_id=ci.category_id),0) AS same_category,
                cat.name AS category
            FROM claims c JOIN items ci ON ci.id=c.item_id JOIN categories cat ON cat.id=ci.category_id
            LEFT JOIN claims o ON o.id<>c.id AND (o.account_id=c.account_id
                 OR (c.account_id IS NULL AND o.account_id IS NULL AND o.claimant_id=c.claimant_id))
            LEFT JOIN items oi ON oi.id=o.item_id
            WHERE c.id=? GROUP BY c.id""", OPEN_CLAIM + OPEN_CLAIM + (claim_id,)).fetchone()
    history = dict(row) if row else dict(total=0, rejected=0, collected=0, open=0, same_category=0, category="")
    flags = []
    if history["same_category"] >= 2:
        flags.append(f"Has {history['same_category']} other open claims on {history['category']} items. "
                     "Check they aren't claiming every lookalike.")
    if history["rejected"] >= 2:
        flags.append(f"{history['rejected']} earlier claims were rejected.")
    history["flags"] = flags
    return history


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


# ---- Ownership review ---------------------------------------------------------------------
# Evidence a claimant may give, by category. Every field is optional: many owners have no
# receipt, serial number or earlier photo, and that alone never counts against them.
EVIDENCE_FIELDS = {
    "Electronics": (
        ("Device model", "Model, if you know it", "e.g. AirPods Pro (2nd generation)"),
        ("Serial number", "Serial number or its last four characters", "e.g. Ends in H7QK"),
        ("Paired device", "Which of your devices it pairs with or shows up on", "e.g. Shows in Find My on my iPhone"),
        ("Purchase record", "Receipt, order or box you could show at pickup", "e.g. Online order from last spring"),
    ),
    "Bags": (
        ("Contents", "What is inside it", "e.g. Blue binder, a calculator and gym socks"),
        ("Hidden marking", "Name tags, initials or marks inside", "e.g. Initials on the inside label"),
        ("Damage or wear", "Damage, repairs or wear", "e.g. Frayed left strap"),
    ),
    "Keys": (
        ("Keychain", "Keychain, tags or ring", "e.g. Red fabric loop and a bottle opener"),
        ("What it opens", "What the keys open", "e.g. A Honda car key and a bike lock"),
    ),
    "Drinkware": (
        ("Stickers or markings", "Stickers, writing or markings", "e.g. Aztecs sticker near the base"),
        ("Damage or wear", "Scratches or dents", "e.g. Scuffed paint on one side"),
        ("Size or model", "Size or model", "e.g. 32 oz with a straw lid"),
    ),
    "Clothing": (
        ("Stickers or markings", "Markings, patches or writing", "e.g. Name written on the tag"),
        ("Damage or wear", "Stains, tears or wear", "e.g. Small tear by the left pocket"),
        ("Size or model", "Size, brand or fit", "e.g. Men's medium"),
    ),
}
EVIDENCE_FIELDS["Accessories"] = EVIDENCE_FIELDS["Other"] = (
    ("Hidden marking", "Marks only you would know about", "e.g. Scratch on the underside"),
    ("Damage or wear", "Damage or wear", "e.g. Worn corner"),
)
EVIDENCE_KINDS = tuple(dict.fromkeys(kind for fields in EVIDENCE_FIELDS.values() for kind, _, _ in fields))
SENSITIVE_TYPES = ("Wallet",)


def sensitive_item(item):
    """Wallets and IDs follow official campus procedure: no evidence is collected in FindIt."""
    text = f"{item.get('title', '')} {item.get('description', '')}".casefold()
    return item.get("item_type") in SENSITIVE_TYPES or any(word in text for word in ("wallet", "red id", "passport", "license"))


def evidence_fields(item):
    return () if sensitive_item(item) else EVIDENCE_FIELDS.get(item.get("category"), EVIDENCE_FIELDS["Other"])


def read_evidence(form, item):
    """Optional category evidence from the claim form, keyed by kind."""
    evidence = {}
    for kind, _, _ in evidence_fields(item):
        text = " ".join(form.get("evidence_" + kind.lower().replace(" ", "_"), "").split())
        if text:
            evidence[kind] = text[:300]
    return evidence


def claim_evidence(store, claim_id):
    with store.connection() as db:
        return db.execute("SELECT kind, detail FROM claim_evidence WHERE claim_id=? ORDER BY rowid", (claim_id,)).fetchall()


def claim_photos(store, claim_id):
    with store.connection() as db:
        return db.execute("SELECT id, file_name, width, height FROM claim_photos WHERE claim_id=? ORDER BY id",
                          (claim_id,)).fetchall()


def claim_photo(store, photo_id):
    with store.connection() as db:
        return db.execute("""SELECT p.file_name, c.account_id FROM claim_photos p JOIN claims c ON c.id=p.claim_id
                             WHERE p.id=?""", (photo_id,)).fetchone()


def add_thread_entry(db, claim_id, author, body, kind):
    """Copy a request, reply or pickup note into the claim's private thread."""
    if author and body and body.strip():
        db.execute("INSERT INTO claim_messages(claim_id,author_id,body,kind) VALUES (?,?,?,?)",
                   (claim_id, author, body.strip()[:600], kind))


def keep_in_review(store, claim_id, actor, note):
    note = " ".join(note.split())
    if not 5 <= len(note) <= 600:
        return False
    with transaction(store) as db:
        stage = db.execute("SELECT stage FROM claims WHERE id=?", (claim_id,)).fetchone()
        if not stage or stage[0] not in WAITING:
            return False
        if stage[0] != "In review":
            db.execute("UPDATE claims SET stage='In review' WHERE id=?", (claim_id,))
        claim_event(db, claim_id, actor, "In review", "Kept under review: " + note)
    return True


def verification(store, claim_id):
    with store.connection() as db:
        row = db.execute("SELECT * FROM claim_verifications WHERE claim_id=?", (claim_id,)).fetchone()
    return dict(row) if row else None


def arrange_verification(store, claim_id, actor, details):
    details = " ".join(details.split())
    if not 5 <= len(details) <= 400:
        return False
    try:
        with transaction(store) as db:
            stage = db.execute("SELECT stage FROM claims WHERE id=?", (claim_id,)).fetchone()
            if not stage or stage[0] not in WAITING:
                return False
            db.execute("""INSERT INTO claim_verifications(claim_id,arranged_by,details) VALUES (?,?,?)
                          ON CONFLICT(claim_id) DO UPDATE SET details=excluded.details, arranged_by=excluded.arranged_by,
                          arranged_at=CURRENT_TIMESTAMP, outcome=NULL, decided_at=NULL""", (claim_id, actor, details))
            if stage[0] == "Submitted":
                db.execute("UPDATE claims SET stage='In review' WHERE id=?", (claim_id,))
            claim_event(db, claim_id, actor, "In review", "In-person ownership check arranged.")
            add_thread_entry(db, claim_id, actor, details, "Verification")
    except sqlite3.IntegrityError:
        return False
    return True


def record_verification(store, claim_id, actor, outcome):
    if outcome not in ("Passed", "Not passed"):
        return False
    with transaction(store) as db:
        updated = db.execute("""UPDATE claim_verifications SET outcome=?, decided_at=CURRENT_TIMESTAMP
                                WHERE claim_id=? AND outcome IS NULL""", (outcome, claim_id)).rowcount
        if updated:
            stage = db.execute("SELECT stage FROM claims WHERE id=?", (claim_id,)).fetchone()[0]
            claim_event(db, claim_id, actor, stage, f"In-person ownership check: {outcome.lower()}.")
    return bool(updated)


def open_dispute(store, item_id):
    with store.connection() as db:
        row = db.execute("""SELECT * FROM ownership_disputes WHERE item_id=? AND resolved_at IS NULL""", (item_id,)).fetchone()
    return dict(row) if row else None


def dispute_history(store, item_id):
    with store.connection() as db:
        return db.execute("SELECT * FROM ownership_disputes WHERE item_id=? ORDER BY id DESC", (item_id,)).fetchall()


def mark_disputed(store, item_id, actor, reason):
    reason = " ".join(reason.split())
    if not 5 <= len(reason) <= 600:
        return False
    try:
        with transaction(store) as db:
            db.execute("INSERT INTO ownership_disputes(item_id,opened_by,reason) VALUES (?,?,?)", (item_id, actor, reason))
            for claim in db.execute("""SELECT id, stage FROM claims WHERE item_id=? AND stage IN
                    ('Submitted','In review','Information requested','Awaiting collection')""", (item_id,)).fetchall():
                claim_event(db, claim["id"], actor, claim["stage"], "Ownership marked as disputed. No one can collect the item until staff decide.")
    except sqlite3.IntegrityError:
        return False
    return True


def resolve_dispute(store, item_id, actor, resolution):
    resolution = " ".join(resolution.split())
    if not 5 <= len(resolution) <= 600:
        return False
    with transaction(store) as db:
        return bool(db.execute("""UPDATE ownership_disputes SET resolved_by=?, resolution=?, resolved_at=CURRENT_TIMESTAMP
                                  WHERE item_id=? AND resolved_at IS NULL""", (actor, resolution, item_id)).rowcount)


def mark_read(store, claim_id, account_id):
    with store.connection() as db:
        latest = db.execute("SELECT coalesce(max(id),0) FROM claim_messages WHERE claim_id=?", (claim_id,)).fetchone()[0]
        db.execute("""INSERT INTO claim_reads(claim_id,account_id,last_message_id) VALUES (?,?,?)
                      ON CONFLICT(claim_id,account_id) DO UPDATE SET last_message_id=max(last_message_id, excluded.last_message_id)""",
                   (claim_id, account_id, latest))


def last_read(store, claim_id, account_id):
    with store.connection() as db:
        row = db.execute("SELECT last_message_id FROM claim_reads WHERE claim_id=? AND account_id=?",
                         (claim_id, account_id)).fetchone()
    return row[0] if row else 0


def other_claims_exist(store, claim):
    """Whether anyone else has a live claim on the item. Never who, or what they said."""
    with store.connection() as db:
        return bool(db.execute("""SELECT 1 FROM claims WHERE item_id=? AND id<>?
            AND stage IN ('Submitted','In review','Information requested','Awaiting collection')""",
            (claim["item_id"], claim["id"])).fetchone())


def unread_for_staff(store, account_id):
    """Claim ids with claimant messages newer than this staff member last read."""
    with store.connection() as db:
        return {row[0] for row in db.execute("""SELECT m.claim_id FROM claim_messages m JOIN claims c ON c.id=m.claim_id
            LEFT JOIN claim_reads r ON r.claim_id=m.claim_id AND r.account_id=?
            WHERE m.author_id=c.account_id AND m.id > coalesce(r.last_message_id,0)
              AND c.stage IN ('Submitted','In review','Information requested','Awaiting collection')
            GROUP BY m.claim_id""", (account_id,))}


def unread_for_member(store, account_id):
    """Claim ids with staff messages this claimant has not opened yet."""
    with store.connection() as db:
        return {row[0] for row in db.execute("""SELECT m.claim_id FROM claim_messages m JOIN claims c ON c.id=m.claim_id
            JOIN accounts a ON a.id=m.author_id
            LEFT JOIN claim_reads r ON r.claim_id=m.claim_id AND r.account_id=c.account_id
            WHERE c.account_id=? AND a.role='staff' AND m.id > coalesce(r.last_message_id,0)
            GROUP BY m.claim_id""", (account_id,))}


ATTRIBUTES = (("category", "Category"), ("item_type", "Item type"), ("brand", "Brand"),
              ("model", "Model"), ("color", "Color"), ("location", "Place"))


def assess_claim(found, lost, answers, evidence, photos, checks_exist, *, finder_private=""):
    """What fits, what conflicts and what is missing. Advisory only: staff decide."""
    from .matching import same_attribute
    compatible, contradictory, missing = [], [], []
    if lost:
        for key, label in ATTRIBUTES:
            left, right = found.get(key), lost.get(key)
            if not left or not right or left == "Other" or right == "Other":
                continue
            if same_attribute(found, lost, key):
                compatible.append(f"{label}: {right}")
            elif key != "location":
                contradictory.append(f"{label}: lost report says {right}, item is {left}")
            else:
                missing.append(f"Lost in {right}, found in {left}. Possible, but worth asking about.")
        if lost.get("report_date") and found.get("report_date") and lost["report_date"] > found["report_date"]:
            contradictory.append(f"Reported lost on {lost['report_date']}, after the item was found on {found['report_date']}")
    else:
        missing.append("No lost report linked to this claim")
    if checks_exist:
        given = [row for row in answers if row["given"]]
        unknown = [row for row in given if row["given"].casefold().strip(" .!") in
                   ("i don't know", "i dont know", "not sure", "don't know", "dont know", "no idea", "idk", "unsure")]
        if unknown:
            missing.append(f"Said they don't know {len(unknown)} of {len(answers)} owner question{'s' if len(answers) != 1 else ''}")
    elif not finder_private:
        missing.append("The finder left no private details or owner questions. Add questions on the inventory page.")
    if not evidence and not photos:
        missing.append("No category evidence or earlier photos")
    return compatible, contradictory, missing


def custody_timeline(store, item):
    """Where a found item is, step by step. A finder's drop-off is never treated as a confirmed receipt."""
    if item["kind"] != "Found":
        return []
    with store.connection() as db:
        row = db.execute("""SELECT
            (SELECT received_at FROM inventory WHERE item_id=?) AS received_at,
            EXISTS(SELECT 1 FROM claims WHERE item_id=? AND stage NOT IN ('Withdrawn','Legacy returned')) AS claimed,
            EXISTS(SELECT 1 FROM claims WHERE item_id=? AND stage IN ('Awaiting collection','Collected')) AS approved,
            EXISTS(SELECT 1 FROM recoveries WHERE item_id=?) OR ?='Returned' AS collected""",
            (item["id"],) * 4 + (item["status"],)).fetchone()
    staff_intake = item.get("custody") == "Staff intake"
    dropped = item.get("custody") == "Turned in"
    return [
        ("Reported found", True, item["report_date"]),
        ("Finder reports a drop-off", dropped or staff_intake,
         f"At {item['custody_office']}, as the finder says" if dropped
         else "Handed straight to a campus desk" if staff_intake else "Still with the finder"),
        ("Receipt confirmed by staff", bool(row["received_at"]),
         "Staff have the item in a numbered storage spot" if row["received_at"] else "Not confirmed yet"),
        ("Claim under review", bool(row["claimed"]), "Staff are comparing evidence" if row["claimed"] else ""),
        ("Awaiting collection", bool(row["approved"]), "An owner has been approved" if row["approved"] else ""),
        ("Collected", bool(row["collected"]), "Handed over in person" if row["collected"] else ""),
    ]
