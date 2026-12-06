-- Phase 1 feedback: tell identical items apart with hidden questions, verify owners at pickup,
-- let staff and claimants message each other, and tell people when a possible match reaches a desk.

-- Staff record how ownership was proven when an item is handed over.
ALTER TABLE recoveries ADD COLUMN verification TEXT CHECK (verification IS NULL OR verification IN
    ('Described hidden details correctly', 'Paired or unlocked with their own device',
     'Showed an earlier photo of it', 'Serial number or receipt matched'));

CREATE TRIGGER handover_needs_verification BEFORE INSERT ON recoveries
WHEN NEW.method = 'Handover' AND NEW.verification IS NULL
BEGIN
    SELECT RAISE(ABORT, 'record how ownership was verified');
END;

-- Questions about a found item that only its owner could answer. The finder or the staff member
-- holding the item writes the answer from what they can see; claimants only ever see the question.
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

-- Each claimant answers blind, once per claim.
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

-- Once someone has answered, the questions are frozen so nobody can move the goalposts.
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

-- One conversation per claim, open until the claim is closed.
CREATE TABLE claim_messages (
    id INTEGER PRIMARY KEY,
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 600),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_claim_messages ON claim_messages(claim_id, id);

CREATE TRIGGER claim_message_open BEFORE INSERT ON claim_messages
WHEN NOT EXISTS (SELECT 1 FROM claims WHERE id = NEW.claim_id
    AND stage IN ('Submitted', 'In review', 'Information requested', 'Awaiting collection'))
BEGIN
    SELECT RAISE(ABORT, 'this claim is closed');
END;

CREATE TRIGGER claim_message_notification AFTER INSERT ON claim_messages
BEGIN
    INSERT OR IGNORE INTO notifications(account_id, dedupe, kind, claim_id, message)
    SELECT account_id, 'message:' || NEW.id, 'Claim', id, 'New message from the review team'
    FROM claims WHERE id = NEW.claim_id AND account_id IS NOT NULL AND account_id <> NEW.author_id;
END;

-- When staff check a found item in, tell its claimants and anyone whose lost report matched it.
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
