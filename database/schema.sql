-- FindIt SDSU — the complete SQLite schema.
--
-- This is the only schema file. The project has not been deployed yet, so there
-- is no upgrade path for databases created by earlier versions: each run of
-- `python -m app.init_db` builds the database from this file (schema version 1)
-- and re-seeds the fictional demo rows. Local databases are disposable.
--
-- The file is ordered so tables come before the views and triggers that use
-- them. Apply it with: sqlite3 instance/findit.sqlite3 < database/schema.sql
-- or let app/init_db.py do it, which also enables foreign keys per connection.

CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 80),
    email TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (length(email) BETWEEN 5 AND 120
               AND email LIKE '%_@_%._%' AND instr(email, ' ') = 0)
);

CREATE TABLE categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (length(trim(name)) BETWEEN 1 AND 60)
);

CREATE TABLE locations (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (length(trim(name)) BETWEEN 1 AND 80)
);

CREATE TABLE items (
    id INTEGER PRIMARY KEY,
    reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE RESTRICT,
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 4 AND 90),
    description TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 12 AND 1200),
    kind TEXT NOT NULL CHECK (kind IN ('Lost', 'Found')),
    status TEXT NOT NULL DEFAULT 'Open'
        CHECK (status IN ('Open', 'Returned') AND (status = 'Open' OR kind = 'Found')),
    visibility TEXT NOT NULL DEFAULT 'Visible'
        CHECK (visibility IN ('Visible', 'Hidden')),
    report_date TEXT NOT NULL
        CHECK (length(report_date) = 10
               AND report_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
               AND coalesce(date(report_date) = report_date, 0)),
    image_key TEXT CHECK (image_key IS NULL OR image_key IN ('bottle', 'earbuds', 'backpack')),
    item_type TEXT CHECK (item_type IS NULL OR item_type IN
        ('Smartphone','Earbuds','Laptop','Backpack','Water Bottle','Keys','Wallet','Notebook','Clothing','Other')),
    brand TEXT CHECK (brand IS NULL OR length(trim(brand)) BETWEEN 1 AND 60),
    model TEXT CHECK (model IS NULL OR length(trim(model)) BETWEEN 1 AND 80),
    color TEXT CHECK (color IS NULL OR length(trim(color)) BETWEEN 1 AND 30),
    distinguishing_features TEXT CHECK (distinguishing_features IS NULL OR
        length(trim(distinguishing_features)) BETWEEN 3 AND 300),
    contact_email TEXT CHECK (contact_email IS NULL OR
        (length(contact_email) BETWEEN 5 AND 120 AND
         contact_email LIKE '%_@_%._%' AND instr(contact_email, ' ') = 0))
, account_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT, precision TEXT NOT NULL DEFAULT 'Exact' CHECK (precision IN ('Exact', 'Approximate')), observed_time TEXT CHECK (observed_time IS NULL OR length(observed_time) = 5), custody TEXT CHECK (custody IN ('With finder', 'Turned in', 'Staff intake')), custody_office TEXT CHECK (custody_office IS NULL OR length(custody_office) <= 80), private_details TEXT CHECK (private_details IS NULL OR length(private_details) <= 600), resolution TEXT CHECK (resolution IN ('Closed', 'Recovered')));

CREATE TABLE item_photos (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL UNIQUE
        CHECK (length(file_name) = 37 AND substr(file_name, -5) = '.webp'),
    position INTEGER NOT NULL CHECK (position BETWEEN 1 AND 3),
    mime_type TEXT NOT NULL CHECK (mime_type = 'image/webp'),
    width INTEGER NOT NULL CHECK (width BETWEEN 1 AND 1600),
    height INTEGER NOT NULL CHECK (height BETWEEN 1 AND 1600),
    byte_count INTEGER NOT NULL CHECK (byte_count BETWEEN 1 AND 8388608),
    UNIQUE (item_id, position)
);

CREATE TABLE claims (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE RESTRICT,
    claimant_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    explanation TEXT NOT NULL CHECK (length(trim(explanation)) BETWEEN 15 AND 1000),
    status TEXT NOT NULL DEFAULT 'Pending'
        CHECK (status IN ('Pending', 'Approved', 'Rejected')),
    created_at TEXT NOT NULL DEFAULT (date('now'))
, account_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT, lost_item_id INTEGER REFERENCES items(id) ON DELETE RESTRICT, stage TEXT NOT NULL DEFAULT 'Submitted'
    CHECK (stage IN ('Submitted','In review','Information requested','Awaiting collection','Collected','Rejected','Withdrawn','Legacy returned')), collection_instructions TEXT CHECK (collection_instructions IS NULL OR length(collection_instructions) <= 600));

CREATE TABLE submission_attempts (
    id INTEGER PRIMARY KEY,
    action TEXT NOT NULL CHECK (action IN ('report', 'claim', 'login')),
    actor_key TEXT NOT NULL CHECK (length(actor_key) = 64),
    created_at INTEGER NOT NULL CHECK (created_at > 0)
);

CREATE INDEX idx_items_date ON items(report_date DESC, id DESC);

CREATE INDEX idx_items_visibility_date
    ON items(visibility, report_date DESC, id DESC);

CREATE INDEX idx_items_kind_category_location
    ON items(kind, category_id, location_id);

CREATE INDEX idx_items_match_candidates
    ON items(kind, status, category_id, report_date);

CREATE INDEX idx_items_match_type
    ON items(kind, status, category_id, item_type, report_date);

CREATE INDEX idx_claims_item_status ON claims(item_id, status);

CREATE INDEX idx_submission_attempts_window
    ON submission_attempts(action, actor_key, created_at);

CREATE TRIGGER items_start_open
BEFORE INSERT ON items
WHEN NEW.status != 'Open'
BEGIN
    SELECT RAISE(ABORT, 'a new report must start open');
END;

CREATE TRIGGER items_keep_kind_with_claims
BEFORE UPDATE OF kind ON items
WHEN NEW.kind != OLD.kind
     AND EXISTS (SELECT 1 FROM claims WHERE item_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'an item with claims cannot change kind');
END;

CREATE TRIGGER claims_valid_insert
BEFORE INSERT ON claims
WHEN NEW.status != 'Pending'
     OR NOT EXISTS (SELECT 1 FROM items
                    WHERE id = NEW.item_id AND kind = 'Found' AND status = 'Open')
BEGIN
    SELECT RAISE(ABORT, 'claims require an open found item and Pending status');
END;

CREATE TRIGGER claims_keep_identity
BEFORE UPDATE OF item_id, claimant_id ON claims
WHEN NEW.item_id != OLD.item_id OR NEW.claimant_id != OLD.claimant_id
BEGIN
    SELECT RAISE(ABORT, 'a claim cannot change its item or claimant');
END;

CREATE TRIGGER claims_keep_approval
BEFORE DELETE ON claims
WHEN OLD.status = 'Approved'
BEGIN
    SELECT RAISE(ABORT, 'an approved claim cannot be deleted');
END;

CREATE TRIGGER items_no_reopen_approved
BEFORE UPDATE OF status ON items
WHEN NEW.status = 'Open'
     AND EXISTS (SELECT 1 FROM claims
                 WHERE item_id = NEW.id AND status = 'Approved')
BEGIN
    SELECT RAISE(ABORT, 'an approved item cannot be reopened');
END;

CREATE TABLE claim_receipts (
    claim_id INTEGER PRIMARY KEY REFERENCES claims(id) ON DELETE CASCADE,
    digest TEXT NOT NULL UNIQUE CHECK (length(digest) = 64)
);

CREATE TABLE report_deduplication (
    digest TEXT PRIMARY KEY NOT NULL CHECK (length(digest) = 64),
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL CHECK (created_at > 0)
);

CREATE INDEX idx_report_deduplication_age ON report_deduplication(created_at);

CREATE TABLE moderation_events (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE RESTRICT,
    claim_id INTEGER REFERENCES claims(id) ON DELETE SET NULL,
    action TEXT NOT NULL CHECK (action IN ('Approved', 'Rejected', 'Hidden', 'Visible')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TRIGGER audit_visibility
AFTER UPDATE OF visibility ON items
WHEN NEW.visibility <> OLD.visibility
BEGIN
    INSERT INTO moderation_events(item_id, action) VALUES (NEW.id, NEW.visibility);
END;

CREATE TRIGGER claims_reject_hidden_insert
BEFORE INSERT ON claims
WHEN EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND visibility = 'Hidden')
BEGIN
    SELECT RAISE(ABORT, 'claims require a visible report');
END;

CREATE TRIGGER claims_reject_hidden_approval
BEFORE UPDATE OF status ON claims
WHEN NEW.status = 'Approved'
     AND EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND visibility = 'Hidden')
BEGIN
    SELECT RAISE(ABORT, 'restore report visibility before approving a claim');
END;

CREATE INDEX idx_items_browse_kind_status_date
    ON items(visibility, kind, status, report_date DESC, id DESC);

CREATE INDEX idx_claims_review_status ON claims(status, id DESC);

CREATE INDEX idx_submission_attempts_age ON submission_attempts(created_at);

CREATE VIEW report_dimensions AS
    SELECT i.id, i.kind, i.status, i.visibility, i.report_date,
           c.name AS category, l.name AS location
    FROM items AS i
    JOIN categories AS c ON c.id = i.category_id
    JOIN locations AS l ON l.id = i.location_id;

CREATE VIEW report_search_content AS
    SELECT i.id, i.title, i.description, i.distinguishing_features, i.item_type,
           i.brand, i.model, i.color, d.category, d.location
    FROM items AS i JOIN report_dimensions AS d ON d.id = i.id;

CREATE VIRTUAL TABLE report_search USING fts5(
    title, description, distinguishing_features, item_type, brand, model, color, category, location,
    content='report_search_content', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER report_search_insert AFTER INSERT ON items
BEGIN
    INSERT INTO report_search(rowid, title, description, distinguishing_features, item_type, brand, model, color, category, location)
    SELECT id, title, description, distinguishing_features, item_type, brand, model, color, category, location
    FROM report_search_content WHERE id = NEW.id;
END;

CREATE TRIGGER report_search_delete AFTER DELETE ON items
BEGIN
    INSERT INTO report_search(report_search, rowid, title, description, distinguishing_features, item_type, brand, model, color, category, location)
    VALUES ('delete', OLD.id, OLD.title, OLD.description, OLD.distinguishing_features, OLD.item_type,
            OLD.brand, OLD.model, OLD.color, (SELECT name FROM categories WHERE id = OLD.category_id),
            (SELECT name FROM locations WHERE id = OLD.location_id));
END;

CREATE TRIGGER report_search_update
AFTER UPDATE OF title, description, distinguishing_features, item_type, brand, model, color, category_id, location_id ON items
BEGIN
    INSERT INTO report_search(report_search, rowid, title, description, distinguishing_features, item_type, brand, model, color, category, location)
    VALUES ('delete', OLD.id, OLD.title, OLD.description, OLD.distinguishing_features, OLD.item_type,
            OLD.brand, OLD.model, OLD.color, (SELECT name FROM categories WHERE id = OLD.category_id),
            (SELECT name FROM locations WHERE id = OLD.location_id));
    INSERT INTO report_search(rowid, title, description, distinguishing_features, item_type, brand, model, color, category, location)
    SELECT id, title, description, distinguishing_features, item_type, brand, model, color, category, location
    FROM report_search_content WHERE id = NEW.id;
END;

CREATE TRIGGER report_search_category_rename AFTER UPDATE OF name ON categories
WHEN NEW.name <> OLD.name COLLATE BINARY
BEGIN
    INSERT INTO report_search(report_search) VALUES ('rebuild');
END;

CREATE TRIGGER report_search_location_rename AFTER UPDATE OF name ON locations
WHEN NEW.name <> OLD.name COLLATE BINARY
BEGIN
    INSERT INTO report_search(report_search) VALUES ('rebuild');
END;

CREATE TABLE accounts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 80),
    email TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK (length(email) BETWEEN 5 AND 120),
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'staff')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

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
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, verification TEXT CHECK (verification IS NULL OR verification IN
    ('Described hidden details correctly', 'Paired or unlocked with their own device',
     'Showed an earlier photo of it', 'Serial number or receipt matched')),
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

CREATE TRIGGER handover_needs_verification BEFORE INSERT ON recoveries
WHEN NEW.method = 'Handover' AND NEW.verification IS NULL
BEGIN
    SELECT RAISE(ABORT, 'record how ownership was verified');
END;

CREATE TABLE item_checks (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position BETWEEN 1 AND 3),
    question TEXT NOT NULL CHECK (length(trim(question)) BETWEEN 5 AND 120),
    answer TEXT NOT NULL CHECK (length(trim(answer)) BETWEEN 2 AND 200),
    UNIQUE (item_id, position)
);

CREATE TRIGGER item_checks_found_only BEFORE INSERT ON item_checks
WHEN NOT EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND kind = 'Found')
BEGIN
    SELECT RAISE(ABORT, 'only found items have owner questions');
END;

CREATE TABLE claim_answers (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    check_id INTEGER NOT NULL REFERENCES item_checks(id) ON DELETE CASCADE,
    answer TEXT NOT NULL CHECK (length(trim(answer)) BETWEEN 1 AND 200),
    PRIMARY KEY (claim_id, check_id)
);

CREATE TRIGGER claim_answer_same_item BEFORE INSERT ON claim_answers
WHEN NOT EXISTS (SELECT 1 FROM claims c JOIN item_checks k ON k.item_id = c.item_id
                 WHERE c.id = NEW.claim_id AND k.id = NEW.check_id)
BEGIN
    SELECT RAISE(ABORT, 'answer a question about the claimed item');
END;

CREATE TRIGGER item_checks_frozen_update BEFORE UPDATE ON item_checks
WHEN EXISTS (SELECT 1 FROM claim_answers WHERE check_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'questions that claimants answered cannot change');
END;

CREATE TRIGGER item_checks_frozen_delete BEFORE DELETE ON item_checks
WHEN EXISTS (SELECT 1 FROM claim_answers WHERE check_id = OLD.id)
    AND EXISTS (SELECT 1 FROM items WHERE id = OLD.item_id)
BEGIN
    SELECT RAISE(ABORT, 'questions that claimants answered cannot change');
END;

CREATE TABLE claim_messages (
    id INTEGER PRIMARY KEY,
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 600),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
, kind TEXT NOT NULL DEFAULT 'Message'
    CHECK (kind IN ('Message', 'Information request', 'Reply', 'Collection instructions', 'Verification')));

CREATE INDEX idx_claim_messages ON claim_messages(claim_id, id);

CREATE TRIGGER claim_message_open BEFORE INSERT ON claim_messages
WHEN NOT EXISTS (SELECT 1 FROM claims WHERE id = NEW.claim_id
    AND stage IN ('Submitted', 'In review', 'Information requested', 'Awaiting collection'))
BEGIN
    SELECT RAISE(ABORT, 'this claim is closed');
END;

CREATE TRIGGER desk_intake_notification AFTER INSERT ON inventory
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT c.account_id, 'desk:claim:' || c.id, 'Claim', c.id,
           'The item you claimed is now held by staff (' || l.name || ').'
    FROM claims c JOIN locations l ON l.id = NEW.location_id
    WHERE c.item_id = NEW.item_id AND c.account_id IS NOT NULL
      AND c.stage IN ('Submitted', 'In review', 'Information requested', 'Awaiting collection');
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, item_id, related_item_id, message)
    SELECT n.account_id, 'desk:' || NEW.item_id || ':' || n.item_id, 'Match', n.item_id, NEW.item_id,
           'A possible match for your report is now held by staff (' || l.name || ').'
    FROM notifications n JOIN locations l ON l.id = NEW.location_id
    WHERE n.kind = 'Match' AND n.related_item_id = NEW.item_id;
END;

CREATE TABLE claim_evidence (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('Device model', 'Serial number', 'Paired device', 'Purchase record',
        'Contents', 'Hidden marking', 'Damage or wear', 'Keychain', 'What it opens',
        'Stickers or markings', 'Size or model')),
    detail TEXT NOT NULL CHECK (length(trim(detail)) BETWEEN 1 AND 300),
    PRIMARY KEY (claim_id, kind)
);

CREATE TABLE claim_photos (
    id INTEGER PRIMARY KEY,
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL UNIQUE CHECK (length(file_name) = 37 AND file_name LIKE '%.webp'),
    width INTEGER NOT NULL CHECK (width > 0),
    height INTEGER NOT NULL CHECK (height > 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_claim_photos ON claim_photos(claim_id);

CREATE TRIGGER claim_photo_limit BEFORE INSERT ON claim_photos
WHEN (SELECT count(*) FROM claim_photos WHERE claim_id = NEW.claim_id) >= 2
BEGIN
    SELECT RAISE(ABORT, 'a claim can have at most two earlier photos');
END;

CREATE TABLE claim_verifications (
    claim_id INTEGER PRIMARY KEY REFERENCES claims(id) ON DELETE CASCADE,
    arranged_by INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    details TEXT NOT NULL CHECK (length(trim(details)) BETWEEN 5 AND 400),
    outcome TEXT CHECK (outcome IS NULL OR outcome IN ('Passed', 'Not passed')),
    arranged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at TEXT,
    CHECK ((outcome IS NULL) = (decided_at IS NULL))
);

CREATE TRIGGER verification_open_claim BEFORE INSERT ON claim_verifications
WHEN NOT EXISTS (SELECT 1 FROM claims WHERE id = NEW.claim_id
    AND stage IN ('Submitted', 'In review', 'Information requested'))
BEGIN
    SELECT RAISE(ABORT, 'arrange checks only for claims under review');
END;

CREATE TRIGGER verification_notification AFTER INSERT ON claim_verifications
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'verify:' || id, 'Claim', id, 'Staff arranged an in-person ownership check'
    FROM claims WHERE id = NEW.claim_id AND account_id IS NOT NULL;
END;

CREATE TABLE ownership_disputes (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    opened_by INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    reason TEXT NOT NULL CHECK (length(trim(reason)) BETWEEN 5 AND 600),
    opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_by INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    resolution TEXT CHECK (resolution IS NULL OR length(trim(resolution)) BETWEEN 5 AND 600),
    resolved_at TEXT,
    CHECK ((resolution IS NULL) = (resolved_at IS NULL))
);

CREATE UNIQUE INDEX one_open_dispute ON ownership_disputes(item_id) WHERE resolved_at IS NULL;

CREATE TRIGGER disputed_item_blocks_release BEFORE UPDATE OF stage ON claims
WHEN NEW.stage IN ('Awaiting collection', 'Collected')
    AND EXISTS (SELECT 1 FROM ownership_disputes WHERE item_id = NEW.item_id AND resolved_at IS NULL)
BEGIN
    SELECT RAISE(ABORT, 'ownership of this item is disputed');
END;

CREATE TRIGGER dispute_found_only BEFORE INSERT ON ownership_disputes
WHEN NOT EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND kind = 'Found')
BEGIN
    SELECT RAISE(ABORT, 'only found items can be disputed');
END;

CREATE TRIGGER dispute_notification AFTER INSERT ON ownership_disputes
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'dispute:' || NEW.id || ':' || id, 'Claim', id,
           'Staff need more time to confirm who owns this item'
    FROM claims WHERE item_id = NEW.item_id AND account_id IS NOT NULL
      AND stage IN ('Submitted', 'In review', 'Information requested', 'Awaiting collection');
END;

CREATE TRIGGER claim_message_notification AFTER INSERT ON claim_messages
WHEN NEW.kind = 'Message'
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'message:' || NEW.id, 'Claim', id, 'New message from the review team'
    FROM claims WHERE id = NEW.claim_id AND account_id IS NOT NULL AND account_id <> NEW.author_id;
END;

CREATE TABLE claim_reads (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    last_message_id INTEGER NOT NULL DEFAULT 0 CHECK (last_message_id >= 0),
    PRIMARY KEY (claim_id, account_id)
);
