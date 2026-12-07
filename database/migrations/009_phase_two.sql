-- Receipt digests have no public identifier or recoverable plaintext.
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

CREATE TRIGGER audit_claim_review
AFTER UPDATE OF status ON claims
WHEN NEW.status <> OLD.status
BEGIN
    INSERT INTO moderation_events(item_id, claim_id, action) VALUES (NEW.item_id, NEW.id, NEW.status);
END;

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

INSERT INTO report_search(report_search) VALUES ('rebuild');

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
