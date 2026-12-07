# FindIt SDSU

FindIt SDSU is our final project for CS 514 (Database Systems) at San Diego State. It's a lost-and-found site for campus: you can post something you lost or found, search by building, and send a private claim when you spot your stuff. Staff get their own side of the app to review claims and hand items back.

Team: **Alexander Hills**, **Andy Thai** and **Samuel Shadi**. This is a student project, not an official SDSU service.

Built with Flask and SQLite (with FTS5 for search). **This `main` branch is the final version**: Alexander's `phase-2-polish` work with Andy's `test/database-tests` branch merged in. The merge was done on the `final-phase` branch, which is kept for reference.

What's in the final version: lost and found reports with full SDSU building names, an indoor area and a campus map; search; possible matches with plain reasons; private claims with hidden questions, older photos and an in-person check; staff review, disputes and handover; and an "Inside the database" page that shows the schema and the rules working.

[Live site](https://finditsdsu.pythonanywhere.com/) (it runs whatever was last deployed, so it can lag behind this branch) · [Technical report](app/static/docs/phase2-technical-report.pdf) · [Database notes](docs/database.md) · [Evaluation](docs/database-evaluation.md)

![FindIt SDSU homepage](docs/screenshots/editorial/home-1440.webp)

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

## The identical items problem

After Phase 1 our TA asked: what happens if two people lose the exact same AirPods? Matching can't tell them apart, so we changed how claims work:

- Matching only **suggests** possible matches. It never decides who owns something.
- Whoever turns in an item answers a few private questions about it (what's inside, any stickers or scratches). Claimants answer the same questions without seeing the real answers, and staff compare the two.
- Claimants can add an older photo. Staff see it next to the found item with zoom that moves on both photos at once.
- For phones and earbuds, staff can ask the person to prove it at the desk, like playing a sound from Find My on their own phone. We never ask for passwords.
- Approving a claim only reserves the item. It counts as returned once staff actually hand it over.
- One account can't have more than three open claims in the same category, so nobody can claim every pair of black earbuds.
- If two people really can't be told apart, staff mark the item **disputed**. The database then refuses to release it to anyone until staff settle it.

The demo has a few of these cases set up:

- **Two identical white AirPods Pro** turned in at Love Library, each claimed by different students.
- **Two identical black bottles** at the ARC. One claimant says "water", the other says "cold brew", and the bottle had iced coffee in it.
- **Two black backpacks** that only differ by what's inside. One pair is marked as disputed.
- **Two silver MacBook Airs**. One owner had a serial number, the other unlocked it in front of staff.

## Quick walkthrough (about 3 minutes)

1. Signed out, open **Browse** and click an item. Private details never show up on public pages.
2. Sign in as `student@example.test`. Click **Is this yours?** on an item to see the claim form, then open **My claims** to see a claim where staff asked a question.
3. Sign out, then use **Staff sign in** in the footer with `staff@example.test`.
4. Under **Claims > Needs a decision**, open the **Black Sierra bottle**. One claim matches 0 of 2 answers and the other matches 2 of 2.
5. Open the **White AirPods Pro** claim to see the answers, the photo comparison and the in-person check.
6. Under **Ready for pickup**, hand over the **Burgundy cap**.

## The database

Schema version 13 has 26 tables, 45 foreign keys, 45 triggers, 26 indexes and 3 views (counted by `python -m tools.schema_facts`). Open **Inside the database** in the footer to see the live ER diagram, real queries with their query plans, and the database refusing bad writes on a throwaway copy.

Setting up never deletes anything. `python -m app.init_db` creates a new database, or backs up an older FindIt one and upgrades it in one transaction. If anything fails it rolls back. It refuses files it doesn't recognise. More in [docs/database.md](docs/database.md).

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

The full breakdown, including how we used AI tools, is in [docs/phase2-contributions.md](docs/phase2-contributions.md).

## Other stuff

- The site follows your phone or laptop's light or dark setting, and the moon/sun button in the header switches it. Press <kbd>/</kbd> to jump to the search box.
- The 3D objects floating on the home page were rendered in Blender.
- The database design, queries and integrity rules are explained in the technical report.

[Screenshots](docs/screenshots/editorial/) · [AirPods walkthrough screenshots](docs/screenshots/ownership/) · [Database notes](docs/database.md) · [Evaluation](docs/database-evaluation.md) · [ER diagram](docs/er-diagram.svg) · [Design notes](docs/DESIGN.md) · [Who did what, and how we used AI](docs/phase2-contributions.md)
