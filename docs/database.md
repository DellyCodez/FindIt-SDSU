# FindIt SDSU database design

The application uses SQLite 3 with FTS5 and foreign keys enabled on each connection. `database/schema.sql` is the only schema file: it defines every table, index, view and trigger in one place and is applied as schema version 1. The project has not been deployed, so there is no upgrade path for older databases. `python -m app.init_db` deletes and rebuilds any database whose version is not current, then re-seeds the fictional demo rows; the initializer checks foreign keys before it commits. Export anything you want to keep before rebuilding.

## Logical relations

| Area | Tables and relationships |
| --- | --- |
| Core reports | `items` references a legacy reporter identity, category, and location. New records reference one `accounts` row. Each item can have up to three `item_photos` rows. Metadata is stored in SQLite and WebP bytes stay outside the public static directory. |
| Identity | `users` preserves legacy contact records. `accounts` owns credentials and role. Its case-insensitive email key never joins a historical report or claim to a member. Provision a staff account from a trusted shell. |
| Claims | `claims` references the found report, legacy contact, optional authenticated owner, and optional lost report. `claim_events` stores evidence requests, replies, state changes, and their timestamps. `claim_receipts` preserves legacy guest receipt digests. |
| Recovery | `recoveries` has one row per recovered item and at most one row per collecting claim. It records a handover or a lost report resolved by its own account. A handover must say how ownership was verified (`verification`). |
| Owner questions | `item_checks` holds up to three questions about a found item, with the answer written by whoever holds it. `claim_answers` stores each claimant's blind answer, keyed by claim and question. Triggers keep questions on found items, keep answers on the claimed item, and freeze questions once answered. |
| Messages | `claim_messages` references one claim and its author account. Its `kind` says whether a row is a plain message, an information request, a reply, collection instructions or a verification note. A trigger refuses messages on closed claims, and another notifies the claimant when staff write a plain message (stage changes already notify). `claim_reads` stores the last message each participant opened, for unread markers. |
| Ownership evidence | `claim_evidence` holds optional category evidence keyed by claim and kind (serial number, contents, keychain and so on). `claim_photos` holds at most two earlier photos per claim, re-encoded without metadata and served only to the claimant and staff. |
| Verification and disputes | `claim_verifications` records one in-person check per claim (Find My, pairing, unlocking) and its outcome, and can only be arranged while a claim is under review. `ownership_disputes` allows one open dispute per found item. While it is open, a trigger refuses to move any claim on that item to Awaiting collection or Collected. |
| Inventory | `inventory` references one found report and a current custody location. The stable reference is derived from its report ID. `inventory_events` records receipt, transfer, custody updates, collection, and archival. |
| Follow-up | `saved_items` uses the account/item composite key. `saved_searches` stores canonical filtered criteria, unique per account. `notifications` uses unique account/event keys, optional referenced records, and read timestamps. |
| Operations | `moderation_events` preserves earlier administrative history. `report_deduplication` and `submission_attempts` keep bounded duplicate and rate-limit windows. |

## Lifecycle and transactions

The legacy `claims.status` column is kept only for the Phase 1 rows that already use it. The current workflow reads `claims.stage`. A new claim moves through Submitted, In review, optional Information requested, Awaiting collection, and Collected. Rejection or withdrawal ends an eligible claim. A reviewer can release an uncollected reservation. An earlier Approved claim becomes Legacy returned and has no synthetic recovery event.

A staff action acquires an SQLite write reservation with `BEGIN IMMEDIATE`. Approval changes the claim stage and stores private collection instructions. Partial unique indexes reserve at most one claim per found report and one per linked lost report. Collection inserts a recovery record, completes the claim, updates the found report and any linked lost report, closes competing claims, logs custody activity, and commits together. Database triggers prevent incompatible stage transitions, returned items without a recorded handover, and reopening collected items. An owner can independently resolve an eligible lost report. Competing writes that lose the reservation or collection race do not create a second return. Matching never approves anyone: the highest similarity score or best answer set only informs the reviewer, and identical reports stay separate rows with their own inventory references. A finder's reported drop-off (`custody = 'Turned in'`) is not a receipt; only an `inventory` row is.

Legacy visibility and report constraints still apply. Archive one collected inventory entry at a time. Hiding a report removes it from public search, matches, and photo delivery. Associated claimants can still track their own claim.

## Search and analytics

FTS5 builds from the external-content `report_search_content` view. Postings follow report CRUD through triggers and stay separate from credentials, private proof, collection instructions, and inventory storage fields. Search parses supported location phrases, today/yesterday and selected synonyms, then uses a parameterized MATCH expression, filters, counts, and bounded pages. The same query builder evaluates saved-search notifications for inserted or edited reports. Match notifications use the current deterministic heuristic and deduplicate by report pair and recipient.

`report_2_status` joins the reporting dimensions to canonical claim and report states. Dashboard counts and charts use date filters, grouped SQL and snapshot reads. A confirmed handover rate divides eligible found reports with a recovery event by all found reports in that report-date cohort. Claim totals use the submission date and current stage. Inventory receipts and recovery activity use their recorded dates. Average time to handover uses calendar dates for reports marked exact. Historical Returned reports are retained but excluded from handover numerators.

The [Phase 2 query benchmark](phase2-benchmark.json) is a historical measurement. Run `python -m database.benchmark_phase2` for a new disposable synthetic run and `python -m database.evaluate` to check candidate index plans and claim integrity.

## Local setup and tests

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m app.init_db        # rebuilds the file from schema.sql and seeds demo rows
.venv/bin/python -m app.init_db --no-demo
.venv/bin/python -m pytest -q          # runs tests/ and app/test_*.py
.venv/bin/python run.py
```

Re-running the initializer on a database that is already at the current version keeps its rows; a database from an older version is rebuilt from scratch.
