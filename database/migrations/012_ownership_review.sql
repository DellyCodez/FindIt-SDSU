-- Ownership review: category evidence and earlier photos from claimants, in-person checks,
-- item-level ownership disputes, typed claim messages and read receipts.
-- Matching never decides ownership. These tables record evidence and staff decisions only.

-- Optional evidence a claimant can give, depending on the kind of item. Never passwords or
-- account credentials: the form does not ask for them and staff must not request them.
CREATE TABLE claim_evidence (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('Device model', 'Serial number', 'Paired device', 'Purchase record',
        'Contents', 'Hidden marking', 'Damage or wear', 'Keychain', 'What it opens',
        'Stickers or markings', 'Size or model')),
    detail TEXT NOT NULL CHECK (length(trim(detail)) BETWEEN 1 AND 300),
    PRIMARY KEY (claim_id, kind)
);

-- Earlier photos of the item that the claimant owns. Re-encoded without metadata and served
-- only to the claimant and staff.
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

-- An in-person ownership check (Find My, unlocking the device, showing an older photo).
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

-- When staff cannot yet tell who owns an item. While a dispute is open nobody can be approved
-- or handed the item, whatever the evidence scores say.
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

-- Claimants learn that review is taking longer, without learning anything about anyone else.
CREATE TRIGGER dispute_notification AFTER INSERT ON ownership_disputes
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'dispute:' || NEW.id || ':' || id, 'Claim', id,
           'Staff need more time to confirm who owns this item'
    FROM claims WHERE item_id = NEW.item_id AND account_id IS NOT NULL
      AND stage IN ('Submitted', 'In review', 'Information requested', 'Awaiting collection');
END;

-- Requests for information, replies and pickup instructions join the same private thread.
ALTER TABLE claim_messages ADD COLUMN kind TEXT NOT NULL DEFAULT 'Message'
    CHECK (kind IN ('Message', 'Information request', 'Reply', 'Collection instructions', 'Verification'));

-- Stage changes already notify the claimant, so only plain messages raise a message alert.
DROP TRIGGER claim_message_notification;
CREATE TRIGGER claim_message_notification AFTER INSERT ON claim_messages
WHEN NEW.kind = 'Message'
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'message:' || NEW.id, 'Claim', id, 'New message from the review team'
    FROM claims WHERE id = NEW.claim_id AND account_id IS NOT NULL AND account_id <> NEW.author_id;
END;

-- The last message each participant has seen, for unread markers.
CREATE TABLE claim_reads (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    last_message_id INTEGER NOT NULL DEFAULT 0 CHECK (last_message_id >= 0),
    PRIMARY KEY (claim_id, account_id)
);
