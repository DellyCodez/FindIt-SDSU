# PythonAnywhere Phase 2 runbook

Target Python 3.12, the `finditsdsu` PythonAnywhere account, and HTTPS. Publishing the development branch requires a GitHub account with write access. No deployment credentials are needed for the local demo.

## Preflight

Use a PythonAnywhere Bash console. Back up the private SQLite database and uploads during a maintenance window with writers stopped. Select Disable in the Web tab if the existing application is active. Retain the current WSGI configuration and Git commit for rollback.

```bash
set -euo pipefail
umask 077
cd /home/finditsdsu/FindIt-SDSU
test -z "$(git status --porcelain)"
db=/home/finditsdsu/private/findit.sqlite3
uploads=/home/finditsdsu/private/uploads
py=/home/finditsdsu/.virtualenvs/findit/bin/python
backup="/home/finditsdsu/private/backups/phase2-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup"
git rev-parse HEAD > "$backup/previous-commit.txt"
cp /var/www/finditsdsu_pythonanywhere_com_wsgi.py "$backup/wsgi.py"
"$py" - "$db" "$backup/findit.sqlite3" <<'PY'
from contextlib import closing
import sqlite3
import sys
from pathlib import Path

source, destination = sys.argv[1:]
with closing(sqlite3.connect(Path(source).as_uri() + "?mode=ro", uri=True)) as live:
    live.execute("CREATE VIRTUAL TABLE temp.phase2_fts_preflight USING fts5(sample)")
    with closing(sqlite3.connect(destination)) as saved:
        live.backup(saved)
        assert saved.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert saved.execute("PRAGMA foreign_key_check").fetchone() is None
PY
if [ -d "$uploads" ]; then cp -a "$uploads" "$backup/uploads"; fi
printf 'Rollback backup: %s\n' "$backup"
```

Open the printed path and confirm the database and uploads are present before upgrading. For a fresh installation, create a Python 3.12 virtualenv and private upload directory, set them to mode 700 as appropriate, and run `python deployment/create_private_settings.py` from the checkout. That helper writes the scrypt password hash and Flask secret outside Git. Initialize fresh production databases with `--no-demo`.

## Install and migrate

```bash
git fetch origin phase-2-final
git switch phase-2-final || git switch --track -c phase-2-final origin/phase-2-final
git merge --ff-only origin/phase-2-final
"$py" -m pip install -r requirements.txt
FINDIT_DB_PATH="$db" "$py" -m app.init_db --no-demo
FINDIT_DB_PATH="$db" FINDIT_UPLOAD_DIR="$uploads" "$py" - <<'PY'
from app.storage import SCHEMA_VERSION, SQLiteStore

store = SQLiteStore()
with store.connection() as db:
    assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert db.execute("PRAGMA foreign_key_check").fetchone() is None
    db.execute("INSERT INTO report_search(report_search, rank) VALUES ('integrity-check', 1)")
PY
cp deployment/pythonanywhere_wsgi.py /var/www/finditsdsu_pythonanywhere_com_wsgi.py
```

The initializer writes its own pre-migration SQLite backup alongside the existing database. Keep the separate backup above because it also preserves uploads and the previous release metadata.

## Reload and verify

In the Web tab, use `/home/finditsdsu/FindIt-SDSU` for source and working directory, `/home/finditsdsu/.virtualenvs/findit` for virtualenv, and map `/static/` to the checkout's `app/static`. Keep private uploads outside that mapping. Enable HTTPS enforcement. Reload the site.

```bash
base=https://finditsdsu.pythonanywhere.com
for path in / /items /claims/track /resources /static/docs/phase2-technical-report.pdf /static/docs/phase2-presentation.pptx; do
  curl --fail --silent --show-error --output /dev/null "$base$path"
done
curl --silent --show-error --head "$base/admin"
```

Verify the last request redirects to sign-in. Test report, upload, match, claim receipt, tracking, review, and moderation with fictional data in an isolated staging database. Use read-only checks on production unless separately authorized to write demo data there.

## Roll back

Stop writers again. Save the failed release database and uploads in a separate timestamped backup before rollback, particularly if the site accepted new records. Return the Git checkout to the recorded commit, restore the matching WSGI file, and restore the preflight database **and** corresponding uploads together. If new live records exist, reconcile those records before directing traffic to the older data. Reload and repeat the read-only smoke checks. Keep private settings, archives, and production data outside Git.
