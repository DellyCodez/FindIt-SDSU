# FindIt SDSU

FindIt SDSU is our campus lost-and-found project for CS 514 at San Diego State University. Students can post and search reports, find possible matches and submit private claims. Staff can review claims and record when items are returned.

Team: **Alexander Hills**, **Andy Thai** and **Samuel Shadi**. This is a student project, not an official SDSU service.

Built with Flask and SQLite (with FTS5 for search). **This `main` branch is the final version**: Alexander's `phase-2-polish` work with Andy's `test/database-tests` branch merged in. The merge was done on the `final-phase` branch, which is kept for reference.

The app includes campus search, a reporting form with a map, student accounts, private ownership checks, and staff inventory. A database tour is available when running locally.

[Live site](https://finditsdsu.pythonanywhere.com/) (it runs whatever was last deployed, so it can lag behind this branch) · [Technical report](app/static/docs/phase2-technical-report.pdf) · [Database notes](docs/database.md) · [Evaluation](docs/database-evaluation.md)

![FindIt SDSU homepage](docs/screenshots/editorial/home-1440.webp)

## Staff access for grading

To try the staff workspace on the [live site](https://finditsdsu.pythonanywhere.com/), use **Sign in** in the top navigation (not the separate admin password page).

- Staff email: `staff@finditsdsu.example`
- Password: available privately from the project team through Canvas.

The staff workspace lets the grader review claims, verify ownership, manage inventory and confirm item returns. For unrestricted testing with fictional accounts, use the local demo setup below.

## Running it

You need Python 3.12. Make a virtual environment first with `python -m venv .venv`, then activate it:

- macOS or Linux: `source .venv/bin/activate`
- PowerShell: `.\.venv\Scripts\Activate.ps1`

Then:

```sh
python -m pip install -r requirements.txt
python -m app.init_db --no-demo
python run.py
```

Go to [localhost:5000](http://127.0.0.1:5000/) and make an account.

## Demo data

We made a demo database with 54 fake reports and photos so there's something to click through. Everything in it is made up.

```sh
python -m tools.demo_overhaul --database instance/demo.sqlite3
```

That prints the demo logins and a password. To start over, run it again with `--replace`. That only works on a file the demo tool made, so it can't wipe a real database.

Run the site against it:

**macOS or Linux**

```sh
FINDIT_DB_PATH=instance/demo.sqlite3 FINDIT_DEMO=1 python run.py
```

**PowerShell**

```powershell
$env:FINDIT_DB_PATH = "instance/demo.sqlite3"
$env:FINDIT_DEMO = "1"
python run.py
```

## Ownership verification

Our TA asked how we would handle two students losing identical AirPods. Matching only suggests possible items; it does not prove ownership. Staff compare private answers and photos, request more evidence if needed, and confirm collection separately from approval. Disputed items cannot be released until the dispute is resolved.

See the [demo walkthrough](docs/phase2-demo.md) for examples and the presentation steps.

## The database

Schema version 13 has 26 tables, 45 foreign keys, 45 triggers, 26 indexes and 3 views (counted by `python -m tools.schema_facts`). When running locally, open **Inside the database** in the footer to see the live ER diagram, real queries with their query plans, and the database refusing bad writes on a throwaway copy.

The initializer does not automatically delete existing databases. `python -m app.init_db` creates a new database, or backs up an older FindIt one and upgrades it in one transaction. If anything fails it rolls back. It refuses files it doesn't recognise. More in [docs/database.md](docs/database.md).

## How the code is laid out

| Folder | What's in it |
| --- | --- |
| `app/` | The Flask app. `__init__.py` and `portal.py` have the routes, `storage.py` and `workspace.py` talk to the database, `matching.py` and `search.py` do matching and search. |
| `app/templates/` | Jinja pages. Files starting with `_` are pieces shared between pages. |
| `app/static/` | CSS, JavaScript, fonts and images. All the colors live in `tokens.css`. |
| `tests/` | Our tests (pytest), including database, migration, concurrency and browser tests. |
| `database/` | `schema.sql`, the numbered migrations (002 to 013), the benchmark and the matching evaluation. |
| `tools/` | Scripts for the demo data, staff accounts, screenshots and the slides. |
| `deployment/` | Setup for PythonAnywhere. |
| `docs/` | Our notes, screenshots and the contributions page. |
| `project-site/` | The earlier static Phase 1 information site (GitHub Pages). It's not the Flask app. |

Other branches are kept as history: `phase-2-polish` (Alexander's Phase 2 work), `test/database-tests` (Andy's tests and schema checks), `final-phase` (where the two were merged), and the earlier `work/*` branches from Phase 1.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The browser tests need Chromium for Playwright (`python -m playwright install chromium`) and skip themselves without it. GitHub Actions runs the app and database tests and the browser tests in separate jobs on every push.

Benchmarks and the matching comparison: `python -m database.benchmark_phase2` and `python -m database.matching_evaluation`. Results and what they mean are in [docs/database-evaluation.md](docs/database-evaluation.md).

## Who did what

| Member | Focus |
| --- | --- |
| **Alexander Hills** | App development, SQLite integration, the claim and ownership work, deployment |
| **Andy Thai** | Database design, ER diagram, SQL checks, the test suite and browser tests |
| **Samuel Shadi** | Technical documentation and the presentation |

See [docs/phase2-contributions.md](docs/phase2-contributions.md).

## Other details

- The site follows your phone or laptop's light or dark setting, and the moon/sun button in the header switches it. Press <kbd>/</kbd> to jump to the search box.
- The 3D objects floating on the home page were rendered in Blender.
- The database design, queries and integrity rules are explained in the technical report.

[Screenshots](docs/screenshots/editorial/) · [AirPods walkthrough screenshots](docs/screenshots/ownership/) · [Database notes](docs/database.md) · [Evaluation](docs/database-evaluation.md) · [ER diagram](docs/er-diagram.svg) · [Design notes](docs/DESIGN.md) · [Team contributions](docs/phase2-contributions.md)
