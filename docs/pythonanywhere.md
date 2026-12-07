# Deploy FindIt SDSU (final-phase) on PythonAnywhere

This deploys the `final-phase` branch (schema version 13). We did not deploy it ourselves: these are the steps to do it by hand. The app requires Python 3.12, SQLite 3.35 or newer with FTS5, HTTPS, and a persistent secret. Keep the database, photos, and settings outside the checkout and the static mapping. Deploy only after the target branch is available for the account to fetch.

## Preflight and backup

Stop writers during migration. For an existing deployment, disable the web app in the Web tab and save the current WSGI configuration, checkout commit, database, and uploads. Use SQLite’s backup API to capture committed WAL state.

```bash
set -euo pipefail
umask 077
cd /home/finditsdsu/FindIt-SDSU
test -z "$(git status --porcelain)"
db=/home/finditsdsu/private/findit.sqlite3
uploads=/home/finditsdsu/private/uploads
py=/home/finditsdsu/.virtualenvs/findit/bin/python
backup="/home/finditsdsu/private/backups/findit-final-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup"
git rev-parse HEAD > "$backup/previous-commit.txt"
cp /var/www/finditsdsu_pythonanywhere_com_wsgi.py "$backup/wsgi.py"
"$py" - "$db" "$backup/findit.sqlite3" <<'PY'
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

assert sqlite3.sqlite_version_info >= (3, 35, 0), sqlite3.sqlite_version  # migration 013 needs DROP COLUMN
with closing(sqlite3.connect(Path(sys.argv[1]).as_uri() + "?mode=ro", uri=True)) as source:
    source.execute("CREATE VIRTUAL TABLE temp.preflight USING fts5(value)")
    with closing(sqlite3.connect(sys.argv[2])) as target:
        source.backup(target)
        assert target.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert not target.execute("PRAGMA foreign_key_check").fetchall()
PY
if [ -d "$uploads" ]; then cp -a "$uploads" "$backup/uploads"; fi
printf 'Backup saved in %s\n' "$backup"
```

For a fresh installation, create the private directory and a Python 3.12 virtualenv. Use the production-only secret setup helper in `deployment/create_private_settings.py` or set a generated `SECRET_KEY` in a mode-600 private settings JSON file. `PRESENTER_PASSWORD_HASH` is optional for legacy access.

## Migrate and configure staff

```bash
git fetch origin final-phase
git switch final-phase || git switch --track -c final-phase origin/final-phase
git merge --ff-only origin/final-phase
"$py" -m pip install -r requirements.txt
FINDIT_DB_PATH="$db" "$py" -m app.init_db --no-demo
FINDIT_DB_PATH="$db" FINDIT_UPLOAD_DIR="$uploads" "$py" - <<'PY'
from app.storage import SCHEMA_VERSION, SQLiteStore

with SQLiteStore().connection() as db:
    assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
    db.execute("INSERT INTO report_search(report_search,rank) VALUES ('integrity-check',1)")
PY
cp deployment/pythonanywhere_wsgi.py /var/www/finditsdsu_pythonanywhere_com_wsgi.py
```

`app.init_db` never deletes or resets a database. On an older FindIt file it checks the rows against the new rules, writes its own backup next to the database (`findit.sqlite3.before-v12-*.sqlite3`), runs every migration in one transaction, checks foreign keys and compares the result with a fresh schema before it commits. If anything fails it rolls back and leaves the file as it was. It refuses files it does not recognise, including a file from the old rebuild-only `test/database-tests` schema. That file only ever held demo data: make a new database instead.

If no named staff account exists, run `FINDIT_DB_PATH="$db" "$py" -m tools.create_staff "Staff Name" staff-address` with the authorized reviewer's actual address. It prompts privately for a 12 to 128 character password and refuses to reassign an existing email. The app never creates a staff account on its own, and demo accounts only exist in databases made by `tools/demo_overhaul.py`, which refuses to run with `FINDIT_PUBLIC=1`. The migration deliberately leaves legacy contacts and guest reports unowned by newly created accounts. It also preserves historical Returned statuses without creating new handover events.

## Reload and verify

Set the source and working directory to `/home/finditsdsu/FindIt-SDSU`, the virtualenv to `/home/finditsdsu/.virtualenvs/findit`, and the `/static/` mapping to the checkout’s `app/static`. Turn on HTTPS enforcement. Verify that demo mode is off. Re-enable and reload the site.

```bash
base=https://finditsdsu.pythonanywhere.com
for path in / /items /locations /sign-in /resources /claims/track; do
  curl --fail --silent --show-error --output /dev/null "$base$path"
done
curl --silent --show-error --head "$base/account"
curl --silent --show-error --head "$base/admin"
```

The last two requests should redirect an anonymous visitor to sign-in. As an authorized user, verify staff enumeration and the new analytics against the intended production data. Run report, receipt, claim, and handover write tests in an isolated staging database. Leave real department participation unpublished until the operating arrangement has been confirmed.

## Rollback

Stop writes. The quickest rollback for the database is the copy `app.init_db` made (`findit.sqlite3.before-v12-*.sqlite3`) or the preflight backup above; the code rollback is `git switch` back to the commit in `previous-commit.txt`. A version 12 checkout cannot open a version 13 database, so restore both together. Take a separate backup of the failed release database and uploads before restoring the previous version. Match the previous checkout commit, WSGI configuration, database schema, and upload set from the preflight backup. Reconcile any live records created after migration before routing traffic to the restored release.
