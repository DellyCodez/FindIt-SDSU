# FindIt SDSU database design

The final database uses SQLite with foreign keys enabled per connection. `database/schema.sql` defines the Phase 1 base. The initializer applies ordered migrations through [version 9](../database/migrations/009_phase_two.sql) to build the current schema. It takes a verified SQLite backup of an existing database before changing its version and checks referential integrity before commit.

![Phase 2 ER diagram](../app/static/project/phase2/er-diagram.svg)

## Logical relations

| Relation | Keys and dependencies | Role |
| --- | --- | --- |
| `users` | PK `id`, unique case-insensitive `email` | Contact records for claimants and a shared reporter identity for guest reports. This table has no credentials. |
| `categories`, `locations` | PK `id`, unique `name` in each table | Controlled labels referenced by reports. |
| `items` | PK `id`, FKs `reporter_id`, `category_id`, `location_id` | Report facts, public visibility, recovery status, and optional private contact. |
| `item_photos` | PK `id`, FK `item_id`, unique `file_name` and `(item_id, position)` | One metadata row per WebP. An item has zero to three photos. |
| `claims` | PK `id`, FKs `item_id`, `claimant_id` | Private ownership evidence and review state. A found report may have many claims and at most one approved claim. |
| `claim_receipts` | PK/FK `claim_id`, unique `digest` | Zero or one SHA-256 digest per claim. Older claims are preserved without creating fictitious receipts. |
| `report_deduplication` | PK `digest`, FK `item_id` | Short-lived keyed fingerprint and link for duplicate submissions from one browser session. |
| `moderation_events` | PK `id`, FK `item_id`, nullable FK `claim_id` | Visibility and claim decisions with UTC timestamps. |
| `submission_attempts` | PK `id`, keyed actor digest, action and timestamp | Rate limit windows across workers. Historical windows are pruned during writes. |

Each report stores atomic columns and has a separate set of photo rows (1NF). Attributes of each row depend on its complete candidate key, including photo dimensions identified by the complete item/position pair (2NF). Category and location labels and claimant contact identity reside with their own keys (3NF rationale). The FTS5 projection duplicates searchable tokens for performance and can be rebuilt. Return status is persisted for fast browsing and maintained with claim transition triggers. Report contact is a per-report private field for the guest workflow.

## Views, indexes, and triggers

- `report_dimensions` joins reports to category and location for aggregation. The dashboard uses GROUP BY, HAVING, count, and date parameters.
- `report_search_content` exposes the public search columns. External-content FTS5 indexes those columns, including category and location labels. Triggers maintain postings on item insert, search-field update, and delete. Label renames rebuild the index. Search also checks current visibility and references the canonical row.
- `idx_items_browse_kind_status_date` supports combined type, status and date browsing. The Phase 1 visibility/date index remains useful for unfiltered browsing. SQL LIMIT/OFFSET returns 13 rows at a time to display up to 12 with a next-page indicator.
- `one_approved_claim_per_item` is a partial unique index. A claim starts Pending on an open, visible found report. An approved claim changes the item to Returned and rejects other pending claims inside the same transaction.
- Claim and visibility changes append audit events. Competing claims rejected by the approval trigger also create rejection events. Moderation audit records begin with Phase 2.
- The application uses bound parameters for data values. The store uses only fixed columns and operators for dynamic SQL clauses.

## Reproducible evidence

`python -m database.benchmark_phase2` creates a temporary database with 12,000 fictional reports. It compares equivalent ID-page outputs for one selective keyword and a type/status/date browse. The [recorded JSON](phase2-benchmark.json) contains real `EXPLAIN QUERY PLAN` output and warm medians over 40 measurements per query. The tests verify legacy migration, foreign keys, search maintenance, claim concurrency and privacy, and accurate analytics. The [technical report](phase2-technical-report.html) explains the matching algorithm and operating limits.

Phase 1 evaluation material remains available in [database-evaluation.md](database-evaluation.md).
