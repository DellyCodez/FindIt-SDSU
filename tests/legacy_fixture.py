"""Turn a test database back into the old Phase 1 layout so we can test upgrading it."""

def undo_final_integration(connection):
    """Take a fresh test database back to version 12, before migration 013."""
    connection.executescript("""
        DROP TRIGGER items_time_format;
        DROP TRIGGER items_time_format_update;
        DROP TRIGGER items_start_unresolved;
        DROP TRIGGER items_recovered_lost_only;
        DROP TRIGGER item_photo_name_format;
        DROP TRIGGER item_photo_name_fixed;
        DROP TRIGGER claim_photo_name_format;
        DROP TRIGGER accounts_email_format;
        DROP TRIGGER dispute_open_item_only;
        DROP TRIGGER accounts_email_format_update;
        DROP INDEX idx_claims_item_stage;
        DROP INDEX idx_claims_lost_item;
        DROP INDEX idx_notifications_related;
        DROP INDEX idx_claim_answers_check;
        DROP TRIGGER claims_valid_insert;
        ALTER TABLE items DROP COLUMN area;
        ALTER TABLE claims ADD COLUMN status TEXT NOT NULL DEFAULT 'Pending'
            CHECK (status IN ('Pending', 'Approved', 'Rejected'));
        CREATE TRIGGER claims_valid_insert BEFORE INSERT ON claims
        WHEN NEW.status != 'Pending' OR NOT EXISTS (SELECT 1 FROM items
             WHERE id = NEW.item_id AND kind = 'Found' AND status = 'Open')
        BEGIN SELECT RAISE(ABORT, 'claims require an open found item and Pending status'); END;
        CREATE TRIGGER claim_legacy_status_immutable BEFORE UPDATE OF status ON claims
        WHEN NEW.status <> OLD.status
        BEGIN SELECT RAISE(ABORT, 'change the claim stage instead'); END;
        CREATE TRIGGER claims_keep_approval BEFORE DELETE ON claims WHEN OLD.status = 'Approved'
        BEGIN SELECT RAISE(ABORT, 'an approved claim cannot be deleted'); END;
        CREATE TRIGGER claims_reject_hidden_approval BEFORE UPDATE OF status ON claims
        WHEN NEW.status = 'Approved' AND EXISTS (SELECT 1 FROM items WHERE id = NEW.item_id AND visibility = 'Hidden')
        BEGIN SELECT RAISE(ABORT, 'restore report visibility before approving a claim'); END;
        CREATE TRIGGER items_no_reopen_approved BEFORE UPDATE OF status ON items
        WHEN NEW.status = 'Open' AND EXISTS (SELECT 1 FROM claims WHERE item_id = NEW.id AND status = 'Approved')
        BEGIN SELECT RAISE(ABORT, 'an approved item cannot be reopened'); END;
        CREATE INDEX idx_claims_item_status ON claims(item_id, status);
        CREATE INDEX idx_claims_review_status ON claims(status, id DESC);
        UPDATE locations SET name = 'Library' WHERE name = 'Malcolm A. Love Library';
        UPDATE locations SET name = 'Student Union' WHERE name = 'Conrad Prebys Aztec Student Union';
        UPDATE locations SET name = 'Engineering Building' WHERE name = 'Engineering';
        PRAGMA user_version = 12;
    """)


def remove_phase_two(connection):
    """Simulate the legacy table layout on an isolated test fixture."""
    undo_final_integration(connection)
    connection.executescript("""
        DROP TABLE claim_reads;
        DROP TRIGGER dispute_notification;
        DROP TRIGGER dispute_found_only;
        DROP TRIGGER disputed_item_blocks_release;
        DROP TABLE ownership_disputes;
        DROP TRIGGER verification_notification;
        DROP TRIGGER verification_open_claim;
        DROP TABLE claim_verifications;
        DROP TRIGGER claim_photo_limit;
        DROP TABLE claim_photos;
        DROP TABLE claim_evidence;
        DROP TRIGGER item_checks_frozen_delete;
        DROP TRIGGER item_checks_frozen_update;
        DROP TRIGGER claim_answer_same_item;
        DROP TRIGGER item_checks_found_only;
        DROP TABLE claim_answers;
        DROP TABLE item_checks;
        DROP TRIGGER desk_intake_notification;
        DROP TRIGGER claim_message_notification;
        DROP TRIGGER claim_message_open;
        DROP TRIGGER handover_needs_verification;
        DROP TABLE claim_messages;
        DROP TRIGGER claim_link_valid;
        DROP TRIGGER claim_v2_identity;
        DROP TRIGGER claim_legacy_status_immutable;
        DROP TRIGGER claim_v2_transition;
        DROP TRIGGER recovery_valid;
        DROP TRIGGER returned_needs_handover;
        DROP TRIGGER resolution_needs_recovery;
        DROP TRIGGER inventory_found_only;
        DROP TRIGGER claim_notification;
        DROP TRIGGER claim_recovery_immutable;
        DROP TRIGGER collected_item_immutable;
        DROP VIEW report_2_status;
        DROP TABLE notifications;
        DROP TABLE saved_items;
        DROP TABLE saved_searches;
        DROP TABLE inventory_events;
        DROP TABLE inventory;
        DROP TABLE claim_events;
        DROP TABLE recoveries;
        DROP INDEX idx_items_account;
        DROP INDEX idx_claims_account;
        DROP INDEX idx_claims_stage;
        DROP INDEX one_reserved_claim;
        DROP INDEX one_reserved_lost_report;
        DROP INDEX one_active_claim_per_account;
        ALTER TABLE items DROP COLUMN account_id;
        ALTER TABLE items DROP COLUMN precision;
        ALTER TABLE items DROP COLUMN observed_time;
        ALTER TABLE items DROP COLUMN custody;
        ALTER TABLE items DROP COLUMN custody_office;
        ALTER TABLE items DROP COLUMN private_details;
        ALTER TABLE items DROP COLUMN resolution;
        ALTER TABLE claims DROP COLUMN account_id;
        ALTER TABLE claims DROP COLUMN lost_item_id;
        ALTER TABLE claims DROP COLUMN stage;
        ALTER TABLE claims DROP COLUMN collection_instructions;
        DROP TABLE accounts;
    """)
    connection.executescript("""
        DROP TRIGGER IF EXISTS audit_claim_review;
        DROP TRIGGER audit_visibility;
        DROP TRIGGER claims_reject_hidden_insert;
        DROP TRIGGER claims_reject_hidden_approval;
        DROP TRIGGER report_search_insert;
        DROP TRIGGER report_search_delete;
        DROP TRIGGER report_search_update;
        DROP TRIGGER report_search_category_rename;
        DROP TRIGGER report_search_location_rename;
        DROP TABLE report_search;
        DROP VIEW report_search_content;
        DROP VIEW report_dimensions;
        DROP TABLE moderation_events;
        DROP TABLE claim_receipts;
        DROP TABLE report_deduplication;
        DROP INDEX idx_items_browse_kind_status_date;
        DROP INDEX idx_claims_review_status;
        DROP INDEX idx_submission_attempts_age;
    """)


# Migration 013 renames three buildings in place (same ids) and retires claims.status.
RENAMED_IN_013 = {"Library": "Malcolm A. Love Library", "Student Union": "Conrad Prebys Aztec Student Union",
                  "Engineering Building": "Engineering"}


def snapshot(connection, tables):
    """Every row of each table as a dict, ordered by id."""
    result = {}
    for table in tables:
        cursor = connection.execute(f"SELECT * FROM {table} ORDER BY id")
        names = [column[0] for column in cursor.description]
        result[table] = [dict(zip(names, row)) for row in cursor]
    return result


def assert_records_kept(before, after):
    """Every old row survives with the same values, apart from the documented 013 changes."""
    for table, rows in before.items():
        assert len(after[table]) == len(rows), table
        for old, new in zip(rows, after[table]):
            expected = dict(old)
            if table == "locations":
                expected["name"] = RENAMED_IN_013.get(expected["name"], expected["name"])
            expected.pop("status", None) if table == "claims" else None
            assert {key: new[key] for key in expected} == expected, (table, old["id"])
