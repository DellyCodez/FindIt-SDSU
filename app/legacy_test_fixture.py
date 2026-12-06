"""Turn a test database back into the old Phase 1 layout so we can test upgrading it."""

def remove_phase_two(connection):
    """Simulate the legacy table layout on an isolated test fixture."""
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
