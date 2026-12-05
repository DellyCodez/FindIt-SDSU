# FindIt SDSU

A campus lost-and-found board for SDSU students, staff, and visitors. Search public reports, compare related items, and track private claims. FindIt is an independent CS 514 database project.

![FindIt SDSU Phase 2 home page with fictional sample data](app/static/project/phase2/home.webp)

## Run the application

Use Python 3.12 with SQLite FTS5. The Phase 2 development branch is `phase-2-final`, based on the runnable Phase 1 branch `work/unified-site`. An extracted Phase 2 source archive can be run directly.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m app.init_db
.venv/bin/python run.py
```

On Windows, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\python.exe` for the subsequent commands. Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/) and visit [Project resources](http://127.0.0.1:5000/resources) for the final course deliverables.

By default initialization creates six fictional starter listings in a new database. Use `python -m app.init_db --no-demo` for a fresh empty board. When upgrading a database, the initializer captures an SQLite backup before changing the schema and preserves existing rows. The local app includes an open reviewer view at `/admin` when no presenter hash is configured. For authentication and production setup, use the [deployment guide](docs/pythonanywhere.md) and [environment reference](.env.example).

## What Phase 2 adds

- Public search uses indexed keyword prefixes, relevance sorting, report date and status filters, and 12-result pages.
- Lost and found submission paths preselect the report type. Upload previews support removal, and validation re-encodes approved images as WebP.
- Item pages compare the location, date, and reasons behind suggested matches.
- New claims receive a private tracking code. Claimants can check a decision from another browser without creating an account.
- The restricted admin area provides report and claim counts, return rate, category and location summaries, and a moderation activity log.
- Migration 009 adds FTS5, claim receipts, analytics views, and audit triggers while retaining Phase 1 records and upload paths.

## Verification

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m database.benchmark_phase2
```

The suite includes the Phase 1 application tests and independent database QA from the existing test branch. The benchmark generates 12,000 fictional reports in a temporary database and emits the plans and warm median timings. See the [recorded run](docs/phase2-benchmark.json) and [database guide](docs/database.md) for scope and interpretation.

For browser verification, use installed Microsoft Edge or pass a different Chromium channel.

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m tools.verify_browser --channel msedge
```

The browser script starts a separate temporary database, creates fictional reports, submits and tracks a claim from a second browser context, approves it as a reviewer, and checks four widths. Use `--screenshots app/static/project/phase2` to regenerate the sanitized screenshots.

To rebuild the PDF from its editable HTML, run `python -m tools.render_report` with Playwright and Microsoft Edge installed.

## Repository guide

| Path | Contents |
| --- | --- |
| `app/` | Flask routes, SQLite store, views, frontend assets, and tests |
| `database/` | Base schema, ordered migrations, and synthetic benchmarks |
| `deployment/` | PythonAnywhere WSGI entry point and private configuration setup |
| `docs/` | Final technical report source, ER model, runbook, rubric, and evidence |
| `tools/` | Browser verification and deliverable generators |

## Course deliverables

- [Technical report PDF](app/static/docs/phase2-technical-report.pdf) and [editable report source](docs/phase2-technical-report.html)
- [Final presentation](app/static/docs/phase2-presentation.pptx) and [demo guide](docs/phase2-demo.md)
- [Rubric and individual submission requirements](docs/phase2-submission.md)
- [Contribution evidence and AI disclosure](docs/phase2-contributions.md)
- [PythonAnywhere deployment and rollback](docs/pythonanywhere.md)

The repository attributes Alexander Hills to application, database integration, interface, and deployment work, Andy Thai to database design and independent QA, and Samuel Shadi to technical documentation and presentation responsibilities. Codex assisted with Phase 2 implementation, tests, verification, and course materials. See the contribution record for commit evidence and the pending team review.
