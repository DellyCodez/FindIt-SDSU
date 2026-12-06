-- Preserve Phase 1 contact records. A login is a distinct identity, assigned only at creation.
CREATE TABLE accounts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 80),
    email TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK (length(email) BETWEEN 5 AND 120),
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'staff')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE items ADD COLUMN account_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT;
ALTER TABLE items ADD COLUMN precision TEXT NOT NULL DEFAULT 'Exact' CHECK (precision IN ('Exact', 'Approximate'));
ALTER TABLE items ADD COLUMN observed_time TEXT CHECK (observed_time IS NULL OR length(observed_time) = 5);
ALTER TABLE items ADD COLUMN custody TEXT CHECK (custody IN ('With finder', 'Turned in', 'Staff intake'));
ALTER TABLE items ADD COLUMN custody_office TEXT CHECK (custody_office IS NULL OR length(custody_office) <= 80);
ALTER TABLE items ADD COLUMN private_details TEXT CHECK (private_details IS NULL OR length(private_details) <= 600);
ALTER TABLE items ADD COLUMN resolution TEXT CHECK (resolution IN ('Closed', 'Recovered'));

ALTER TABLE claims ADD COLUMN account_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT;
ALTER TABLE claims ADD COLUMN lost_item_id INTEGER REFERENCES items(id) ON DELETE RESTRICT;
ALTER TABLE claims ADD COLUMN stage TEXT NOT NULL DEFAULT 'Submitted'
    CHECK (stage IN ('Submitted','In review','Information requested','Awaiting collection','Collected','Rejected','Withdrawn','Legacy returned'));
ALTER TABLE claims ADD COLUMN collection_instructions TEXT CHECK (collection_instructions IS NULL OR length(collection_instructions) <= 600);

UPDATE claims SET stage = CASE status WHEN 'Approved' THEN 'Legacy returned' WHEN 'Rejected' THEN 'Rejected' ELSE 'Submitted' END;

DROP TRIGGER IF EXISTS claims_approved_updates_item;
DROP TRIGGER IF EXISTS claims_valid_review;
DROP TRIGGER IF EXISTS items_return_requires_approval;
DROP TRIGGER IF EXISTS audit_claim_review;
DROP INDEX IF EXISTS one_approved_claim_per_item;

CREATE INDEX idx_items_account ON items(account_id, id DESC);
CREATE INDEX idx_claims_account ON claims(account_id, id DESC);
CREATE INDEX idx_claims_stage ON claims(stage, id DESC);
CREATE UNIQUE INDEX one_reserved_claim
    ON claims(item_id) WHERE stage IN ('Awaiting collection', 'Collected', 'Legacy returned');
CREATE UNIQUE INDEX one_reserved_lost_report
    ON claims(lost_item_id) WHERE lost_item_id IS NOT NULL AND stage IN ('Awaiting collection', 'Collected');
CREATE UNIQUE INDEX one_active_claim_per_account ON claims(item_id, account_id)
    WHERE account_id IS NOT NULL AND stage NOT IN ('Rejected', 'Withdrawn');

CREATE TABLE claim_events (
    id INTEGER PRIMARY KEY,
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE RESTRICT,
    actor_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    stage TEXT NOT NULL CHECK (stage IN ('Submitted','In review','Information requested','Awaiting collection','Collected','Rejected','Withdrawn')),
    note TEXT CHECK (note IS NULL OR length(note) <= 600),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_claim_events ON claim_events(claim_id, id);

CREATE TABLE recoveries (
    item_id INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE RESTRICT,
    claim_id INTEGER UNIQUE REFERENCES claims(id) ON DELETE RESTRICT,
    actor_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    method TEXT NOT NULL CHECK (method IN ('Handover','Independent')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((method = 'Handover' AND claim_id IS NOT NULL) OR
           (method = 'Independent' AND claim_id IS NULL AND actor_id IS NOT NULL))
);

CREATE TABLE inventory (
    item_id INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE RESTRICT,
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE RESTRICT,
    storage TEXT NOT NULL CHECK (length(trim(storage)) BETWEEN 1 AND 80),
    condition TEXT NOT NULL CHECK (condition IN ('Good','Worn','Damaged','Unknown')),
    notes TEXT CHECK (notes IS NULL OR length(notes) <= 600),
    received_by INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    archived_at TEXT
);
CREATE INDEX idx_inventory_location ON inventory(location_id, archived_at, item_id);
CREATE TABLE inventory_events (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES inventory(item_id) ON DELETE RESTRICT,
    actor_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    action TEXT NOT NULL CHECK (action IN ('Received','Updated','Transferred','Collected','Archived')),
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE RESTRICT,
    storage TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_inventory_events ON inventory_events(item_id, id DESC);

CREATE TABLE saved_items (
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (account_id, item_id)
);
CREATE TABLE saved_searches (
    id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    criteria TEXT NOT NULL CHECK (length(criteria) BETWEEN 2 AND 1200),
    UNIQUE (account_id, criteria)
);
CREATE TABLE notifications (
    id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    dedupe TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('Claim','Match','Search')),
    item_id INTEGER REFERENCES items(id) ON DELETE CASCADE,
    related_item_id INTEGER REFERENCES items(id) ON DELETE CASCADE,
    claim_id INTEGER REFERENCES claims(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at TEXT,
    UNIQUE (account_id, dedupe)
);
CREATE INDEX idx_notifications_account ON notifications(account_id, read_at, id DESC);

CREATE VIEW report_2_status AS
SELECT d.*, COALESCE(i.resolution,
    CASE WHEN i.status = 'Returned' THEN 'Returned'
         WHEN EXISTS(SELECT 1 FROM claims c WHERE c.item_id = i.id AND c.stage = 'Awaiting collection') THEN 'Awaiting collection'
         WHEN EXISTS(SELECT 1 FROM claims c WHERE c.lost_item_id = i.id AND c.stage = 'Awaiting collection') THEN 'Recovery in progress'
         ELSE 'Open' END) AS recovery_status
FROM report_dimensions d JOIN items i ON i.id = d.id;

CREATE TRIGGER claim_link_valid BEFORE INSERT ON claims
WHEN NEW.stage <> 'Submitted'
    OR EXISTS (SELECT 1 FROM claims WHERE item_id = NEW.item_id AND stage = 'Awaiting collection')
    OR EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND
              (resolution IS NOT NULL OR (NEW.account_id IS NOT NULL AND account_id = NEW.account_id)))
    OR (NEW.lost_item_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM items WHERE id = NEW.lost_item_id AND account_id = NEW.account_id
         AND kind = 'Lost' AND visibility = 'Visible' AND resolution IS NULL))
BEGIN
    SELECT RAISE(ABORT, 'claim cannot target this report or linked loss');
END;

CREATE TRIGGER claim_v2_identity BEFORE UPDATE OF account_id, lost_item_id ON claims
WHEN NEW.account_id IS NOT OLD.account_id OR NEW.lost_item_id IS NOT OLD.lost_item_id
BEGIN
    SELECT RAISE(ABORT, 'claim ownership and link are fixed');
END;

CREATE TRIGGER claim_legacy_status_immutable BEFORE UPDATE OF status ON claims
WHEN NEW.status <> OLD.status
BEGIN
    SELECT RAISE(ABORT, 'change the claim stage instead');
END;

CREATE TRIGGER claim_v2_transition BEFORE UPDATE OF stage ON claims WHEN NEW.stage <> OLD.stage
AND NOT (
    (OLD.stage IN ('Submitted','In review','Information requested')
     AND NEW.stage IN ('In review','Information requested','Withdrawn','Rejected'))
    OR (OLD.stage IN ('Submitted','In review','Information requested')
        AND NEW.stage = 'Awaiting collection' AND length(trim(coalesce(NEW.collection_instructions,''))) >= 5
        AND EXISTS (SELECT 1 FROM items WHERE id = OLD.item_id AND kind = 'Found' AND status = 'Open'
                    AND resolution IS NULL AND visibility = 'Visible')
        AND (OLD.lost_item_id IS NULL OR EXISTS (SELECT 1 FROM items WHERE id = OLD.lost_item_id
                    AND resolution IS NULL AND visibility = 'Visible')))
    OR (OLD.stage = 'Awaiting collection' AND NEW.stage = 'Rejected')
    OR (OLD.stage = 'Awaiting collection' AND NEW.stage = 'Collected'
        AND EXISTS (SELECT 1 FROM recoveries WHERE item_id = OLD.item_id AND claim_id = OLD.id))
)
BEGIN
    SELECT RAISE(ABORT, 'invalid claim transition');
END;

CREATE TRIGGER recovery_valid BEFORE INSERT ON recoveries
WHEN (NEW.method = 'Handover' AND NOT EXISTS (
    SELECT 1 FROM claims cl JOIN items i ON i.id = cl.item_id
    WHERE cl.id = NEW.claim_id AND cl.item_id = NEW.item_id AND cl.stage = 'Awaiting collection'
      AND i.kind = 'Found' AND i.status = 'Open' AND i.resolution IS NULL
)) OR (NEW.method = 'Independent' AND NOT EXISTS (
    SELECT 1 FROM items i WHERE i.id = NEW.item_id AND i.kind = 'Lost' AND i.account_id = NEW.actor_id
      AND i.resolution IS NULL AND NOT EXISTS (
        SELECT 1 FROM claims cl WHERE cl.lost_item_id = i.id AND cl.stage = 'Awaiting collection')
))
BEGIN
    SELECT RAISE(ABORT, 'recovery does not match an eligible report');
END;

CREATE TRIGGER returned_needs_handover BEFORE UPDATE OF status ON items
WHEN NEW.status = 'Returned' AND OLD.status <> NEW.status AND NOT EXISTS (
    SELECT 1 FROM recoveries WHERE item_id = OLD.id AND method = 'Handover')
BEGIN
    SELECT RAISE(ABORT, 'return requires a handover');
END;

CREATE TRIGGER resolution_needs_recovery BEFORE UPDATE OF resolution ON items
WHEN NEW.resolution IS NOT OLD.resolution AND (
    OLD.resolution IS NOT NULL OR
    (NEW.resolution = 'Recovered' AND NOT EXISTS (
        SELECT 1 FROM recoveries r LEFT JOIN claims c ON c.id = r.claim_id
        WHERE (r.item_id = OLD.id AND r.method = 'Independent') OR c.lost_item_id = OLD.id))
)
BEGIN
    SELECT RAISE(ABORT, 'resolution requires a recovery record');
END;

CREATE TRIGGER inventory_found_only BEFORE INSERT ON inventory
WHEN NOT EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND kind = 'Found' AND status = 'Open' AND resolution IS NULL)
BEGIN
    SELECT RAISE(ABORT, 'inventory requires open found property');
END;

CREATE TRIGGER claim_notification AFTER INSERT ON claim_events
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'claim:' || NEW.id, 'Claim', id, 'Claim update: ' || NEW.stage
    FROM claims WHERE id = NEW.claim_id AND account_id IS NOT NULL;
END;

CREATE TRIGGER claim_recovery_immutable BEFORE DELETE ON claims
WHEN OLD.stage IN ('Awaiting collection','Collected','Legacy returned')
BEGIN
    SELECT RAISE(ABORT, 'an approved claim cannot be deleted');
END;

CREATE TRIGGER collected_item_immutable BEFORE UPDATE OF status ON items
WHEN OLD.status='Returned' AND NEW.status<>'Returned'
BEGIN
    SELECT RAISE(ABORT, 'a returned item cannot be reopened');
END;
