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

The demo has 54 fictional reports with photos. Open **Browse > Matched pairs** to see examples of good matches and items that just look similar.

It also walks through how FindIt handles identical items. Matching only suggests candidates. Staff decide ownership from the evidence, and approving a claim is separate from handing the item over.

- **Two pairs of white AirPods Pro** lost in Love Library, and two identical pairs handed in. Each pair has its own inventory reference, both match both lost reports, and the hidden owner questions tell them apart. Both claimants added an older photo, and staff compare it with the found item side by side, with zoom that stays in sync.
- **Two identical black backpacks** that differ only in what's inside. One has a contradicting claim that was rejected, and the other is marked as disputed until staff see both claimants in person.
- **Two silver MacBook Airs**. One is matched by its serial number. The other owner has no receipt, so they unlocked it in front of staff.
- **Two black bottles** at the gym, a claim with too little evidence, and a completed recovery.

Sign in as staff and open **Claims** to see the ownership review page. [Walkthrough screenshots](docs/screenshots/ownership/) show the AirPods case from a claimant's side and from staff's.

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

## A few extras

The objects floating on the home page were rendered in Blender. The database design, queries and integrity rules are written up in the technical report.

The site follows the device's light or dark setting. The moon or sun button in the header overrides it. Press <kbd>/</kbd> on any page with a search box to jump to it.

## Tests and project notes

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

[Screenshots](docs/screenshots/editorial/) · [Database notes](docs/database.md) · [Design notes](docs/DESIGN.md) · [Team contributions and AI assistance](docs/phase2-contributions.md)
