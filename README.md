# FindIt SDSU

A campus lost-and-found web app for San Diego State University. Browse public reports, check published campus contacts, and use an account to follow a report or claim. FindIt is an independent student project. Campus offices listed in the directory have no confirmed FindIt participation.

![FindIt 2.0 desktop home with fictional demonstration records](docs/screenshots/home-desktop.webp)

## What works

| Public board | Member workspace | Staff workspace |
| --- | --- | --- |
| Lost and found tabs, grid/list, result counts and pagination | Register, sign in and out, update display name | Review queues, private side-by-side evidence and claim history |
| Keyword prefixes, selected synonyms and location/date phrases | Post and edit eligible reports, replace photos, close or independently recover a lost item | Request information, reserve an approved item, and confirm a separate physical handover |
| Brand, color, campus building, date and status filters | Compare reports, bookmark items, save searches, and receive in-app alerts | Record receipt and transfers, search holdings, print a staff-only QR label, archive collected inventory |
| Published SDSU office directory and sensitive-property guidance | Track claims, send private replies, or withdraw eligible claims | Date-filtered analytics, moderation, and role directory |

## Set up locally

Use Python 3.12 with SQLite FTS5. On Windows, replace `.venv/bin/python` below with `.\.venv\Scripts\python.exe`.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m app.init_db --no-demo
.venv/bin/python run.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/). Create a standard member via the site. Provision a separate trusted staff login from the command line. The command prompts for a password without echoing it.

```bash
.venv/bin/python -m tools.create_staff "Local Reviewer" reviewer@example.test
```

A legacy presenter password hash remains supported for existing installations. Configure public mode and persistent secrets through the [PythonAnywhere runbook](docs/pythonanywhere.md).

## Fictional demonstration

Use a fresh database path for each demonstration seed. The CLI prints three demo emails and a generated password for that disposable database. The board contains 40 fictional reports with item photos across seven categories. The demo banner links to ten side-by-side comparisons, including close matches and plausible lookalikes with conflicting clues.

```bash
.venv/bin/python -m tools.demo_overhaul --database instance/findit-2-demo.sqlite3
FINDIT_DB_PATH=instance/findit-2-demo.sqlite3 FINDIT_DEMO=1 .venv/bin/python run.py
```

PowerShell startup:

```powershell
.\.venv\Scripts\python.exe -m tools.demo_overhaul --database instance/findit-2-demo.sqlite3
$env:FINDIT_DB_PATH = 'instance/findit-2-demo.sqlite3'
$env:FINDIT_DEMO = '1'
.\.venv\Scripts\python.exe run.py
```

Sign in as the demo student to see an open loss with a possible match, saved searches, notifications, and claims in several stages. Sign in as demo staff to inspect inventory, review a claim, and distinguish approval from collection. The demo uses fictional images and data and is blocked from public mode.

## Verify

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m database.benchmark_phase2
.venv/bin/python -m pip install playwright
.venv/bin/python -m tools.verify_browser --channel msedge --screenshots build/overhaul-review
```

The browser script uses a disposable database. It exercises registration, compact search and bookmarking, two guided reports, image preview, comparison examples, a private claim and reply, receipt and transfer, approval, and confirmed collection. The responsive matrix includes 1440, 1024, and 390 px and selected 320 px checks. See the [design review captures](docs/screenshots/editorial/) and [database design](docs/database.md).

## Release notes

- Reports and claims that predate login retain their original contact records. A matching email does not grant account ownership. Older claims with a legacy receipt code remain trackable.
- Earlier Returned records remain visible as historical outcomes. Confirmed-handover statistics count only version 10 recovery events.
- Saved searches use supported deterministic keywords and filters. Alerts are in-app and created when qualifying reports are posted or edited.
- Pilot work still needs campus onboarding, a custody and retention policy, and official approval before institutional use.
- The original course pages and deliverables remain available through the project archive in the footer.

The existing project roles and historic academic materials are preserved in [team contributions](docs/phase2-contributions.md). Technical review and UI reference notes are in [product design](docs/DESIGN.md).
