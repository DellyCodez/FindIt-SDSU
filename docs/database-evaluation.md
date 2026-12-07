# Database evaluation

Everything here was measured on fictional data in temporary databases. None of these scripts open `instance/findit.sqlite3`. The final runs were on 2026-12-06, on one Windows laptop with Python 3.12.10 and SQLite 3.49.1. Times are warm medians of repeated runs and only mean something next to each other: a different machine gives different milliseconds.

| What | Command | Saved results |
| --- | --- | --- |
| Query timings at three sizes | `python -m database.benchmark_phase2 --write` | [phase2-benchmark.json](phase2-benchmark.json) |
| Matching comparison | `python -m database.matching_evaluation --json docs/matching-evaluation.json` | [matching-evaluation.json](matching-evaluation.json) |
| SQL examples, plans, claim integrity, known pairs | `python -m database.evaluate` | printed |
| Schema counts and ER diagram | `python -m tools.schema_facts --write` | [schema-facts.json](schema-facts.json), [er-diagram.svg](er-diagram.svg) |

## Query timings

Each comparison runs two queries that mean the same thing, and the script checks they return the same rows before timing anything. Every size gets its own new database with ANALYZE run. 40 warm runs per query, median in milliseconds.

| Query (before → after) | 3,000 reports | 12,000 reports | 48,000 reports |
| --- | --- | --- | --- |
| Search: Phase 1 substring scan → FTS5 `report_search` | 4.43 → 0.115 | 10.87 → 0.113 | 12.61 → 0.141 |
| Browse found items: Phase 1 index → `idx_items_browse_kind_status_date` | 0.093 → 0.076 | 0.088 → 0.073 | 0.099 → 0.076 |
| Match candidates: no index → `idx_items_match_candidates` | 0.230 → 0.080 | 0.658 → 0.088 | 7.06 → 0.144 |
| Browse page with `report_2_status` (joins + EXISTS): no index → indexes | 0.500 → 0.137 | 1.50 → 0.135 | 12.07 → 0.326 |
| Staff "Needs a decision" queue: no index → indexes | 0.089 → 0.088 | 0.088 → 0.087 | 0.096 → 0.093 |

What we take from this:

- **FTS5 is the big win** and it stays flat as the table grows. The old search reads every visible report.
- **Indexes matter more as data grows.** Without them, finding match candidates and building a page of statuses gets about 30 times slower from 3,000 to 48,000 reports. With them it barely moves.
- **The staff queue index did not help at these sizes.** SQLite walks the claims newest first and stops after 25 rows, which is already fast. We report it anyway instead of leaving it out.
- The FTS5 comparison only means the same thing because the search word appears as a whole word. FTS5 matches words and prefixes, not any substring, so for something like "ottle" the two would give different answers.

At every size: `PRAGMA integrity_check` returned `ok`, `PRAGMA foreign_key_check` found 0 problems, FTS5's own `integrity-check` passed, and the search index had exactly one row per report.

## Matching evaluation

`database/matching_evaluation.py` builds 40 fictional reports: 15 lost reports, 13 of which have a true found match. It covers two identical AirPods pairs owned by different people, phones and backpacks with conflicting brands or models, a branded bottle found by someone who did not know the brand, unbranded keys, wallets, notebooks and clothing, an approximate date, an item handed in at a different building, a tumbler "found" three weeks before it was lost, plain earbuds with almost no description, and two lost reports with nothing on the board. Four approaches were scored on exactly the same reports, three suggestions per page:

- **alexander:** `possible_matches` from phase-2-polish (hard gates, fixed cut-off of 55).
- **andy_alerts:** `possible_matches` from test/database-tests at its alert cut-off of 55.
- **andy_listing:** what Andy's item page showed: every open opposite report, ranked, top three.
- **final:** this branch, at the item-page cut-off (45) and the alert cut-off (55).

Identical-looking items belonging to someone else ("twins") are not counted as wrong, because public details cannot tell them apart. Telling them apart is the job of the hidden questions and staff review.

| Approach | True match in top 3 | True match ranked first | Suggestions shown | Precision | Wrong suggestions | Suggestions when nothing matches | Missed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| alexander | 12/13 (0.923) | 11/13 (0.846) | 15 | 0.933 | 1 | 0 | plain earbuds |
| andy_alerts | 11/13 (0.846) | 10/13 (0.769) | 13 | 1.0 | 0 | 0 | tote at another building, plain earbuds |
| andy_listing | 13/13 (1.0) | 13/13 (1.0) | 45 | 0.333 | 30 | 6 | none |
| **final, item pages (≥ 45)** | **13/13 (1.0)** | **13/13 (1.0)** | **15** | **1.0** | **0** | **0** | **none** |
| final, alerts (≥ 55) | 12/13 (0.923) | 12/13 (0.923) | 14 | 1.0 | 0 | 0 | tote at another building |

How the final approach was chosen, honestly:

1. Our first version of the combined scorer scored 0.923 recall, 0.933 precision and 1 wrong suggestion, the same as Alexander's. It missed the plain earbuds and suggested a red thermos found a month later for a Hydro Flask, only because both descriptions said "lid".
2. We changed two rules: a candidate now needs a word both titles share, two shared description words, or a brand and model; and earbuds count the same color in the same building within two days, because people write almost nothing about earbuds. That gave the table above.
3. **We tuned on the same 40 reports we measured on**, so the final numbers are optimistic. The independent checks are the older project tests (which we did not change to fit the scorer, apart from the two demo cases noted below) and `database.evaluate`, which still found 6 of 6 known pairs among 4,812 synthetic reports and kept an iPhone from matching earbuds.
4. Andy's listing finds everything because it shows everything: it ranks the true match first, but most of what it shows is unrelated, including 6 suggestions for lost reports that have no match at all. We kept his idea that students can keep looking, but as a "Browse every open found report in this category" link instead of mixing unrelated reports into "Possible matches".
5. The cut-offs: on this set, 25 to 50 all behave the same and 55 starts missing the different-building case. We show matches at 45 and send workspace alerts at 55, so alerts are stricter than what a student sees when they look.

Two existing demo tests changed: the white AirPods found at the library now also suggest a plain white earbud case lost in the same library (third, with a lower score). That is a reasonable suggestion for a student to check, and the tests now check that both AirPods reports rank first and that two identical found pairs get exactly the same suggestions.

## Integrity and transactions

`python -m database.evaluate` (4,812 synthetic reports): 0 foreign-key violations, the candidate query uses `idx_items_match_candidates` (0.150 ms indexed versus 0.557 ms forced scan, median of 200), and a claim race ends with one reservation, one confirmed handover and the competing claim rejected.

`tests/test_concurrency.py` uses separate SQLite connections in separate threads, released together by a barrier:

- Two staff approving two different claimants for the same item at the same moment: exactly one is reserved, every time (repeated 5 times per run). The item stays Open and no recovery is written.
- Two staff confirming the same handover: one recovery row and one "Collected" event; the competing claim is rejected.
- A dispute racing a handover: never both. This test found a real bug (a returned item could be marked disputed), fixed by the `dispute_open_item_only` trigger in migration 013.
- The same student double-submitting a claim: one claim.
- A crash halfway through a handover (simulated after the recovery row was written): nothing is kept, not even the recovery row.
- Two raw `sqlite3` connections: the second writer waits for the first (`BEGIN IMMEDIATE`), then the partial unique index refuses a second reservation.

`tests/test_migrations.py` upgrades a real populated version 12 file and checks every row survives, that a failed migration leaves the file exactly as it was, and that unknown files, newer versions, Andy's rebuild-only version 3 layout, rows that break the new rules and SQLite older than 3.35 are all refused without touching the file.

## Limits

- All data is fictional and generated by us. Real reports are messier: typos, wrong categories, missing photos.
- The matching set has 40 reports and we tuned on it. It shows the approaches behave differently on specific situations; it is not an estimate of real-world accuracy.
- Timings come from one laptop with a warm cache and measure query time only, not page loads.
- SQLite allows one writer at a time. That is what makes the reservation races safe, and it is fine for one campus desk, but a much busier service would need a different database.
