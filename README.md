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

## Tests and project notes

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

[Screenshots](docs/screenshots/editorial/) · [Database notes](docs/database.md) · [Team contributions](docs/phase2-contributions.md)
