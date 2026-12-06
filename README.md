# FindIt SDSU

We built FindIt SDSU for our CS 514 database project at San Diego State. It's a lost-and-found board where students can post items, search by campus location, and compare reports. Staff can review claims and keep track of what gets picked up.

The app uses Flask and SQLite. It's an independent student project.

![FindIt SDSU homepage](docs/screenshots/editorial/home-1440.webp)

## Run it locally

Use Python 3.12. Create a virtual environment with `python -m venv .venv`. On macOS or Linux, activate it with `source .venv/bin/activate`. In PowerShell, use `.\.venv\Scripts\Activate.ps1`.

```sh
python -m pip install -r requirements.txt
python -m app.init_db --no-demo
python run.py
```

Open [localhost:5000](http://127.0.0.1:5000/) and create an account.

## Try the demo

The demo has 40 fictional reports with photos. Click **Try a comparison** in the banner to see examples of good matches and items that just look similar.

```sh
python -m tools.demo_overhaul --database instance/demo.sqlite3
```

The command prints the demo logins and password. Use a new filename if you already have a demo database.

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

## Inside the database

Open [/database](http://127.0.0.1:5000/database) (footer link **Inside the database**) for a live tour of the SQLite design:

- An ER diagram drawn from the running schema. Hover or tab to a table to trace its links.
- Six real queries with their results, timings and query plans: joins, aggregates, a self-join, a view, a correlated subquery and FTS5 search.
- Four invalid writes refused by triggers, CHECK and foreign keys, and a transaction that rolls back.
- A reference for every table, column and key.

The demonstrations run on an in-memory copy, so the page never changes real records.

The site follows the device's light or dark setting. The moon or sun button in the header overrides it. Press <kbd>/</kbd> on any page with a search box to jump to it.

## Tests and project notes

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

[Screenshots](docs/screenshots/editorial/) · [Database notes](docs/database.md) · [Design notes](docs/DESIGN.md) · [Team contributions and AI assistance](docs/phase2-contributions.md)
