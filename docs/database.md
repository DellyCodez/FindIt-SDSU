# FindIt SDSU database design

The application uses SQLite 3 with FTS5 and foreign keys enabled on each connection. `database/schema.sql` defines the original tables. [Migration 010](../database/migrations/010_recovery_workspace.sql) extends schema version 9 without rebuilding or reassigning existing records. The initializer uses a SQLite-native backup before modifying an older database and checks foreign keys before commit.

## Logical relations

| Area | Tables and relationships |
| --- | --- |
| Core reports | `items` references a legacy reporter identity, category, and location. New records reference one `accounts` row. Each item can have up to three `item_photos` rows. Metadata is stored in SQLite and WebP bytes stay outside the public static directory. |
| Identity | `users` preserves legacy contact records. `accounts` owns credentials and role. Its case-insensitive email key never joins a historical report or claim to a member. Provision a staff account from a trusted shell. |
| Claims | `claims` references the found report, legacy contact, optional authenticated owner, and optional lost report. `claim_events` stores evidence requests, replies, state changes, and their timestamps. `claim_receipts` preserves legacy guest receipt digests. |
| Recovery | `recoveries` has one row per recovered item and at most one row per collecting claim. It records a handover or a lost report resolved by its own account. |
| Inventory | `inventory` references one found report and a current custody location. The stable reference is derived from its report ID. `inventory_events` records receipt, transfer, custody updates, collection, and archival. |
| Follow-up | `saved_items` uses the account/item composite key. `saved_searches` stores canonical filtered criteria, unique per account. `notifications` uses unique account/event keys, optional referenced records, and read timestamps. |
| Operations | `moderation_events` preserves earlier administrative history. `report_deduplication` and `submission_attempts` keep bounded duplicate and rate-limit windows. |

## Lifecycle and transactions

The legacy `claims.status` value records the historical decision at migration time. The current workflow reads `claims.stage`. A new claim moves through Submitted, In review, optional Information requested, Awaiting collection, and Collected. Rejection or withdrawal ends an eligible claim. A reviewer can release an uncollected reservation. An earlier Approved claim becomes Legacy returned and has no synthetic recovery event.

A staff action acquires an SQLite write reservation with `BEGIN IMMEDIATE`. Approval changes the claim stage and stores private collection instructions. Partial unique indexes reserve at most one claim per found report and one per linked lost report. Collection inserts a recovery record, completes the claim, updates the found report and any linked lost report, closes competing claims, logs custody activity, and commits together. Database triggers prevent incompatible stage transitions, returned items without a recorded handover, and reopening collected items. An owner can independently resolve an eligible lost report. Competing writes that lose the reservation or collection race do not create a second return.

Legacy visibility and report constraints still apply. Archive one collected inventory entry at a time. Hiding a report removes it from public search, matches, and photo delivery. Associated claimants can still track their own claim.

## Search and analytics

FTS5 builds from the external-content `report_search_content` view. Postings follow report CRUD through triggers and stay separate from credentials, private proof, collection instructions, and inventory storage fields. Search parses supported location phrases, today/yesterday and selected synonyms, then uses a parameterized MATCH expression, filters, counts, and bounded pages. The same query builder evaluates saved-search notifications for inserted or edited reports. Match notifications use the current deterministic heuristic and deduplicate by report pair and recipient.

`report_2_status` joins the reporting dimensions to canonical claim and report states. Dashboard counts and charts use date filters, grouped SQL and snapshot reads. A confirmed handover rate divides eligible found reports with a recovery event by all found reports in that report-date cohort. Claim totals use the submission date and current stage. Inventory receipts and recovery activity use their recorded dates. Average time to handover uses calendar dates for reports marked exact. Historical Returned reports are retained but excluded from handover numerators.

The [Phase 2 query benchmark](phase2-benchmark.json) is a historical measurement. Run `python -m database.benchmark_phase2` for a new disposable synthetic run and `python -m database.evaluate` to check candidate index plans and claim integrity.
