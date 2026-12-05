"""Remove Phase 2 objects before simulating a legacy database layout."""

def remove_phase_two(connection):
    connection.executescript("""
        DROP TRIGGER audit_claim_review;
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
