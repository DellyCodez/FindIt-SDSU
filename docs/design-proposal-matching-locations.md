# Design proposal: structured matching, date buckets, campus locations, direct messages

**Status:** sections 2 (retire `users`), 3 (match weights) and 5 (campus buildings plus a vague area) are implemented on `test/database-tests`, together with the optional public description and the 8–32 character password rule. Because `database/schema.sql`, `app/` routes and `app/templates/` belong to Alexander under `AGENTS.md`, that code needs his agreement before it is merged into `work/app`. Sections 4 (relative dates) and 6 (direct messages) are still proposals.

**Outcome in the final version (`main`):** the full building names, the optional indoor area and the brand and model signals are in the final app (migration 013 and `app/matching.py`; the measured comparison of all the matching approaches is in `docs/database-evaluation.md`). Retiring `users` was not merged, because Phase 1 guest reports and claims have no account to move them to (`docs/database.md` explains). The optional public description and the 8 to 32 character password rule were not kept. Relative date buckets and direct messages stay as ideas: date buckets would make the analytics less exact, and claim threads already cover messaging between a claimant and staff.

**Why now:** reporting and claiming both require a signed-in account (`/items/new` and `/items/<id>/claim` read `g.member["id"]`, and `MEMBER_ENDPOINTS` redirects guests to sign-in). That makes the old contact-only `users` table redundant, and it makes a location/date model that assumes anonymous phone-call reporting unnecessary.

---

## 1. What the code does today (checked, not assumed)

| Area | Current behaviour | Where |
| --- | --- | --- |
| Identity | Reports and claims belong solely to an `accounts` row via `items.account_id` and `claims.account_id` (`NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT`). The legacy `users` table, `items.reporter_id`, and `claims.claimant_id` have been retired. | `database/schema.sql`, `app/storage.py` |
| Match alerts | A new report already notifies the owners of earlier reports on the other side: `create_item()` calls `notify_report()`, which scores candidates and writes a `Match` row for each account. So a lost post *is* told when a similar found listing is added later. The gap is only that `notify_report()` is skipped when `account_id` is empty — impossible through the UI today, but the reason demo fixtures had to be patched separately. | `app/storage.py:236-238,303-335` |
| Messages | Messaging exists only inside a claim: `claim_messages.claim_id` is `NOT NULL`, and Python refuses messages on closed claims. There is no way to message the owner of a lost report before a found item turns up. | `database/schema.sql:416-425`, `app/workspace.py:174-184` |
| Matching | Brand and model are weighted highest (26 + 18), item type and category next (18 + 10), then building 12, area 4, date 12/8/4 and colour 4. Shared words are capped at 6 points, so they only break ties. | `app/matching.py:120-150` |
| Dates | `items.report_date` is an exact ISO date with a `CHECK`, plus a separate `precision` of `Exact`/`Approximate`. Forms ask for a date picker; browse filters ask for `from`/`to`. | `database/schema.sql:43-46`, `app/templates/report.html`, `app/__init__.py:282-292` |
| Locations | `locations(name)` now holds full SDSU directory building names (`Malcolm A. Love Library`, `Conrad Prebys Aztec Student Union`, `Engineering`, …) with no abbreviations, and an item has one `location_id` plus an optional vague `area`. | `app/demo_fixtures.py:9-24`, `database/schema.sql:31-38` |

---

## 2. Retire `users`, keep `accounts` (implemented)

Now that every report and claim comes from a login, keeping two identity tables caused redundant workarounds (`coalesce(a.name, u.name)` in staff views, a `contact_email` column duplicating the reporter email, and fallback `claimant_id` comparisons). The `users` table has now been retired in favour of `accounts`.

**Implemented:** the `users` table, `items.reporter_id`, and `claims.claimant_id` have been retired; `items.account_id` and `claims.account_id` are `NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT`, and the `claims_keep_identity` trigger and queries now use `account_id`.

**Original proposal details**

```sql
-- items
account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
-- claims
account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
```

- Drop `items.reporter_id`, `claims.claimant_id`, the `users` table and `items.contact_email` (the account owns the email; keep the optional alternate contact only if the team still wants it).
- Find-or-create the claimant account instead of inserting a `users` row (`app/storage.py:344-350`).
- Update the three joins (`app/portal.py:309`, `app/storage.py:441`, `app/workspace.py:262`) and the duplicate-claim guard at `app/storage.py:352`.
- Update the claim trigger that watches `claimant_id` (`database/schema.sql:136-137`) and the two synthetic-data scripts (`database/evaluate.py:123-127`, `database/benchmark_phase2.py:52`).
- The project has no upgrade path on purpose: `python -m app.init_db` rebuilds from `schema.sql` and re-seeds, so there is no data migration to write — only the demo fixture and test updates.

**Tests to update:** `tests/test_database.py` (FK checks on `users`), `tests/test_independent_database.py`, `tests/test_phase2.py`, and any SQL in `tests/` that selects from `users`.

---

## 3. Structured similarity: brand and model first (implemented)

`possible_matches()` keeps its signature, so no caller moved. Brand and model now outweigh everything else, item type and category come second, and free text only breaks ties.

| Signal | Points | Rule |
| --- | --- | --- |
| Same brand | 26 | rejected when both sides name a brand and they differ |
| Same model | 18 | family-aware (iPhone 13 ≠ iPhone 14, "13-inch" tolerated) |
| Same item type | 18 | rejected when both sides name a type and they differ |
| Same category | 10 | the candidate query already filters on category |
| Same building | 12 | `location_id` comparison, ignored when the place is `Other` |
| Same area | 4 | only when both reports name one |
| Date distance | 12 / 8 / 4 / 0 | ≤2 days / ≤7 / ≤14 / older, capped at 8 when either date is approximate |
| Same colour | 4 | only when both are known |
| Shared words | 6 max | tie-breaker only (2 per shared title word, 1 per other shared word) |

Gates are unchanged: Apple vs Honda, phone vs earbuds and black vs navy are still rejected outright, and a text-only look-alike still appears on the public page (`minimum=0`). The 55-point cut-off used by notifications and the staff queue still applies, so a single shared word falls below it and stops generating alerts while brand, model, type and place matches still clear it. That also keeps the curated demo look-alike counts unchanged, because the gates decide the set and the weights only decide the order.

## 4. Relative report dates

Replace the exact-date picker with a bucket, and keep a representative date so search, analytics and the FTS index keep working unchanged.

```sql
report_age TEXT NOT NULL DEFAULT 'Today'
    CHECK (report_age IN ('Today','1 day ago','3 days ago','7 days ago',
                          '2 weeks ago','1 month ago','3 months ago','6 months ago','Not sure')),
```

- Store the bucket on the item and compute `report_date` as the midpoint of the bucket (`Today` → today, `7 days ago` → today − 7, `6 months ago` → today − 180). Existing ordering, filters, match windows and `report_2_status` continue to use `report_date`.
- Form: replace the date input with a select of the nine values; drop the separate "date is approximate" checkbox (every bucket except `Today` is approximate) or keep it for `Today`.
- Browse filters: `from`/`to` date inputs become a single "reported within" select (`Any time`, `Today`, `Past 3 days`, `Past week`, `Past month`, `Past 3 months`, `Past 6 months`), which maps onto the same `report_date` range.
- Matching reasons become "Reported within a few days of each other" using the bucket pair, instead of exact day counts.
- Analytics caveat: the handover-rate cohort and the benchmark report by date; bucketed data makes cohort precision coarse. Decide whether that is acceptable or whether the report should say so.

---

## 5. Campus buildings and a vague area (implemented)

`locations(name)` keeps its shape, so every JOIN, filter, inventory record and trigger still works. The values are now full campus-directory building names, most-used places first, with no codes: `Malcolm A. Love Library`, `Conrad Prebys Aztec Student Union`, `Aztec Recreation Center`, `Viejas Arena`, `West Commons`, `SDSU Bookstore`, `Engineering`, `Engineering and Interdisciplinary Sciences Complex`, `Arts and Letters`, `Adams Humanities`, `Administration`, `Chemical Sciences Laboratory`, and the rest of the main-campus list from <https://directory.sdsu.edu/>, plus the non-building entries `Campus Green`, `Residence Halls`, `Parking Structures` and `Other`. `app/search.py` still maps what people type ("love library", "student union", "arc") onto these names.

A second, optional column keeps the exact spot vague:

```sql
area TEXT CHECK (area IS NULL OR area IN
    ('Floor 1','Floor 2','Floor 3','Floor 4','Floor 5','Lobby or entrance','Hallway','Stairwell',
     'Elevator','Classroom','Lecture hall','Study area','Bathroom','Food court or cafe',
     'Parking area','Outdoors','Other'))
```

A public page then reads "Malcolm A. Love Library · Floor 2". The room, the desk and what was inside stay in the private claim, so a finder can ask "which floor was it on?" and only the owner can answer.

**Why one column instead of `buildings` plus `areas` tables:** the area vocabulary is the same in every building, so a second lookup table would add a join and a cascade picker without adding information. If per-building floors are ever needed, `area` becomes a foreign key without changing the form.

**Why no room numbers:** SDSU publishes classroom lists per building as per-term PDFs, and room numbers change each term. Seeding them would be stale data presented as fact, so both dropdowns stop at the area.

## 6. Direct messages on lost reports

Two different features are being asked for, and one already exists:

1. **"Notify me when a similar listing is added before mine"** — already implemented: `notify_report()` writes a `Match` notification to the owner of the older lost report, naming the found report's title, place and report number. It only needs the demo/empty-account edge case cleaned up (drop the `if account_id` guard once `account_id` is `NOT NULL`).
2. **"Message the owner of a lost post directly"** — new. Sketch:

```sql
CREATE TABLE report_threads (
    id INTEGER PRIMARY KEY,
    lost_item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    starter_account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (lost_item_id, starter_account_id)
);
CREATE TABLE report_messages (
    id INTEGER PRIMARY KEY,
    thread_id INTEGER NOT NULL REFERENCES report_threads(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 600),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

- Only signed-in members can start a thread, and never on their own report (same check as `claim_item`).
- A trigger notifies the other participant, reusing the `notifications` table (`kind` gains `Thread`); keep the existing 600-character limit and message rate limit.
- Never expose the account email — messages are the only channel.
- Staff can read a thread only when it is attached to a claim under review, or not at all in Phase 2. Decide which; the current `claim_messages` policy is "participants plus staff".
- If the found item is later linked to a claim, either keep the thread separate or promote it into `claim_messages` with a `claim_id`; promoting keeps one inbox but needs a migration path for the thread's rows.

---

## 7. Test and verification plan (Andy's side)

1. Schema tests: `users` gone, every `items.account_id` / `claims.account_id` non-null, FK violations zero after a rebuild.
2. Matching tests: brand/type/place/date cases, conflict rejection (Apple vs Honda, phone vs earbuds), text-only pair scores below 55 for notifications but still appears on the public page, deterministic ordering.
3. Date buckets: each bucket stores the expected representative date, browse "reported within" filters return the right rows, analytics still runs.
4. Locations: every seeded report maps to a directory building, the area list rejects values outside the vocabulary, and claims still keep the exact spot private.
5. Threads: only participants can read/send, own-report threads are refused, closed/returned items stop accepting new threads, notifications are deduplicated.
6. End-to-end: report → match alert on an older lost post → thread message → claim → approval, on a throwaway database.

---

## 8. Decisions needed from Alexander

1. ~~Is the `users` → `accounts` consolidation in scope for this phase, given the database is rebuilt rather than migrated?~~ *(Implemented: `users` retired in favour of `accounts`.)*
2. Accept the new match weights and the resulting demo counts (AirPods gains a same-type candidate)?
3. Bucket-only dates, or bucket plus "exact date still allowed"?
4. Building + area model as above, or a single "building — area" string column?
5. Threads separate from claims, or promoted into `claim_messages`?
