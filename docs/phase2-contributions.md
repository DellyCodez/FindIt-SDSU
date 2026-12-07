# Team contributions and AI assistance

| Team member | Documented role | Repository evidence |
| --- | --- | --- |
| Alexander Hills | Application, SQLite integration, site integration, UX, deployment | [Site unification](https://github.com/DellyCodez/FindIt-SDSU/commit/09d31e2), [public site and moderation](https://github.com/DellyCodez/FindIt-SDSU/commit/18096ae), [Phase 1 contribution evidence](alexander-contributions.md) |
| Andy Thai | Database design, ER modeling, SQL verification, independent database testing | [Independent tests and CI](https://github.com/DellyCodez/FindIt-SDSU/commit/9e70758), [one-file schema and demo rebuild](https://github.com/DellyCodez/FindIt-SDSU/commit/5114685), [building names, map, match suggestions, browser tests and schema hardening](https://github.com/DellyCodez/FindIt-SDSU/commit/dfb6bc0), [recovery and format rules](https://github.com/DellyCodez/FindIt-SDSU/commit/786124e). His database tests live on in `tests/test_database.py`. |
| Samuel Shadi | Technical documentation and presentation preparation | [Setup and demonstration notes](https://github.com/DellyCodez/FindIt-SDSU/commit/6fc352e), [verified setup and evidence documentation](https://github.com/DellyCodez/FindIt-SDSU/commit/4bbafe1). Presentation preparation is a documented role. |

These references identify work visible in Git history. Earlier application commits are retained under their recorded authors. Team role labels are distinct from proof of who wrote each implementation detail.

## Where Codex assisted

- Implemented migration 009, a trigger-maintained search index, guest claim tracking, admin analytics, and its integration into the existing Flask/SQLite application.
- Redesigned the shared web interface using the project’s palette, fonts, and fictional imagery. The sample object images are optimized crops of the existing Phase 1 illustration atlas.
- Added regression and browser checks, incorporated independent QA, and captured the synthetic benchmark and demonstration screenshots.
- Drafted the website content, individual blog entries, editable technical report, presentation, and speaking notes.

## Where Claude assisted (interface polish pass)

We also used a second assistant, Claude (Anthropic), for a polish pass on the `phase-2-polish` branch. We decided what to keep. Each item lists the files involved so anyone can check it.

- Moved every colour into one token file (`app/static/tokens.css`) and migrated the four stylesheets onto it. This removed conflicting overrides left by earlier redesigns and made a dark theme possible. The theme follows the device setting and has a toggle in the header (`app/static/theme-init.js`, `site.js`).
- Added small interaction details: card and button feedback, a page entrance that respects reduced-motion settings, and a "/" shortcut that focuses search.
- Redesigned the home page (`app/templates/home.html`, `app/static/home.css`, `app/static/home.js`): a search box with a moving border, a strip of the latest reports, live counts from the database, and a clickable phone demo of the claim flow. Ideas for the border beam and step tabs came from components on 21st.dev and Magic UI, rewritten as plain CSS and JavaScript because the site's Content Security Policy blocks CDNs and inline scripts.
- Rendered the four floating objects on the home page in Blender with a Python script (`app/static/images/3d/`).
- Replaced the header with a new logo (a luggage tag with a check mark, also used as the favicon) and a navigation menu with a Browse dropdown and a sliding highlight, based on the Motion Navigation Menu on 21st.dev and rewritten in plain JavaScript (`base.html`, `site.js`, `styles.css`).
- Removed the demo banner and demo photo labels, removed CSS rules no template uses and the unused DM Serif Display font, and merged header and footer styles that had been repeated across four stylesheets.
- Built the changes requested in the Phase 1 feedback. These cover the TA's question about two identical pairs of AirPods: hidden questions about each found item that claimants answer without seeing the answers (one try each), competing claims shown side by side with matching answers highlighted, a required ownership check at pickup, and demos with identical AirPods and identical black bottles. They also add claim messages, desk check-in alerts and directions in the campus directory (`database/migrations/011_owner_verification.sql`, `app/workspace.py`, `staff_claim.html`, `app/test_feedback.py`).
- Extended that Phase 1 work into a staff ownership review. Claimants can add optional evidence suited to the category of item, plus up to two private earlier photos. Staff can arrange an in-person Find My or unlock check, mark ownership as disputed (which blocks approval and collection in the database), keep a claim under review, and see what fits, what conflicts and what is missing. Information requests, replies and pickup instructions now share one thread with unread markers. The public page shows a custody timeline that never treats a reported drop-off as a confirmed receipt. Identical found items can be filed as separate records, and the demo has identical AirPods, backpacks and laptops (`database/migrations/012_ownership_review.sql`, `app/workspace.py`, `claim.html`, `staff_claim.html`, `tools/demo_overhaul.py`, `app/test_ownership_review.py`).
- Changed the home page headline to "Lost something on campus?".
- Removed the earlier **Inside the database** page. Its ER diagram, queries and integrity examples moved into the technical report.
- Rewrote the technical report and the about, contributions, blog and product pages in plainer language, and added `app/test_site_shell.py` (CSP and favicon checks).

- Added a limit of three open claims per account in the same category, and showed staff each claimant's past claims so people can't fish for every lookalike (`app/workspace.py`, `app/storage.py`, `staff_claim.html`).
- Added side-by-side photo comparison for staff, where zooming or moving over one photo moves the other too (`staff_claim.html`, `app/static/site.js`, `app/portal.py`).
- Made the claim, claim status and staff review screens simpler for people who aren't technical: one next step at the top of each page, plain button labels, and optional extras folded away (`claim.html`, `claim_status.html`, `staff_claim.html`, `review.html`, `_staff_nav.html`).
- Cleaned up the repository: removed functions, a template, CSS rules and images that nothing used, and rewrote the README and notes in plainer language.

## Final integration (`final-phase`, merged into `main`)

The final branch starts from Alexander's `phase-2-polish` and merges Andy's `test/database-tests` with a real merge commit, so Andy's commits stay in the history under his name. Claude (Anthropic) did the integration on our instructions. What came from where:

- **From Andy's branch (kept):** the `tests/` folder layout and his database test file (foreign keys, cascades, email and date checks, string limits, trigger rules, claim identity, one approved claim, recovery rules, value formats, query plans), the Playwright browser tests and their GitHub Actions workflow, full SDSU building names with search aliases, the optional indoor area, the campus map dialog with a draggable image fallback, the post-report match suggestions dialog, the filter drawer and match card styling, the show-password toggle, and his schema audit: rules that keyed on the retired `claims.status`, clock-time and photo-name formats, recovered-only-for-lost, account email format and extra foreign-key indexes. All of those ended up in migration 013.
- **From Andy's branch (not kept, and why):** the initializer that deleted any database with a different version (replaced by a forward migration with backup and rollback), the staff account with a known default password (staff accounts are still created privately with `tools/create_staff.py`), the 8 to 32 character password rule (we kept 12 to 128), moving database triggers into Python (the database still enforces them), merging `users` into `accounts` (it would mean inventing logins for old guest reports; see `docs/database.md`), listing every opposite report on item pages (replaced by filtered matches plus a browse link), the optional public description (search and matching need it), and a demo-only rewrite of alert messages (the demo should show what the app really sends).
- **Done during integration (Claude):** migration 013 and the safer `init_db` (refuses unknown files, checks rows, backs up, one transaction, compares with a fresh schema), the populated version 12 upgrade fixture and migration tests, the concurrency tests on separate connections (which found the dispute-versus-handover race, now blocked in the database), the combined matching scorer and the labeled comparison of all three approaches, two more browser scenarios (the full report-to-handover story and a disputed claim), the restored "Inside the database" tour updated for version 13, the multi-size benchmark, the schema facts script and ER diagram, the demo `--replace` guard, and the documentation updates.

## Team review

The group’s pre-existing source and commits provide the evidence listed above. This draft does not assign the new AI-assisted code to individual teammates. Each member should record their own review, corrections, extensions, and original code by linking the relevant commit or file and explaining what they changed. Confirm this record before submission and be ready to explain the behavior demonstrated in the report and slides.
