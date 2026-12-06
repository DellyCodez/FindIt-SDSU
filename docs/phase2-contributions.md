# Team contributions and AI assistance

| Team member | Documented role | Repository evidence |
| --- | --- | --- |
| Alexander Hills | Application, SQLite integration, site integration, UX, deployment | [Site unification](https://github.com/DellyCodez/FindIt-SDSU/commit/09d31e2), [public site and moderation](https://github.com/DellyCodez/FindIt-SDSU/commit/18096ae), [Phase 1 contribution evidence](alexander-contributions.md) |
| Andy Thai | Database design, ER modeling, SQL verification, independent database testing | [Independent tests and CI commit](https://github.com/DellyCodez/FindIt-SDSU/commit/9e70758). The Phase 2 suite incorporates the six independent tests in `app/test_independent_database.py`. |
| Samuel Shadi | Technical documentation and presentation preparation | [Setup and demonstration notes](https://github.com/DellyCodez/FindIt-SDSU/commit/6fc352e), [verified setup and evidence documentation](https://github.com/DellyCodez/FindIt-SDSU/commit/4bbafe1). Presentation preparation is a documented role. |

These references identify work visible in Git history. Earlier application commits are retained under their recorded authors. Team role labels are distinct from proof of who wrote each implementation detail.

## Where Codex assisted

- Implemented migration 009, a trigger-maintained search index, guest claim tracking, admin analytics, and its integration into the existing Flask/SQLite application.
- Redesigned the shared web interface using the project’s palette, fonts, and fictional imagery. The sample object images are optimized crops of the existing Phase 1 illustration atlas.
- Added regression and browser checks, incorporated independent QA, and captured the synthetic benchmark and demonstration screenshots.
- Drafted the website content, individual blog entries, editable technical report, presentation, and speaking notes.

## Where Claude assisted (interface polish pass)

A second assistant, Claude (Anthropic), was used for a final polish pass on the `phase-2-polish` branch. The team chose what to keep. Each item below lists the files involved so reviewers can check it.

- Moved every colour into one token file (`app/static/tokens.css`) and migrated the four stylesheets onto it. This removed conflicting overrides left by earlier redesigns and made a dark theme possible. The theme follows the device setting and has a toggle in the header (`app/static/theme-init.js`, `site.js`).
- Built the **Inside the database** page (`/database`, `app/showcase.py`, `app/templates/database.html`, `app/static/database.css`). It reads the live schema, draws the ER diagram from `PRAGMA foreign_key_list`, runs six fixed course-concept queries with their query plans, and attempts four invalid writes plus one failing transaction on an in-memory copy, so real data is never changed.
- Added small interaction details: card and button feedback, a page entrance that respects reduced-motion settings, a "/" shortcut that focuses search, and keyboard-operable query tabs.
- Added `app/test_showcase.py` (10 tests). They cover the read-only guarantee, the strict Content Security Policy, private-field exclusion, and fresh and empty databases.

## Team review

The group’s pre-existing source and commits provide the evidence listed above. This draft does not assign the new AI-assisted code to individual teammates. Each member should record their own review, corrections, extensions, and original code by linking the relevant commit or file and explaining what they changed. Confirm this record before submission and be ready to explain the behavior demonstrated in the report and slides.
