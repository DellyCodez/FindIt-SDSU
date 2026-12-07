# FindIt SDSU

FindIt SDSU is our final project for CS 514 (Database Systems) at San Diego State. It's a lost-and-found site for campus: you can post something you lost or found, search by building, and send a private claim when you spot your stuff. Staff get their own side of the app to review claims and hand items back.

Team: **Alexander Hills**, **Andy Thai** and **Samuel Shadi**. This is a student project, not an official SDSU service.

Built with Flask and SQLite (with FTS5 for search).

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

That prints the demo logins and a password. If you already have a demo database, pick a new filename.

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

## How the code is laid out

| Folder | What's in it |
| --- | --- |
| `app/` | The Flask app. `__init__.py` and `portal.py` have the routes, `storage.py` and `workspace.py` talk to the database, `matching.py` and `search.py` do matching and search. |
| `app/templates/` | Jinja pages. Files starting with `_` are pieces shared between pages. |
| `app/static/` | CSS, JavaScript, fonts and images. All the colors live in `tokens.css`. |
| `tests/` | All the pytest modules (application, database, matching, browser). `tests/support.py` has the shared sign-in helper. |
| `database/` | `schema.sql` (the whole schema in one file) and our benchmark and evaluation scripts. |
| `tools/` | Scripts for the demo data, staff accounts, screenshots and the slides. |
| `deployment/` | Setup for PythonAnywhere. |
| `docs/` | Our notes, screenshots and the contributions page. |

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The same tests run on GitHub Actions on every push.

## Other stuff

- The site follows your phone or laptop's light or dark setting, and the moon/sun button in the header switches it. Press <kbd>/</kbd> to jump to the search box.
- The 3D objects floating on the home page were rendered in Blender.
- The database design, queries and integrity rules are explained in the technical report.

[Screenshots](docs/screenshots/editorial/) · [AirPods walkthrough screenshots](docs/screenshots/ownership/) · [Database notes](docs/database.md) · [Design notes](docs/DESIGN.md) · [Who did what, and how we used AI](docs/phase2-contributions.md)
